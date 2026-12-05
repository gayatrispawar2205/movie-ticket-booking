"""Unit + API tests.  Run:  python -m pytest -q"""
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app import create_app  # noqa: E402
from backend.booking import BookingService, SeatsUnavailable, BookingError  # noqa: E402
from backend.recommender import SeatRecommender  # noqa: E402
from backend.store import JSONStore  # noqa: E402
from backend.theater import candidate_blocks, price_of  # noqa: E402

MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "seat_recommender.joblib")


@pytest.fixture
def service(tmp_path):
    return BookingService(JSONStore(str(tmp_path / "db.json")), SeatRecommender(MODEL))


@pytest.fixture
def client(tmp_path):
    app = create_app(str(tmp_path / "db.json"), MODEL)
    return app.test_client()


# ---------- theatre layout ----------
def test_blocks_never_cross_aisle_or_booked_seats():
    booked = {"A2", "D7"}
    for block in candidate_blocks(booked, 3):
        nums = [int(s[1:]) for s in block]
        assert len({s[0] for s in block}) == 1
        assert nums == list(range(nums[0], nums[0] + 3))
        assert not ({4, 5} <= set(nums) or {10, 11} <= set(nums))  # crosses an aisle
        assert not booked & set(block)


def test_prices_by_zone():
    assert price_of("A1") == 150 and price_of("E5") == 220 and price_of("J14") == 280


# ---------- booking service ----------
def test_book_and_double_book_rejected(service):
    b = service.book("s1", "Gayatri", ["E7", "E8"])
    assert b["total_price"] == 440
    with pytest.raises(SeatsUnavailable):
        service.book("s1", "Someone", ["E8", "E9"])
    # all-or-nothing: E9 must still be free
    assert "E9" not in service.booked_seats("s1")


def test_cancel_frees_seats(service):
    b = service.book("s1", "Gayatri", ["C3"])
    service.cancel(b["id"])
    assert "C3" not in service.booked_seats("s1")
    service.book("s1", "Other", ["C3"])  # can be rebooked


@pytest.mark.parametrize("user,seats", [("", ["A1"]), ("X", []), ("X", ["Z1"]), ("X", ["A1", "A1"]),
                                        ("X", ["A1", "A2", "A3", "A4", "A5", "A6", "A7"])])
def test_validation(service, user, seats):
    with pytest.raises(BookingError):
        service.book("s1", user, seats)


def test_concurrent_bookings_never_double_book(service):
    results = []

    def grab(i):
        try:
            service.book("s2", f"u{i}", ["F6", "F7"])
            results.append("ok")
        except SeatsUnavailable:
            results.append("taken")

    threads = [threading.Thread(target=grab, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1 and results.count("taken") == 49


def test_auto_book_respects_preferences(service):
    b = service.auto_book("s3", "Gayatri", {"group_size": 4, "zone": "back", "max_price": 280})
    rows = {s[0] for s in b["seats"]}
    assert len(b["seats"]) == 4 and len(rows) == 1 and rows <= set("HIJ")


# ---------- recommender ----------
def test_recommendations_valid_and_within_budget(service):
    rec = service.recommender.recommend(set(), {"group_size": 2, "zone": "any", "max_price": 150}, top_k=5)
    assert len(rec) == 5
    for r in rec:
        assert all(price_of(s) <= 150 for s in r["seats"])


def test_recommendation_prefers_requested_zone(service):
    rec = service.recommender.recommend(set(), {"group_size": 2, "zone": "middle", "prefer_center": True}, top_k=3)
    assert all(r["seats"][0][0] in "DEFG" for r in rec)


def test_model_loaded():
    assert SeatRecommender(MODEL).mode.startswith("ml"), "Run: python -m ml.train_recommender"


# ---------- API ----------
def test_api_flow(client):
    assert client.get("/api/health").json["status"] == "ok"
    shows = client.get("/api/movies").json[0]["shows"]
    sid = shows[0]["id"]
    recs = client.post(f"/api/shows/{sid}/recommend", json={"group_size": 3}).json["recommendations"]
    seats = recs[0]["seats"]
    r = client.post("/api/bookings", json={"show_id": sid, "user": "Gayatri", "seats": seats,
                                           "source": "recommended", "recommendation_rank": 1})
    assert r.status_code == 201
    assert client.post("/api/bookings", json={"show_id": sid, "user": "B", "seats": seats}).status_code == 409
    assert set(seats) <= set(client.get(f"/api/shows/{sid}/seats").json["booked"])
    bid = r.json["booking"]["id"]
    assert client.delete(f"/api/bookings/{bid}").status_code == 200
    a = client.get("/api/analytics").json
    assert a["summary"]["cancelled"] == 1
    assert client.get("/api/shows/nope/seats").status_code == 404
    assert client.get("/").status_code == 200 and client.get("/dashboard").status_code == 200
