import os
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from models import db, Admin, Room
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
app.register_blueprint(system_routes)

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def admin_required():
    return session.get("admin_id") is not None

@app.context_processor
def inject_admin():
    return {"logged_in": admin_required()}

@app.route("/")
def index():
    rooms = Room.query.order_by(Room.created_at.desc()).all()
    return render_template("index.html", rooms=rooms)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = Admin.query.filter_by(username=username).first()
        if admin and check_password_hash(admin.password_hash, password):
            session["admin_id"] = admin.id
            session["admin_username"] = admin.username
            flash("Berhasil masuk ke dashboard.", "success")
            return redirect(url_for("dashboard"))
        flash("Username atau password salah.", "danger")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    # Pendaftaran admin pertama hanya tersedia bila belum ada admin.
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

@app.route("/logout")
def logout():
    session.clear()
    flash("Anda sudah keluar.", "info")
    return redirect(url_for("index"))

@app.route("/admin")
def dashboard():
    if not admin_required():
        return redirect(url_for("login"))
    rooms = Room.query.order_by(Room.created_at.desc()).all()
    return render_template("dashboard.html", rooms=rooms, total_rooms=Room.query.count())

@app.route("/admin/kamar/tambah", methods=["GET", "POST"])
def add_room():
    if not admin_required():
        return redirect(url_for("login"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        price = request.form.get("price", type=int)
        description = request.form.get("description", "").strip()
        facilities = request.form.get("facilities", "").strip()
        file = request.files.get("photo")
        if not title or not price or price < 1 or not description:
            flash("Lengkapi nama, harga, dan deskripsi kamar dengan benar.", "danger")
        elif not file or not file.filename or not allowed_file(file.filename):
            flash("Pilih foto JPG, JPEG, PNG, atau WEBP.", "danger")
        else:
            filename = secure_filename(file.filename)
            unique_name = f"{os.urandom(8).hex()}_{filename}"
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
            room = Room(title=title, price=price, description=description,
                        facilities=facilities, image=unique_name)
            db.session.add(room)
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
        file = request.files.get("photo")
        if not title or not price or price < 1 or not description:
            flash("Lengkapi data kamar dengan benar.", "danger")
        else:
            room.title, room.price = title, price
            room.description, room.facilities = description, facilities
            if file and file.filename:
                if not allowed_file(file.filename):
                    flash("Format foto tidak didukung.", "danger")
                    return render_template("room_form.html", room=room)
                old_path = os.path.join(app.config["UPLOAD_FOLDER"], room.image)
                if os.path.exists(old_path):
                    os.remove(old_path)
                filename = secure_filename(file.filename)
                unique_name = f"{os.urandom(8).hex()}_{filename}"
                file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
                room.image = unique_name
            db.session.commit()
            flash("Data kamar berhasil diperbarui.", "success")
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

with app.app_context():
    db.create_all()

if __name__ == "__main__":
    # Untuk pengembangan lokal. Hosting akan menjalankan aplikasi melalui Gunicorn.
    app.run(debug=True)
