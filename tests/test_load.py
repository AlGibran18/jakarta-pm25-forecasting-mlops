"""Pengirim beban: penemuan replika dan penghitungan request tanpa Docker."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from src.observability import load


def container(name, port, status="healthy"):
    return {
        "Name": name,
        "State": {"Health": {"Status": status}},
        "NetworkSettings": {"Ports": {"8080/tcp": [{"HostPort": port}]}},
    }


def fake_docker(monkeypatch, containers):
    def output(command, text):
        if command[1] == "compose":
            return "\n".join(c["Name"] for c in containers)
        return json.dumps(containers)

    monkeypatch.setattr(load.subprocess, "check_output", output)


def test_replicas_are_sorted_and_mapped_to_host_port(monkeypatch):
    fake_docker(monkeypatch, [container("/b", "2"), container("/a", "1")])
    assert load.discover_replicas(2) == [
        ("/a", "http://127.0.0.1:1"),
        ("/b", "http://127.0.0.1:2"),
    ]


def test_missing_or_unhealthy_replica_is_an_error(monkeypatch):
    fake_docker(monkeypatch, [container("/a", "1", "starting")])
    with pytest.raises(RuntimeError, match="ditemukan 1"):
        load.discover_replicas(2)
    with pytest.raises(RuntimeError, match="healthy"):
        load.discover_replicas(1)


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        body = b'{"predictions": [1.0]}'

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.body)

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield Handler, f"http://127.0.0.1:{http.server_port}"
    http.shutdown()
    http.server_close()


def test_send_requires_predictions(server):
    handler, url = server
    assert load.send(url, {})
    handler.body = b'{"predictions": []}'
    assert not load.send(url, {})
    handler.body = b"bukan json"
    assert not load.send(url, {})
    assert not load.send("http://127.0.0.1:1", {})


@pytest.fixture
def workload(monkeypatch, tmp_path):
    (tmp_path / "build/serving").mkdir(parents=True)
    request = {"dataframe_split": {"columns": ["hour", "pm2_5"]}}
    (tmp_path / "build/serving/request.json").write_text(json.dumps(request))
    (tmp_path / "build/serving/replay.csv").write_text("hour,pm2_5\n1.0,30\n2.0,\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(load, "discover_replicas", lambda n: [("a", "url-a"), ("b", "url-b")])
    monkeypatch.setattr(
        sys, "argv", ["load", "--duration", "0.3", "--rps", "40", "--replicas", "2"]
    )


def test_load_reaches_every_replica(workload, monkeypatch, capsys):
    monkeypatch.setattr(load, "send", lambda url, payload: True)
    load.main()
    counts = json.loads(capsys.readouterr().out)["replicas"]
    assert all(c["success"] > 0 and c["failed"] == 0 for c in counts.values())


def test_load_fails_when_one_replica_fails(workload, monkeypatch):
    monkeypatch.setattr(load, "send", lambda url, payload: url != "url-b")
    with pytest.raises(SystemExit, match="replika gagal"):
        load.main()


def test_missing_history_is_sent_as_null(workload, monkeypatch):
    sent = []
    monkeypatch.setattr(load, "send", lambda url, payload: sent.append(payload) or True)
    load.main()
    assert [p["dataframe_split"]["data"] for p in sent[:2]] == [[[1.0, 30.0]], [[2.0, None]]]
