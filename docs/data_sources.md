# Sumber data nyata: OpenAQ, stasiun Jakarta Central

> **Data bersifat *preliminary*.** Pengukuran ini belum diverifikasi atau divalidasi penuh dan dapat berubah.

## Identitas

| Hal | Keterangan |
| --- | --- |
| Stasiun | US Diplomatic Post: Jakarta Central (lokasi OpenAQ `8637`, sensor PM2.5 `25072`) |
| Sumber asal | U.S. Department of State dan program U.S. EPA AirNow |
| Diakses melalui | [OpenAQ](https://openaq.org), arsip publik `s3://openaq-data-archive` |
| Cakupan | 10 November 2016 – 9 April 2025 (WIB), per jam |
| Tanggal unduh | 23 Desember 2026 |
| Berkas raw | `data/raw/openaq_jakarta_central.csv`: waktu dikonversi ke UTC, nilai PM2.5 tidak diubah, kolom `source` ditambahkan |
| Berkas fitur | `data/processed/features_openaq.csv`: turunan hasil pembersihan dan rekayasa fitur proyek ini |

## Atribusi

Data PM2.5: U.S. Department of State dan U.S. EPA AirNow, diakses melalui OpenAQ. Data bersifat *preliminary*. Pemilik data tidak terlibat dalam proyek ini dan tidak mendukung hasilnya.

## Ketentuan yang diikuti

- [Ketentuan OpenAQ](https://docs.openaq.org/about/terms) dan [FAQ lisensinya](https://docs.openaq.org/about/faq): cantumkan OpenAQ dan sumber asal; pengguna bertanggung jawab mematuhi ketentuan pemilik data.
- [AirNow Data Exchange Guidelines](https://docs.airnowapi.org/docs/DataUseGuidelines.pdf): cantumkan sumber, sebarkan nilai tanpa perubahan, dan nyatakan bahwa data serta hasil analisisnya *preliminary*.
- Lisensi MIT repo ini berlaku untuk kode, **bukan** untuk data stasiun.
- **Belum terverifikasi:** kolom lisensi khusus stasiun pada API OpenAQ. API tersebut memerlukan kunci yang belum tersedia saat dokumen ini ditulis.

## Batas penggunaan

Data dan model turunannya ditujukan untuk pembelajaran dan demonstrasi MLOps. Jangan memakainya untuk regulasi, kebijakan publik, peringatan kesehatan, atau menyimpulkan tren kualitas udara Jakarta.

## Kualitas data

| Pemeriksaan | Jumlah |
| --- | ---: |
| Baris raw | 65.965 |
| Nilai negatif, menjadi hilang | 20.711 (20.450 bernilai `-999`) |
| Nilai tepat 985, menjadi hilang | 453 |
| Jam dengan nilai valid | 44.801 |
| Baris fitur dengan window dan target lengkap | 42.038 |

- Nilai valid tertinggi adalah 238 µg/m³. Karena tidak ada nilai di antara 238 dan 985, angka 985 diperlakukan sebagai kode galat. Ini kesimpulan dari pola data, bukan dari dokumentasi alat.
- Sebanyak 80 jam bernilai nol dipertahankan karena tidak ada dasar untuk membuangnya.
- Waktu menandai **akhir** jam pengukuran. Berkas harian arsip berisi 01:00 sampai 00:00 hari berikutnya, sejalan dengan [penjelasan AirNow](https://www.airnow.gov/about-the-data/). Karena itu nilai pada waktu `t` sudah tersedia saat prediksi dibuat dan tidak membocorkan masa depan.
- Cakupan 2023–2024 sangat jarang. Evaluasi pada periode itu tidak mewakili seluruh tahun.

## Mengulang dari awal

```bash
python -m src.data.ingest_openaq
python -m src.features.preprocess --dataset openaq_historical
```

Selama arsip OpenAQ tidak berubah, hasilnya identik dengan MD5 pada pointer DVC.
