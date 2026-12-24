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

## Data cuaca: ERA5 lewat Open-Meteo

Dipakai hanya untuk menguji apakah cuaca membantu memperingatkan lonjakan. Model yang dilayani saat ini tidak memakainya.

| Hal | Keterangan |
| --- | --- |
| Sumber | Analisis ulang ERA5 dari ECMWF/Copernicus, lewat [Historical Weather API Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api) dengan `models=era5` |
| Lokasi | Titik grid terdekat dari stasiun Jakarta Central; grid sekitar 25 km |
| Cakupan | 8 November 2016 – 9 April 2025 (UTC), 73.800 jam |
| Tanggal unduh | 24 Desember 2026 |
| Berkas | `data/raw/weather_era5.csv`, dilacak DVC. Aturannya di [configs/weather.yaml](../configs/weather.yaml) |
| Lisensi | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). API gratisnya hanya untuk pemakaian nonkomersial, kurang dari 10.000 panggilan per hari |

[Weather data by Open-Meteo.com](https://open-meteo.com/). Perubahan: nilai tidak diubah, kolom `source` ditambahkan, lalu data diturunkan menjadi fitur.

| Variabel | Satuan | Arti waktu pada jam `t` | Jam kosong |
| --- | --- | --- | ---: |
| Kecepatan dan arah angin (10 m) | km/jam, ° | Sesaat | 0 |
| Curah hujan | mm | Jumlah selama satu jam sebelum `t` | 0 |
| Suhu dan kelembapan (2 m) | °C, % | Sesaat | 0 |
| Tekanan permukaan | hPa | Sesaat | 0 |
| Tinggi lapisan batas | m | Tidak dijelaskan di dokumentasi; diperlakukan sebagai sesaat | 4.368 |

- Tinggi lapisan batas kosong pada 1 Januari – 30 Juni 2024. Nilainya dibiarkan kosong. Periode validasi 2019–2021 lengkap.
- Fitur hanya memakai cuaca pada jam `t` atau sebelumnya, dan tes otomatis membuktikannya. Waktu PM2.5 menandai akhir jam pengukuran, jadi keduanya sejajar.
- **Bukan pengukuran di stasiun.** Satu sel grid mencakup wilayah luas, termasuk laut di utara Jakarta.
- **Tidak tersedia seketika.** ERA5 terlambat sekitar 5 hari dan disusun dengan pengamatan yang datang kemudian. Hasil eksperimen dengan data ini adalah batas atas, bukan kinerja pemakaian langsung.

Unduh ulang dengan `python -m src.data.ingest_weather`. Hasilnya bisa berbeda bila sumbernya direvisi, jadi versi yang dipakai adalah yang tercatat di DVC.
