# Berkontribusi

## Menyiapkan

Gunakan Python 3.12.

```bash
make install
```

```bash
make data
```

```bash
make hooks
```

`make hooks` mengaktifkan ruff dan pemeriksaan rahasia sebelum setiap commit.

## Alur kerja

1. Buat branch dari `main`, misalnya `feat/...`, `fix/...`, atau `docs/...`.
2. Sertakan tes untuk setiap perubahan perilaku.
3. Jalankan `make check`. Isinya sama dengan pemeriksaan lint, tipe, dan tes di CI.
4. Buka pull request kecil dan terfokus ke `main`. Merge dilakukan setelah CI hijau.

## Aturan

- **Data simulasi selalu diberi label simulasi.** Metriknya tidak boleh disajikan sebagai akurasi nyata.
- **Dataset diubah hanya melalui DVC:** `dvc add`, `dvc push -r ci_remote`, lalu commit pointer dan objeknya.
- **Data uji (mulai 2022) tidak dipakai untuk memilih model.**
- Versi dependensi dipatok.
- Ambang tes dan cakupan tidak diturunkan hanya agar CI lulus.
- API key dan `.env` tidak boleh masuk Git.
