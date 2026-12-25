# Catatan Perubahan

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/) dan nomor versi mengikuti [Semantic Versioning](https://semver.org/lang/id/).

## [0.13.0] - 2026-12-25

Model diuji di stasiun kedua.

### Ditambahkan

- Dataset stasiun Jakarta Selatan dari OpenAQ (November 2016 – November 2025), dilacak dengan DVC dan hanya dipakai untuk evaluasi.
- `make second-station`: uji dengan aturan yang dibekukan sebelum dinilai, tanpa dan dengan pelatihan ulang.
- Dashboard: hasil kedua stasiun berdampingan di halaman Keandalan.

### Diubah

- `src.data.ingest_openaq` memilih stasiun lewat `--dataset`, menggantikan `--location-id`.

### Temuan

- Tanpa dilatih ulang, model 13,4% lebih baik daripada persistence di Jakarta Selatan, dan 16,0% pada data setelah 9 April 2025 yang belum pernah dipakai.
- Pelatihan ulang dengan kedua stasiun hanya menurunkan galat sekitar 1%, jadi model yang dilayani tidak diganti.
- Pada jam berpolusi tinggi, model tetap kalah dari persistence.

## [0.12.0] - 2026-12-24

Model berjalan langsung di browser.

### Ditambahkan

- Halaman "Bagaimana kalau?" di dashboard: pengunjung mengubah PM2.5 sekarang, riwayat 24 jam, jam, atau bulan, lalu prakiraan dan rentang 90% dihitung ulang tanpa server.
- Grafik reaksi prakiraan terhadap setiap nilai PM2.5 sekarang, termasuk batas saat prakiraan berhenti naik.
- Pemeriksaan di CI bahwa model browser sama dengan Python pada seluruh data uji dan 300 contoh angka yang diubah.

## [0.11.0] - 2026-12-24

Percobaan peringatan lonjakan dan data cuaca.

### Ditambahkan

- `make spikes`: pembanding resmi cara memperingatkan lonjakan pada data validasi, dengan average precision, hitungan per episode, dan uji ambang maju bertahap.
- Aturan eksperimen cuaca di `configs/experiment_spikes.yaml`, dikunci sebelum data cuaca diuji.
- Dataset cuaca ERA5 per jam (CC BY 4.0, lewat Open-Meteo) yang dicatat dengan DVC, dan empat kelompok fitur cuaca dengan tes anti-kebocoran. Belum dipakai model.
- `make weather-experiment`: percobaan terdaftar pada data validasi. Cuaca menaikkan average precision lonjakan dari 0,366 menjadi 0,399, sedikit di atas syarat 0,03.
- `make spikes-final`: uji akhir dengan konfigurasi beku pada data 2022–2025.
- Dashboard: hasil ambang alarm dan cuaca pada dua periode, berdampingan.

### Temuan

- Keunggulan cuaca tidak bertahan pada data uji (0,268 menjadi 0,269), jadi model yang dilayani tetap tanpa cuaca.
- Ambang alarm 44,8 menangkap 41% lonjakan pada data uji, dibanding 6% pada ambang 55. Alarm yang benar turun dari 42% menjadi 27%.

## [0.10.0] - 2026-12-24

Pengatur kepekaan alarm di dashboard publik.

### Ditambahkan

- Penggeser ambang alarm yang menunjukkan lonjakan baru yang tertangkap, dibanding alarm dari nilai sekarang pada jumlah alarm yang sama.
- Penggeser harga satu jam tinggi yang terlewat, dengan ambang termurah dan rentang 95% dari penghematannya.

### Batasan yang diketahui

- Alarm model terbukti lebih murah daripada alarm dari nilai sekarang hanya bila satu jam yang terlewat setara 7 alarm palsu atau lebih.
- Ini simulasi keputusan pada data uji, bukan alat peringatan.

## [0.9.0] - 2026-12-24

Dashboard publik di [GitHub Pages](https://algibran18.github.io/jakarta-pm25-forecasting-mlops/).

### Ditambahkan

- Putar ulang prakiraan data uji 2022–2025: panorama Jakarta yang memudar mengikuti PM2.5, pola harian, interval 90%, alasan prakiraan, dan kegagalan terburuk model.
- "Tebak dulu": pengunjung menebak PM2.5 tiga jam lagi dan dibandingkan dengan model.
- Halaman keandalan, pemantauan yang membaca laporan mingguan terbaru, dan ringkasan sistem. Tersedia dalam bahasa Indonesia dan Inggris.
- `make dashboard` dan workflow yang membangun, memeriksa di Chrome, lalu menerbitkan situs. Pembangunan berhenti bila prediksinya berbeda dari hasil yang dipublikasikan.

### Batasan yang diketahui

- Model card kini mencatat dua temuan: hanya 18 dari 294 lonjakan baru yang terbaca, dan model kalah dari persistence saat udara sangat bersih.
- Dashboard memutar ulang data lama, bukan kondisi udara saat ini.

## [0.8.0] - 2026-12-23

Tiga replika serving dan dashboard Grafana kini memakai model data stasiun.

### Diubah

- Image replika membungkus model `pm25-openaq` beralias `production`, setelah versi data, konfigurasi, dan gerbang kualitasnya diperiksa.
- Simulasi trafik memutar ulang data uji stasiun 2022–2025, termasuk baris dengan fitur riwayat kosong.
- Tangkapan layar README diambil ulang: serving dengan model stasiun, drift dengan laporan asli.

### Ditambahkan

- Panel Grafana dan label `data_source` yang menampilkan model serta sumber datanya.

### Batasan yang diketahui

- Trafik di Grafana adalah putar ulang data lama, bukan pengguna sungguhan.
- `/predict` masih memakai model demo dari **data simulasi**.

## [0.7.0] - 2026-12-23

API kini melayani model yang dilatih dari data stasiun nyata.

### Ditambahkan

- `POST /forecast`: prediksi PM2.5 tiga jam ke depan dengan interval 90% dari pembacaan stasiun per jam. Fitur dihitung dengan kode pelatihan, dan tes memastikan hasilnya sama dengan evaluasi.
- Opsi `--promote` pada `src.models.train_openaq`. Hanya model yang lolos gerbang kualitas yang melayani API.
- Contoh permintaan di [samples/forecast_request.json](samples/forecast_request.json).

### Diubah

- `/health` menampilkan model demo dan model stasiun beserta sumber datanya.
- Jawaban `/predict` memuat `data_source: simulation`.

### Batasan yang diketahui

- Data stasiun berhenti April 2025, jadi pembacaan terbaru harus dikirim pengguna.
- Tiga replika serving, Grafana, dan `/predict` masih memakai model demo dari **data simulasi**.

## [0.6.0] - 2026-12-23

Pemantauan drift dan pelatihan ulang kini berjalan dengan data asli.

### Ditambahkan

- Jalur hidup berjalan dengan data asli dari Open-Meteo, tanpa API key. [Hasil putaran pertama](docs/live_pipeline.md#putaran-pertama-23-desember-2026) dan selisihnya terhadap stasiun dipublikasikan.
- Tindakan `check-owm` untuk memeriksa apakah OpenWeatherMap menjawab.

### Diubah

- Sumber jalur hidup diganti dari OpenWeatherMap ke Open-Meteo karena OpenWeatherMap hanya menjawab riwayat sekitar 3 hari terakhir.
- Model aktif dari sumber data lain ditolak, sehingga simulasi dan data hidup tidak tercampur.

### Diperbaiki

- Penarikan riwayat OpenWeatherMap mencoba ulang saat koneksi lambat atau server sibuk, dan menyebutkan jenis galatnya.

### Batasan yang diketahui

- Target jalur hidup adalah **estimasi**, bukan pengukuran. Rata-ratanya 20 µg/m³ di atas stasiun Jakarta Central dengan korelasi 0,31.
- API masih melayani model demo yang dilatih dari **data simulasi**.

## [0.5.0] - 2026-12-23

Rilis bertag pertama. Merangkum pengembangan sejak versi tugas kuliah.

### Ditambahkan

- **Data nyata:** riwayat PM2.5 stasiun Jakarta Central dari OpenAQ, terversi dengan DVC, dengan [atribusi dan batas penggunaan](docs/data_sources.md).
- **Model data nyata** `pm25-openaq` dengan baseline, validasi expanding-window, data uji terpisah, dan interval prediksi. Hasilnya ada di [model card](docs/model_card.md).
- **Jalur hidup** OpenWeatherMap: deteksi drift, pelatihan ulang, promosi, dan rollback. Lihat [penjelasannya](docs/live_pipeline.md).
- Dashboard Grafana untuk drift dan pelatihan ulang.
- Cakupan tes dengan batas minimum 80% di CI, pengecekan tipe pada modul inti, pemindaian kerentanan image, dan pre-commit.
- Makefile, ruff, `CONTRIBUTING.md`, dan `SECURITY.md`.
- README ringkas dengan ringkasan bahasa Inggris dan tangkapan layar dari sistem yang berjalan.

### Diubah

- CI menjalankan uji Docker dan pelatihan secara paralel. Pendaftaran ke Registry tetap menunggu keduanya lulus.
- GitHub Actions diperbarui ke versi yang memakai Node.js 24.

### Keamanan

- MLflow diperbarui dari 3.17.1 ke 3.18.2 untuk menutup CVE-2026-53995 dan CVE-2026-150441.

### Batasan yang diketahui

- API masih melayani model demo yang dilatih dari **data simulasi**.
- Jalur hidup belum pernah dijalankan dengan data OpenWeatherMap sungguhan.

[0.7.0]: https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/releases/tag/v0.7.0
[0.6.0]: https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/releases/tag/v0.6.0
[0.5.0]: https://github.com/AlGibran18/jakarta-pm25-forecasting-mlops/releases/tag/v0.5.0
