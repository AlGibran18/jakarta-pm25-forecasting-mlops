# Keamanan

## Versi yang didukung

Hanya versi terbaru di `main` yang menerima perbaikan.

## Melaporkan kerentanan

Gunakan **Security → Report a vulnerability** pada repo ini. Jangan membuka issue publik untuk kerentanan atau kunci yang bocor. Sertakan langkah untuk mengulangnya dan dampaknya.

## Yang diterapkan

- API key dibaca dari environment, `.env` lokal, atau GitHub Secrets, dan tidak ditampilkan pada pesan galat.
- Pre-commit memeriksa rahasia dengan gitleaks.
- CI melaporkan kerentanan HIGH dan CRITICAL pada image Docker dengan Trivy. Temuan belum menggagalkan CI.

## Batasan

Proyek ini adalah demonstrasi. API dan MLflow **tidak memiliki autentikasi**, dan Grafana memakai kata sandi awal `admin`. Jangan membukanya ke internet tanpa pengamanan tambahan.
