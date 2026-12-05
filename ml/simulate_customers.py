"""Customer behaviour simulator.

There is no public dataset of real cinema seat choices, so we simulate
customers. Each simulated customer has:
  * the preferences they *tell* us (zone, aisle, centre, budget, group size), and
  * hidden personal tastes we never see (exact favourite row, how much they
    care about each thing, price sensitivity, random mood).

The customer looks at every free block and picks the one with the highest
personal "utility". The recommender only sees the stated preferences, so
it has to learn how people really choose - it can't simply read the answer.
"""
import numpy as np

from backend.config import ROWS, SEATS_PER_ROW, ZONE_IDEAL_ROW
from backend.features import FEATURE_NAMES, normalize_prefs, request_matrix
from backend.theater import all_seats, candidate_blocks

F = {name: i for i, name in enumerate(FEATURE_NAMES)}


def random_customer(rng: np.random.Generator):
    group = int(rng.choice([1, 2, 2, 2, 3, 4, 4, 5, 6]))
    zone = str(rng.choice(["front", "middle", "middle", "back", "back", "any"]))
    stated = normalize_prefs({
        "group_size": group,
        "zone": zone,
        "prefer_aisle": bool(rng.random() < 0.3),
        "prefer_center": bool(rng.random() < 0.5),
        "max_price": int(rng.choice([150, 220, 280, 0, 0])) or None,
    })
    base_row = ZONE_IDEAL_ROW[zone] if zone != "any" else ZONE_IDEAL_ROW["middle"]
    hidden = {
        "ideal_row": float(np.clip(rng.normal(base_row, 1.0), 0, len(ROWS) - 1)),
        "w_row": rng.uniform(0.6, 1.4),
        "w_center": rng.uniform(1.5, 3.0) if stated["prefer_center"] else rng.uniform(0.3, 1.2),
        "w_aisle": rng.uniform(0.8, 1.8) if stated["prefer_aisle"] else rng.uniform(-0.4, 0.2),
        "w_price": rng.uniform(0.0, 0.012),
        "w_neighbors": rng.uniform(0.1, 0.6),
        "noise": 0.35,
    }
    return stated, hidden


def utility(feats: np.ndarray, hidden: dict, rng: np.random.Generator) -> np.ndarray:
    row_idx = feats[:, F["row_pos"]] * (len(ROWS) - 1)
    u = (
        -hidden["w_row"] * np.abs(row_idx - hidden["ideal_row"])
        - hidden["w_center"] * feats[:, F["center_offset"]]
        + hidden["w_aisle"] * feats[:, F["is_aisle"]]
        - hidden["w_price"] * feats[:, F["price"]]
        - 6.0 * feats[:, F["over_budget"]]
        - hidden["w_neighbors"] * feats[:, F["neighbors_booked"]]
    )
    return u + rng.gumbel(0, hidden["noise"], size=len(u))


def random_occupancy(rng: np.random.Generator) -> set:
    """Pre-book a random share (10-75%) of the hall, clustered toward good seats."""
    seats = all_seats()
    share = rng.uniform(0.10, 0.75)
    weights = []
    for s in seats:
        r = ROWS.index(s[0])
        n = int(s[1:])
        weights.append(np.exp(-abs(r - 5.5) / 3) * np.exp(-abs(n - (SEATS_PER_ROW + 1) / 2) / 6))
    weights = np.array(weights) / sum(weights)
    k = int(share * len(seats))
    return set(rng.choice(seats, size=k, replace=False, p=weights))


def generate(n_requests: int, seed: int = 42):
    """Return a list of booking situations with all candidate blocks,
    their features, and which block the customer actually picked."""
    rng = np.random.default_rng(seed)
    situations = []
    while len(situations) < n_requests:
        booked = random_occupancy(rng)
        stated, hidden = random_customer(rng)
        blocks = candidate_blocks(booked, stated["group_size"])
        if len(blocks) < 3:
            continue
        X = request_matrix(blocks, stated, booked)
        chosen = int(np.argmax(utility(X, hidden, rng)))
        situations.append({"prefs": stated, "booked": booked, "blocks": blocks, "X": X, "chosen": chosen})
    return situations
