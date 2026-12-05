"""Feature engineering shared by model training (ml/) and live recommendations (backend/).

Each (booking request, candidate seat block) pair becomes one feature row.
The model learns which candidate block a customer is most likely to pick.
"""
from backend.config import ROWS, SEATS_PER_ROW, ZONE_IDEAL_ROW, ZONES
from backend.theater import parse_seat, row_index, is_aisle, section_of, price_of

BASE_FEATURES = [
    "group_size",
    "row_pos",            # 0 = front row, 1 = last row
    "zone_distance",      # rows away from the preferred zone (0 = inside it)
    "zone_any",           # customer has no zone preference
    "center_offset",      # 0 = dead centre, 1 = far edge
    "prefer_center",
    "is_aisle",
    "prefer_aisle",
    "price",
    "over_budget",
    "budget_slack",       # share of budget left after paying for one seat
    "neighbors_booked",   # booked seats directly beside the block
    "row_fill",           # share of the row already booked
    "middle_section",
    "aisle_x_pref",       # interaction: aisle seat AND customer wants aisle
    "center_x_pref",      # interaction: centre offset AND customer wants centre
    "ideal_row_distance", # rows away from the middle of the preferred zone
]

# Relative features compare a block with the other free blocks in the same
# request (e.g. "is this the most central block still available?").
RELATIVE_FEATURES = [
    "rel_ideal_row_distance",
    "rel_center_offset",
    "rel_neighbors_booked",
    "rel_price",
]
FEATURE_NAMES = BASE_FEATURES + RELATIVE_FEATURES

CENTER = (SEATS_PER_ROW + 1) / 2  # 7.5


def normalize_prefs(prefs: dict) -> dict:
    """Validate/normalise a preference dict coming from the API or simulator."""
    prefs = prefs or {}
    zone = prefs.get("zone", "any")
    if zone not in ("front", "middle", "back", "any"):
        zone = "any"
    try:
        group = int(prefs.get("group_size", 1))
    except (TypeError, ValueError):
        group = 1
    max_price = prefs.get("max_price")
    try:
        max_price = int(max_price) if max_price not in (None, "", 0) else None
    except (TypeError, ValueError):
        max_price = None
    return {
        "group_size": max(1, min(group, 6)),
        "zone": zone,
        "prefer_aisle": bool(prefs.get("prefer_aisle", False)),
        "prefer_center": bool(prefs.get("prefer_center", False)),
        "max_price": max_price,
    }


def _zone_distance(r_idx: int, zone: str) -> float:
    if zone == "any":
        return 0.0
    rows = [row_index(r) for r in ZONES[zone]]
    if min(rows) <= r_idx <= max(rows):
        return 0.0
    return float(min(abs(r_idx - min(rows)), abs(r_idx - max(rows))))


def block_features(block, prefs: dict, booked: set) -> list:
    """Base feature vector (ordered as BASE_FEATURES) for one candidate block."""
    rows_nums = [parse_seat(s) for s in block]
    row = rows_nums[0][0]
    nums = [n for _, n in rows_nums]
    r_idx = row_index(row)
    lo, hi = min(nums), max(nums)

    block_center = (lo + hi) / 2
    center_offset = abs(block_center - CENTER) / (CENTER - 1)
    aisle = 1.0 if (is_aisle(lo) or is_aisle(hi)) else 0.0
    price = price_of(block[0])
    max_price = prefs["max_price"]
    over = 1.0 if (max_price is not None and price > max_price) else 0.0
    slack = ((max_price - price) / max_price) if max_price else 0.0

    neighbors = 0
    for n in (lo - 1, hi + 1):
        if 1 <= n <= SEATS_PER_ROW and f"{row}{n}" in booked:
            neighbors += 1
    row_fill = sum(1 for n in range(1, SEATS_PER_ROW + 1) if f"{row}{n}" in booked) / SEATS_PER_ROW

    return [
        prefs["group_size"],
        r_idx / (len(ROWS) - 1),
        _zone_distance(r_idx, prefs["zone"]),
        1.0 if prefs["zone"] == "any" else 0.0,
        center_offset,
        1.0 if prefs["prefer_center"] else 0.0,
        aisle,
        1.0 if prefs["prefer_aisle"] else 0.0,
        float(price),
        over,
        slack,
        float(neighbors),
        row_fill,
        1.0 if section_of(lo) == 1 else 0.0,
        aisle * (1.0 if prefs["prefer_aisle"] else 0.0),
        center_offset * (1.0 if prefs["prefer_center"] else 0.0),
        abs(r_idx - ZONE_IDEAL_ROW[prefs["zone"] if prefs["zone"] != "any" else "middle"]),
    ]


def request_matrix(blocks, prefs: dict, booked: set):
    """Full feature matrix (FEATURE_NAMES) for all candidate blocks of one request."""
    import numpy as np
    base = np.array([block_features(b, prefs, booked) for b in blocks], dtype=float)
    idx = {n: i for i, n in enumerate(BASE_FEATURES)}
    rel = np.column_stack([
        base[:, idx["ideal_row_distance"]] - base[:, idx["ideal_row_distance"]].min(),
        base[:, idx["center_offset"]] - base[:, idx["center_offset"]].min(),
        base[:, idx["neighbors_booked"]] - base[:, idx["neighbors_booked"]].min(),
        base[:, idx["price"]] - base[:, idx["price"]].min(),
    ])
    return np.hstack([base, rel])


def rule_based_score(block, prefs: dict, booked: set) -> float:
    """Hand-written heuristic: used as the baseline in evaluation and as a
    fallback when no trained model file is available."""
    f = dict(zip(BASE_FEATURES, block_features(block, prefs, booked)))
    score = 0.0
    score -= 1.0 * f["zone_distance"]
    if prefs["zone"] == "any":
        ideal = ZONE_IDEAL_ROW["middle"] / (len(ROWS) - 1)
        score -= 2.0 * abs(f["row_pos"] - ideal)
    score -= (2.0 if prefs["prefer_center"] else 0.5) * f["center_offset"]
    if prefs["prefer_aisle"]:
        score += 1.0 * f["is_aisle"]
    score -= 5.0 * f["over_budget"]
    score -= 0.3 * f["neighbors_booked"]
    return score
