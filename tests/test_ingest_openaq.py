import gzip

import pandas as pd
import pytest

from src.data import ingest_openaq as openaq

HEADER = "location_id,sensors_id,location,datetime,lat,lon,parameter,units,value\n"


def day(rows):
    return gzip.compress((HEADER + "".join(rows)).encode())


def row(time="2020-01-01T01:00:00+07:00", parameter="pm25", units="µg/m³", value=30, location=8637):
    return f"{location},1,Jakarta,{time},-6.18,106.83,{parameter},{units},{value}\n"


def test_parse_keeps_only_pm25_in_utc_and_preserves_error_codes():
    df = openaq.parse_day(
        day(
            [row(), row(parameter="o3", units="ppm"), row("2020-01-01T02:00:00+07:00", value=-999)]
        ),
        8637,
    )
    assert list(df["timestamp"]) == [
        pd.Timestamp("2019-12-31T18:00Z"),
        pd.Timestamp("2019-12-31T19:00Z"),
    ]
    assert list(df["pm2_5"]) == [30.0, -999.0]


def test_unexpected_unit_or_location_rejected():
    with pytest.raises(ValueError, match="Satuan"):
        openaq.parse_day(day([row(units="ppm")]), 8637)
    with pytest.raises(ValueError, match="lokasi"):
        openaq.parse_day(day([row(location=1)]), 8637)


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass


def listing(key, token=None):
    more = f"<NextContinuationToken>{token}</NextContinuationToken>" if token else ""
    return FakeResponse(
        '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        f"{more}<Contents><Key>{key}</Key></Contents></ListBucketResult>".encode()
    )


def test_listing_follows_every_page():
    class Session:
        def get(self, url, params, timeout):
            return listing("b") if "continuation-token" in params else listing("a", "x+/=")

    assert openaq.list_keys(Session(), 8637, 2020) == ["a", "b"]


def test_empty_archive_is_an_error(monkeypatch):
    monkeypatch.setattr(openaq, "list_keys", lambda *a: [])
    with pytest.raises(ValueError, match="tidak memuat"):
        openaq.fetch_history(8637, 2020, 2020)
