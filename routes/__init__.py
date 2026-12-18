from flask import Blueprint, jsonify

system_routes = Blueprint("system_routes", __name__)

@system_routes.get("/status")
def status():
    """Endpoint sederhana untuk memeriksa apakah aplikasi sedang berjalan."""
    return jsonify({"application": "Kost Penginapan Gen Z", "status": "online"})
