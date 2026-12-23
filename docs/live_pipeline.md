# Jalur hidup: drift, pelatihan ulang, dan promosi

Proyek ini memakai dua sumber nyata dengan peran yang berbeda.

| Jalur | Target | Peran | Dilatih ulang otomatis? |
| --- | --- | --- | --- |
| `pm25-openaq` | Pengukuran stasiun | Acuan akurasi | Tidak. Data stasiun berhenti April 2025 |
| Jalur hidup `owm_live` | **Estimasi** OpenWeatherMap | Memantau drift dan melatih ulang | Ya, bila syaratnya terpenuhi |

Galat jalur hidup diukur terhadap estimasi OpenWeatherMap. Angkanya **tidak boleh** dibandingkan dengan akurasi model stasiun.

## Satu putaran

Workflow [Pemantauan Data Hidup](../.github/workflows/live-monitoring.yaml) berjalan setiap Senin 03.17 WIB dan dapat dijalankan manual.

1. Menarik ulang 760 hari riwayat per jam dari OpenWeatherMap pada koordinat stasiun.
2. Membandingkan 30 hari terbaru dengan periode yang sama (±45 hari) pada tahun-tahun sebelumnya, agar pergantian musim tidak selalu terbaca sebagai drift.
3. Menilai model aktif pada 30 hari terbaru.
4. Melatih penantang bila ada PSI ≥ 0,25, model aktif melanggar ambang, atau belum ada model aktif. Data latih berakhir sebelum jendela penilaian.
5. Mempromosikan penantang hanya bila lolos ambang kualitas **dan** MAE-nya lebih dari 5% lebih baik daripada model aktif pada jendela yang sama.

Semua angka diatur di `configs/monitoring.yaml` dan bagian `owm_live` pada `configs/thresholds.yaml`.

## Status dan rollback

Status disimpan di branch `live-state`: model aktif, beberapa versi terakhir, setiap laporan, dan catatan promosi beserta alasannya. Branch `main` tidak diubah. Data mentah OpenWeatherMap tidak disimpan.

Untuk mengembalikan model sebelumnya, jalankan workflow secara manual dengan tindakan `rollback` dan isi alasannya. Rollback juga tercatat.

## Menyiapkan

Isi secret `OWM_API_KEY` di **Settings → Secrets and variables → Actions**. Tanpa kunci, workflow berhenti dengan peringatan. Jadwal baru aktif setelah workflow berada di `main`; GitHub menonaktifkan jadwal pada repo publik yang tidak aktif selama 60 hari.

| Tindakan manual | Hasil |
| --- | --- |
| `run` | Satu putaran biasa |
| `force-retrain` | Melatih penantang walau tidak ada pemicu; aturan promosi tetap berlaku |
| `rollback` | Mengaktifkan kembali model sebelumnya |
| `check-api` | Memeriksa apakah OpenWeatherMap menjawab, tanpa mengubah status |
| `compare-sources` | Mengukur selisih estimasi OpenWeatherMap terhadap stasiun pada November 2020 – April 2025 |

## Mencoba tanpa kunci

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

Panel **Sumber data** menampilkan `owm_live` atau `simulation`, sehingga demo tidak tertukar dengan data hidup.

## Batasan

- Ambang PSI 0,10 dan 0,25 adalah aturan umum, belum dikalibrasi untuk data ini.
- Jendela 30 hari dipakai untuk memilih penantang sekaligus melaporkan MAE-nya, sehingga MAE penantang yang terpilih cenderung sedikit optimistis. Nilai pada putaran berikutnya lebih adil.
- Model jalur hidup belum melayani API.
- Alert otomatis belum tersedia.

## Atribusi

Data polusi udara: [OpenWeather](https://openweathermap.org/), menurut [halaman harganya](https://openweathermap.org/full-price) berlisensi ODbL dan wajib mencantumkan atribusi.
