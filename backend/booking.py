"""Booking service: manual booking, automatic (AI) allocation and cancellation."""
from datetime import datetime, timezone

from backend.config import MAX_GROUP_SIZE
from backend.features import normalize_prefs
from backend.theater import parse_seat, price_of


class BookingError(Exception):
    status = 400


class NotFound(BookingError):
    status = 404


class SeatsUnavailable(BookingError):
    status = 409

    def __init__(self, taken):
        super().__init__(f"Seats already booked: {', '.join(taken)}")
        self.taken = taken


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class BookingService:
    def __init__(self, store, recommender):
        self.store = store
        self.recommender = recommender

    # ---------- reads ----------
    def get_show(self, show_id):
        for s in self.store.data["shows"]:
            if s["id"] == show_id:
                return s
        raise NotFound(f"Show {show_id} not found")

    def booked_seats(self, show_id) -> set:
        self.get_show(show_id)
        with self.store.lock:
            return set(self.store.seat_index.get(show_id, {}))

    def list_bookings(self, user=None):
        with self.store.lock:
            items = list(self.store.data["bookings"])
        if user:
            items = [b for b in items if b["user"].lower() == user.lower()]
        return items

    # ---------- validation ----------
    @staticmethod
    def _validate(user, seats):
        if not isinstance(user, str) or not user.strip():
            raise BookingError("Please enter your name")
        if len(user.strip()) > 50:
            raise BookingError("Name is too long (max 50 characters)")
        if not isinstance(seats, list) or not seats:
            raise BookingError("Select at least one seat")
        if len(seats) > MAX_GROUP_SIZE:
            raise BookingError(f"You can book at most {MAX_GROUP_SIZE} seats at once")
        try:
            clean = [f"{r}{n}" for r, n in (parse_seat(s) for s in seats)]
        except ValueError as e:
            raise BookingError(str(e))
        if len(set(clean)) != len(clean):
            raise BookingError("Duplicate seats in request")
        return user.strip(), clean

    # ---------- writes ----------
    def book(self, show_id, user, seats, preferences=None, source="manual", rec_rank=None):
        """Book exact seats. All-or-nothing: if any seat is taken, nothing is booked."""
        user, seats = self._validate(user, seats)
        self.get_show(show_id)
        with self.store.lock:
            return self._book_locked(show_id, user, seats, preferences, source, rec_rank)

    def _book_locked(self, show_id, user, seats, preferences, source, rec_rank):
        index = self.store.seat_index.setdefault(show_id, {})
        taken = [s for s in seats if s in index]
        if taken:
            raise SeatsUnavailable(taken)
        data = self.store.data
        booking = {
            "id": f"BK{data['next_booking_no']:05d}",
            "show_id": show_id,
            "user": user,
            "seats": seats,
            "total_price": sum(price_of(s) for s in seats),
            "status": "confirmed",
            "source": source,                    # manual | recommended | auto
            "recommendation_rank": rec_rank,     # which suggestion the user picked
            "preferences": normalize_prefs(preferences) if preferences else None,
            "created_at": _now(),
        }
        data["next_booking_no"] += 1
        data["bookings"].append(booking)
        for s in seats:
            index[s] = booking["id"]
        self.store.save()
        return booking

    def auto_book(self, show_id, user, preferences):
        """AI allocation: pick the best block for the preferences and book it in
        one locked step, so the chosen seats can't be taken in between."""
        prefs = normalize_prefs(preferences)
        if not isinstance(user, str) or not user.strip():
            raise BookingError("Please enter your name")
        self.get_show(show_id)
        with self.store.lock:
            booked = set(self.store.seat_index.get(show_id, {}))
            recs = self.recommender.recommend(booked, prefs, top_k=1)
            if not recs:
                raise SeatsUnavailable([f"no {prefs['group_size']} seats together left"])
            return self._book_locked(show_id, user.strip()[:50], recs[0]["seats"], prefs, "auto", 1)

    def cancel(self, booking_id):
        with self.store.lock:
            for b in self.store.data["bookings"]:
                if b["id"] == booking_id:
                    if b["status"] != "confirmed":
                        raise BookingError("Booking is already cancelled")
                    b["status"] = "cancelled"
                    b["cancelled_at"] = _now()
                    index = self.store.seat_index.get(b["show_id"], {})
                    for s in b["seats"]:
                        index.pop(s, None)
                    self.store.save()
                    return b
        raise NotFound(f"Booking {booking_id} not found")

