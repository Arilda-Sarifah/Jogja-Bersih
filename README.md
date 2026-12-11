# Jogja Bersih

**Aplikasi Pelaporan Sampah Liar Berbasis Lokasi (LBS) dengan Integrasi Analisis Spasial (Geospatial
Intelligence) untuk Penentuan Prioritas Penanganan Sampah di Kota Yogyakarta**

Teknologi: Python FastAPI · MySQL · penyimpanan foto di disk lokal · Leaflet · NumPy/SciPy/scikit-learn.

## Halaman

| Alamat | Untuk | Isi |
|---|---|---|
| `/` | Publik | Heatmap dan peta (klaster, hot spot, keputusan, tempat sampah), peringkat penumpukan, ringkasan hasil analisis, keputusan yang diambil. Hanya data agregat, tanpa foto atau identitas pelapor |
| `/lapor` | Warga | Masuk/daftar, lapor dengan foto + GPS, riwayat laporan |
| `/admin` | Petugas | Login petugas, lalu menuju `/dashboard` (tab: Peta Laporan, Prioritas & Keputusan, Heatmap, Clustering, Coverage, Tren Temporal, Tempat Sampah/TPS) dan `/review` (verifikasi laporan) |

Navigasi memakai menu dropdown (Umum, Tampilan warga, Tampilan admin). Header transparan sehingga menyatu dengan latar halaman.

Ringkasan di `/` di-cache 60 detik. Wilayah layanan = batas kota + **5 km** ke segala arah (`BOUNDARY_BUFFER_KM` di `.env`, isi 0 untuk menonaktifkan).
Jalankan ulang `clear-demo` lalu `seed-demo` agar data contoh menyebar di wilayah yang diperluas.

## 1. Alur sistem

| Tahap (sesuai diagram) | Implementasi |
|---|---|
| Warga Lapor | `/lapor`: ambil foto, lokasi GPS terdeteksi otomatis, kirim |
| Sistem Simpan Data | `app/services/reports.py`: validasi, foto ke disk lokal, koordinat + waktu ke MySQL |
| Database | `sql/schema.sql` |
| **Review petugas** (tambahan sesuai kebutuhan) | `/review`: verifikasi/tolak, nilai keparahan 1–4 |
| Dashboard | `/dashboard` tab Peta Laporan |
| Sistem Menghitung Heatmap | `app/analytics/` (hanya data hasil review) |
| Heatmap | Tab Heatmap, Clustering, Coverage, Tren Temporal di panel petugas; Beranda menampilkan heatmap dan ringkasannya |
| Petugas Mengambil Keputusan | tab Prioritas & Keputusan |

Status laporan: `menunggu` → `terverifikasi` → `selesai`, atau `ditolak`. Setiap perubahan dicatat di `review_logs`.

## 2. Menjalankan

Prasyarat: Python 3.10+, MySQL 8 (atau MariaDB 10.5+), koneksi internet di browser (peta Leaflet dan
ubin OpenStreetMap dimuat dari internet).

```bash
cd jogja-bersih
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Isi `DB_PASSWORD` dan `SECRET_KEY` di `.env`. Siapkan MySQL, pilih salah satu:

- Docker: `docker compose up -d` (tunggu sekitar 30 detik sampai siap), atau
- MySQL yang sudah terpasang (XAMPP, MySQL Server, dll.), jalankan sebagai root:

```sql
CREATE DATABASE jogja_bersih CHARACTER SET utf8mb4;
CREATE USER 'jogja'@'localhost' IDENTIFIED BY 'sandi-yang-sama-dengan-.env';
GRANT ALL PRIVILEGES ON jogja_bersih.* TO 'jogja'@'localhost';
```

Lalu:

```bash
python -m app.cli init-db
python -m app.cli create-petugas --nama "Nama Petugas" --email petugas@contoh.id --no-hp 081200000000
python -m app.cli seed-demo        # opsional: data SINTETIS untuk demonstrasi
uvicorn app.main:app --reload
```

Buka <http://localhost:8000>. Warga mendaftar sendiri; akun petugas hanya dibuat lewat perintah di atas.
Dokumentasi API otomatis: <http://localhost:8000/docs>.

> **Data demo bukan data nyata.** Lokasi tumpukan, tanggal, dan fasilitas contoh dibuat acak oleh
> program. Jalankan `python -m app.cli clear-demo` sebelum dipakai dengan data asli.

### Memakai HP (GPS dan kamera)

Browser hanya mengizinkan GPS pada `https://` atau `localhost`. Untuk mengakses dari HP di jaringan yang sama,
buat sertifikat lokal (mis. dengan [mkcert](https://github.com/FiloSottile/mkcert), ganti IP sesuai komputer Anda):

```bash
mkcert -install
mkcert -cert-file cert.pem -key-file key.pem 192.168.1.10 localhost
uvicorn app.main:app --host 0.0.0.0 --port 8000 --ssl-certfile cert.pem --ssl-keyfile key.pem
```

Set `COOKIE_SECURE=true`. Sertifikat akar mkcert juga perlu dipasang di HP; layanan tunnel HTTPS bisa menjadi
alternatif. Untuk uji di laptop tanpa GPS, set `ALLOW_MANUAL_LOCATION=true`, pilih foto, lalu klik
**Pilih di peta (mode uji)**. Laporan manual ditandai di halaman review.

## 3. Penyimpanan

- Foto: `storage/uploads/YYYY/MM/<uuid>.jpg` beserta thumbnail (folder diatur lewat `UPLOAD_DIR`).
- Database hanya menyimpan **path relatif** (`photo_path`, `thumb_path`), koordinat, akurasi GPS, waktu (UTC),
  dan SHA-256 foto.
- Foto disimpan ulang sebagai JPEG tanpa metadata EXIF. Bila foto asli memuat GPS, selisihnya terhadap lokasi
  laporan dicatat sebagai bahan pemeriksaan petugas.
- Cadangkan **database dan folder foto bersama-sama**.

## 4. Aturan kualitas laporan

1. Maksimal **3 laporan per akun** dalam radius **25 m** (jarak haversine). Orang lain tetap boleh melapor di
   titik yang sama, sehingga titik yang dikeluhkan banyak orang berbobot lebih tinggi.
2. Foto yang identik (byte sama) ditolak, siapa pun pengirimnya. Foto yang sama tetapi sudah diedit atau
   dikompres ulang tidak terdeteksi otomatis, jadi tetap perlu diperiksa petugas.
3. Akurasi GPS maksimal ±100 m dan lokasi harus di dalam wilayah studi.
4. Hanya laporan **terverifikasi** dan **selesai** yang masuk analisis.
5. Email dan nomor HP unik per akun. Kepemilikan nomor tidak diverifikasi (tidak ada OTP), sehingga akun ganda
   masih mungkin.

Radius, jumlah, periode, dan perlakuan laporan ditolak dapat diubah di `.env`.
Catatan: GPS HP umumnya meleset beberapa sampai puluhan meter, jadi radius 25 m perlu dikalibrasi di lapangan.

### Rubrik keparahan (diisi petugas)

| Nilai | Label | Patokan |
|---|---|---|
| 1 | Ringan | < ±0,5 m³, tidak mengganggu akses |
| 2 | Sedang | ±0,5–2 m³, mulai berbau/mengganggu |
| 3 | Berat | ±2–5 m³, menutup sebagian jalan atau dekat saluran air |
| 4 | Kritis | > ±5 m³, menyumbat saluran, limbah berbahaya, atau dibakar |

Rubrik ini usulan awal; sesuaikan dengan standar instansi terkait.

## 5. Geospatial Intelligence

Semua perhitungan jarak memakai proyeksi lokal dalam meter. Bobot default = nilai keparahan.

| Analisis | Metode | Parameter default | Cara membaca |
|---|---|---|---|
| Heatmap kepadatan | Leaflet.heat + agregasi grid | sel 100 m | Visual cepat; warna berubah mengikuti zoom, gunakan tabel sel untuk angka |
| Clustering | DBSCAN | eps 120 m, min 5 titik | Kelompok tumpukan; titik terpencil = noise |
| Coverage | Jangkauan radius + greedy maximal covering | radius baru 250 m, 5 usulan | % terlayani dan usulan lokasi tempat sampah |
| Tren temporal | Harian/mingguan/bulanan, jam, hari, Mann-Kendall, Sen's slope | — | Arah tren dan waktu rawan |

### Analisis yang dihapus: KDE, Getis-Ord Gi\*, Space-Time Scan

Menu ketiganya sudah dihapus dari panel petugas. Saya memeriksa apakah ada menu atau perhitungan lain yang masih
memakainya: **tidak ada**. Beranda hanya menampilkan klaster, coverage, dan tren, dan skor prioritas tidak lagi memakai
faktor hot spot Gi\*. Karena itu modul `kde.py`, `getis.py`, `scan.py`, endpoint `/api/analytics/kde|getis|scan`, dan tes
terkaitnya ikut dihapus. Bila nanti diperlukan lagi, ketiganya ada di berkas zip versi sebelumnya.

### Skor prioritas (0–100)

Unit: klaster DBSCAN yang masih punya laporan belum ditangani, ditambah titik berkeparahan Kritis yang berdiri sendiri.

`skor = 35% kepadatan + 30% keparahan + 20% kebaruan + 15% di luar jangkauan fasilitas`

Kategori: ≥70 Mendesak, ≥50 Tinggi, ≥30 Sedang, selain itu Rendah. Bobot ada di `app/analytics/priority.py`.
**Bobot dan ambang ini adalah rancangan proyek, belum divalidasi**; untuk laporan akademik, sebaiknya ditetapkan
bersama ahli (mis. dengan AHP) dan diuji sensitivitasnya.

### Keterbatasan yang perlu ditulis di laporan

- Data berasal dari laporan warga, sehingga area dengan banyak pelapor tampak lebih bermasalah (bias pelaporan).
  Area tanpa laporan belum tentu bersih.
- Hasil heatmap, DBSCAN, dan coverage peka terhadap ukuran sel, eps, radius layanan, dan batas wilayah studi.
- Batas wilayah bawaan adalah **kotak perkiraan kota + 5 km**, sehingga mencakup sebagian Sleman dan Bantul. Taruh batas
  administratif resmi di `data/batas_kota.geojson` agar validasi lokasi dan analisis memakai poligon.
- Coverage memakai jarak garis lurus, bukan jarak jalan, dan tidak memeriksa ketersediaan lahan.
- Waktu laporan adalah waktu unggah, bukan waktu sampah mulai menumpuk.

## 6. Struktur proyek

```
app/
  main.py, config.py, db.py, security.py, geo.py, photos.py, seed.py, cli.py
  services/reports.py      aturan laporan dan review
  routers/                 auth, reports (+review), analytics, management (fasilitas, keputusan)
  analytics/               heatmap, clustering, coverage, temporal, priority
static/                    halaman web + Leaflet
sql/schema.sql             skema MySQL
storage/uploads/           foto unggahan
tests/                     pytest (memakai SQLite sebagai pengganti MySQL)
```

## 7. Pengujian

```bash
pytest -q
```

Tes mencakup batas 3 laporan, foto ganda, validasi lokasi, alur review, dan algoritma analisis pada data buatan
dengan jawaban yang diketahui. Tes tidak menyentuh MySQL maupun lapisan HTTP.

### Daftar uji terima setelah instalasi

1. `init-db` selesai tanpa galat, akun petugas bisa login.
2. Warga daftar, kirim 3 laporan di satu titik; yang ke-4 ditolak.
3. Berkas foto muncul di `storage/uploads/`, baris baru ada di tabel `reports`.
4. Laporan belum tampak di heatmap sebelum diverifikasi, tampak sesudahnya.
5. Setiap tab dashboard menampilkan lapisan peta (heatmap, klaster, coverage), dan Beranda menampilkan semua kartu analisis.
6. Catat satu keputusan dari tab Prioritas.

## 8. Sebelum dipakai publik

Gunakan HTTPS, `SECRET_KEY` tetap, verifikasi nomor HP (OTP), pembatas laju permintaan di reverse proxy,
pencadangan rutin, dan kebijakan privasi (foto dapat memuat wajah atau plat nomor). Ubin OpenStreetMap publik
punya [kebijakan pemakaian](https://operations.osmfoundation.org/policies/tiles/); untuk trafik besar pakai
penyedia ubin lain.
