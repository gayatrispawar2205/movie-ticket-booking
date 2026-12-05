"""Fill the app with realistic demo bookings so the dashboard has data.

    python -m scripts.demo_data            # ~250 bookings
    python -m scripts.demo_data --reset    # wipe all bookings first

Stop the web server before running this (it writes the data file directly).
Simulated customers (ml/simulate_customers.py) decide which seats to take,
using the same hidden-taste model the recommender was trained on.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

from backend.booking import BookingService  # noqa: E402
from backend.config import DATA_FILE  # noqa: E402
from backend.features import request_matrix  # noqa: E402
from backend.recommender import SeatRecommender, apply_budget_rule  # noqa: E402
from backend.store import JSONStore  # noqa: E402
from backend.theater import candidate_blocks  # noqa: E402
from ml.simulate_customers import random_customer, utility  # noqa: E402

NAMES = ["Aarav", "Diya", "Ishaan", "Meera", "Kabir", "Ananya", "Rohan", "Sneha", "Vihaan", "Priya",
         "Arjun", "Kavya", "Aditya", "Riya", "Siddharth", "Neha", "Yash", "Pooja", "Omkar", "Tanvi"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=250)
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    store = JSONStore(DATA_FILE)
    if args.reset:
        store.reset()
    service = BookingService(store, SeatRecommender())
    rng = np.random.default_rng(args.seed)
    shows = [s["id"] for s in store.data["shows"]]
    # Evening shows are more popular
    weights = np.array([2.0 if s["time"] >= "18:00" else 1.0 for s in store.data["shows"]])
    weights /= weights.sum()

    made = 0
    for i in range(args.n):
        show = str(rng.choice(shows, p=weights))
        prefs, hidden = random_customer(rng)
        user = f"{NAMES[i % len(NAMES)]}{i}"
        booked = service.booked_seats(show)
        mode = rng.random()
        try:
            if mode < 0.25:
                service.auto_book(show, user, prefs)
            else:
                recs = service.recommender.recommend(booked, prefs, top_k=5)
                blocks = apply_budget_rule(candidate_blocks(booked, prefs["group_size"]), prefs)
                if not blocks:
                    continue
                # Customer looks at the hall and picks by their own taste
                choice = blocks[int(np.argmax(utility(request_matrix(blocks, prefs, booked), hidden, rng)))]
                rank = next((r["rank"] for r in recs if r["seats"] == choice), None)
                service.book(show, user, choice, prefs, source="recommended" if rank else "manual", rec_rank=rank)
            made += 1
        except Exception:
            continue
    # A few cancellations for realism
    for b in list(store.data["bookings"])[::25]:
        if b["status"] == "confirmed":
            service.cancel(b["id"])
    print(f"Created {made} demo bookings in {DATA_FILE}")


if __name__ == "__main__":
    main()
