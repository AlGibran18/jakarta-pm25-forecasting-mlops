# Prediksi PM2.5 Jakarta: Sistem MLOps dari Data sampai Pemantauan

[![MLOps Automation](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/workflows/mlops-automation.yaml/badge.svg)](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/workflows/mlops-automation.yaml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
[![Lisensi MIT](https://img.shields.io/badge/lisensi-MIT-green)](LICENSE)

**[Buka dashboard](https://algibran18.github.io/jakarta-pm25-forecasting-mlops/)** · tersedia dalam bahasa Indonesia dan Inggris (*English via the top-right button*)

[![Dashboard: panorama Jakarta yang memudar mengikuti PM2.5 sekarang, prakiraan tiga jam lagi, dan yang benar-benar terjadi](dashboard/preview.png)](https://algibran18.github.io/jakarta-pm25-forecasting-mlops/)

> **English summary.** An end-to-end MLOps system that forecasts PM2.5 in Jakarta three hours ahead. Data is versioned with DVC, an XGBoost model is tracked and registered with MLflow, and GitHub Actions tests, trains, evaluates, and registers it. The stack runs on Docker Compose with FastAPI, three serving replicas, Prometheus, and Grafana. On held-out station data (January 2022 – April 2025), the model's error is **9.6% lower than a persistence baseline** (MAE 9.31 vs 10.29 µg/m³). It performs *worse* than persistence during high-pollution hours, so it must not be used for health alerts. The forecast API and all three serving replicas run this station model; only the legacy `/predict` endpoint still uses **simulated** data.

## Masalah dan solusi

Kualitas udara Jakarta dapat berubah dalam hitungan jam. Proyek ini memprediksi PM2.5 **tiga jam ke depan** dan membangun sistem di sekelilingnya: data yang terversi, evaluasi yang jujur, rilis model yang terkendali, dan pemantauan setelah model berjalan.

## Hasil pada data nyata

Data uji: pengukuran per jam satu stasiun di Jakarta Pusat, Januari 2022 – April 2025, 5.700 baris. Periode ini tidak dipakai untuk memilih model.

| Metode | MAE (µg/m³) | RMSE | R² |
| --- | ---: | ---: | ---: |
| **Model XGBoost** | **9,31** | **13,14** | **0,52** |
| Persistence (prediksi = nilai sekarang) | 10,29 | 15,05 | 0,37 |
| Rata-rata per jam | 16,20 | 20,13 | -0,12 |

Galat model **9,6% lebih kecil** daripada persistence (rentang 95%: 6,9% – 12,1%).

**Kelemahan utama:** saat PM2.5 mencapai 55 µg/m³ atau lebih, model justru lebih buruk daripada persistence (MAE 21,98 dibanding 20,36) dan cenderung memprediksi terlalu rendah. Dari 294 lonjakan baru, hanya 18 yang terbaca. Model juga kalah saat udara ternyata sangat bersih. Jangan memakainya untuk peringatan kesehatan. Rinciannya ada di [model card](docs/model_card.md).

## Pemantauan dengan data terbaru

Setiap minggu, workflow menarik estimasi polusi terbaru, mengukur drift, dan melatih ulang bila perlu. Putaran pertama pada 23 Desember 2026 menemukan drift besar pada empat dari lima polutan, lalu melatih dan mengaktifkan model versi 1.

Pada 30 hari terakhir, MAE model 9,31 µg/m³ dibanding 14,16 untuk persistence. **Angka ini diukur terhadap estimasi Open-Meteo, bukan stasiun.** Kemiripannya dengan 9,31 pada tabel di atas hanya kebetulan; data dan modelnya berbeda. Rinciannya ada di [jalur hidup](docs/live_pipeline.md), dan laporannya di branch [`live-state`](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/tree/live-state).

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
```

GitHub Actions menjalankan seluruh alur: lint, tes, uji Docker, pelatihan, evaluasi, lalu registrasi. Model yang gagal gerbang kualitas tidak didaftarkan.

## Tampilan sistem

Gambar diambil dari layanan yang berjalan di [GitHub Actions](https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/actions/runs/51306661974) pada 23 Desember 2026, lalu dipotong ke bagian utamanya.

**Tiga replika serving di Grafana.** Model `pm25-openaq` dilatih dari data stasiun. Trafiknya memutar ulang data uji 2022–2025, jadi angkanya bukan kondisi udara saat ini.

![Dashboard Grafana: model pm25-openaq, tiga replika aktif, throughput, latensi, dan distribusi prediksi](docs/images/grafana-serving.png)

**Drift dan pelatihan ulang.** Laporan asli putaran kedua, dihitung dari **estimasi Open-Meteo**, bukan pengukuran stasiun. Model penantang (9,28) hampir sama dengan model aktif (9,29), jadi tidak dipromosikan.

![Dashboard Grafana: PSI dan KS per polutan dengan sumber data openmeteo_live](docs/images/grafana-drift.png)

<details>
<summary><b>Run model data nyata di MLflow</b>, lengkap dengan versi data dan status gerbang kualitas</summary>

![Run MLflow pm25-openaq dengan MAE 9,31 dan quality_gate passed](docs/images/mlflow-run.png)

</details>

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

Untuk tiga replika, Prometheus, dan Grafana, ikuti [panduan monitoring](docs/PANDUAN.md#observability-dan-dashboard).

## Keputusan desain

| Keputusan | Alasan |
| --- | --- |
| Persistence sebagai pembanding wajib | Persistence saja sudah lolos ambang MAE 15, jadi ambang tetap tidak cukup membuktikan model berguna |
| Data uji dikunci sebelum tuning | Hasil validasi (perbaikan 18,2%) ternyata lebih optimistis daripada hasil uji (9,6%) |
| Tiga sumber data dipisah | Pengukuran, estimasi, dan simulasi punya arti berbeda; mencampurnya membuat metrik menyesatkan |
| Drift dibandingkan dengan musim yang sama | Pergantian musim hujan dan kemarau tidak selalu berarti model rusak |
| Promosi hanya bila lebih dari 5% lebih baik | Mencegah model berganti karena selisih kecil yang kebetulan |

## Batasan

- **API tidak memprediksi udara hari ini secara otomatis.** Data stasiun berhenti April 2025, jadi pembacaan terbaru harus dikirim pengguna.
- **Trafik di Grafana adalah putar ulang data uji 2022–2025**, bukan pengguna sungguhan.
- Endpoint lama `/predict` masih memakai model demo dari **data simulasi**.
- **Jalur hidup memakai estimasi, bukan pengukuran.** Rata-ratanya 20 µg/m³ di atas stasiun dan korelasinya hanya 0,31, jadi tidak menggambarkan udara di stasiun itu.
- Hanya satu stasiun, dan datanya berhenti pada April 2025. Akurasi hari ini tidak diketahui.
- Data stasiun bersifat *preliminary*.
- **Dashboard publik memutar ulang data uji 2022–2025**, bukan kondisi udara saat ini. Kabut pada panoramanya adalah ilustrasi.
- Tidak ada autentikasi atau alert otomatis. API dan layanan Docker untuk dijalankan lokal.

## Kualitas rekayasa

Lebih dari 150 tes dengan cakupan minimal 80%, pengecekan tipe pada modul inti, dan pemindaian kerentanan image berjalan di CI. Salah satu tes melatih ulang model data nyata dan mencocokkan hasilnya dengan angka yang dipublikasikan. Dashboard publik dibangun dari model itu dan dibuka di Chrome sebelum diterbitkan.

## Dokumentasi

| Dokumen | Isi |
| --- | --- |
| [Panduan teknis](docs/PANDUAN.md) | Penjelasan lengkap setiap komponen dan perintahnya |
| [Model card](docs/model_card.md) | Hasil, kelemahan, dan cara model dipilih |
| [Sumber data](docs/data_sources.md) | Asal, atribusi, dan kualitas data |
| [Jalur hidup](docs/live_pipeline.md) | Drift, pelatihan ulang, promosi, dan rollback |
| [Kontribusi](CONTRIBUTING.md) · [Keamanan](SECURITY.md) · [Riwayat versi](CHANGELOG.md) | Aturan kerja dan catatan rilis |

## Lisensi dan atribusi

Kode berlisensi [MIT](LICENSE). Data PM2.5 stasiun: U.S. Department of State dan U.S. EPA AirNow, diakses melalui [OpenAQ](https://openaq.org); lisensi MIT tidak berlaku untuk data ini. Data polusi terbaru: [Open-Meteo.com](https://open-meteo.com/) dari model CAMS, lisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
