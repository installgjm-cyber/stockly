# Maz-Print

Maz-Print menyediakan dua aplikasi Windows untuk menggunakan printer Epson L3210 USB dari laptop lain di jaringan lokal:

- `Maz-Print-Server.exe` dijalankan di laptop yang tersambung USB ke printer.
- `Maz-Print-Client.exe` dijalankan pada laptop pengguna.

Maz-Print **tidak memakai Windows printer sharing/SMB**. Host menerima pekerjaan melalui aplikasi sendiri dan menyediakan antrean jaringan IPP; client memasang antrean IPP Windows supaya printer muncul pada dialog **Print**. Aplikasi client dapat mengirim PDF, DOCX, XLSX, CSV, JPG, dan JPEG langsung.

## Membangun executable

Build dilakukan di Windows:

```powershell
python -m pip install -r requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

Hasil build tersedia di `dist\` dan salinan untuk diunduh melalui website tersedia di `downloads\`:

- `downloads\Maz-Print-Server.exe`
- `downloads\Maz-Print-Client.exe`

Halaman `downloads.html` menyediakan tombol unduh khusus untuk kedua aplikasi.

Executable ini belum ditandatangani dengan sertifikat code-signing, sehingga Windows SmartScreen dapat menampilkan peringatan saat pertama kali dijalankan.

## Menyiapkan laptop server

1. Sambungkan Epson L3210 via USB, pasang driver resmi Epson, lalu pastikan printer dapat mencetak tes dari laptop server.
2. Jalankan `Maz-Print-Server.exe`, pilih antrean lokal Epson L3210, lalu klik **Jalankan server**.
3. Jika Windows Firewall meminta izin, izinkan Maz-Print hanya pada jaringan **Private**.
4. Catat kode pairing yang ditampilkan. Server akan ditemukan otomatis oleh Client di jaringan lokal; bagikan kode hanya ke laptop client yang dipercaya. Alamat IPv4 tetap dapat dimasukkan manual jika discovery diblokir.
5. Centang **Mulai otomatis saat login Windows** untuk menjalankan server di background setiap kali pengguna login. Tutup jendela server untuk menyembunyikannya ke system tray; pilih **Keluar** dari menu ikon tray jika ingin menghentikan server.

## Menyiapkan setiap laptop client

1. Pastikan laptop tersambung ke jaringan privat/router yang sama.
2. Jalankan `Maz-Print-Client.exe`, klik **Cari server** agar alamat server ditemukan di jaringan lokal, masukkan kode pairing, lalu klik **Hubungkan**. Jika multicast mDNS diblokir router/firewall, masukkan alamat IPv4 server secara manual.
3. Centang **Jalankan otomatis saat login Windows dan tetap di system tray** supaya client standby di background. Client akan tersimpan di profil pengguna dan dijalankan kembali saat login.
4. Jalankan client sebagai administrator saat memilih **Pasang printer IPP**. Pada Windows 11 yang menyediakan `Add-Printer -IppURL`, antrean dipasang otomatis; ini tidak memasang driver Epson di setiap client.
5. Pada Windows 10 yang tidak menyediakan pemasangan IPP otomatis, client membuka pengaturan printer. Coba tambahkan URL `http://ALAMAT-SERVER:8765/ipp/print` menggunakan opsi printer Internet/IPP dan driver **Microsoft IPP Class Driver**. Jangan pilih koneksi SMB. Jika versi Windows tidak menerima URL itu, gunakan pengiriman PDF di bawah.
6. Untuk mencetak dari Word atau aplikasi Windows setelah antrean berhasil dipasang, pilih **Maz-Print - Epson L3210** di dialog **Print**.
7. Alternatif yang didukung tanpa pemasangan antrean: pilih dokumen di aplikasi client dan kirim langsung ke server. PDF dan gambar JPEG diproses langsung; DOCX memerlukan Microsoft Word dan XLSX/CSV memerlukan Microsoft Excel pada laptop client. File Office dikonversi lokal menjadi PDF sebelum dikirim.
8. Untuk mengatur margin pada satu job Windows, buka tab **Margin cetak** di Client, isi margin kiri/atas/kanan/bawah dalam mm, lalu klik **Gunakan untuk cetakan berikutnya** sebelum mencetak. Pengaturan hanya berlaku satu kali untuk job IPP dari laptop tersebut dan kedaluwarsa setelah 5 menit. Ukuran halaman IPP dipertahankan 100% (ukuran aktual); margin dan batas fisik printer dapat memotong tepi halaman. Ukuran kertas tetap mengikuti driver Epson di Server.

Pada aplikasi Server, tab **Client** menampilkan nama laptop dan alamat IP yang telah dipasangkan. Status **Online** berarti aplikasi Client mengirim heartbeat dalam 20 detik terakhir; client yang tidak aktif akan tampil **Offline** namun tetap terdaftar.

Saat aplikasi berjalan di system tray, klik kanan ikonnya untuk membuka aplikasi atau memilih **Keluar**. Memilih Keluar menghentikan proses; aplikasi akan berjalan lagi saat login Windows berikutnya jika mulai otomatis aktif.

Jika alamat IP server berubah, pasangkan ulang client dengan alamat baru. Reservasi DHCP di router disarankan.

## Jika status pekerjaan "Menunggu dokumen"

1. Tutup Maz-Print Server melalui menu ikon tray → **Keluar**, lalu jalankan versi Server terbaru. Pastikan server menggunakan port `8765`.
2. Kirim ulang pekerjaan dan lihat kolom **Detail** di daftar pekerjaan server. Untuk format IPP yang ditolak, Detail menampilkan format/signature yang dikenali dan ukuran payload, tanpa mencatat isi dokumen.
3. Jika driver IPP client mengirim format yang belum didukung, ekspor dokumen sebagai PDF lalu kirim dari aplikasi Client. Hindari mengulang job yang sama karena setiap percobaan masuk sebagai pekerjaan baru.

## Dukungan dan batasan versi awal

- Server dan client: Windows 10/11, pada jaringan lokal privat. Pemasangan otomatis printer IPP tersedia pada versi Windows yang menyediakan parameter `Add-Printer -IppURL`; pada Windows 10, pemasangan URL lewat UI harus dikonfirmasi di perangkat target.
- Server menggunakan antrean/driver printer Epson yang telah terpasang secara lokal untuk mencetak hasil PDF/XPS/JPEG/PNG dan dokumen lain yang dapat dibaca MuPDF.
- Orientasi portrait/landscape mengikuti atribut IPP dari client; jika tidak dikirim, orientasi disimpulkan dari ukuran halaman PDF. Properti printer selain orientasi menggunakan default driver pada laptop server. Atur ukuran kertas dan properti default printer Epson di laptop server.
- Antrean IPP mengiklankan mode warna **Warna**, **Monokrom**, dan **Otomatis**. Jika opsi warna belum muncul setelah pembaruan Maz-Print, hapus lalu pasang ulang antrean IPP di client agar Windows memperbarui kemampuan printer. Hasil cetak tetap bergantung pada driver Epson dan tinta/konfigurasi printer di server.
- Job IPP dicetak pada ukuran aktual 100% secara default untuk menyamakan ukuran Server dan Client. Bila client secara eksplisit meminta `print-scaling=fit`, halaman akan dikecilkan agar masuk ke area cetak. Margin khusus diatur melalui tab **Margin cetak** pada Maz-Print Client; nilai diterapkan dari tepi kertas tanpa mengecilkan halaman, sehingga tepi dapat terpotong bila tidak muat di area kertas/printer.
- Mulai otomatis memakai registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` untuk akun Windows saat ini; executable disalin ke `%LOCALAPPDATA%\Programs\Maz-Print`. Menonaktifkan opsi startup menghentikan peluncuran otomatis, sedangkan memilih **Keluar** dari tray menghentikan sesi saat ini.
- Versi Maz-Print memindahkan konfigurasi lama CetakKu secara otomatis dan memperbarui entri mulai otomatis saat aplikasi baru dijalankan. Client dapat memasang antrean baru bernama **Maz-Print - Epson L3210**; antrean CetakKu lama dibersihkan setelah antrean baru berhasil tersedia.
- Jalur aplikasi client menerima PDF, DOCX, XLSX, CSV, JPG, dan JPEG hingga 50 MB; hasil konversi dibatasi maksimal 300 halaman. DOCX/XLSX/CSV memerlukan Microsoft Office terpasang di laptop client.
- Antrean IPP menerima PDF, XPS/OXPS, JPEG, PNG, dan otomatis mencoba format dokumen lain yang dapat dibaca MuPDF. Perilaku dialog Print tetap bergantung pada format yang dikirim Windows IPP Class Driver; format yang tidak dikenal renderer ditolak.
- Untuk memeriksa antrean Windows yang berstatus Error, lihat kolom Detail job di server. Format yang tidak didukung dicatat sebagai job Gagal beserta MIME, ukuran payload, dan 16 byte pertama dalam bentuk hex bila signature tidak dikenali. Isi dokumen tidak disimpan.
- Versi ini belum menggunakan TLS, dan pairing IPP membatasi client berdasarkan alamat IP lokal yang terdaftar. Gunakan hanya pada jaringan privat tepercaya; jangan lakukan port-forwarding ke internet atau jalankan pada Wi-Fi publik.
- Penemuan server otomatis menggunakan mDNS pada UDP 5353 di jaringan lokal. Fitur ini tidak menggunakan cloud; izinkan trafik Maz-Print hanya pada jaringan **Private**. Jika jaringan memblokir multicast, gunakan alamat IP server manual.
- Pengujian end-to-end dengan printer USB Epson L3210 dan pemasangan IPP pada 10 laptop Windows 10/11 perlu dilakukan di jaringan pengguna. Lingkungan build tidak memiliki printer tersebut; karena itu dukungan dialog Print pada Windows 10 belum terverifikasi.

## Struktur pengembangan

- `maz_print\host_app.py`: UI dan konfigurasi laptop server.
- `maz_print\client_app.py`, `maz_print\documents.py`: pairing, konversi dokumen lokal, pengiriman, dan pemasangan antrean IPP Windows.
- `Logo.svg`, `Logo.png`, dan `Logo.ico`: logo website, ikon tray, jendela, dan executable Maz-Print.
- `maz_print\server.py`, `maz_print\ipp.py`: gateway HTTP/IPP, pairing, serta antrean.
- `maz_print\printing.py`: render PDF dan kirim halaman ke driver printer Windows lokal.
- `tests\`: pengujian parser IPP, pairing, dan penerimaan pekerjaan.
- `index.html`, `styles.css`, `app.js`: dashboard demo awal; tidak digunakan oleh executable server/client.
