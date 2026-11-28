# CetakKu

CetakKu menyediakan dua aplikasi Windows untuk menggunakan printer Epson L3210 USB dari laptop lain di jaringan lokal:

- `CetakKu-Server.exe` dijalankan di laptop yang tersambung USB ke printer.
- `CetakKu-Client.exe` dijalankan pada laptop pengguna.

CetakKu **tidak memakai Windows printer sharing/SMB**. Host menerima pekerjaan melalui aplikasi sendiri dan menyediakan antrean jaringan IPP; client memasang antrean IPP Windows supaya printer muncul pada dialog **Print**. Aplikasi client juga dapat mengirim file PDF langsung.

## Membangun executable

Build dilakukan di Windows:

```powershell
python -m pip install -r requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

Hasil build tersedia di `dist\` dan salinan untuk diunduh melalui website tersedia di `downloads\`:

- `downloads\CetakKu-Server.exe`
- `downloads\CetakKu-Client.exe`

Halaman `downloads.html` menyediakan tombol unduh khusus untuk kedua aplikasi.

Executable ini belum ditandatangani dengan sertifikat code-signing, sehingga Windows SmartScreen dapat menampilkan peringatan saat pertama kali dijalankan.

## Menyiapkan laptop server

1. Sambungkan Epson L3210 via USB, pasang driver resmi Epson, lalu pastikan printer dapat mencetak tes dari laptop server.
2. Jalankan `CetakKu-Server.exe`, pilih antrean lokal Epson L3210, lalu klik **Jalankan server**.
3. Jika Windows Firewall meminta izin, izinkan CetakKu hanya pada jaringan **Private**.
4. Catat alamat IPv4 dan kode pairing yang ditampilkan. Bagikan hanya ke laptop client yang dipercaya.
5. Centang **Mulai otomatis saat login Windows** untuk menjalankan server di background setiap kali pengguna login. Tutup jendela server untuk menyembunyikannya ke system tray; pilih **Keluar** dari menu ikon tray jika ingin menghentikan server.

## Menyiapkan setiap laptop client

1. Pastikan laptop tersambung ke jaringan privat/router yang sama.
2. Jalankan `CetakKu-Client.exe`, masukkan alamat server dan kode pairing, lalu klik **Hubungkan**.
3. Centang **Jalankan otomatis saat login Windows dan tetap di system tray** supaya client standby di background. Client akan tersimpan di profil pengguna dan dijalankan kembali saat login.
4. Jalankan client sebagai administrator saat memilih **Pasang printer IPP**. Pada Windows 11 yang menyediakan `Add-Printer -IppURL`, antrean dipasang otomatis; ini tidak memasang driver Epson di setiap client.
5. Pada Windows 10 yang tidak menyediakan pemasangan IPP otomatis, client membuka pengaturan printer. Coba tambahkan URL `http://ALAMAT-SERVER:8765/ipp/print` menggunakan opsi printer Internet/IPP dan driver **Microsoft IPP Class Driver**. Jangan pilih koneksi SMB. Jika versi Windows tidak menerima URL itu, gunakan pengiriman PDF di bawah.
6. Untuk mencetak dari Word atau aplikasi Windows setelah antrean berhasil dipasang, pilih **CetakKu - Epson L3210** di dialog **Print**.
7. Alternatif yang didukung tanpa pemasangan antrean: pilih **Pilih PDF** di client dan kirim dokumen langsung ke server.

Saat aplikasi berjalan di system tray, klik kanan ikonnya untuk membuka aplikasi atau memilih **Keluar**. Memilih Keluar menghentikan proses; aplikasi akan berjalan lagi saat login Windows berikutnya jika mulai otomatis aktif.

Jika alamat IP server berubah, pasangkan ulang client dengan alamat baru. Reservasi DHCP di router disarankan.

## Jika status pekerjaan "Menunggu dokumen"

1. Tutup CetakKu Server melalui menu ikon tray → **Keluar**, lalu jalankan versi Server terbaru. Pastikan server menggunakan port `8765`.
2. Kirim ulang pekerjaan dan lihat kolom **Detail** di daftar pekerjaan server. Versi terbaru membaca body IPP `Content-Length` maupun `chunked`, menerima PDF yang ditandai `application/octet-stream`, dan menampilkan alasan jika client mengirim format selain PDF.
3. Jika detail menyebut format seperti PWG Raster, XPS, atau PCL, driver IPP client mengirim format yang belum dapat dikonversi oleh CetakKu. Untuk sementara, ekspor dokumen sebagai PDF lalu kirim dari **CetakKu Client**. Hindari mengulang job yang sama karena setiap percobaan masuk sebagai pekerjaan baru.

## Dukungan dan batasan versi awal

- Server dan client: Windows 10/11, pada jaringan lokal privat. Pemasangan otomatis printer IPP tersedia pada versi Windows yang menyediakan parameter `Add-Printer -IppURL`; pada Windows 10, pemasangan URL lewat UI harus dikonfirmasi di perangkat target.
- Server menggunakan antrean/driver printer Epson yang telah terpasang secara lokal untuk mencetak hasil PDF.
- Mulai otomatis memakai registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` untuk akun Windows saat ini; executable disalin ke `%LOCALAPPDATA%\Programs\CetakKu`. Menonaktifkan opsi startup menghentikan peluncuran otomatis, sedangkan memilih **Keluar** dari tray menghentikan sesi saat ini.
- Jalur aplikasi client menerima PDF berukuran sampai 50 MB dan maksimal 300 halaman.
- Antrean IPP saat ini mengiklankan dan menerima `application/pdf`. Perilaku dialog Print bergantung pada format yang dikirim Windows IPP Class Driver. Jika driver client mengirim format selain PDF, job IPP akan ditolak; gunakan pengiriman PDF dari aplikasi client.
- Versi awal belum menemukan host otomatis, belum menggunakan TLS, dan pairing IPP membatasi client berdasarkan alamat IP lokal yang terdaftar. Gunakan hanya pada jaringan privat tepercaya; jangan lakukan port-forwarding ke internet atau jalankan pada Wi-Fi publik.
- Pengujian end-to-end dengan printer USB Epson L3210 dan pemasangan IPP pada 10 laptop Windows 10/11 perlu dilakukan di jaringan pengguna. Lingkungan build tidak memiliki printer tersebut; karena itu dukungan dialog Print pada Windows 10 belum terverifikasi.

## Struktur pengembangan

- `cetakku\host_app.py`: UI dan konfigurasi laptop server.
- `cetakku\client_app.py`: pairing, pengiriman PDF, dan pemasangan antrean IPP Windows.
- `cetakku\server.py`, `cetakku\ipp.py`: gateway HTTP/IPP, pairing, serta antrean.
- `cetakku\printing.py`: render PDF dan kirim halaman ke driver printer Windows lokal.
- `tests\`: pengujian parser IPP, pairing, dan penerimaan pekerjaan.
- `index.html`, `styles.css`, `app.js`: dashboard demo awal; tidak digunakan oleh executable server/client.
