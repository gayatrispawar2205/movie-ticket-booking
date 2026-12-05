"""Reservation-pattern analytics shown on the /dashboard page."""
from collections import Counter
from datetime import datetime

from backend.config import ROWS, SEATS_PER_ROW
from backend.theater import parse_seat, zone_of, is_aisle

TOTAL_SEATS = len(ROWS) * SEATS_PER_ROW


def compute(data: dict) -> dict:
    movies = {m["id"]: m for m in data["movies"]}
    shows = {s["id"]: s for s in data["shows"]}
    bookings = data["bookings"]
    confirmed = [b for b in bookings if b["status"] == "confirmed"]

    # Occupancy & revenue per show
    per_show = {sid: {"seats": 0, "revenue": 0} for sid in shows}
    for b in confirmed:
        per_show[b["show_id"]]["seats"] += len(b["seats"])
        per_show[b["show_id"]]["revenue"] += b["total_price"]
    occupancy = []
    for sid, s in shows.items():
        occupancy.append({
            "show_id": sid,
            "label": f"{movies[s['movie_id']]['title']} {s['time']}",
            "seats_booked": per_show[sid]["seats"],
            "occupancy_pct": round(100 * per_show[sid]["seats"] / TOTAL_SEATS, 1),
            "revenue": per_show[sid]["revenue"],
        })

    # Seat-level patterns
    row_counts = Counter()
    zone_counts = Counter()
    aisle = 0
    heat = {r: [0] * SEATS_PER_ROW for r in ROWS}
    seats_sold = 0
    for b in confirmed:
        for s in b["seats"]:
            row, num = parse_seat(s)
            row_counts[row] += 1
            zone_counts[zone_of(row)] += 1
            heat[row][num - 1] += 1
            aisle += is_aisle(num)
            seats_sold += 1

    group_sizes = Counter(len(b["seats"]) for b in confirmed)
    sources = Counter(b.get("source", "manual") for b in confirmed)
    ranks = Counter(b["recommendation_rank"] for b in confirmed
                    if b.get("source") == "recommended" and b.get("recommendation_rank"))

    hours = Counter()
    for b in confirmed:
        try:
            hours[datetime.fromisoformat(b["created_at"]).hour] += 1
        except (KeyError, ValueError):
            pass

    rec_bookings = sources.get("recommended", 0) + sources.get("auto", 0)
    return {
        "summary": {
            "bookings": len(confirmed),
            "cancelled": sum(1 for b in bookings if b["status"] == "cancelled"),
            "seats_sold": seats_sold,
            "revenue": sum(b["total_price"] for b in confirmed),
            "avg_group_size": round(seats_sold / len(confirmed), 2) if confirmed else 0,
            "overall_occupancy_pct": round(100 * seats_sold / (TOTAL_SEATS * len(shows)), 1) if shows else 0,
            "ai_assisted_pct": round(100 * rec_bookings / len(confirmed), 1) if confirmed else 0,
            "aisle_seat_pct": round(100 * aisle / seats_sold, 1) if seats_sold else 0,
        },
        "occupancy_by_show": occupancy,
        "bookings_by_row": {r: row_counts.get(r, 0) for r in ROWS},
        "bookings_by_zone": dict(zone_counts),
        "group_sizes": {str(k): v for k, v in sorted(group_sizes.items())},
        "booking_sources": dict(sources),
        "recommendation_rank_picked": {str(k): v for k, v in sorted(ranks.items())},
        "bookings_by_hour_utc": {str(h): hours.get(h, 0) for h in range(24)},
        "seat_heatmap": heat,
    }
