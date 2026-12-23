"""Penyimpanan model aktif, riwayat promosi, dan rollback berbasis berkas.

Registry MLflow di CI bersifat sementara, sehingga status jalur hidup disimpan sebagai
berkas pada branch `live-state`: setiap perubahan tercatat dan dapat dikembalikan.
"""

import json
import shutil
from pathlib import Path

from xgboost import XGBRegressor


class ModelStore:
    def __init__(self, root):
        self.root = Path(root)
        self.champion_file = self.root / "champion.json"
        self.log_file = self.root / "promotions.jsonl"

    def model_dir(self, version):
        return self.root / "models" / f"v{version}"

    def log(self):
        if not self.log_file.exists():
            return []
        return [json.loads(line) for line in self.log_file.read_text().splitlines() if line]

    def champion(self):
        """Kembalikan (metadata, model), atau None bila belum pernah ada model aktif."""
        if not self.champion_file.exists():
            return None
        version = json.loads(self.champion_file.read_text())["version"]
        return self.load(version)

    def load(self, version):
        directory = self.model_dir(version)
        metadata = json.loads((directory / "metadata.json").read_text())
        model = XGBRegressor()
        model.load_model(directory / "model.ubj")
        return metadata, model

    def promote(self, model, metadata, at, reason, keep=5):
        """Simpan sebagai versi baru lalu jadikan model aktif."""
        versions = [entry["to"] for entry in self.log() if entry["action"] == "promote"]
        version = max(versions, default=0) + 1
        directory = self.model_dir(version)
        directory.mkdir(parents=True)
        model.save_model(directory / "model.ubj")
        metadata = {"version": version, "promoted_at": at, **metadata}
        (directory / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
        self._activate("promote", version, at, reason)
        self._prune(keep)
        return version

    def rollback(self, at, reason):
        """Aktifkan kembali model yang digantikan oleh promosi terakhir yang masih berlaku."""
        current = json.loads(self.champion_file.read_text()) if self.champion_file.exists() else {}
        target = current.get("previous")
        if target is None or not self.model_dir(target).exists():
            raise ValueError("Tidak ada versi sebelumnya untuk rollback")
        self._activate("rollback", target, at, reason)
        return target

    def _activate(self, action, version, at, reason):
        old = None
        if self.champion_file.exists():
            old = json.loads(self.champion_file.read_text())["version"]
        # Setelah rollback, "previous" menunjuk versi sebelum target, bukan versi yang dibuang.
        previous = old
        if action == "rollback":
            origin = [e for e in self.log() if e["action"] == "promote" and e["to"] == version]
            previous = origin[-1]["from"]
        self.champion_file.write_text(
            json.dumps({"version": version, "previous": previous, "since": at}, indent=2) + "\n"
        )
        entry = {"at": at, "action": action, "from": old, "to": version, "reason": reason}
        with self.log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _prune(self, keep):
        active = json.loads(self.champion_file.read_text())
        protected = {active["version"], active["previous"]}
        directories = sorted((self.root / "models").glob("v*"), key=lambda p: int(p.name[1:]))
        for directory in directories[:-keep]:
            if int(directory.name[1:]) not in protected:
                shutil.rmtree(directory)


def decide_promotion(champion_mae, challenger_mae, violations, min_improvement):
    """Kembalikan (promosikan?, alasan). Model pertama cukup lolos syarat kualitas."""
    if violations:
        return False, "Tidak lolos syarat kualitas: " + "; ".join(violations)
    if champion_mae is None:
        return True, "Model pertama; belum ada model aktif"
    # Dibulatkan agar perbaikan tepat di batas tidak lolos karena galat bilangan pecahan.
    improvement = round(1 - challenger_mae / champion_mae, 9)
    detail = f"perbaikan MAE {improvement:.1%}, syarat lebih dari {min_improvement:.0%}"
    return improvement > min_improvement, detail
