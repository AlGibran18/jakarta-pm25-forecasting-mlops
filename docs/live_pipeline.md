# Jalur hidup: drift, pelatihan ulang, dan promosi

Proyek ini memakai dua sumber nyata dengan peran yang berbeda.

| Jalur | Target | Peran | Dilatih ulang otomatis? |
| --- | --- | --- | --- |
| `pm25-openaq` | Pengukuran stasiun | Acuan akurasi | Tidak. Data Jakarta Pusat berhenti April 2025 dan Jakarta Selatan November 2025 |
| Jalur hidup `openmeteo_live` | **Estimasi** model CAMS lewat Open-Meteo | Memantau drift dan melatih ulang | Ya, bila syaratnya terpenuhi |

Galat jalur hidup diukur terhadap estimasi Open-Meteo. Angkanya **tidak boleh** dibandingkan dengan akurasi model stasiun.

## Satu putaran

Workflow [Pemantauan Data Hidup](../.github/workflows/live-monitoring.yaml) berjalan setiap Senin 03.17 WIB dan dapat dijalankan manual.

1. Menarik ulang 760 hari riwayat per jam dari Open-Meteo pada koordinat stasiun. Jam yang belum terjadi (prakiraan) dibuang.
2. Membandingkan 30 hari terbaru dengan periode yang sama (±45 hari) pada tahun-tahun sebelumnya, agar pergantian musim tidak selalu terbaca sebagai drift.
3. Menilai model aktif pada 30 hari terbaru.
4. Melatih penantang bila ada PSI ≥ 0,25, model aktif melanggar ambang, atau belum ada model aktif. Data latih berakhir sebelum jendela penilaian.
5. Mempromosikan penantang hanya bila lolos ambang kualitas **dan** MAE-nya lebih dari 5% lebih baik daripada model aktif pada jendela yang sama.

Semua angka diatur di `configs/monitoring.yaml` dan bagian `openmeteo_live` pada `configs/thresholds.yaml`.

## Putaran pertama: 23 Desember 2026

Jendela penilaian: 23 November – 23 Desember 2026, 717 baris. Data latih: 17.520 baris sebelum jendela itu.

| Metode | MAE (µg/m³) | RMSE |
| --- | ---: | ---: |
| Model versi 1 | 9,31 | 12,45 |
| Persistence | 14,16 | 19,31 |

| Polutan | PSI | Status |
| --- | ---: | --- |
| CO | 0,458 | Drift besar |
| NO2 | 0,379 | Drift besar |
| PM2.5 | 0,281 | Drift besar |
| PM10 | 0,274 | Drift besar |
| SO2 | 0,156 | Drift sedang |

Rata-rata PM2.5 pada jendela ini 50,3 µg/m³, dibanding 38,4 pada musim yang sama di tahun-tahun sebelumnya. Model versi 1 diaktifkan karena belum ada model sebelumnya dan lolos ambang kualitas.

Targetnya estimasi Open-Meteo. MAE 9,31 kebetulan sama dengan MAE model stasiun, tetapi keduanya **tidak sebanding**.

### Putaran kedua

Dijalankan 14 menit kemudian dari `main` untuk memeriksa aturan promosi, jadi datanya hampir sama. Drift masih besar sehingga penantang dilatih, tetapi **ditolak**: MAE 9,283 dibanding 9,293, perbaikan 0,1% dari syarat lebih dari 5%. Versi 1 tetap aktif.

## Selisih terhadap stasiun

Diukur pada 4.055 jam yang tersedia di kedua sumber, Agustus 2022 – April 2025.

| Periode | Jam | Rata-rata stasiun | Rata-rata estimasi | MAE | Korelasi |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2022 | 741 | 26,6 | 52,0 | 28,0 | 0,27 |
| 2023 | 1.860 | 44,8 | 58,2 | 26,0 | 0,16 |
| 2024 | 586 | 31,9 | 54,3 | 26,0 | 0,50 |
| 2025 | 868 | 17,3 | 45,6 | 29,4 | 0,38 |
| **Semua** | **4.055** | **33,7** | **53,8** | **27,1** | **0,31** |

Estimasi ini terlalu berbeda untuk mewakili stasiun Jakarta Central. Jalur hidup menunjukkan proses MLOps dengan data yang terus berubah, bukan kondisi udara di stasiun.

## Status dan rollback

Status disimpan di branch `live-state`: model aktif, beberapa versi terakhir, setiap laporan, dan catatan promosi beserta alasannya. Branch `main` tidak diubah. Data mentah tidak disimpan. Model aktif dari sumber lain ditolak, sehingga simulasi dan data hidup tidak tercampur.

Untuk mengembalikan model sebelumnya, jalankan workflow secara manual dengan tindakan `rollback` dan isi alasannya. Rollback juga tercatat.

## Menyiapkan

Jalur hidup tidak memerlukan API key. Jadwal baru aktif setelah workflow berada di `main`; GitHub menonaktifkan jadwal pada repo publik yang tidak aktif selama 60 hari.

| Tindakan manual | Hasil |
| --- | --- |
| `run` | Satu putaran biasa |
| `force-retrain` | Melatih penantang walau tidak ada pemicu; aturan promosi tetap berlaku |
| `rollback` | Mengaktifkan kembali model sebelumnya |
| `check-owm` | Memeriksa apakah OpenWeatherMap menjawab, tanpa mengubah status. Perlu secret `OWM_API_KEY` |
| `compare-sources` | Mengukur selisih estimasi Open-Meteo terhadap stasiun pada Agustus 2022 – April 2025 |

## Mengapa bukan OpenWeatherMap

Rencana awal memakai OpenWeatherMap. Pada 23 Desember 2026, API-nya hanya menjawab riwayat sekitar 3 hari terakhir; permintaan untuk hari yang lebih lama tidak dijawab dalam 45 detik, walau kuncinya valid. Penyebabnya belum diketahui. Kodenya (`src/data/ingest_owm.py`, dataset `owm_live`) tetap ada. Untuk memakainya lagi, tarik datanya, ganti `dataset` di `configs/monitoring.yaml`, dan pakai folder status yang baru.

## Mencoba dengan simulasi

```bash
make live-demo
```

Perintah ini memakai **data simulasi**. Hasilnya hanya memeriksa alur dan tidak berarti apa pun tentang kualitas udara.

## Melihat di Grafana

Dashboard **PM2.5 Jakarta - Drift dan Retraining** membaca laporan di folder `state/`. Isi folder itu dengan `make live-demo` atau laporan asli dari branch `live-state`:

```bash
git fetch origin live-state
```

```bash
git worktree add state FETCH_HEAD
```

Panel **Sumber data** menampilkan `openmeteo_live` atau `simulation`, sehingga demo tidak tertukar dengan data hidup.

## Batasan

- Ambang PSI 0,10 dan 0,25 adalah aturan umum, belum dikalibrasi untuk data ini.
- Jendela 30 hari dipakai untuk memilih penantang sekaligus melaporkan MAE-nya, sehingga MAE penantang yang terpilih cenderung sedikit optimistis. Nilai pada putaran berikutnya lebih adil.
- Model jalur hidup belum melayani API.
- Alert otomatis belum tersedia.

## Atribusi

Data polusi udara: [Open-Meteo.com](https://open-meteo.com/), berlisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) dan bersumber dari model Copernicus Atmosphere Monitoring Service (CAMS). Perubahan: waktu yang belum terjadi dibuang, lalu data diubah menjadi fitur. API gratisnya hanya untuk penggunaan nonkomersial.
