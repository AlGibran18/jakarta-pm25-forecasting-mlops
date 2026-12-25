# Prediksi PM2.5 Jakarta: Sistem MLOps dari Data sampai Pemantauan

[![MLOps Automation](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/workflows/mlops-automation.yaml/badge.svg)](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/workflows/mlops-automation.yaml)
[![Dashboard](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/workflows/dashboard.yaml/badge.svg)](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/workflows/dashboard.yaml)
[![Rilis](https://img.shields.io/github/v/release/AlGibran18/jakarta-pm25-forecasting-mlops?label=rilis)](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/releases)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
[![Lisensi MIT](https://img.shields.io/badge/lisensi-MIT-green)](LICENSE)

Sistem yang memprediksi PM2.5 Jakarta **tiga jam ke depan**, lengkap dengan data terversi, gerbang kualitas, API, pemantauan drift, dan dashboard publik.

**[Buka dashboard](https://algibran18.github.io/jakarta-pm25-forecasting-mlops/)** · [Model card](docs/model_card.md) · [Panduan teknis](docs/PANDUAN.md) · [Riwayat versi](CHANGELOG.md)

[![Dashboard: panorama Jakarta yang memudar mengikuti PM2.5 sekarang, prakiraan tiga jam lagi, dan yang benar-benar terjadi](dashboard/preview.png)](https://algibran18.github.io/jakarta-pm25-forecasting-mlops/)

> **English summary.** An end-to-end MLOps system that forecasts Jakarta's PM2.5 three hours ahead. On held-out station data (January 2022 – April 2025), its error is **9.6% lower than a persistence baseline** (MAE 9.31 vs 10.29 µg/m³). Data is versioned with DVC, models are tracked and registered with MLflow, and GitHub Actions tests, trains, and evaluates every change. FastAPI and three serving replicas run on Docker Compose, monitored with Prometheus and Grafana. A weekly job measures drift and retrains when needed. The [public dashboard](https://algibran18.github.io/jakarta-pm25-forecasting-mlops/) replays the test period, lets you guess against the model, and is available in English. Without retraining, the same model also beats persistence by 13.4% at a second station in South Jakarta. The model also **runs in your browser**, where you can change the inputs; CI checks that it matches the Python version. Weather data improved spike warnings on 2019–2021 data, but the gain disappeared in a single test on 2022–2025, so weather was left out. The model does *worse* than persistence during high-pollution hours, so it must not be used for health alerts.

## Sekilas

| | |
| --- | --- |
| **Hasil** | MAE 9,31 µg/m³, 9,6% lebih kecil daripada persistence, pada 5.700 jam yang tidak dipakai untuk memilih model |
| **Data** | Pengukuran per jam stasiun Jakarta Pusat, diuji lagi di Jakarta Selatan; keduanya melalui OpenAQ dan terversi dengan DVC |
| **Model** | XGBoost dengan interval ketidakpastian 90%; validasi selalu berurutan menurut waktu |
| **Otomasi** | Setiap perubahan kode dites, dilatih ulang, dan dinilai di GitHub Actions; model yang gagal gerbang kualitas ditolak |
| **Operasi** | FastAPI, tiga replika serving, Prometheus, Grafana, drift mingguan, promosi, dan rollback |
| **Kelemahan utama** | Hanya 18 dari 294 lonjakan baru yang terbaca pada ambang 55 µg/m³, jadi tidak layak untuk peringatan kesehatan |

## Dashboard: tebak dulu, lalu lihat jawabannya

[![Rekaman dashboard: pengunjung menggeser tebakan PM2.5, kota ikut memudar, lalu jawabannya dibuka](docs/images/dashboard-tebak.gif)](https://algibran18.github.io/jakarta-pm25-forecasting-mlops/#/tebak)

Pengunjung menebak PM2.5 tiga jam lagi dan dibandingkan dengan model. Halaman lainnya:

- **Prakiraan:** memutar ulang data uji jam demi jam, dengan interval 90%, alasan prakiraan, dan kegagalan terburuk model.
- **Bagaimana kalau?:** pengunjung mengubah PM2.5, riwayat 24 jam, jam, atau bulan, lalu model yang sama dengan produksi menghitung ulang **di browser, tanpa server**. CI memastikan hasilnya sama dengan Python, dengan selisih paling besar 0,001 µg/m³.
- **Keandalan:** menunjukkan kapan model bisa dipercaya. Pengunjung dapat mengatur kepekaan alarm dan harga satu jam yang terlewat, lalu melihat apakah model benar-benar membantu.
- **Pemantauan:** membaca laporan drift mingguan terbaru.

Dashboard memutar ulang data 2022–2025, **bukan kondisi udara saat ini**, dan kabut pada panoramanya adalah ilustrasi.

## Hasil pada data nyata

Data uji: Januari 2022 – April 2025, 5.700 baris.

| Metode | MAE (µg/m³) | RMSE | R² |
| --- | ---: | ---: | ---: |
| **Model XGBoost** | **9,31** | **13,14** | **0,52** |
| Persistence (prediksi = nilai sekarang) | 10,29 | 15,05 | 0,37 |
| Rata-rata per jam | 16,20 | 20,13 | -0,12 |

Galat model **9,6% lebih kecil** daripada persistence (rentang 95%: 6,9% – 12,1%).

**Kapan model kalah.** Saat PM2.5 mencapai 55 µg/m³ atau lebih, model lebih buruk daripada persistence (MAE 21,98 dibanding 20,36) dan cenderung memprediksi terlalu rendah. Model juga kalah saat udara ternyata di bawah 15 µg/m³ (7,69 dibanding 6,52).

**Kapan model berguna sebagai alarm.** Hanya bila satu jam tinggi yang terlewat dianggap setara sekitar 7 alarm palsu atau lebih. Di bawah itu, keunggulannya atas alarm dari nilai sekarang belum terbukti.

**Apakah model berlaku di stasiun lain?** Ya, di Jakarta Selatan, **tanpa dilatih ulang**. Aturannya dibekukan sebelum dinilai:

| Stasiun dan periode uji | MAE model | MAE persistence | Perbaikan (rentang 95%) |
| --- | ---: | ---: | ---: |
| Jakarta Pusat, 2022 – April 2025 | 9,31 | 10,29 | 9,6% (6,9% – 12,1%) |
| **Jakarta Selatan, 2022 – November 2025** | **10,61** | **12,24** | **13,4% (11,7% – 14,8%)** |
| Jakarta Selatan, setelah 9 April 2025 | 10,59 | 12,61 | 16,0% (13,9% – 18,2%) |

Periode terakhir belum pernah dipakai di proyek ini. Udara Jakarta Selatan lebih kotor dan lebih sulit diprakirakan, sehingga galatnya lebih besar walau perbaikannya lebih tinggi. Kelemahannya tetap sama: pada jam 55 µg/m³ atau lebih, model kalah dari persistence.

**Apakah data cuaca membantu memperingatkan lonjakan?** Pada data 2019–2021 ya: average precision naik dari 0,366 menjadi 0,399, melewati syarat yang dikunci sebelum percobaan. Saat diuji satu kali pada 2022–2025, keunggulan itu hilang (0,268 menjadi 0,269), jadi model tetap tanpa cuaca. Menurunkan ambang alarm dari 55 menjadi 44,8 lebih berguna: lonjakan yang tertangkap naik dari 6% menjadi 41%, dengan 27% alarm yang benar. Rinciannya ada di [model card](docs/model_card.md).

## Arsitektur

```mermaid
flowchart LR
    openaq["OpenAQ<br/>pengukuran stasiun"] --> dvc[("DVC<br/>data terversi")]
    sim["Simulasi<br/>data demo"] --> dvc
    dvc --> train["Pelatihan<br/>XGBoost + MLflow"]
    train --> gate{"Gerbang<br/>kualitas"}
    gate --> registry["Model Registry"]
    registry --> api["FastAPI"]
    registry --> serving["3 replika<br/>MLflow Models"]
    serving --> prom["Prometheus"]
    prom --> grafana["Grafana"]
    cams["Open-Meteo (CAMS)<br/>estimasi terbaru"] --> live["Drift, latih ulang,<br/>promosi, rollback"]
    live --> prom
    gate --> site["Dashboard publik<br/>GitHub Pages"]
    live --> site
```

GitHub Actions menjalankan seluruh alur: lint, tes, uji Docker, pelatihan, evaluasi, lalu registrasi. Model yang gagal gerbang kualitas tidak didaftarkan.

## Yang dibangun

| Kemampuan | Penerapan |
| --- | --- |
| Data yang bisa ditelusuri | DVC, kontrak data, dan [registri sumber](configs/datasets.yaml) yang mencegah data simulasi tercampur dengan pengukuran |
| Evaluasi tanpa kebocoran | [Enam lipatan validasi maju](src/models/backtest.py), data uji terkunci, dan bootstrap mingguan |
| Ketidakpastian | Regresi kuantil yang dikalibrasi secara konformal; cakupan 88,9% dari target 90% |
| Rilis model terkendali | MLflow Model Registry dengan [gerbang kualitas](configs/thresholds.yaml) |
| Penyajian | [`POST /forecast`](src/api/app.py) memakai kode fitur yang sama dengan pelatihan; tiga replika MLflow Models |
| Model di browser | [Pohon XGBoost dihitung dengan JavaScript](dashboard/model.js); CI mencocokkannya dengan Python pada seluruh data uji |
| Pemantauan dan pelatihan ulang | PSI dan KS terhadap musim yang sama, [champion–challenger](docs/live_pipeline.md), dan rollback |
| Pengujian | 241 tes dengan cakupan minimal 80%, mypy, pemindaian image dengan Trivy, dan pemeriksaan dashboard di Chrome |

Salah satu tes melatih ulang model data nyata dan mencocokkan hasilnya dengan angka yang dipublikasikan.

## Sistem yang sedang berjalan

Gambar diambil dari layanan yang berjalan di [GitHub Actions](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/runs/51306661974) pada 23 Desember 2026, lalu dipotong ke bagian utamanya.

**Tiga replika serving di Grafana.** Trafiknya memutar ulang data uji 2022–2025, bukan pengguna sungguhan.

![Dashboard Grafana: model pm25-openaq, tiga replika aktif, throughput, latensi, dan distribusi prediksi](docs/images/grafana-serving.png)

**Drift dan pelatihan ulang.** Drift besar ditemukan pada empat dari lima polutan, sehingga model baru dilatih. Model baru itu (9,28) hampir sama dengan model aktif (9,29), jadi tidak dipromosikan. **Angka ini diukur terhadap estimasi Open-Meteo, bukan stasiun**, dan tidak bisa dibandingkan dengan tabel hasil di atas.

![Dashboard Grafana: PSI dan KS per polutan dengan sumber data openmeteo_live](docs/images/grafana-drift.png)

<details>
<summary><b>Run model data nyata di MLflow</b>, lengkap dengan versi data dan status gerbang kualitas</summary>

![Run MLflow pm25-openaq dengan MAE 9,31 dan quality_gate passed](docs/images/mlflow-run.png)

</details>

## Keputusan desain

| Keputusan | Alasan |
| --- | --- |
| Persistence sebagai pembanding wajib | Persistence saja sudah lolos ambang MAE 15, jadi ambang tetap tidak cukup membuktikan model berguna |
| Data uji dikunci sebelum tuning | Hasil validasi (perbaikan 18,2%) ternyata lebih optimistis daripada hasil uji (9,6%) |
| Syarat percobaan dikunci sebelum hasilnya terlihat | Cuaca lolos syarat pada data validasi, tetapi keunggulannya hilang pada data uji. Tanpa uji akhir, model akan bertambah rumit tanpa manfaat untuk peringatan lonjakan |
| Tiga sumber data dipisah | Pengukuran, estimasi, dan simulasi punya arti berbeda; mencampurnya membuat metrik menyesatkan |
| Drift dibandingkan dengan musim yang sama | Pergantian musim hujan dan kemarau tidak selalu berarti model rusak |
| Promosi hanya bila lebih dari 5% lebih baik | Mencegah model berganti karena selisih kecil yang kebetulan |

## Batasan

- **API tidak memprediksi udara hari ini secara otomatis.** Data Jakarta Pusat berhenti April 2025 dan Jakarta Selatan November 2025, jadi pembacaan terbaru harus dikirim pengguna.
- **Trafik di Grafana adalah putar ulang data uji 2022–2025**, bukan pengguna sungguhan.
- Endpoint lama `/predict` masih memakai model demo dari **data simulasi**.
- **Jalur hidup memakai estimasi, bukan pengukuran.** Rata-ratanya 20 µg/m³ di atas stasiun dan korelasinya hanya 0,31, jadi tidak menggambarkan udara di stasiun itu.
- Hanya diuji di dua stasiun Jakarta yang berjarak sekitar 7,5 km. Datanya berhenti pada April dan November 2025, jadi akurasi hari ini tidak diketahui.
- Data stasiun bersifat *preliminary*.
- **Dashboard publik memutar ulang data uji 2022–2025**, bukan kondisi udara saat ini. Kabut pada panoramanya adalah ilustrasi.
- Tidak ada autentikasi atau alert otomatis. API dan layanan Docker untuk dijalankan lokal.

## Mencoba sendiri

Perlu Python 3.12 dan Docker. Tidak perlu API key.

```bash
git clone https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops.git
```

```bash
cd jakarta-pm25-forecasting-mlops
```

```bash
make install
```

```bash
make data
```

Latih model data nyata dan hasilkan ulang tabel di atas:

```bash
make train-real
```

Jalankan API dan MLflow:

```bash
make up
```

Buka API di <http://localhost:18000/docs> dan MLflow di <http://localhost:5000>. Saat pertama kali menyala, API melatih modelnya dari data terversi.

Minta prediksi tiga jam ke depan dari 25 pembacaan PM2.5 terakhir di stasiun:

```bash
curl -X POST http://localhost:18000/forecast -H 'Content-Type: application/json' --data-binary @samples/forecast_request.json
```

Jawabannya, untuk 9 April 2025 pukul 17.00 UTC (dipersingkat):

```json
{"forecast_for": "2025-04-09T17:00:00Z", "pm2_5": 28.9, "interval_90": [11.1, 61.4], "data_source": "openaq_historical"}
```

Setelah model dilatih dengan `python -m src.models.train_openaq --promote`, `make dashboard` membangun dashboard dan membukanya di <http://localhost:8080>.

Untuk tiga replika, Prometheus, dan Grafana, ikuti [panduan monitoring](docs/PANDUAN.md#observability-dan-dashboard).

## Struktur repositori

```text
configs/      konfigurasi dataset, eksperimen, model, dan ambang kualitas
dashboard/    halaman dashboard publik (HTML, CSS, JavaScript)
data/         pointer DVC; isinya dipulihkan dengan `make data`
docs/         panduan, model card, dan laporan evaluasi
monitoring/   konfigurasi dan panel Grafana
src/          data, fitur, model, API, pemantauan, dan pembuat dashboard
tests/        tes unit, integrasi, layanan Docker, dan browser
```

## Dokumentasi

| Dokumen | Isi |
| --- | --- |
| [Panduan teknis](docs/PANDUAN.md) | Penjelasan lengkap setiap komponen dan perintahnya |
| [Model card](docs/model_card.md) | Hasil, kelemahan, dan cara model dipilih |
| [Sumber data](docs/data_sources.md) | Asal, atribusi, dan kualitas data |
| [Jalur hidup](docs/live_pipeline.md) | Drift, pelatihan ulang, promosi, dan rollback |
| [Kontribusi](CONTRIBUTING.md) · [Keamanan](SECURITY.md) · [Riwayat versi](CHANGELOG.md) | Aturan kerja dan catatan rilis |

## Lisensi dan atribusi

Kode berlisensi [MIT](LICENSE). Data PM2.5 stasiun: U.S. Department of State dan U.S. EPA AirNow, diakses melalui [OpenAQ](https://openaq.org); lisensi MIT tidak berlaku untuk data ini. Cuaca historis: ERA5 lewat [Open-Meteo](https://open-meteo.com/), lisensi CC BY 4.0. Data polusi terbaru: [Open-Meteo.com](https://open-meteo.com/) dari model CAMS, lisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
