"""Tautan relatif di dokumentasi harus menunjuk berkas dan judul yang ada."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md")]


def anchors(path):
    headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_relative_links_resolve(page):
    for link in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
        if re.match(r"(https?|mailto):", link):
            continue
        target, _, anchor = link.partition("#")
        path = (page.parent / target).resolve() if target else page
        assert path.exists(), link
        assert not anchor or anchor in anchors(path), link


def test_readme_metrics_match_published_report():
    """Angka di README tidak boleh berbeda dari laporan evaluasi."""
    report = json.loads((ROOT / "docs/experiments_openaq.json").read_text())["test"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = {"model": "**Model XGBoost**", "persistence": "Persistence", "hourly_mean": "Rata-rata"}
    for name, label in rows.items():
        row = next(line for line in readme.splitlines() if line.startswith(f"| {label}"))
        for metric in ("mae", "rmse", "r2"):
            value = f"{report['overall']['metrics'][name][metric]:.2f}".replace(".", ",")
            assert value in row, (name, metric)
    skill = report["overall"]["metrics"]["model"]["mae_skill"]
    assert f"{skill:.1%}".replace(".", ",") in readme and f"{skill:.1%}" in readme
