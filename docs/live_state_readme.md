# Status jalur hidup

Branch ini ditulis otomatis oleh workflow **Pemantauan Data Hidup**. Jangan digabungkan ke `main`.

| Berkas | Isi |
| --- | --- |
| `champion.json` | Versi model aktif dan versi sebelumnya |
| `promotions.jsonl` | Catatan setiap promosi dan rollback beserta alasannya |
| `report.json` | Laporan pemantauan terakhir |
| `history.jsonl` | Seluruh laporan |
| `models/` | Beberapa versi model terakhir |
| `source_comparison.json` | Selisih estimasi OpenWeatherMap terhadap stasiun, bila sudah dijalankan |

Model dan statistik di sini diturunkan dari data [OpenWeather](https://openweathermap.org/), berupa **estimasi**, bukan pengukuran stasiun. Data mentahnya tidak disimpan.
