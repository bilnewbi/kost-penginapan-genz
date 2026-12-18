import secrets
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
from datetime import datetime
from urllib.parse import urlparse, urljoin, quote
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import or_
from models import (
    db, Admin, Room, RoomPhoto, User,
    UserReservation, UserSurvey, UserFavorite, UserChatMessage, UserNotification
)
from routes import system_routes

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "ganti-secret-key-ini-sebelum-online")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(BASE_DIR, "kost_genz.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db.init_app(app)
with app.app_context():
    db.create_all()
app.register_blueprint(system_routes)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def admin_required():
    return session.get("admin_id") is not None


def user_required():
    return session.get("user_id") is not None


def is_safe_url(target):
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


@app.context_processor
def inject_globals():
    return {
        "logged_in": admin_required(),
        "is_user_logged_in": user_required(),
        "current_username": session.get("user_username"),
    }


@app.route("/must-login")
def must_login():
    next_url = request.args.get("next") or url_for("index")
    if not is_safe_url(next_url):
        next_url = url_for("index")
    return render_template("must_login.html", next_url=next_url)


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    query = Room.query
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                Room.title.ilike(pattern),
                Room.description.ilike(pattern),
                Room.facilities.ilike(pattern),
            )
        )

    tipe_penghuni = request.args.get("tipe_penghuni", "Semua").strip()
    if tipe_penghuni and tipe_penghuni != "Semua":
        target = tipe_penghuni.lower()
        pria_words = ["pria", "putra", "cowok", "laki-laki", "ikhwan"]
        wanita_words = ["wanita", "putri", "cewek", "perempuan", "akhwat"]
        campur_words = ["campur", "mixed", "umum"]

        all_rooms = query.all()
        tersaring = []

        for r in all_rooms:
            teks_kamar = " ".join([
                str(getattr(r, "tipe_penghuni", "") or ""),
                str(getattr(r, "gender", "") or ""),
                str(getattr(r, "title", "") or ""),
                str(getattr(r, "description", "") or ""),
                str(getattr(r, "facilities", "") or ""),
            ]).lower()

            punya_pria = any(w in teks_kamar for w in pria_words)
            punya_wanita = any(w in teks_kamar for w in wanita_words)
            punya_campur = any(w in teks_kamar for w in campur_words)

            if target == "pria":
                cocok = punya_pria and not punya_wanita
            elif target == "wanita":
                cocok = punya_wanita and not punya_pria
            elif target == "campur":
                cocok = punya_campur or (not punya_pria and not punya_wanita)
            else:
                cocok = True

            if cocok:
                tersaring.append(r)

        allowed_ids = [r.id for r in tersaring]
        if allowed_ids:
            query = query.filter(Room.id.in_(allowed_ids))
        else:
            query = query.filter(Room.id == -1)

    rooms = query.order_by(Room.created_at.desc()).all()
    return render_template("index.html", rooms=rooms, q=q)

@app.route("/kamar/<int:room_id>")
def room_detail(room_id):
    room = Room.query.get_or_404(room_id)
    return render_template("room_detail.html", room=room)
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = Admin.query.filter_by(username=username).first()
        if admin and check_password_hash(admin.password_hash, password):
            session["admin_id"] = admin.id
            session["admin_username"] = admin.username
            flash("Berhasil masuk ke dashboard admin.", "success")
            next_page = request.args.get("next") or request.form.get("next")
            if next_page and is_safe_url(next_page):
                return redirect(next_page)
            return redirect(url_for("dashboard"))
        flash("Username atau password admin salah.", "danger")
    return render_template("login.html")


@app.route("/kamar/<int:room_id>/booking")
def booking_room(room_id):
    room = Room.query.get_or_404(room_id)
    qty = max(1, request.args.get("qty", default=1, type=int))
    months = max(1, request.args.get("months", default=1, type=int))
    guests = request.args.get("guests", default="1 orang")
    smoking = request.args.get("smoking", default="Bebas rokok")
    if user_required():
        uid = session.get("user_id")
        existing = UserReservation.query.filter_by(user_id=uid, room_id=room.id).first()
        if not existing:
            db.session.add(UserReservation(
                user_id=uid,
                room_id=room.id,
                room_title=room.title,
                status="Dialihkan ke WhatsApp",
            ))
            db.session.add(UserNotification(
                user_id=uid,
                message=f"Pengajuan booking kamar '{room.title}' dicatat ke riwayat reservasi.",
            ))
            db.session.commit()
    wa_text = quote(
    f"Halo Admin Kost Gen Z, saya ingin booking kamar '{room.title}'. "
    f"Detail: {qty} kamar, {months} bulan, {guests}, {smoking}."
)
    return redirect(f"https://wa.me/6289678434110?text={wa_text}")


@app.route("/kamar/<int:room_id>/booking/detail", methods=["GET", "POST"])
def booking_detail_tamu(room_id):
    room = Room.query.get_or_404(room_id)
    qty = max(1, request.args.get("qty", default=1, type=int))
    months = max(1, request.args.get("months", default=1, type=int))
    guests = request.args.get("guests", default="1 orang")
    smoking = request.args.get("smoking", default="Bebas rokok")
    nama_tamu = ""
    no_hp = ""
    tgl_masuk = ""
    catatan = ""
    harga_satuan = room.price or 0
    harga_awal = harga_satuan * qty * months
    biaya_layanan = 0
    total_bayar = harga_awal + biaya_layanan
    return render_template(
        "booking_detail.html",
        room=room,
        qty=qty,
        months=months,
        guests=guests,
        smoking=smoking,
        nama_tamu=nama_tamu,
        no_hp=no_hp,
        tgl_masuk=tgl_masuk,
        catatan=catatan,
        harga_satuan=harga_satuan,
        harga_awal=harga_awal,
        biaya_layanan=biaya_layanan,
        total_bayar=total_bayar,
    )

@app.route("/kamar/<int:room_id>/pembayaran", methods=["GET", "POST"])
def pembayaran_kamar(room_id):
    room = Room.query.get_or_404(room_id)
    qty = max(1, request.args.get("qty", default=1, type=int))
    months = max(1, request.args.get("months", default=1, type=int))
    guests = request.args.get("guests", default="1 orang")
    smoking = request.args.get("smoking", default="Bebas rokok")

    harga_satuan = room.price or 0
    total_bayar = harga_satuan * qty * months
    metode = "Transfer Bank"
    nama_pengirim = ""
    bukti_url = ""

    if request.method == "POST":
        nama_pengirim = request.form.get("nama_pengirim", "").strip()
        metode = request.form.get("metode_pembayaran", "Transfer Bank").strip()
        catatan = request.form.get("catatan", "").strip()
        bukti = request.files.get("bukti_bayar")

        if not bukti or bukti.filename == "":
            flash("Pilih foto/screenshot bukti pembayaran terlebih dahulu.", "warning")
            return redirect(request.url)

        ext = os.path.splitext(bukti.filename or "")[1].lstrip(".").lower()
        if ext == "jpeg":
            ext = "jpg"
        if ext not in {"jpg", "png", "webp"}:
            ext = "jpg"

        upload_dir = os.path.join(app.root_path, "static", "uploads", "pembayaran")
        os.makedirs(upload_dir, exist_ok=True)
        filename = f"bukti_room{room.id}_{int(datetime.utcnow().timestamp())}.{ext}"
        bukti.save(os.path.join(upload_dir, filename))
        bukti_url = f"/static/uploads/pembayaran/{filename}"

    uid = session.get("user_id")
    if uid:
        existing = UserReservation.query.filter_by(user_id=uid, room_id=room.id).first()
        if existing:
            existing.status = f"Bukti Bayar Terkirim ({metode})"
        else:
            db.session.add(
                UserReservation(
                    user_id=uid,
                    room_id=room.id,
                    room_title=room.title,
                    status=f"Bukti Bayar Terkirim ({metode})",
                )
            )

        db.session.add(
            UserNotification(
                user_id=uid,
                message=(
                    f"Info Pembayaran: Bukti transfer kamar '{room.title}' ({qty} kamar, {months} bln) "
                    f"sebesar Rp {total_bayar:,.0f} via {metode} a.n. {nama_pengirim or '-'} berhasil diunggah. "
                    f"[Bukti: {bukti_url}]"
                ),
            )
        )
        db.session.commit()
        if "filename" not in locals():
            filename = f"bukti_room{room.id}_{int(datetime.utcnow().timestamp())}.jpg"
        flash("Bukti pembayaran berhasil dikirim! Admin akan segera memverifikasi.", "success")
        return render_template(
            "pembayaran.html",
            room=room,
            qty=qty,
            months=months,
            guests=guests,
            smoking=smoking,
            total_bayar=total_bayar,
            bukti_url=url_for("static", filename=f"uploads/pembayaran/{filename}"),
            metode=metode,
            nama_pengirim=nama_pengirim,
        )
    return render_template(
        "pembayaran.html",
        room=room,
        qty=qty,
        months=months,
        guests=guests,
        smoking=smoking,
        total_bayar=total_bayar,
        bukti_url=None,
        metode="",
        nama_pengirim="",
    )

    if request.method == "POST":
        nama_tamu = request.form.get("nama_tamu", "").strip()
        no_hp = request.form.get("no_hp", "").strip()
        tgl_masuk = request.form.get("tgl_masuk", "").strip()
        catatan = request.form.get("catatan", "").strip()

        qty = max(1, int(request.form.get("qty", qty)))
        months = max(1, int(request.form.get("months", months)))
        guests = request.form.get("guests", guests)
        smoking = request.form.get("smoking", smoking)

        harga_awal = harga_satuan * qty * months
        total_bayar = harga_awal + biaya_layanan

    info_tamu_ringkas = f'{nama_tamu or "Tamu"}'
    if tgl_masuk:
        info_tamu_ringkas += f', masuk {tgl_masuk}'

        if user_required():
            uid = session.get("user_id")
            existing = UserReservation.query.filter_by(user_id=uid, room_id=room.id).first()
            if not existing:
                db.session.add(UserReservation(
                    user_id=uid,
                    room_id=room.id,
                    room_title=room.title,
                    status="Dialihkan ke WhatsApp",
                ))
            db.session.add(UserNotification(
                user_id=uid,
                message=f"Booking kamar '{room.title}' ({qty} kamar, {months} bln) - {info_tamu_ringkas}."
            ))
            db.session.commit()

        baris_pesan = [
            "Halo Admin Kost Gen Z, saya ingin booking kamar:",
            f"- Kamar: {room.title}",
            f"- Jumlah & Durasi: {qty} kamar, {months} bulan",
            f"- Penghuni & Preferensi: {guests}, {smoking}",
            f"- Estimasi Total: Rp {total_bayar:,.0f}".replace(",", "."),
            f"- Nama Tamu: {nama_tamu or '-'}",
            f"- No. HP/WA: {no_hp or '-'}",
            f"- Tanggal Masuk: {tgl_masuk or '-'}",
        ]
        if catatan:
            baris_pesan.append(f"- Catatan: {catatan}")

        pesan = "\n".join(baris_pesan)
        return redirect(f"https://wa.me/6289678434110?text={quote(pesan)}")

    return render_template(
        "booking_detail.html",
        room=room,
        qty=qty,
        months=months,
        guests=guests,
        smoking=smoking,
        harga_awal=harga_awal,
        biaya_layanan=biaya_layanan,
        total_bayar=total_bayar,
    )

@app.route("/register", methods=["GET", "POST"])
def register():
    if Admin.query.count() > 0:
        flash("Akun admin sudah dibuat. Silakan login.", "warning")
        return redirect(url_for("login"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if len(username) < 4 or len(password) < 8:
            flash("Username minimal 4 karakter dan password minimal 8 karakter.", "danger")
        elif password != confirm:
            flash("Konfirmasi password tidak sama.", "danger")
        else:
            admin = Admin(username=username, password_hash=generate_password_hash(password))
            db.session.add(admin)
            db.session.commit()
            flash("Akun admin berhasil dibuat. Silakan login.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/daftar-user", methods=["GET", "POST"])
def user_register():
    next_page = request.args.get("next") or request.form.get("next")
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if len(username) < 4 or len(password) < 6:
            flash("Username minimal 4 karakter dan password minimal 6 karakter.", "danger")
        elif password != confirm:
            flash("Konfirmasi password tidak sama.", "danger")
        elif User.query.filter_by(username=username).first():
            flash("Username sudah digunakan. Silakan pilih username lain.", "danger")
        else:
            new_user = User(
                username=username,
                password_hash=generate_password_hash(password),
            )
            db.session.add(new_user)
            db.session.flush()
            db.session.add(UserNotification(
                user_id=new_user.id,
                message="Selamat datang di Kost Penginapan Gen Z! Lengkapi profil agar akun terverifikasi.",
            ))
            db.session.add(UserChatMessage(
                user_id=new_user.id,
                sender="Admin",
                message="Halo! Selamat datang di Kost Penginapan Gen Z. Ada yang bisa kami bantu?",
            ))
            db.session.commit()
            session["user_id"] = new_user.id
            session["user_username"] = new_user.username
            flash("Akun berhasil dibuat dan Anda sudah masuk.", "success")
            return redirect(url_for("user_account"))
    return render_template("user_register.html", next_url=next_page)


@app.route("/masuk-user", methods=["GET", "POST"])
def user_login():
    next_page = request.args.get("next") or request.form.get("next")
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session["user_id"] = user.id
            session["user_username"] = user.username
            flash("Berhasil masuk.", "success")
            if next_page and is_safe_url(next_page):
                return redirect(next_page)
            return redirect(url_for("user_account"))
        flash("Username atau password salah.", "danger")
    return render_template("user_login.html", next_url=next_page)


@app.route("/akun", methods=["GET", "POST"])
def user_account():
    is_adm = admin_required()
    current_user = None

    if not is_adm:
        uid = session.get("user_id")
        current_user = User.query.get(uid) if uid else None

        if not current_user:
            guest_user = User.query.filter_by(username="tamu_pengunjung").first()
            if not guest_user:
                guest_user = User(
                    username="tamu_pengunjung",
                    password_hash=generate_password_hash(secrets.token_hex(16)),
                )
                db.session.add(guest_user)
                db.session.commit()
            session["user_id"] = guest_user.id
            session["user_username"] = guest_user.username
            session["is_guest_chat"] = True
            current_user = guest_user

    if request.method == "POST":
        action = request.form.get("action", "")

        if current_user and action == "update_profile":
            current_user.full_name = request.form.get("full_name", "").strip() or None
            current_user.email = request.form.get("email", "").strip() or None
            current_user.phone = request.form.get("phone", "").strip() or None
            gender = request.form.get("gender", "").strip()
            current_user.gender = gender if gender in ("Laki-laki", "Perempuan") else None
            current_user.nik = request.form.get("nik", "").strip() or None

            def save_user_photo(field_name, prefix):
                file = request.files.get(field_name)
                if file and file.filename:
                    if not allowed_file(file.filename):
                        return None, f"Format {prefix} harus JPG, JPEG, PNG, atau WEBP."
                    ext = file.filename.rsplit(".", 1)[1].lower()
                    fname = f"{prefix}_{current_user.id}_{os.urandom(6).hex()}.{ext}"
                    file.save(os.path.join(app.config["UPLOAD_FOLDER"], fname))
                    return fname, None
                return None, None

            for field_name, prefix, attr_name in [
                ("avatar_photo", "avatar", "avatar_image"),
                ("id_card_photo", "idcard", "id_card_image"),
                ("selfie_id_photo", "selfie_id", "selfie_id_image"),
            ]:
                saved_name, err = save_user_photo(field_name, prefix)
                if err:
                    flash(err, "danger")
                    return redirect(url_for("user_account", tab="profile"))
                if saved_name:
                    setattr(current_user, attr_name, saved_name)

            has_core = bool(
                current_user.full_name
                and current_user.email
                and current_user.phone
                and current_user.nik
            )
            has_docs = bool(current_user.id_card_image and current_user.selfie_id_image)
            if has_core and has_docs:
                current_user.is_verified = True
                current_user.verification_status = "Terverifikasi"
            elif has_core or has_docs:
                current_user.is_verified = False
                current_user.verification_status = "Menunggu Verifikasi"
            else:
                current_user.is_verified = False
                current_user.verification_status = "Belum Terverifikasi"

            db.session.add(UserNotification(
                user_id=current_user.id,
                message=f"Profil diperbarui (Status: {current_user.verification_status}).",
            ))
            db.session.commit()
            flash("Profil dan data verifikasi berhasil disimpan.", "success")
            return redirect(url_for("user_account", tab="profile"))

        if current_user and action == "change_password":
            old_pw = request.form.get("old_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")
            if not check_password_hash(current_user.password_hash, old_pw):
                flash("Kata sandi lama tidak sesuai.", "danger")
            elif len(new_pw) < 6:
                flash("Kata sandi baru minimal 6 karakter.", "danger")
            elif new_pw != confirm_pw:
                flash("Konfirmasi kata sandi baru tidak sama.", "danger")
            else:
                current_user.password_hash = generate_password_hash(new_pw)
                db.session.add(UserNotification(
                    user_id=current_user.id,
                    message="Kata sandi akun kamu berhasil diubah.",
                ))
                db.session.commit()
                flash("Kata sandi berhasil diubah.", "success")
            return redirect(url_for("user_account", tab="password"))

        if current_user and action == "add_reservation":
            room_id = request.form.get("room_id", type=int)
            room = Room.query.get(room_id) if room_id else None
            room_title = room.title if room else request.form.get("room_title", "").strip()
            if room_title:
                db.session.add(UserReservation(
                    user_id=current_user.id,
                    room_id=room.id if room else None,
                    room_title=room_title,
                    status="Menunggu Konfirmasi",
                ))
                db.session.add(UserNotification(
                    user_id=current_user.id,
                    message=f"Reservasi kamar '{room_title}' berhasil diajukan.",
                ))
                db.session.commit()
                flash("Reservasi kamar berhasil disimpan.", "success")
            return redirect(url_for("user_account", tab="reservations"))

        if current_user and action == "add_survey":
            room_title = request.form.get("room_title", "").strip()
            survey_date = request.form.get("survey_date", "").strip()
            note = request.form.get("note", "").strip()
            if room_title and survey_date:
                db.session.add(UserSurvey(
                    user_id=current_user.id,
                    room_title=room_title,
                    survey_date=survey_date,
                    note=note,
                ))
                db.session.add(UserNotification(
                    user_id=current_user.id,
                    message=f"Jadwal survey '{room_title}' pada {survey_date} tersimpan.",
                ))
                db.session.commit()
                flash("Jadwal survey lokasi berhasil diajukan.", "success")
            return redirect(url_for("user_account", tab="survey"))

        if current_user and action == "toggle_favorite":
            room_id = request.form.get("room_id", type=int)
            room_title = request.form.get("room_title", "").strip()
            existing = UserFavorite.query.filter_by(user_id=current_user.id, room_id=room_id).first()
            if existing:
                db.session.delete(existing)
                flash("Kamar dihapus dari favorit.", "info")
            elif room_title:
                db.session.add(UserFavorite(
                    user_id=current_user.id,
                    room_id=room_id,
                    room_title=room_title,
                ))
                flash("Kamar ditambahkan ke favorit.", "success")
            db.session.commit()
            return redirect(url_for("user_account", tab="favorites"))

        if current_user and action == "send_chat":
            msg = request.form.get("message", "").strip()
            if msg:
                db.session.add(UserChatMessage(
                    user_id=current_user.id,
                    sender="Saya",
                    message=msg,
                ))
                db.session.commit()
            return redirect(url_for("user_account", tab="chat"))

        if current_user and action == "delete_account":
            target_user_id = current_user.id

            UserReservation.query.filter_by(user_id=target_user_id).delete(synchronize_session=False)
            UserSurvey.query.filter_by(user_id=target_user_id).delete(synchronize_session=False)
            UserFavorite.query.filter_by(user_id=target_user_id).delete(synchronize_session=False)
            UserChatMessage.query.filter_by(user_id=target_user_id).delete(synchronize_session=False)
            UserNotification.query.filter_by(user_id=target_user_id).delete(synchronize_session=False)

            db.session.delete(current_user)
            db.session.commit()

            session.pop("user_id", None)
            session.pop("user_username", None)

            flash("Akun Anda telah dihapus secara permanen.", "success")
            return redirect(url_for("index"))

    active_tab = request.args.get("tab", "overview")
    rooms = Room.query.order_by(Room.created_at.desc()).all()

    if current_user:
        reservations = UserReservation.query.filter_by(user_id=current_user.id).order_by(UserReservation.created_at.desc()).all()
        surveys = UserSurvey.query.filter_by(user_id=current_user.id).order_by(UserSurvey.created_at.desc()).all()
        favorites = UserFavorite.query.filter_by(user_id=current_user.id).order_by(UserFavorite.created_at.desc()).all()
        chats = UserChatMessage.query.filter_by(user_id=current_user.id).order_by(UserChatMessage.created_at.asc()).all()
        notifications = UserNotification.query.filter_by(user_id=current_user.id).order_by(UserNotification.created_at.desc()).all()
    else:
        reservations, surveys, favorites, chats, notifications = [], [], [], [], []

    return render_template(
        "user_account.html",
        current_user=current_user,
        active_tab=active_tab,
        rooms=rooms,
        reservations=reservations,
        surveys=surveys,
        favorites=favorites,
        chats=chats,
        notifications=notifications,
    )


@app.route("/logout")
def logout():
    session.clear()
    session["manual_logout"] = True
    flash("Anda sudah keluar.", "info")
    return redirect(url_for("user_login"))

@app.route("/notifikasi")
def notifications_page():
    is_adm = admin_required()
    user_id = session.get("user_id")

    tipe = (request.args.get("tipe") or "semua").lower()

    # === MODE ADMIN ===
    if is_adm:
        all_notifs = (
            db.session.query(UserNotification, User)
            .join(User, UserNotification.user_id == User.id)
            .order_by(UserNotification.created_at.desc(), UserNotification.id.desc())
            .all()
        )

        filtered_items = []
        for n, u in all_notifs:
            msg_text = n.message or ""
            if tipe in ("reservasi", "reminder", "info"):
                if tipe not in msg_text.lower():
                    continue
            filtered_items.append({
                "id": n.id,
                "message": f"[{u.username}] {msg_text}",
                "is_read": n.is_read,
                "created_at": n.created_at,
            })

        unread_count = UserNotification.query.filter_by(is_read=False).count()

        return render_template(
            "notifikasi.html",
            is_admin_view=True,
            notifications=filtered_items,
            unread_count=unread_count,
            active_filter=tipe,
        )

    # === MODE USER / TANPA LOGIN ===
    if user_id:
        query = UserNotification.query.filter_by(user_id=user_id)
        unread_count = UserNotification.query.filter_by(user_id=user_id, is_read=False).count()
    else:
        query = UserNotification.query
        unread_count = UserNotification.query.filter_by(is_read=False).count()

    if tipe in ("reservasi", "reminder", "info"):
        query = query.filter(UserNotification.message.ilike(f"%{tipe}%"))

    notifs = query.order_by(UserNotification.created_at.desc(), UserNotification.id.desc()).all()

    return render_template(
        "notifikasi.html",
        is_admin_view=False,
        notifications=notifs,
        unread_count=unread_count,
        active_filter=tipe,
    )

@app.route("/notifikasi/baca-semua", methods=["POST"])
def mark_all_notifications_read():
    is_adm = admin_required()
    user_id = session.get("user_id")

    if not is_adm and not user_id:
        return redirect(url_for("user_login"))

    if is_adm:
        UserNotification.query.filter_by(is_read=False).update({"is_read": True})
    else:
        UserNotification.query.filter_by(user_id=user_id, is_read=False).update({"is_read": True})

    db.session.commit()
    return redirect(url_for("notifications_page"))


@app.route("/admin")
def dashboard():
    if not admin_required():
        return redirect(url_for("login"))

    rooms = Room.query.order_by(Room.created_at.desc()).all()

    chat_rows = (
        db.session.query(UserChatMessage, User)
        .join(User, UserChatMessage.user_id == User.id)
        .order_by(UserChatMessage.created_at.desc(), UserChatMessage.id.desc())
        .all()
    )

    return render_template(
        "dashboard.html",
        rooms=rooms,
        total_rooms=Room.query.count(),
        chat_rows=chat_rows,
        total_chats=UserChatMessage.query.count(),
    )


@app.route("/admin/chat/balas", methods=["POST"])
def admin_reply_chat():
    if not admin_required():
        return redirect(url_for("login"))

    user_id = request.form.get("user_id", type=int)
    reply_text = (request.form.get("message") or "").strip()

    if user_id and reply_text:
        balasan = UserChatMessage(
            user_id=user_id,
            sender="Admin",
            message=reply_text,
        )
        db.session.add(balasan)
        db.session.commit()
        flash("Balasan chat berhasil dikirim.", "success")
    else:
        flash("Pilih pengguna dan isi pesan balasan terlebih dahulu.", "danger")

    return redirect(url_for("dashboard"))


@app.route("/admin/kamar/tambah", methods=["GET", "POST"])
def add_room():
    if not admin_required():
        return redirect(url_for("login"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        price = request.form.get("price", type=int)
        description = request.form.get("description", "").strip()
        facilities = request.form.get("facilities", "").strip()
        photos = [
         
            f for f in request.files.getlist("photos")
            if f and f.filename and allowed_file(f.filename)
        ]
        if not title or not price or price < 1 or not description:
            flash("Lengkapi nama, harga, dan deskripsi kamar.", "danger")
        elif not photos:
            flash("Pilih minimal 1 foto JPG, JPEG, PNG, atau WEBP.", "danger")
        else:
            saved_names = []
            for f in photos:
                filename = secure_filename(f.filename)
                unique_name = f"{os.urandom(8).hex()}_{filename}"
                f.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
                saved_names.append(unique_name)

            room = Room(
                title=title,
                price=price,
                description=description,
                facilities=facilities,
                image=saved_names[0],
            )
            db.session.add(room)
            db.session.flush()

            for fname in saved_names:
                db.session.add(RoomPhoto(room_id=room.id, filename=fname))

            db.session.commit()
            flash("Kamar berhasil ditambahkan.", "success")
            return redirect(url_for("dashboard"))
    return render_template("room_form.html", room=None)


@app.route("/admin/kamar/<int:room_id>/edit", methods=["GET", "POST"])
def edit_room(room_id):
    if not admin_required():
        return redirect(url_for("login"))
    room = Room.query.get_or_404(room_id)
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        price = request.form.get("price", type=int)
        description = request.form.get("description", "").strip()
        facilities = request.form.get("facilities", "").strip()
        location = request.form.get("location", "").strip() or None

        uploaded_files = [
            f for f in request.files.getlist("photos")
            if f and f.filename
        ]
        single_file = request.files.get("photo")
        if single_file and single_file.filename:
            uploaded_files.append(single_file)
        print("DEBUG FILES:", [f.filename for f in uploaded_files])
        if not title or not price or price < 1 or not description:
            flash("Lengkapi data kamar dengan benar.", "danger")
        elif any(not allowed_file(f.filename) for f in uploaded_files):
            flash("Format foto harus JPG, JPEG, PNG, atau WEBP.", "danger")
        else:
            room.title, room.price = title, price
            room.description, room.facilities = description, facilities
            room.location = location

            saved_names = []
            for f in uploaded_files:
                filename = secure_filename(f.filename)
                unique_name = f"{os.urandom(8).hex()}_{filename}"
                f.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
                saved_names.append(unique_name)

            if saved_names:
                old_path = os.path.join(app.config["UPLOAD_FOLDER"], room.image)
                if room.image and os.path.exists(old_path):
                    os.remove(old_path)
                room.image = saved_names[0]
                for fname in saved_names:
                    db.session.add(RoomPhoto(room_id=room.id, filename=fname))

            db.session.commit()
            flash("Data dan foto kamar berhasil diperbarui.", "success")
            return redirect(url_for("dashboard"))
    return render_template("room_form.html", room=room)


@app.route("/admin/kamar/<int:room_id>/hapus", methods=["POST"])
def delete_room(room_id):
    if not admin_required():
        return redirect(url_for("login"))
    room = Room.query.get_or_404(room_id)
    path = os.path.join(app.config["UPLOAD_FOLDER"], room.image)
    if os.path.exists(path):
        os.remove(path)
    db.session.delete(room)
    db.session.commit()
    flash("Kamar berhasil dihapus.", "success")
    return redirect(url_for("dashboard"))


@app.route("/chat", methods=["GET", "POST"])
def chat_page():
    is_adm = admin_required()
    user_id = session.get("user_id")

    if not is_adm and not user_id:
        guest_user = User.query.filter_by(username="tamu_pengunjung").first()
        if not guest_user:
            guest_user = User(
                username="tamu_pengunjung",
                password_hash=generate_password_hash(secrets.token_hex(16)),
            )
            db.session.add(guest_user)
            db.session.commit()
        session["user_id"] = guest_user.id
        session["is_guest_chat"] = True

    status_filter = (request.args.get("status") or "semua").lower()
    search_query = (request.args.get("q") or "").strip()
    selected_user_id = request.args.get("user_id", type=int)

    # === MODE ADMIN ===
    if is_adm:
        if request.method == "POST":
            target_uid = request.form.get("user_id", type=int)
            reply_msg = (request.form.get("message") or "").strip()
            if target_uid and reply_msg:
                db.session.add(UserChatMessage(
                    user_id=target_uid,
                    sender="Admin",
                    message=reply_msg,
                ))
                db.session.commit()
                flash("Balasan chat ke pengguna berhasil dikirim.", "success")
            return redirect(url_for("chat_page", user_id=target_uid, status=status_filter, q=search_query))

        users_with_chats = (
            db.session.query(User)
            .join(UserChatMessage, UserChatMessage.user_id == User.id)
            .distinct()
            .all()
        )

        threads = []
        for u in users_with_chats:
            u_msgs = (
                UserChatMessage.query.filter_by(user_id=u.id)
                .order_by(UserChatMessage.created_at.asc(), UserChatMessage.id.asc())
                .all()
            )
            last_msg = u_msgs[-1] if u_msgs else None
            is_unread = bool(last_msg and last_msg.sender != "Admin")

            display_label = (u.full_name or u.username or f"User #{u.id}").strip()
            if search_query and search_query.lower() not in display_label.lower() and search_query.lower() not in (u.username or "").lower():
                continue

            if status_filter == "belum" and not is_unread:
                continue
            if status_filter == "sudah" and is_unread:
                continue

            threads.append({
                "user": u,
                "label": display_label,
                "messages": u_msgs,
                "last_msg": last_msg,
                "is_unread": is_unread,
            })

        threads.sort(
            key=lambda t: (
                t["last_msg"].created_at if t["last_msg"] and t["last_msg"].created_at else datetime.min,
                t["last_msg"].id if t["last_msg"] else 0,
            ),
            reverse=True,
        )

        active_thread = None
        if threads:
            if selected_user_id:
                active_thread = next((t for t in threads if t["user"].id == selected_user_id), threads[0])
            else:
                active_thread = threads[0]

        return render_template(
            "chat.html",
            is_admin_view=True,
            threads=threads,
            active_thread=active_thread,
            chats=active_thread["messages"] if active_thread else [],
            active_status=status_filter,
            search_query=search_query,
            show_admin_thread=bool(threads),
            has_unread_admin=any(t["is_unread"] for t in threads),
        )

    # === MODE USER ===
    if request.method == "POST":
        msg = (request.form.get("message") or "").strip()
        if msg:
            db.session.add(UserChatMessage(
                user_id=user_id,
                sender="Saya",
                message=msg,
            ))
            db.session.commit()
        return redirect(url_for("chat_page"))

    chats = (
        UserChatMessage.query.filter_by(user_id=user_id)
        .order_by(UserChatMessage.created_at.asc(), UserChatMessage.id.asc())
        .all()
    )

    has_unread_admin = bool(chats and chats[-1].sender != "Saya")
    matches_search = (
        not search_query
        or search_query.lower() in "admin kost gen z"
        or search_query.lower() in "pengelola"
    )

    if not matches_search:
        show_admin_thread = False
    elif status_filter == "belum":
        show_admin_thread = has_unread_admin
    elif status_filter == "sudah":
        show_admin_thread = not has_unread_admin
    else:
        show_admin_thread = True

    return render_template(
        "chat.html",
        is_admin_view=False,
        threads=[],
        active_thread=None,
        chats=chats,
        active_status=status_filter,
        search_query=search_query,
        show_admin_thread=show_admin_thread,
        has_unread_admin=has_unread_admin,
    )


with app.app_context():
    db.create_all()
@app.route("/api/chat-ai", methods=["POST"])
def chat_ai():
    data = request.get_json(silent=True) or {}
    pertanyaan = (data.get("pesan") or "").strip()
    room_id = data.get("room_id")

    if not pertanyaan:
        return jsonify({"balasan": "Silakan tulis pertanyaan kamu terlebih dahulu ya."}), 400

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return jsonify({"balasan": "Asisten AI belum aktif. Silakan lanjutkan ke WhatsApp admin."}), 500

    konteks_kamar = ""
    if room_id:
        room = Room.query.get(room_id)
        if room:
            harga = f"Rp {room.price:,.0f}".replace(",", ".") if room.price else "Hubungi admin"
            konteks_kamar = (
                f"Kamar yang sedang dilihat tamu: {room.title}, "
                f"Lokasi: {room.location or 'Kost Gen Z'}, "
                f"Harga: {harga}/bulan, "
                f"Deskripsi/Fasilitas: {room.description or '-'}"
            )

    daftar_kamar = Room.query.limit(10).all()
    ringkasan_semua = "\n".join(
        f"- {r.title} ({r.location or 'Kost Gen Z'}): Rp {(r.price or 0):,.0f}/bulan".replace(",", ".")
        for r in daftar_kamar
    )

    instruksi = (
        "Kamu adalah asisten AI customer service untuk Kost Penginapan Gen Z. "
        "Jawab pertanyaan calon penghuni dengan ramah, singkat, jelas, dan sopan dalam Bahasa Indonesia. "
        "Gunakan informasi kamar di bawah ini untuk menjawab. Jika tamu menanyakan hal khusus di luar data "
        "(seperti negosiasi harga, jadwal survei mendadak, atau konfirmasi pembayaran), arahkan mereka "
        "mengisi form dan klik tombol 'Lanjutkan ke WhatsApp' untuk terhubung langsung dengan admin.\n\n"
        f"{konteks_kamar}\n\nDaftar kamar di Kost Gen Z:\n{ringkasan_semua}"
    )

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
          model="gemini-3.5-flash-lite",
            contents=f"{instruksi}\n\nPertanyaan tamu: {pertanyaan}",
        )
        balasan = (response.text or "").strip() or "Maaf, saya belum bisa membalas saat ini."
        return jsonify({"balasan": balasan})
    except Exception as e:
        print("Error Gemini AI:", e)
        return jsonify({"balasan": "Maaf, asisten AI sedang sibuk. Silakan klik Lanjutkan ke WhatsApp admin ya."}), 500
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)