# BagiRata — Smart Split Bill dengan AI Receipt Scanner

Aplikasi web berbasis Django yang memudahkan pembagian tagihan makan berkelompok secara adil, cepat, dan proporsional menggunakan integrasi **Gemini AI Receipt Scanner**.

## Fitur Utama
- **AI Receipt Scanner (Gemini AI):** Mengekstrak otomatis daftar menu, kuantitas, harga, pajak (PB1/PPN), *service charge*, dan diskon langsung dari foto struk.
- **Human-in-the-Loop Verification:** Pengguna dapat memeriksa dan mengedit hasil pembacaan AI sebelum tagihan dikunci.
- **Kalkulasi Proporsional Akurat:** Membagi pajak, biaya layanan, dan diskon sesuai porsi masing-masing peserta tanpa selisih pembulatan rupiah.
- **Input Manual & Shared Item:** Mendukung menu yang dinikmati bersama oleh beberapa orang maupun pencatatan tagihan tanpa foto struk.
- **Info Acara & Rekening Pembayaran (Auto-Save):** Input nama acara/tempat, nama bank/e-wallet, nomor rekening, dan atas nama pada halaman hasil yang otomatis tersimpan di *browser* (`localStorage`).
- **Kuitansi Digital Personal & Salin Rekening:** Halaman rincian tagihan per peserta lengkap dengan daftar pesanan, porsi diskon/pajak/layanan, nominal bayar, serta tombol salin nomor rekening sekali klik.
- **Integrasi Share WhatsApp (Grup & Personal):** Tombol cepat untuk membagikan rekap tagihan grup beserta info rekening tujuan ke grup WhatsApp, maupun mengirim kuitansi personal langsung ke masing-masing peserta.

## Cara Menjalankan Proyek Secara Lokal
1. *Clone* repositori ini dan masuk ke folder proyek.
2. Siapkan file `.env` berisi `GEMINI_API_KEY`.
3. Jalankan server lokal:
   ```bash
   uv run --env-file .env python manage.py runserver