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
| 3 | Model yang jujur | Selesai, di-merge lewat PR #19. Model `pm25-openaq`; lihat `docs/model_card.md`. Data uji mulai 2022 tidak boleh dipakai untuk memilih model. Dilayani API sejak tahap 7 |
| 4 | Drift dan retraining | Selesai. Kode di PR #20; data asli dari Open-Meteo berjalan sejak 23 Desember 2026 |
| 5 | Kualitas rekayasa | Selesai, di-merge lewat PR #21. Tanpa Dependabot atas keputusan pemilik; rilis `v0.5.0` diterbitkan pemilik |
| 6 | Presentasi portofolio | Selesai, PR #22, rilis v0.5.0 |
| 7 | API melayani model data nyata | Selesai, PR #25, rilis v0.7.0. `/forecast` memakai `pm25-openaq` |
| 8 | Replika dan Grafana memakai data nyata | Selesai, PR #26, rilis v0.8.0. Trafik memutar ulang data uji; `/predict` tetap demo simulasi |
| 9 | Dashboard publik | Selesai, PR #27. Situs statis di GitHub Pages dari `dashboard/` dan `src/dashboard/build.py`. Rilis v0.9.0. Rencana lanjutan ada pada tahap 10–13 |
| 10 | Pengatur kepekaan alarm | Selesai, PR #29, rilis v0.10.0. Alarm model terbukti lebih murah hanya bila satu jam terlewat setara 7 alarm palsu atau lebih |
| 11 | Model berjalan di browser | Langkah berikutnya. Percobaan awal: JavaScript sama persis dengan Python pada 5.700 baris, unduhan sekitar 290 KB |
| 12 | Peringatan lonjakan dan data cuaca | Berjalan. Bagian A selesai (PR #30), bagian B selesai (PR #31), bagian C selesai (PR #32): syarat terpenuhi tipis pada validasi (+0,033). Bagian D di branch `feat/spike-final-evaluation`: keunggulan itu tidak bertahan pada data uji (+0,002), jadi model tetap tanpa cuaca |
| 13 | Uji pada stasiun lain | Opsional. Stasiun Jakarta Selatan belum ditemukan di arsip OpenAQ, dan kunci API yang tersimpan ditolak |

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

### Tahap 10: Pengatur kepekaan alarm
- Tujuan: pengunjung menggeser ambang alarm dan melihat lonjakan yang tertangkap serta alarm yang salah.
- Letak: halaman Keandalan di `dashboard/`; hitungannya di `src/dashboard/build.py`, memakai prediksi yang belum dibulatkan.
- Isi: penggeser ambang, 294 titik lonjakan yang menyala atau padam, dan pertanyaan "satu lonjakan terlewat setara berapa alarm palsu?".
- Pembanding: alarm dari nilai sekarang pada jumlah alarm yang sama. Perhitungan awal dari data yang dibulatkan: pada 1.000 alarm, model menangkap 382 jam tinggi dan persistence 388, sedangkan untuk lonjakan baru 140 dibanding 119. Hitung ulang dan tampilkan apa adanya.
- Batasan: hanya simulasi keputusan pada data uji, tidak dipakai untuk memilih model atau ambang produksi.
- Selesai bila: hasil pada ambang 55 sama dengan model card (18 dari 294), tes dan pemeriksaan browser hijau, dokumentasi diperbarui, rilis v0.10.0.

### Tahap 11: Model berjalan di browser
- Tujuan: "Bagaimana kalau?"; pengunjung mengubah nilai PM2.5 atau jam, lalu prakiraan dan panorama berubah tanpa server.
- Cara: ekspor pohon XGBoost ke JSON dan jalankan dengan JavaScript sendiri, atau ONNX Runtime Web. Bandingkan ukuran berkasnya dulu.
- Selesai bila: hasil JavaScript sama dengan Python pada seluruh data uji dalam toleransi yang ditetapkan di awal.
- Hasil (branch `feat/browser-model`): pohon diekspor ke `model.json` (sekitar 330 KB setelah gzip) dan dihitung oleh `dashboard/model.js`. Toleransi 0,001 µg/m³; selisih terbesar 0,000002 pada 5.700 jam uji dan 300 contoh angka yang diubah.

### Tahap 12: Peringatan lonjakan
Pertanyaan: apakah data cuaca membantu memperingatkan lonjakan PM2.5 tiga jam sebelumnya? Lonjakan berarti PM2.5 sekarang di bawah 55 µg/m³ dan tiga jam lagi 55 atau lebih. Rencana dari pemilik, dibagi menjadi empat PR.

Aturannya dikunci di `configs/experiment_spikes.yaml` sebelum cuaca diuji:
- Semua pilihan hanya memakai enam lipatan validasi 2019–2021.
- Cuaca membantu bila average precision naik minimal 0,03 **dan** batas bawah rentang 95% bootstrap mingguan di atas nol. Yang diputuskan hanya seluruh kelompok cuaca bersama; hasil per kelompok sebagai penjelasan.
- Fitur cuaca hanya dari jam `t` atau sebelumnya. Hasil negatif tetap dilaporkan, dan syarat tidak diubah setelah hasil terlihat.
- Data uji 2022 ke atas sudah pernah dilihat saat menemukan masalah lonjakan. Laporkan dengan catatan itu.

| Bagian | Branch | Isi | Selesai bila |
| --- | --- | --- | --- |
| A | `feat/spike-baseline` | Pembanding resmi, ambang alarm, dan aturan eksperimen | `make spikes` mengulang tabel resmi |
| B | `feat/weather-data` | Dataset ERA5 terversi DVC, fitur angin, hujan, udara, dan lapisan batas | Tes membuktikan cuaca setelah `t` tidak memengaruhi fitur |
| C | `feat/weather-experiment` | Model dengan dan tanpa cuaca, semua run di MLflow, MAE ikut dilaporkan | **Berhenti dan minta keputusan pemilik** |
| D | `feat/spike-final-evaluation` | Bekukan konfigurasi, nilai satu kali pada data uji, perbarui dashboard dan rilis | Semua hasil dilaporkan |

Yang sudah diperiksa untuk bagian B:
- Arsip Open-Meteo (CC BY 4.0, gratis untuk pemakaian nonkomersial, ada batas panggilan harian). Kunci `models=era5`; pilihan bawaan bisa mencampur beberapa model.
- Angin dan hujan ERA5 lengkap 10 November 2016 – 9 April 2025. Suhu, kelembapan, dan tekanan juga lengkap. Tinggi lapisan batas kosong Januari–Juni 2024.
- ERA5 terlambat sekitar 5 hari dan resolusinya sekitar 25 km. Sebut hasilnya sebagai batas atas, bukan kinerja langsung.

### Tahap 13: Uji pada stasiun lain
- Tujuan: mengetahui apakah model berlaku di luar satu lokasi.
- Mulai dengan memeriksa stasiun Jakarta lain di OpenAQ: lisensi, rentang waktu, dan kelengkapan. Hentikan bila datanya tidak memadai.
- Laporkan hasil tanpa pelatihan ulang dan dengan pelatihan ulang secara terpisah.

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

## Sumber jalur hidup (23 Desember 2026)

Pemilik menyetujui penggantian OpenWeatherMap dengan Open-Meteo. OpenWeatherMap hanya menjawab riwayat sekitar 3 hari terakhir walau kuncinya valid. Alasan, hasil putaran pertama, dan selisih terhadap stasiun ada di `docs/live_pipeline.md`.
