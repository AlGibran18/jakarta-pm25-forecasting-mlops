"""Sajikan laporan drift terakhir sebagai metrik Prometheus. Hanya memakai pustaka standar."""

import json
import os
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 9108
HELP = {
    "pm25_live_report_available": "1 bila laporan pemantauan tersedia.",
    "pm25_live_report_timestamp_seconds": "Waktu laporan terakhir dibuat.",
    "pm25_live_active_model_version": "Versi model aktif pada jalur hidup.",
    "pm25_live_retrain_triggered": "1 bila putaran terakhir melatih model penantang.",
    "pm25_live_model_mae": "MAE pada jendela terbaru terhadap target sumber yang sama.",
    "pm25_live_model_mae_skill": "Perbaikan MAE terhadap persistence; 0 berarti setara.",
    "pm25_drift_psi": "Population Stability Index terhadap musim yang sama.",
    "pm25_drift_ks": "Statistik Kolmogorov-Smirnov terhadap musim yang sama.",
}


def samples(report):
    """Hasilkan (nama metrik, label, nilai) dari satu laporan."""
    source = {"source": report["source"]}
    yield "pm25_live_report_available", {}, 1
    generated = datetime.fromisoformat(report["generated_at"]).timestamp()
    yield "pm25_live_report_timestamp_seconds", source, generated
    yield "pm25_live_retrain_triggered", source, int(bool(report["retrain_reasons"]))
    decision, champion = report["decision"] or {}, report["champion"] or {}
    version = decision.get("version", champion.get("version"))
    if version is not None:
        yield "pm25_live_active_model_version", source, version
    for role in ("champion", "challenger"):
        if report[role]:
            labels = {**source, "role": role}
            yield "pm25_live_model_mae", labels, report[role]["metrics"]["mae"]
            yield "pm25_live_model_mae_skill", labels, report[role]["metrics"]["mae_skill"]
    for feature, values in report["drift"]["features"].items():
        labels = {**source, "feature": feature}
        yield "pm25_drift_psi", labels, values["psi"]
        yield "pm25_drift_ks", labels, values["ks"]


def render(path):
    path = Path(path)
    rows: list[tuple[str, dict, float]] = [("pm25_live_report_available", {}, 0)]
    if path.exists():
        rows = list(samples(json.loads(path.read_text(encoding="utf-8"))))
    lines = []
    for name, text in HELP.items():
        selected = [row for row in rows if row[0] == name]
        if selected:
            lines += [f"# HELP {name} {text}", f"# TYPE {name} gauge"]
        for _, labels, value in selected:
            body = ",".join(f'{key}="{label}"' for key, label in labels.items())
            lines.append(f"{name}{{{body}}} {value}" if body else f"{name} {value}")
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    report = os.getenv("DRIFT_REPORT", "/state/report.json")

    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return
        body = render(self.report).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        """Scrape setiap beberapa detik tidak perlu dicatat."""


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
