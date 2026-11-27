# KOST PENGINAPAN GEN Z

Website katalog kamar kost berbasis Python Flask, SQLite, dan Bootstrap.

## Struktur project

```text
kost_penginapan_genz/
├── app.py
├── models/\n│   └── __init__.py
├── routes/\n│   └── __init__.py\n├── requirements.txt
├── Procfile
├── runtime.txt
├── .env.example
├── README.md
├── templates/
│   ├── layout_atas.html
│   ├── layout_bawah.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   └── room_form.html
└── static/
    ├── css/style.css
    ├── js/main.js
    ├── images/
    └── uploads/
```

## Menjalankan di VS Code (Windows)

1. Ekstrak ZIP, lalu buka folder `kost_penginapan_genz` di VS Code.
2. Pastikan Python 3.10 atau lebih baru sudah terpasang.
3. Buka Terminal di VS Code.
4. Jalankan:

```powershell
py -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
python app.py
```

5. Buka alamat yang ditampilkan Flask di browser. Saat pengembangan, alamatnya biasanya `http://127.0.0.1:5000`.
6. Buat akun admin pertama melalui menu **Daftar Admin**. Pendaftaran otomatis ditutup setelah akun admin pertama dibuat.

## Mengonlinekan website

Project sudah dilengkapi `Procfile` untuk deployment Gunicorn. Cara umum:
1. Buat repository GitHub dan unggah source project (jangan unggah database atau file rahasia).
2. Buat Web Service baru di Render dan hubungkan repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`
5. Tambahkan environment variable `SECRET_KEY` dengan nilai acak yang panjang.
6. Untuk penggunaan nyata, pasang persistent disk dan arahkan database SQLite serta folder upload ke disk tersebut, atau migrasikan ke database dan object storage terkelola. Tanpa penyimpanan persisten, data upload/database pada hosting gratis dapat hilang saat instance diganti.

## Catatan penting

- Website ini adalah web app responsif, bukan APK Android native. Bisa dibuka dari browser HP dan komputer.
- File template HTML tetap diperlukan oleh Flask sebagai tampilan web; kamu tidak membuka file HTML secara langsung.
- Ganti secret key sebelum online. Gunakan HTTPS dan backup data secara berkala.
- Akun admin dibuat sendiri melalui halaman pendaftaran pertama; jangan bagikan password admin.
- Foto yang diunggah tersimpan di `static/uploads/` pada server.
