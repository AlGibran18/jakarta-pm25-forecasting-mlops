# Model card: `pm25-openaq`

> Model ini dilatih dari data stasiun yang bersifat *preliminary*. Hasilnya juga *preliminary* dan tidak boleh menjadi dasar peringatan kesehatan atau kebijakan.

## Ringkasan

| Hal | Keterangan |
| --- | --- |
| Tugas | Memprediksi PM2.5 tiga jam ke depan (µg/m³) |
| Model | XGBoost regresi, `reg:absoluteerror` |
| Interval | XGBoost kuantil 5% dan 95%, dikalibrasi secara konformal (CQR) untuk target cakupan 90% |
| Data | Stasiun US Diplomatic Post: Jakarta Central, lihat [sumber dan atribusi](data_sources.md) |
| Status | `production` di Model Registry, melayani `POST /forecast`. Model yang dilayani sama dengan yang dinilai di bawah; tidak dilatih ulang dengan data uji |

## Hasil pada data uji

Data uji: 1 Januari 2022 – 9 April 2025, 5.700 baris. Periode ini dipisahkan sebelum pemilihan fitur dan tuning.

| Metode | MAE | RMSE | R² |
| --- | ---: | ---: | ---: |
| **Model** | **9,31** | **13,14** | **0,52** |
| Persistence (prediksi = nilai sekarang) | 10,29 | 15,05 | 0,37 |
| Rata-rata per jam | 16,20 | 20,13 | -0,12 |

MAE model **9,6% lebih kecil** daripada persistence, dengan rentang 95% dari bootstrap mingguan 6,9% – 12,1%. Pada data validasi perbaikannya 18,2% (10,27 dibanding 12,55), jadi hasil uji lebih rendah daripada yang terlihat saat pengembangan.

### Per tahun

| Tahun | Baris | MAE model | MAE persistence | Perbaikan | Cakupan interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2022 | 3.282 | 8,83 | 9,76 | 9,5% | 90,3% |
| 2023 | 1.331 | 12,21 | 13,18 | 7,4% | 90,3% |
| 2024 | 232 | 9,23 | 10,16 | 9,1% | 86,6% |
| 2025 (sampai April) | 855 | 6,64 | 7,89 | 15,8% | 82,3% |

Tahun 2024 hanya memiliki 232 baris, jadi angkanya kurang dapat diandalkan.

### Interval ketidakpastian

Cakupan keseluruhan 88,9% dari target 90%, dengan lebar rata-rata 45 µg/m³. Interval selebar ini menunjukkan ketidakpastian prediksi per jam memang besar. Jaminan konformal tidak berlaku penuh karena distribusi data berubah dari waktu ke waktu, terlihat dari cakupan 2025.

## Kelemahan utama: jam berpolusi tinggi

Pada 563 baris dengan PM2.5 aktual 55 µg/m³ atau lebih, **model lebih buruk daripada persistence**: MAE 21,98 dibanding 20,36. Cakupan intervalnya hanya 71,9%.

Baris ini dipilih berdasarkan nilai yang baru diketahui kemudian, sehingga semua metode yang memprediksi mendekati nilai tengah akan tampak lebih buruk. Meski begitu, prediksi model terlalu rendah pada 94,0% baris ini, rata-rata 21,4 µg/m³ di bawah nilai aktual. **Jangan memakainya untuk mendeteksi atau memperingatkan episode polusi.**

Pada 294 dari 563 jam itu, PM2.5 tiga jam sebelumnya masih di bawah 55. Lonjakan baru seperti ini paling penting untuk diperingatkan, tetapi hampir selalu terlewat:

| Alarm bila… | Jam tinggi tertangkap | Lonjakan baru tertangkap | Alarm salah |
| --- | ---: | ---: | ---: |
| Prakiraan ≥ 55 | 132 dari 563 (23%) | 18 dari 294 | 117 dari 249 |
| Batas atas interval ≥ 55 | 551 dari 563 (98%) | 282 dari 294 | 2.500 dari 3.051 |
| Nilai sekarang ≥ 55 (persistence) | 269 dari 563 (48%) | 0 dari 294 | 288 dari 557 |

Batas atas interval menangkap hampir semuanya, tetapi sebagian besar alarmnya salah.

### Ambang lain dan harga jam yang terlewat

Ambang prakiraan yang lebih rendah menangkap lebih banyak lonjakan dengan lebih banyak alarm palsu. Pada jumlah alarm yang sama, alarm dari nilai sekarang kira-kira setara untuk jam tinggi, tetapi lebih jarang menangkap lonjakan baru:

| Ambang prakiraan | Alarm | Jam tinggi: model / nilai sekarang | Lonjakan baru: model / nilai sekarang |
| ---: | ---: | ---: | ---: |
| 55 | 249 | 132 / 145 | 18 / 0 |
| 45 | 867 | 343 / 360 | 115 / 91 |
| 35 | 1.842 | 514 / 494 | 245 / 225 |

Apakah model membantu bergantung pada harga satu jam tinggi yang terlewat. Kedua alarm dibandingkan pada ambang termurahnya masing-masing, dengan rentang 95% dari bootstrap mingguan:

| Satu jam terlewat setara | Penghematan model | Rentang 95% | Kesimpulan |
| --- | ---: | ---: | --- |
| 1 alarm palsu | −6% | −14% sampai 3% | Belum pasti, cenderung kalah |
| 5 alarm palsu | 4% | −4% sampai 11% | Belum pasti |
| 10 alarm palsu | 12% | 4% sampai 18% | Model membantu |

Pada harga 7 alarm palsu atau lebih, seluruh rentangnya di atas nol. Ini simulasi keputusan pada data uji: ambang termurahnya dipilih dari data yang sama, tidak dipakai untuk mengubah model, dan bukan dasar peringatan kesehatan.

### Pembanding resmi pada data validasi

Tiga cara memperingatkan lonjakan dibandingkan pada enam lipatan validasi 2019–2021: 18.715 jam dengan PM2.5 di bawah 55, dan 1.984 di antaranya berubah menjadi lonjakan tiga jam kemudian (758 episode). Data uji tidak dinilai.

| Skor alarm | Average precision | Selisih terhadap prakiraan (rentang 95%) | Alarm benar saat minimal 50% lonjakan tertangkap |
| --- | ---: | ---: | ---: |
| **Prakiraan model ini** | **0,366** | – | **37%** |
| Klasifikasi khusus lonjakan | 0,348 | −0,018 (−0,029 sampai −0,007) | 35% |
| Nilai sekarang | 0,253 | −0,113 (−0,135 sampai −0,094) | 25% |

- Model klasifikasi terpisah tidak lebih baik, jadi tidak dibangun.
- Pada data validasi, menurunkan ambang alarm dari 55 menjadi **44,8** menaikkan tangkapan dari 9% menjadi 50% lonjakan. Ketepatan alarm turun dari 51% menjadi 37%.
- **Ambang tetap tidak stabil.** Saat ambang dari masa lalu diterapkan pada enam bulan berikutnya, tangkapannya berkisar 31% sampai 78%, bukan selalu 50%.

Ambangnya tersimpan di [configs/alarm_openaq.yaml](../configs/alarm_openaq.yaml) dan belum dipakai API maupun dashboard. Seluruh angka ada di [experiments_spikes.json](experiments_spikes.json).

### Apakah data cuaca membantu?

Syaratnya dikunci di [configs/experiment_spikes.yaml](../configs/experiment_spikes.yaml) sebelum percobaan: average precision naik minimal 0,03 dan batas bawah rentang 95% di atas nol, untuk semua kelompok cuaca bersama. **Syarat terpenuhi, tetapi tipis.** Data uji tidak dinilai.

| Fitur tambahan | Average precision | Kenaikan (rentang 95%) | MAE validasi |
| --- | ---: | ---: | ---: |
| Tanpa cuaca | 0,366 | – | 10,31 |
| Angin | 0,381 | 0,014 (0,008 sampai 0,021) | 10,12 |
| Hujan | 0,381 | 0,015 (0,008 sampai 0,022) | 10,27 |
| Suhu, kelembapan, tekanan | 0,372 | 0,006 (0,002 sampai 0,010) | 10,30 |
| Tinggi lapisan batas | 0,373 | 0,007 (0,003 sampai 0,011) | 10,23 |
| **Semua (penentu)** | **0,399** | **0,033 (0,022 sampai 0,043)** | **10,05** |

- **Manfaat praktisnya kecil.** Saat 50% lonjakan tertangkap, alarm yang benar naik dari 37% menjadi 39%. Episode yang tertangkap hampir sama: 454 dibanding 459 dari 758.
- **Kenaikannya konsisten** pada keenam lipatan. Dengan empat seed lain nilainya 0,031 sampai 0,033.
- **Berasal dari cuaca, bukan tambahan kolom.** Cuaca dari tahun lain hanya memberi kenaikan 0,003. Pemeriksaan seed dan tahun lain ditambahkan setelah hasil utama terlihat dan tidak mengubah keputusan.
- **Ini batas atas.** ERA5 terlambat sekitar 5 hari dan disusun dengan pengamatan yang datang kemudian, jadi pemakaian langsung bisa lebih buruk.
- Parameter model dipilih tanpa cuaca dan tidak disetel ulang.

Model yang dilayani tidak memakai cuaca. Seluruh angka ada di [experiments_weather.json](experiments_weather.json). MAE di tabel dihitung dari gabungan semua baris validasi, sehingga sedikit berbeda dari rata-rata per lipatan (10,27).

### Uji akhir pada data 2022–2025

Konfigurasi dan ambang dibekukan di [configs/experiment_spikes_final.yaml](../configs/experiment_spikes_final.yaml), lalu dinilai satu kali pada 5.143 jam dengan PM2.5 di bawah 55 (294 lonjakan, 120 episode).

| Ukuran | Tanpa cuaca | Dengan cuaca |
| --- | ---: | ---: |
| Average precision | 0,268 | 0,269 |
| Ambang alarm dari validasi | 44,8 | 45,5 |
| Lonjakan tertangkap | 120 dari 294 (41%) | 118 dari 294 (40%) |
| Alarm yang benar | 120 dari 446 (27%) | 118 dari 441 (27%) |
| Episode tertangkap | 59 dari 120 | 56 dari 120 |
| MAE semua jam uji | 9,31 | 9,07 |

- **Keunggulan cuaca untuk peringatan lonjakan tidak bertahan.** Kenaikannya hanya 0,002 dengan rentang 95% −0,020 sampai 0,031, padahal pada validasi 0,033.
- **Prakiraan umum tetap sedikit membaik:** MAE turun 2,6% (rentang 95% 1,1% sampai 4,2%).
- **Ambang 44,8 tetap jauh lebih peka daripada 55,** yang hanya menangkap 18 dari 294 lonjakan (6%). Namun hasilnya di bawah harapan dari validasi: tangkapan 41% dari target 50%, dan alarm yang benar 27% dibanding 37%.
- **Hasilnya berbeda antar tahun.** Tangkapan model tanpa cuaca 17% pada 2022 dan 53% pada 2023. Tahun 2024 dan 2025 hanya memiliki 14 dan 8 lonjakan, jadi angkanya tidak dapat diandalkan.
- Lonjakan lebih jarang pada data uji (5,7% dibanding 10,6%), sehingga nilai average precision antarperiode tidak bisa dibandingkan langsung. Yang dibandingkan adalah selisihnya.
- Data uji ini sudah pernah dilihat saat masalah lonjakan ditemukan. Untuk model tanpa cuaca, hasil ini konfirmasi, bukan temuan baru.
- Tinggi lapisan batas kosong pada Januari sampai Juni 2024.

**Keputusan:** model yang dilayani tetap tanpa cuaca. Seluruh angka ada di [experiments_spikes_final.json](experiments_spikes_final.json).

## Kelemahan kedua: udara sangat bersih

Pada 1.426 baris dengan PM2.5 aktual di bawah 15 µg/m³, MAE model 7,69 dan persistence 6,52. Model unggul pada rentang 15–55. Bila baris dikelompokkan menurut prakiraan, yang sudah diketahui saat prakiraan dibuat, model unggul di semua tingkat.

Angka di atas dihitung oleh [src/dashboard/build.py](../src/dashboard/build.py) setelah model dipilih, dan tidak dipakai untuk mengubah model.

## Uji di stasiun kedua: Jakarta Selatan

Model yang sama dinilai satu kali di stasiun US Diplomatic Post: Jakarta South, sekitar 7,5 km dari stasiun asalnya. Aturannya dibekukan di [configs/experiment_second_station.yaml](../configs/experiment_second_station.yaml) sebelum model mana pun dinilai di sana. Data uji: 12.501 baris, Januari 2022 – November 2025.

| Data latih (sebelum 2022) | MAE | Perbaikan atas persistence (rentang 95%) | Perbaikan atas model sekarang (rentang 95%) |
| --- | ---: | ---: | ---: |
| **Jakarta Pusat (model yang dilayani)** | **10,61** | **13,4% (11,7% – 14,8%)** | – |
| Jakarta Selatan | 10,54 | 13,9% (12,6% – 15,2%) | −0,1% – 1,4% |
| Kedua stasiun | 10,51 | 14,2% (12,8% – 15,5%) | 0,5% – 1,5% |
| Persistence | 12,24 | – | – |

- **Model berlaku di stasiun ini tanpa pelatihan ulang.** Syaratnya, batas bawah rentang 95% di atas nol, terpenuhi. Perbaikannya positif pada setiap tahun, dari 8,2% (2023) sampai 16,0% (2025).
- **Pada data yang belum pernah dipakai** (setelah 9 April 2025, 4.875 baris) perbaikannya 16,0% (13,9% – 18,2%).
- **Rentang 90%** mencakup 90,3% jam.
- **Kelemahan yang sama muncul lagi.** Pada 2.066 jam dengan PM2.5 55 atau lebih, model kalah tipis dari persistence (20,64 dibanding 20,25), dan rentang 90% hanya mencakup 74,8%. Ambang 55 menangkap 46 dari 1.028 lonjakan baru (4%); ambang 44,8 menangkap 443 (43%) dengan 29% alarm yang benar.
- **Pelatihan ulang hampir tidak membantu.** Data kedua stasiun menurunkan galat sekitar 1%, jauh di bawah syarat 5% untuk mengganti model. Model yang dilayani tidak berubah.

Batasannya: kedua stasiun dikelola pihak yang sama dan berada di satu kota, jadi hasil ini tidak membuktikan apa pun tentang kota lain. Sensor di Jakarta Selatan berganti antara Oktober 2022 dan April 2023. Seluruh angka ada di [experiments_second_station.json](experiments_second_station.json).

## Cara model dipilih

1. **Pembagian waktu:** enam lipatan validasi maju bertahap, masing-masing enam bulan, dari 2019 sampai 2021. Label latih selalu lebih awal daripada awal validasi.
2. **Fitur:** fitur dasar (PM2.5 saat ini, lag 1–6 jam, jam WIB) dibandingkan dengan tambahan riwayat 24 jam dan kalender. Fitur tambahan menurunkan MAE validasi dari 10,69 menjadi 10,31. Syarat pemakaiannya, minimal 1%, ditetapkan sebelumnya.
3. **Hiperparameter:** 40 percobaan Optuna, dipilih dari rata-rata MAE enam lipatan. MAE validasi setelah tuning sedikit optimistis karena lipatan yang sama dipakai untuk memilih.
4. **Data uji:** dinilai setelah konfigurasi dibekukan di Git. CI melatih ulang model terpilih dan menerapkan syarat lolos, bukan memilih model.

Protokol ada di [configs/experiment_openaq.yaml](../configs/experiment_openaq.yaml), konfigurasi terpilih di [configs/model_openaq.yaml](../configs/model_openaq.yaml), dan seluruh angka di [experiments_openaq.json](experiments_openaq.json).

## Syarat lolos

Model harus memenuhi MAE maksimal 15 µg/m³ (LK-01) **dan** MAE minimal 5% lebih kecil daripada persistence. Syarat kedua ditambahkan karena persistence saja sudah lolos ambang 15.

## Batasan

- Dilatih dari satu stasiun di Jakarta Pusat dan diuji di dua stasiun. Hasil tidak mewakili seluruh Jakarta.
- Data Jakarta Pusat berhenti pada April 2025 dan Jakarta Selatan pada November 2025. Akurasi hari ini tidak diketahui.
- Model yang dilayani tidak memakai data cuaca, kebakaran, atau lalu lintas.
- Data Jakarta Pusat 2023–2024 sangat berlubang, sehingga evaluasi condong ke periode saat alat beroperasi.
- Model belum diuji dengan masukan Open-Meteo. Estimasi itu rata-rata 20 µg/m³ lebih tinggi daripada stasiun ini dengan korelasi 0,31, jadi tidak bisa menggantikan pengukuran. Lihat [perbandingannya](live_pipeline.md#selisih-terhadap-stasiun).

## Masukan lewat API

`/forecast` menerima pembacaan PM2.5 per jam dari stasiun ini dan menghitung fiturnya dengan kode pelatihan. Tes otomatis membandingkan 150 baris data uji: hasil API sama dengan hasil evaluasi.

- Kirim 25 jam terakhir agar semua fitur riwayat terisi.
- Ditolak bila ada nilai negatif, nilai 985 atau lebih, jam ganda, celah lebih dari 2 jam pada 6 jam terakhir, atau kurang dari 12 pembacaan dalam 24 jam.
- API tidak dapat mengetahui asal pembacaan. Data dari alat, lokasi, atau estimasi lain belum pernah diuji.

## Penggunaan

**Sesuai untuk:** pembelajaran, demonstrasi MLOps, dan pembanding bagi model lain.

**Tidak disarankan untuk:** peringatan kesehatan, deteksi episode polusi, kebijakan publik, atau lokasi yang jauh dari kedua stasiun yang diuji.

## Mengulang hasil

```bash
make data
make tune-real    # opsional, beberapa menit; hanya memakai data validasi
make train-real   # melatih model terpilih dan menilai data uji
make spikes       # pembanding alarm lonjakan; hanya memakai data validasi
make weather-experiment   # pengaruh cuaca; hanya memakai data validasi
make spikes-final # uji akhir dengan konfigurasi beku
make second-station   # uji di Jakarta Selatan dengan aturan beku
```
