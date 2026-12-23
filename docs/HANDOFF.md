# Catatan Pengembangan: Proyek Portofolio PM2.5 Jakarta

Dokumen ini memuat aturan dan rencana pengembangan proyek. Baca seluruhnya sebelum mengubah apa pun.

## 1. Tujuan

Menyempurnakan repo `AlGibran18/jakarta-pm25-forecasting-mlops` menjadi proyek portofolio MLOps yang matang. Pemilik: `AlGibran18`. Proyek ini awalnya tugas akhir mata kuliah MLOps (LK-05 sampai LK-10), semesternya sudah selesai, dan sekarang dikembangkan untuk portofolio.

Prinsip kerja yang diminta pemilik:
- Dikerjakan pelan tapi matang, tahap demi tahap. **Tidak boleh ada kesalahan:** verifikasi setiap perubahan sebelum dianggap selesai.
- Pemilik hanya memeriksa hasil. Kerjakan otomatis, tetapi lewat branch dan pull request.
- Bahasa komunikasi dan dokumentasi utama: Indonesia. Komentar kode dan README mengikuti gaya yang sudah ada.

## 2. Aturan wajib

1. **Jangan pernah push langsung ke `main`.** Satu tahap = satu branch (`chore/...`, `feat/...`) = satu pull request kecil dan terfokus. Jangan force-push dan jangan menulis ulang riwayat.
2. **Jangan memalsukan hasil.** Dataset `source=simulation` harus selalu berlabel simulasi. Jangan menyajikan metrik data simulasi sebagai akurasi nyata. Jangan memfabrikasi angka, tangkapan layar, atau riwayat run CI.
3. **Rahasia tidak boleh masuk Git:** `.env`, `.dvc/config.local`, `mlflow.db`, kunci API OpenWeatherMap atau OpenAQ, kredensial MinIO. Hanya `.env.example` yang dilacak. Pindai sebelum setiap commit.
4. **Jangan mengubah data terversi tanpa DVC.** Setiap perubahan dataset: `dvc add`, `dvc push` ke `ci_remote`, lalu commit pointer `.dvc` beserta objek di `dvc_ci_store/`.
5. **Jangan menambah dependensi tanpa dipatok versinya** (ikuti gaya `==` di `requirements*.txt`). Jaga `mlflow-skinny` untuk image API dan `mlflow` penuh hanya di tempat yang memang perlu.
6. **Jangan menyentuh tugas kuliah lama sebagai bukti akademik** (`docs/legacy/`, laporan LK). Boleh dirapikan, tidak boleh dihapus.
7. Satu perubahan perilaku = satu tes. Jangan menurunkan ambang atau menghapus tes agar CI hijau.

## 3. Fakta repo (per 23 Des 2026)

- Python 3.12 (CI), XGBoost 3.4.1, scikit-learn 1.9.1, pandas 3.0.6, MLflow 3.17.1, DVC 3.x, FastAPI 0.135.2, ruff 0.17.8.
- Struktur: `src/{api,data,features,models,observability}`, `tests/`, `configs/thresholds.yaml` (`mae_max: 15.0`, dari LK-01), `docker/`, `monitoring/` (Grafana + Prometheus), `docs/`, `dvc_ci_store/`.
- Target: PM2.5 pada +3 jam, fitur lag 1 sampai 6 jam, kolom target `target_pm2_5_lead_3`, split kronologis dengan purging (`purged_temporal_v1`).
- Data demo: 327 baris, `source=simulation`. Pointer DVC: raw md5 `fadb38dde13da2dd352faa8f7733344e`, fitur md5 `65c3e5aaa6d16236bd260ce73ee8a298`. Objeknya ada di `dvc_ci_store/`.
- DVC remote default: `ci_remote` (`../dvc_ci_store`, di dalam Git). `minio_remote` hanya untuk lokal (endpoint `127.0.0.1:9000`, kredensial di `.dvc/config.local`).
- Pipeline CI (`.github/workflows/mlops-automation.yaml`): lint, test, train, evaluate, register. Registry CI bersifat sementara (artifact).
- Tes: 52 lulus saat data DVC sudah dipulihkan. Tanpa `dvc pull`, 5 tes kontrak data gagal dengan `FileNotFoundError`; itu perilaku yang disengaja, bukan bug.
- Layanan: API di port 18000, Grafana di 3000, Prometheus scrape tiga replika serving.
- Repo sebelumnya bernama `MLOps-Prediksi-PM25-Jakarta`. GitHub mengalihkan nama lama.

## 4. Status tahap

| Tahap | Isi | Status |
| --- | --- | --- |
| 1 | Kerapian repo: ruff, `pyproject.toml`, Makefile, lint di CI, perbaikan nama repo | Selesai, di-merge lewat PR #17 |
| 2 | Data nyata (gabungan) | Selesai, di-merge lewat PR #18. Dataset OpenAQ PM2.5 terversi; lihat `docs/data_sources.md`. Model nyata hanya memakai PM2.5 dan waktu. OpenWeatherMap disimpan terpisah dan belum diuji dengan kunci sungguhan |
| 3 | Model yang jujur | Selesai, di-merge lewat PR #19. Model `pm25-openaq`; lihat `docs/model_card.md`. Data uji mulai 2022 tidak boleh dipakai untuk memilih model. API belum memakainya |
| 4 | Drift dan retraining | Kode di-merge lewat PR #20; menunggu `OWM_API_KEY` untuk putaran pertama |
| 5 | Kualitas rekayasa | Selesai, di-merge lewat PR #21. Tanpa Dependabot atas keputusan pemilik; rilis `v0.5.0` diterbitkan pemilik |
| 6 | Presentasi portofolio | Selesai, PR #22, rilis v0.5.0 |

Cara memeriksa tahap 1: `git log --oneline -5`, `ls Makefile pyproject.toml requirements-lint.txt`, lalu `make check` setelah `make install` dan `make data`.

## 5. Rencana tahap

Keputusan pemilik: sumber data nyata adalah **gabungan** data historis publik (untuk melatih) dan OpenWeatherMap berjalan (untuk data terbaru dan drift).

### Tahap 2: Data nyata
- Cari dan **verifikasi** sumber data historis PM2.5 publik untuk Jakarta (mis. OpenAQ, stasiun kedutaan AS, data resmi DKI). Periksa lisensi, cakupan waktu, frekuensi, dan apakah memerlukan kunci API. Jangan mengasumsikan; baca dokumentasi terkini.
- Bila diperlukan kunci API, hentikan dan minta pemilik menyediakannya lewat `.env` lokal atau GitHub Secrets. Jangan menyimpannya di repo.
- Tambahkan skema dan kolom provenance (`source` bernilai misalnya `openaq_historical`, `owm_live`, `simulation`) dan validasi sumber di `src/data/ingest_data.py`.
- Perluas `src/features/preprocess.py` untuk menangani celah waktu, duplikat, dan nilai hilang secara eksplisit (dan teruji). Dokumentasikan keputusan imputasi.
- Versikan dataset nyata dengan DVC. Pastikan ukurannya wajar untuk Git; bila besar, jangan masukkan ke `dvc_ci_store/` dan jelaskan strategi remote untuk CI.
- Pertahankan dataset simulasi hanya untuk demo dan tes. Pisahkan jalur data nyata dan simulasi di konfigurasi.
- Selesai bila: dataset nyata terversi, tes kontrak data hijau, README menjelaskan sumber, lisensi, dan batasannya.

### Tahap 3: Model yang jujur
- Tambahkan baseline: persistence (prediksi = nilai sekarang) dan rata-rata per jam. Model XGBoost harus dibandingkan terhadap baseline.
- Validasi berbasis waktu (rolling-origin atau expanding window) selain split tunggal. Laporkan MAE, RMSE, R², dan skill score terhadap persistence.
- Tuning hiperparameter yang terlacak di MLflow (mis. Optuna) tanpa kebocoran data. Tetap pilih model berdasarkan validasi, bukan test.
- Interval ketidakpastian (mis. quantile regression atau conformal) dan pelaporan cakupannya.
- Model card di `docs/model_card.md`: data, metrik, batasan, penggunaan yang tidak disarankan.
- Perbarui `configs/thresholds.yaml` hanya dengan alasan tertulis; jangan melonggarkan ambang demi lolos.

### Tahap 4: Drift dan retraining
- Deteksi drift fitur dan target (mis. PSI atau KS test, bisa dengan Evidently bila ringan). Keluarkan metrik ke Prometheus dan panel Grafana.
- Workflow terjadwal (`schedule` dan `workflow_dispatch`) untuk menarik data terbaru, mengevaluasi drift, dan melatih ulang bila melewati ambang.
- Aturan champion-challenger: model baru dipromosikan hanya bila MAE membaik lebih dari 5% (sesuai LK-01) dan lolos gate. Promosi harus tercatat dan bisa di-rollback.
- Tes untuk logika drift dan keputusan promosi.

### Tahap 5: Kualitas rekayasa
- Cakupan tes (pytest-cov) dengan ambang realistis di CI.
- Pre-commit (ruff) dan, bila bermanfaat, pengecekan tipe bertahap (mypy atau pyright) pada modul inti.
- CI membangun image Docker dan memindai kerentanan (mis. Trivy) tanpa menggagalkan tanpa alasan.
- Pisahkan job CI agar paralel dan lebih cepat; manfaatkan cache.
- Rilis bertag (`v0.x`) dan `CHANGELOG.md`. Dependabot atau Renovate untuk dependensi.
- `CONTRIBUTING.md` singkat dan `SECURITY.md`.

### Tahap 6: Presentasi portofolio
- README baru yang ringkas: satu paragraf masalah dan solusi, diagram arsitektur, hasil nyata terhadap baseline, tangkapan layar Grafana dan MLflow, quick start 5 menit, dan tautan ke dokumen mendalam. Pindahkan isi laporan panjang ke `docs/`.
- Ringkasan bahasa Inggris di bagian atas README (atau `README.en.md`).
- Tangkapan layar dan GIF demo harus dari sistem yang benar-benar berjalan. Minta pemilik bila perlu menjalankan lokal.
- Topik repo GitHub, deskripsi singkat, dan badge CI. Bila memungkinkan, demo daring ringan atau video pendek.
- Bagian "Keputusan desain dan batasan" yang jujur: apa yang dibangun, apa yang tidak, dan kenapa.

## 6. Cara memverifikasi setiap tahap

```bash
make install          # dependensi dev
make data             # dvc pull dataset CI
make check            # ruff + pytest, harus hijau
make train            # latih dan catat ke MLflow
make up && make down  # layanan Docker Compose
```

Sebelum membuka PR: `ruff check .`, `ruff format --check .`, `pytest`, pindai rahasia (`git diff --cached | grep -iE "api[_-]?key|secret|password|minioadmin"`), pastikan `git status` tidak memuat `.env`, `mlflow.db`, `mlruns/`, atau `build/`. Setelah PR dibuka, tunggu seluruh job CI hijau dan baca lognya, jangan menganggap lolos tanpa melihat.

Setiap PR berisi: ringkasan perubahan, alasan, cara menguji, dan hal yang belum terverifikasi (jujur). Setelah tiap tahap, laporkan ke pemilik dengan singkat.

## 7. Jebakan yang sudah dikenal

- `dvc diff` terhadap commit lama gagal dengan "expected 'url'" bila `.dvc/config.local` ada; pindahkan sementara.
- Remote `minio_remote` hanya berfungsi bila container MinIO hidup (`docker start minio_server`). CI selalu memakai `ci_remote`.
- Image resmi MinIO ditarik dari Docker Hub dan Quay; pemilik memakai mirror `dappros/minio:RELEASE.2025-09-07T16-13-09Z`.
- Perubahan dataset tanpa `dvc add` membuat tes kontrak data gagal (run #1 LK-08 gagal karena ini).
- Stage Model Registry sudah deprecated di MLflow 3.x tetapi masih dipakai bersama alias; saat mempromosikan ke Production, hapus alias `staging` yang basi.
- Registry di CI bersifat sementara; jangan mengklaimnya sebagai registry permanen.
- Pemilik bekerja di VS Code dengan WSL Ubuntu (clone di `~/projects/`), kadang di GitHub Codespaces. Jangan mengasumsikan path Windows.

## Titik lanjut: data OpenWeatherMap asli (23 Desember 2026)

Branch `fix/owm-retry`, belum di-merge dan belum ada PR. Secret `OWM_API_KEY` sudah terpasang dan kuncinya valid.

Hasil aksi `check-api` dari GitHub Actions:

| Permintaan | Hasil |
| --- | --- |
| Data saat ini | HTTP 200 |
| Riwayat 1 hari dan 3 hari terakhir | HTTP 200 (25 dan 73 baris) |
| Riwayat 7 hari terakhir | Tidak dijawab dalam 45 detik |
| Riwayat 1 hari yang berakhir 3, 7, 30, dan 365 hari lalu | Tidak dijawab dalam 45 detik |

Belum diketahui apakah ini gangguan sementara atau batasan layanan. Belum ada putaran pemantauan dengan data asli yang berhasil.

Langkah berikutnya:

1. Jalankan `check-api` lagi. Bila riwayat lama sudah dijawab, jalankan `run` lalu `compare-sources`.
2. Bila tetap tidak dijawab, usulkan pengumpulan harian yang menyimpan data di branch `live-state`. Jadwal mingguan tidak cukup karena hanya sekitar 3 hari terakhir yang terbaca.
3. Jangan mengganti data yang hilang dengan simulasi.
