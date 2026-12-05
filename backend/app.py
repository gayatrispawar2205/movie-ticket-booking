"""Flask REST API + web pages for the AI Movie Ticket Booking System.

Run from the project root:
    python -m backend.app
"""
import os
import sys

# Allow "python backend/app.py" as well as "python -m backend.app"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, jsonify, render_template, request  # noqa: E402

from backend import analytics  # noqa: E402
from backend.booking import BookingService, BookingError, SeatsUnavailable  # noqa: E402
from backend.config import BASE_DIR, DATA_FILE, MODEL_FILE  # noqa: E402
from backend.recommender import SeatRecommender  # noqa: E402
from backend.store import JSONStore  # noqa: E402
from backend.theater import layout  # noqa: E402


def create_app(data_file: str = DATA_FILE, model_file: str = MODEL_FILE) -> Flask:
    app = Flask(
        __name__,
        template_folder=os.path.join(BASE_DIR, "frontend", "templates"),
        static_folder=os.path.join(BASE_DIR, "frontend", "static"),
    )
    store = JSONStore(data_file)
    recommender = SeatRecommender(model_file)
    service = BookingService(store, recommender)
    app.config["service"] = service

    # ---------------- pages ----------------
    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/dashboard")
    def dashboard():
        return render_template("dashboard.html")

    # ---------------- API ----------------
    @app.errorhandler(BookingError)
    def handle_booking_error(e):
        body = {"status": "failed", "message": str(e)}
        if isinstance(e, SeatsUnavailable):
            body["taken"] = e.taken
        return jsonify(body), e.status

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "recommender": recommender.mode})

    @app.get("/api/movies")
    def movies():
        data = store.data
        out = []
        for m in data["movies"]:
            shows = [s for s in data["shows"] if s["movie_id"] == m["id"]]
            out.append({**m, "shows": shows})
        return jsonify(out)

    @app.get("/api/shows/<show_id>/seats")
    def seats(show_id):
        booked = sorted(service.booked_seats(show_id))
        return jsonify({"show": service.get_show(show_id), "layout": layout(), "booked": booked})

    @app.post("/api/shows/<show_id>/recommend")
    def recommend(show_id):
        prefs = request.get_json(silent=True) or {}
        booked = service.booked_seats(show_id)
        top_k = min(int(prefs.pop("top_k", 5) or 5), 10)
        recs = recommender.recommend(booked, prefs, top_k=top_k)
        return jsonify({"model": recommender.mode, "recommendations": recs})

    @app.post("/api/bookings")
    def create_booking():
        body = request.get_json(silent=True) or {}
        source = body.get("source", "manual")
        if source not in ("manual", "recommended"):
            source = "manual"
        booking = service.book(
            body.get("show_id", ""), body.get("user"), body.get("seats"),
            preferences=body.get("preferences"), source=source,
            rec_rank=body.get("recommendation_rank"),
        )
        return jsonify({"status": "success", "booking": booking}), 201

    @app.post("/api/bookings/auto")
    def auto_booking():
        body = request.get_json(silent=True) or {}
        booking = service.auto_book(body.get("show_id", ""), body.get("user"), body.get("preferences") or {})
        return jsonify({"status": "success", "booking": booking}), 201

    @app.get("/api/bookings")
    def list_bookings():
        return jsonify(service.list_bookings(request.args.get("user")))

    @app.delete("/api/bookings/<booking_id>")
    def cancel_booking(booking_id):
        return jsonify({"status": "success", "booking": service.cancel(booking_id)})

    @app.get("/api/analytics")
    def get_analytics():
        with store.lock:
            return jsonify(analytics.compute(store.data))

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    create_app().run(host="127.0.0.1", port=port, debug=False, threaded=True)
