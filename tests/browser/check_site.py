"""Buka situs hasil build di Chrome: setiap halaman harus tampil tanpa galat dan tanpa terpotong.

Dipakai oleh workflow Pages sebelum menerbitkan. Laporan mingguan dibaca langsung dari GitHub.
"""

import argparse
import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = ["prakiraan", "tebak", "coba", "keandalan", "pemantauan", "sistem"]
SIZES = {"laptop": (1440, 900), "ponsel": (390, 844)}
ROUNDS = 5
MODEL_TOLERANCE = 0.001  # µg/m³; ditetapkan sebelum model browser dibuat
COMPARE = """async (reference) => {
  const { loadModel, scenario } = await import("./model.js");
  const [{ forecast }, data] = await Promise.all([
    loadModel(), fetch("data.json").then((response) => response.json()),
  ]);
  const readings = new Map(data.readings.h.map((hour, i) => [hour, data.readings.v[i]]));
  const gap = (hour, edit, expected) => {
    const { p, lo, hi } = forecast(scenario(readings, hour, data.horizon, edit));
    return Math.max(...[p, lo, hi].map((value, i) => Math.abs(value - expected[i])));
  };
  return [
    ...reference.hours.map((hour, i) => gap(hour, {}, reference.expected[i])),
    ...reference.edits.map((edit, i) =>
      gap(reference.hours[edit.index], edit, reference.edits_expected[i])),
  ];
}"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check_pages(browser, url, output):
    for device, (width, height) in SIZES.items():
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda error, log=errors: log.append(str(error)))
        page.on("console", lambda m, log=errors: m.type == "error" and log.append(m.text))
        page.goto(url)
        for language in ("id", "en"):
            for name in PAGES:
                page.goto(f"{url}#/{name}")
                page.wait_for_selector(f"#{name}:not([hidden]) h1")
                if name == "pemantauan":
                    page.wait_for_selector("#psi svg")
                if name == "coba":
                    page.wait_for_selector("#what-curve svg")
                extra = page.evaluate("document.documentElement.scrollWidth - innerWidth")
                assert extra <= 0, f"{device}/{language}/{name} terpotong {extra}px"
                if language == "id":
                    page.screenshot(path=output / f"{device}-{name}.png", full_page=True)
            page.click("#lang")
        assert not errors, errors
        page.close()


def check_alarm(browser, url):
    page = browser.new_page()
    page.goto(f"{url}#/keandalan")
    lit = page.locator("#dots .on")
    before = lit.count()
    page.fill("#threshold", "35")
    assert lit.count() > before, "ambang lebih rendah harus menangkap lebih banyak lonjakan"
    page.fill("#cost", "20")
    page.click("#use-threshold")
    assert page.is_disabled("#use-threshold")
    page.close()


def check_model(browser, url, reference):
    """Model di browser harus sama dengan Python, termasuk untuk angka yang diubah pengunjung."""
    page = browser.new_page()
    page.goto(url)
    gaps = page.evaluate(COMPARE, reference)
    assert len(gaps) == len(reference["hours"]) + len(reference["edits"])
    # NaN tidak lolos: perbandingannya harus benar untuk setiap baris.
    assert all(gap is not None and gap <= MODEL_TOLERANCE for gap in gaps), max(gaps)
    page.close()
    return max(gaps)


def check_what_if(browser, url):
    page = browser.new_page()
    page.goto(f"{url}#/coba")
    figure = page.locator("#what-scene .pane").nth(1).locator(".figure")
    page.wait_for_selector("#what-curve svg")
    before = figure.inner_text()
    assert page.is_disabled("#what-reset")
    page.fill("#what-now", "180")
    page.fill("#what-history", "300")
    assert figure.inner_text() != before, "prakiraan harus berubah saat angkanya diubah"
    page.click("#what-reset")
    assert figure.inner_text() == before
    page.click("#what-random")
    page.close()


def check_quiz(browser, url):
    page = browser.new_page()
    page.goto(f"{url}#/tebak")
    for number in range(1, ROUNDS + 1):
        answer = page.locator("#quiz-scene .pane").nth(2).locator(".figure")
        assert answer.inner_text() == "?", "jawaban terlihat sebelum tebakan dikunci"
        page.fill("#guess", "30")
        page.click("#lock")
        assert answer.inner_text() != "?"
        if number < ROUNDS:
            page.click("#lock")
    assert page.inner_text("#lock") == "Main lagi"
    page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="build/site")
    parser.add_argument("--output", default="build/screens")
    parser.add_argument("--reference", default="build/model_reference.json")
    args = parser.parse_args()
    reference = json.loads(Path(args.reference).read_text(encoding="utf-8"))
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(QuietHandler, directory=args.site)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        check_pages(browser, url, output)
        check_alarm(browser, url)
        check_quiz(browser, url)
        gap = check_model(browser, url, reference)
        check_what_if(browser, url)
        browser.close()
    print(f"[OK] {len(PAGES)} halaman, {len(SIZES)} ukuran layar, 2 bahasa, dan semua interaksi")
    print(f"[OK] Model browser sama dengan Python; selisih terbesar {gap:.7f} µg/m³")


if __name__ == "__main__":
    main()
