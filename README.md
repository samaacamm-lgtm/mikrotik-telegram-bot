<p align="center">
  <img src="assets/logo.png" width="120" alt="Logo MikroTik Telegram Bot">
</p>

<h1 align="center">MikroTik Telegram Bot</h1>

Atur router MikroTik dari chat Telegram. Aplikasi desktop Windows (`.exe`) ini menerima perintah singkat seperti `.ip`, `.hotspot`, dan `.cek`, lalu menerjemahkannya menjadi perintah RouterOS lewat API.

![Python](https://img.shields.io/badge/Python-3.9%2B-7C3AED)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-4C1D95)
![RouterOS](https://img.shields.io/badge/RouterOS-6.x-2E1065)

![Tampilan aplikasi](docs/preview.png)

## Isi

- [Fitur](#fitur)
- [Cara kerja](#cara-kerja)
- [Setup dari awal (Windows)](#setup-dari-awal-windows)
- [Setup di Linux](#setup-di-linux)
- [Daftar perintah](#daftar-perintah)
- [Batch dan bantuan AI](#batch-dan-bantuan-ai)
- [Keamanan](#keamanan)
- [Pemecahan masalah](#pemecahan-masalah)
- [Struktur proyek dan pengembangan](#struktur-proyek-dan-pengembangan)
- [Status pengujian](#status-pengujian)

## Fitur

- Lebih dari 45 perintah: IP, hotspot, voucher, firewall, NAT, port forward, WiFi, PPPoE, queue, DHCP, log, dan lainnya.
- `.cmd` menerjemahkan sintaks terminal MikroTik (`/ip address print`) ke API, dengan hasil berbentuk tabel seperti di terminal.
- Kirim beberapa perintah sekaligus. Bot menampilkan daftarnya dulu dan baru menjalankannya setelah kamu membalas `.ya`.
- `.prompt` membuat teks panduan untuk AI chat apa pun, jadi kamu bisa meminta AI menyusun konfigurasi lalu menempelkan hasilnya ke bot.
- Hanya ID Telegram yang terdaftar sebagai admin yang dilayani.
- Antarmuka gelap (hitam dan ungu) dengan log berwarna dan indikator status bot.
- Berjalan di Windows dan Linux, termasuk mode tanpa GUI untuk server dan Raspberry Pi.

## Cara kerja

```
HP (Telegram)  ->  Server Telegram  ->  Aplikasi di PC kamu  ->  MikroTik (API, port 8728)
      ^                                         |
      +------------- hasil perintah ------------+
```

Aplikasi hanya terhubung **keluar** ke Telegram, jadi router tidak perlu dibuka ke internet. PC yang menjalankan aplikasi harus tersambung ke router (jaringan lokal) dan ke internet, dan harus tetap menyala selama bot dipakai.

## Setup dari awal (Windows)

### 1. Siapkan Python

1. Unduh Python 3.9 atau lebih baru dari [python.org](https://www.python.org/downloads/).
2. Saat instalasi, **centang "Add python.exe to PATH"**.
3. Cek di Command Prompt:
   ```
   python --version
   ```

### 2. Ambil proyek

```
git clone https://github.com/USERNAME/mikrotik-telegram-bot.git
cd mikrotik-telegram-bot
```

Tanpa Git: klik **Code > Download ZIP** di halaman repo, lalu ekstrak semuanya ke satu folder. Jangan menjalankan file dari dalam ZIP.

### 3. Buat bot Telegram

1. Di Telegram, cari **@BotFather** (yang bercentang biru) dan kirim `/newbot`.
2. Isi nama bot, lalu username bot. Username harus unik dan berakhiran `bot`, misalnya `router_saya_bot`.
3. Salin **token** dari pesan BotFather. Bentuknya seperti `123456789:AAH...`.
4. Cari ID Telegram kamu lewat **@userinfobot** (tekan Start, balasannya berisi angka **Id**). Atau lewati dulu langkah ini dan kirim `.id` ke bot setelah bot berjalan.

> Token itu seperti kunci bot. Siapa pun yang memilikinya bisa mengendalikan bot-nya. Jangan dibagikan, jangan di-commit, dan jangan ikut terlihat di screenshot. Kalau bocor, kirim `/revoke` ke @BotFather untuk membuat yang baru.

### 4. Siapkan MikroTik

Buka Winbox, lalu **New Terminal**, dan jalankan:

```
/ip service enable api
/user add name=botTG password=GantiDenganPasswordKuat group=full
/ip service print
```

Pada hasil `print`, baris `api` tidak boleh bertanda **X** (nonaktif). Port bawaannya **8728**.

**Disarankan:** batasi API hanya untuk IP PC yang menjalankan bot (ganti IP-nya):

```
/ip service set api address=192.168.88.10/32
```

**Opsional:** pakai grup izin yang lebih terbatas daripada `full`. Kalau ada perintah yang ditolak karena izin, tambahkan policy yang diminta.

```
/user group add name=botgroup policy=api,read,write,test,reboot
/user add name=botTG password=GantiDenganPasswordKuat group=botgroup
```

### 5. Hubungkan PC ke router

PC butuh dua jalur: ke router (untuk API) dan ke internet (untuk Telegram).

**Ke router.** Colok kabel dari PC ke port LAN router (bukan port internet/WAN). Kalau router tidak punya DHCP server, atur IP manual di PC:

1. Tekan `Win+R`, ketik `ncpa.cpl`, Enter.
2. Klik kanan **Ethernet > Properties**, lalu klik dua kali **Internet Protocol Version 4 (TCP/IPv4)**.
3. Pilih **Use the following IP address** dan isi:
   - IP address: `192.168.88.10` (sesuaikan dengan jaringan routermu)
   - Subnet mask: `255.255.255.0`
   - Default gateway: kosongkan jika internet datang dari jalur lain (WiFi atau tethering HP)

Tes dari PowerShell:

```
ping 192.168.88.1
Test-NetConnection 192.168.88.1 -Port 8728
```

`TcpTestSucceeded : True` berarti port API terjangkau.

**Ke internet.** Boleh lewat WiFi PC, tethering HP, atau lewat router itu sendiri. Kalau lewat router, isi default gateway PC dengan IP router dan pastikan router punya akses internet.

### 6. Jalankan aplikasi

**Opsi A: jadikan `.exe` (disarankan).** Klik dua kali `build_exe.bat`. Skrip ini memasang dependensi dan membuat `dist\MikroTikBot.exe`. Ikon exe diambil otomatis dari `assets/icon.ico`. Salin exe itu ke mana saja, misalnya Desktop.

**Opsi B: jalankan langsung dari Python.**

```
pip install -r requirements.txt
python mikrotik_bot.py
```

### 7. Isi pengaturan dan mulai

| Kolom | Isi |
|---|---|
| Bot token | Token dari BotFather |
| ID Telegram admin | ID kamu. Beberapa admin dipisah koma |
| IP router | Alamat router, misalnya `192.168.88.1` |
| Port API | `8728` (atau `8729` jika memakai API-SSL) |
| Username / Password | User yang dibuat di langkah 4 |

1. Klik **Tes koneksi**. Log harus menampilkan `✔ Terhubung ke MikroTik`.
2. Klik **Simpan**, lalu **Mulai bot**. Indikator di kanan atas berubah menjadi **Bot berjalan**.
3. Di Telegram, buka bot kamu, tekan **Start**, lalu kirim `.help`.

Pengaturan disimpan di `config.json` di samping exe atau skrip. Aplikasi belum menjalankan bot otomatis saat dibuka, jadi klik **Mulai bot** setiap kali.

## Setup di Linux

Cocok untuk PC Linux, mini PC, atau Raspberry Pi yang menyala terus. Langkah 3 (bot Telegram) dan 4 (MikroTik) di bagian Windows berlaku sama. Untuk jaringan, PC tetap butuh jalur ke router dan ke internet. Contoh IP manual sementara (ganti `eth0` dengan nama interface dari `ip link`):

```
sudo ip addr add 192.168.88.10/24 dev eth0
ping 192.168.88.1
nc -vz 192.168.88.1 8728
```

**Pasang:**

```
git clone https://github.com/USERNAME/mikrotik-telegram-bot.git
cd mikrotik-telegram-bot
./install_linux.sh             # dengan GUI
./install_linux.sh --no-gui    # server tanpa layar
```

Skrip mendukung `apt` (Debian, Ubuntu, Raspberry Pi OS), `dnf` (Fedora), dan `pacman` (Arch). Distro lain: pasang `python3` (3.9+), `venv`, `pip`, dan `tkinter` secara manual. Skrip membuat virtualenv `.venv` di folder proyek.

**A. Dengan GUI (desktop Linux)**

```
./run_gui.sh
```

Isi pengaturan seperti di Windows (langkah 7).

**B. Tanpa GUI (disarankan untuk server)**

```
.venv/bin/python mikrotik_bot.py --setup     # isi pengaturan lewat terminal
.venv/bin/python mikrotik_bot.py --test      # tes koneksi ke MikroTik dan Telegram
./run_headless.sh                            # jalankan bot (Ctrl+C untuk berhenti)
```

**C. Jalan otomatis saat boot (systemd)**

```
./install_service.sh
systemctl status mikrotik-bot
journalctl -u mikrotik-bot -f
sudo systemctl restart mikrotik-bot
```

Service akan hidup lagi sendiri 10 detik setelah berhenti, termasuk kalau jaringan belum siap saat boot. Jalankan `--setup` dan `--test` dulu, karena `install_service.sh` menolak berjalan tanpa `config.json`.

**D. Satu file program (PyInstaller)**

```
./build_linux.sh
./dist/MikroTikBot              # GUI
./dist/MikroTikBot --nogui      # tanpa GUI
```

Hasil build hanya cocok untuk arsitektur CPU dan versi glibc yang sama dengan mesin pembuatnya, jadi bangun di mesin tempat program akan dipakai.

**Opsi baris perintah**

| Opsi | Fungsi |
|---|---|
| `--nogui` (`--headless`) | Jalan tanpa jendela |
| `--setup` | Wizard pengisian `config.json` lewat terminal |
| `--test` | Tes MikroTik dan Telegram, lalu keluar |
| `--config FILE` | Pakai `config.json` di lokasi lain (atau set variabel `MIKROTIK_BOT_CONFIG`) |

## Daftar perintah

Semua perintah diawali titik dan argumennya dipisah spasi. Kirim `.help` di bot untuk daftar lengkapnya. Nomor pada `del`, `on`, `off`, dan `move` adalah nomor dari daftar yang ditampilkan perintahnya (misalnya hasil `.ip` atau `.fw`). Nama, alamat, atau komentar juga bisa dipakai.

### Umum

| Perintah | Fungsi |
|---|---|
| `.help` | Daftar perintah |
| `.id` | Menampilkan ID Telegram kamu (bisa dipakai siapa saja) |
| `.info` | Identity, model, versi RouterOS, uptime, CPU, RAM |
| `.clock` / `.clock tz Asia/Jakarta` | Lihat jam router, ubah zona waktu |
| `.identity [nama]` | Lihat atau ganti nama router |
| `.log [n] [kata]` | Log terakhir, bisa difilter dengan kata kunci |
| `.backup` | Buat file backup di router |
| `.reboot confirm` | Restart router |
| `.script` / `.script run <nama>` | Daftar dan jalankan script di router |
| `.prompt [router]` | Teks panduan untuk AI (lihat bagian AI) |

### IP dan jaringan

| Perintah | Fungsi |
|---|---|
| `.ip` / `.ip add <ip/mask> <iface>` / `.ip del <no>` | Kelola IP address |
| `.iface` / `.iface on\|off <nama>` | Daftar dan nyalakan atau matikan interface |
| `.bridge`, `.neighbor` | Port bridge dan perangkat yang terdeteksi |
| `.dhcp`, `.arp`, `.route`, `.queue` | Daftar, plus `del`, `on`, `off` |
| `.route add <dst> <gateway>` | Tambah route |
| `.queue add <nama> <ip> <up/down>` | Batasi kecepatan, contoh `2M/5M` |
| `.static <ip>` | Ubah lease DHCP jadi static |
| `.dns` / `.dns set 8.8.8.8,1.1.1.1` | Lihat atau ubah DNS |
| `.traffic [iface]` | Kecepatan upload dan download (rata-rata 2 detik) |
| `.service` / `.service off <nama>` | Lihat dan matikan service router |

### Cek dan blokir

| Perintah | Fungsi |
|---|---|
| `.cek <ip/host/mac>` | Ping, ARP, DHCP lease, dan status hotspot |
| `.ping <host>` | Ping dari router |
| `.block <ip>` / `.unblock <ip>` | Blokir IP lewat address-list dan rule drop |

### Firewall

| Perintah | Fungsi |
|---|---|
| `.fw` | Daftar rule filter dalam format ringkas |
| `.fw add <chain> <action> kunci=nilai ...` | Tambah rule, contoh `.fw add forward drop src-address=192.168.88.50` |
| `.fw del\|on\|off <no>` | Hapus, aktifkan, nonaktifkan rule |
| `.fw move <no> <no-tujuan>` | Pindahkan rule ke sebelum rule tujuan |
| `.fw comment <no> <teks>` | Ubah komentar |
| `.fw stat` | Hitungan paket dan byte tiap rule |
| `.blockport <tcp\|udp> <port> [src-ip]` | Blokir port |
| `.blockmac <mac>` / `.unblockmac <mac>` | Blokir perangkat berdasarkan MAC |
| `.blocksite <domain>` / `.unblocksite <domain>` | Blokir situs (address-list dan DNS static). `.blocksite` saja menampilkan daftar |

### NAT

| Perintah | Fungsi |
|---|---|
| `.nat` | Daftar rule NAT (juga `add`, `del`, `on`, `off`, `move`, `comment`, `stat`) |
| `.nat masq <iface-keluar>` | Masquerade (internet sharing) |
| `.forward <port> <ip[:port]> [tcp\|udp] [wan=<iface>]` | Port forward. Interface WAN ditebak dari default route kalau tidak diisi |
| `.forward` / `.forward del <no>` | Daftar dan hapus port forward |

### Hotspot

| Perintah | Fungsi |
|---|---|
| `.hotspot` | User yang sedang aktif |
| `.hotspot user` / `.hotspot profile` | Daftar user dan profile |
| `.hotspot add <user> <pass> [profile] [limit-uptime]` | Buat user |
| `.hotspot del\|on\|off <user>` | Hapus, aktifkan, nonaktifkan user |
| `.hotspot kick <user/ip>` | Putus user yang aktif |
| `.voucher <jumlah> [profile] [limit-uptime]` | Buat 1 sampai 50 voucher acak (user = password) |
| `.voucher clear` | Hapus voucher buatan bot yang belum terpakai |
| `.bypass` / `.bypass add <mac> [ket]` / `.bypass del <no>` | Akses hotspot tanpa login untuk perangkat tertentu |

### WiFi dan PPPoE

| Perintah | Fungsi |
|---|---|
| `.wifi` | Client yang terhubung |
| `.wifi list` / `.wifi on\|off <iface>` | Daftar dan nyalakan atau matikan interface WiFi |
| `.wifi ssid <iface> <nama baru>` | Ganti nama WiFi (RouterOS 6) |
| `.wifi pass <security-profile> <password>` | Ganti password WiFi, minimal 8 karakter (RouterOS 6) |
| `.pppoe` / `.pppoe kick <user>` | Client PPPoE aktif dan putus koneksi |
| `.ppp` / `.ppp add <user> <pass> [profile]` | Kelola PPP secret (juga `del`, `on`, `off`) |

### `.cmd`: sintaks terminal MikroTik

```
.cmd /ip address print
.cmd /interface print detail
.cmd /interface print show=name,running
.cmd /ip route print where dst-address=0.0.0.0/0
.cmd /ip hotspot user add name=tamu password=abc
.cmd /ip dns set servers=8.8.8.8
```

Verb yang didukung: `print`, `add`, `remove`, `set`, `enable`, `disable`. Pilihan untuk `print`: `detail`, `count-only`, `where kunci=nilai`, dan `show=kolom1,kolom2`. Perintah seperti `reset-configuration` sengaja tidak didukung.

## Batch dan bantuan AI

Kirim beberapa perintah dalam satu pesan, satu per baris:

```
.hotspot add tamu1 pass1 default 1h
.hotspot add tamu2 pass2 default 1h
.blocksite tiktok.com
```

Bot menampilkan daftarnya dulu. Balas `.ya` untuk menjalankan atau `.batal` untuk membatalkan (berlaku 5 menit). Aturannya:

- Maksimal 25 perintah per batch, dijalankan berurutan dan **berhenti di perintah pertama yang gagal**.
- `.reboot` tidak boleh ada di dalam batch.
- Nomor urut, bullet, backtick, dan baris `/ip ...` (sintaks RouterOS mentah) dari jawaban AI dibersihkan atau dijalankan lewat `.cmd` secara otomatis.

**Memakai AI chat gratis sebagai penyusun konfigurasi:**

1. Kirim `.prompt` ke bot (atau `.prompt router` untuk menyertakan nama interface, IP, dan profil hotspot). Salin pesan balasannya.
2. Tempel ke AI chat, lalu tulis permintaanmu di bagian akhir, misalnya "buat 3 user hotspot dan blokir tiktok".
3. Salin jawaban AI (daftar perintah) dan tempel ke bot.
4. Baca daftar yang ditampilkan bot, lalu balas `.ya`.

AI bisa salah. Baca dulu daftar perintahnya sebelum menjalankan, terutama baris `del`, `off`, dan `.fw`. `.prompt router` ikut mengirim nama interface dan alamat IP (termasuk IP WAN) ke AI yang kamu pakai.

## Keamanan

- **Admin.** Hanya ID di kolom "ID Telegram admin" yang dilayani. Kalau kolomnya kosong, semua perintah ditolak.
- **User MikroTik khusus.** Jangan pakai `admin` untuk bot. Batasi API ke IP PC dengan `/ip service set api address=...`.
- **`config.json` menyimpan token dan password apa adanya.** Jangan pernah di-commit ke GitHub (sudah ada di `.gitignore`) dan jangan dibagikan. Di Linux file ini otomatis dibuat dengan izin 600 (hanya pemilik yang bisa membaca).
- Log aplikasi tidak menampilkan argumen perintah, dan token serta password disamarkan (`***`) dalam pesan error. Riwayat chat Telegram tetap menyimpan apa yang kamu ketik, termasuk password.
- Bot menolak rule `drop` atau `reject` tanpa kondisi, rule `input drop` ke port API-nya sendiri, dan `.service off api`.
- Pesan lama yang menunggu di Telegram dilewati saat bot dinyalakan, jadi perintah basi tidak dieksekusi.
- Perintah mengubah router langsung berjalan dan tidak ada tombol undo (kecuali batch, yang meminta `.ya`).
- Pakai hanya pada router milikmu atau yang kamu kelola.

## Pemecahan masalah

| Gejala di log atau bot | Penyebab dan solusi |
|---|---|
| `'python' is not recognized` | Python belum terpasang atau tidak dicentang "Add to PATH". Pasang ulang |
| Folder `dist` tidak muncul | Build gagal. Baca pesan error di jendela hitam `build_exe.bat`, pastikan ZIP sudah diekstrak dan ada internet saat `pip install` |
| `WinError 10051 ... unreachable network` | PC belum punya IP di jaringan router. Atur IP manual (langkah 5) dan cek kabel |
| `WinError 10060` atau `10061` | Router tidak terjangkau atau service `api` mati/port salah. Cek `/ip service print` |
| `invalid user name or password` | Username atau password tidak cocok. Ketik ulang password di aplikasi dan cek `/user print` |
| `SSL: WRONG_VERSION_NUMBER` | Centang API-SSL aktif tapi port 8728. Matikan centang, atau pakai port 8729 dengan sertifikat |
| `Failed to resolve api.telegram.org` | PC tidak punya internet. Sambungkan WiFi/tethering atau beri gateway ke router yang online |
| `Telegram error: Unauthorized` | Token salah atau kurang karakter |
| `Telegram error: Conflict` | Dua instance bot memakai token yang sama. Tutup salah satunya lewat Task Manager |
| Bot membalas `⛔ Tidak diizinkan` | ID di kolom admin tidak sama dengan ID akunmu. Pakai angka yang disebut bot |
| Bot tidak membalas sama sekali | Pesan harus diawali titik, log harus menampilkan "Bot berjalan", dan chat harus dengan bot yang benar |
| Koneksi bot putus setelah `.iface off` | Interface yang dimatikan adalah yang dipakai PC. Pulihkan lewat Winbox (koneksi MAC) |
| `No module named 'tkinter'` (Linux) | Pasang `python3-tk` (`sudo apt install python3-tk`), atau pakai `--nogui` |
| `no display name and no $DISPLAY` (Linux) | Tidak ada layar grafis. Pakai `--nogui` atau service systemd |
| Service systemd tidak mau jalan | Lihat `journalctl -u mikrotik-bot -n 50`, pastikan `config.json` ada dan `--test` berhasil |
| `GLIBC_x.xx not found` saat menjalankan hasil build | Binary hanya cocok untuk glibc dan arsitektur mesin pembuatnya. Build ulang di mesin tujuan atau pakai `run_gui.sh` |

## Struktur proyek dan pengembangan

```
.
├── mikrotik_bot.py        # seluruh aplikasi (GUI, bot Telegram, perintah)
├── requirements.txt       # requests, routeros-api, pyinstaller
├── build_exe.bat          # Windows: membuat dist\MikroTikBot.exe
├── install_linux.sh       # Linux: pasang dependensi dan virtualenv
├── run_gui.sh             # Linux: jalankan dengan GUI
├── run_headless.sh        # Linux: jalankan tanpa GUI
├── install_service.sh     # Linux: pasang sebagai service systemd
├── mikrotik-bot.service   # templat service systemd
├── build_linux.sh         # Linux: membuat dist/MikroTikBot
├── config.example.json    # contoh isi config.json
├── .gitignore
├── assets/
│   ├── logo.svg           # logo (vektor)
│   ├── logo.png           # logo 512 px, dipakai di README
│   └── icon.ico           # ikon .exe (16 sampai 256 px)
└── docs/
    └── preview.png        # tangkapan layar untuk README
```

**Menambah perintah baru:**

1. Tulis fungsi `c_namaperintah(a)` yang menerima daftar argumen dan mengembalikan teks balasan.
2. Daftarkan di dictionary `CMDS`, misalnya `"namaperintah": c_namaperintah`.
3. Tambahkan barisnya di teks `HELP` supaya muncul di `.help` dan `.prompt`.

Akses router memakai pustaka [`routeros-api`](https://pypi.org/project/RouterOS-api/): `R.res("/ip/address")` untuk resource daftar (`get`, `add`, `set`, `remove`) dan `R.api().get_binary_resource("/").call(...)` untuk perintah seperti `ping` atau `system/reboot`.

## Status pengujian

- Diuji langsung pada MikroTik hAP (mipsbe) dengan RouterOS 6.49.17: koneksi API, bot Telegram, `.help`, `.ip`, `.hotspot`, dan `.cmd ... print`.
- Perintah lainnya diuji dengan router simulasi, bukan perangkat asli. Perilaku bisa berbeda di versi atau perangkat lain. Kalau menemukan perintah yang error, buka **Issues** dan sertakan teks balasan bot (tanpa token atau password).
- Versi Linux (skrip pemasangan, `--nogui`, `--setup`, `--test`, penghentian dengan sinyal, dan build PyInstaller) diuji di Ubuntu 24.04 x86_64, termasuk GUI yang dijalankan di layar virtual. Belum diuji di Raspberry Pi atau CPU ARM, dan `install_service.sh` belum diuji pada systemd asli.
- `.wifi ssid` dan `.wifi pass` memakai struktur RouterOS 6 (`/interface wireless`). Di RouterOS 7 hanya daftar client yang dicoba.

---

Credit by **Fardan**
