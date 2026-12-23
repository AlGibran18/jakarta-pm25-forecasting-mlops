# Status jalur hidup

Branch ini ditulis otomatis oleh workflow **Pemantauan Data Hidup**. Jangan digabungkan ke `main`.

| Berkas | Isi |
| --- | --- |
| `champion.json` | Versi model aktif dan versi sebelumnya |
| `promotions.jsonl` | Catatan setiap promosi dan rollback beserta alasannya |
| `report.json` | Laporan pemantauan terakhir |
| `history.jsonl` | Seluruh laporan |
| `models/` | Beberapa versi model terakhir |
| `source_comparison.json` | Selisih estimasi Open-Meteo terhadap stasiun, bila sudah dijalankan |

Model dan statistik di sini diturunkan dari data [Open-Meteo](https://open-meteo.com/) (model CAMS, lisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), berupa **estimasi**, bukan pengukuran stasiun. Data mentahnya tidak disimpan.
