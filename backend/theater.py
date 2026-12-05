"""Theatre layout helpers: seat ids, zones, prices and candidate seat blocks."""
from backend.config import ROWS, SEATS_PER_ROW, SECTIONS, AISLE_SEATS, ZONES, ZONE_PRICES


def seat_id(row: str, num: int) -> str:
    return f"{row}{num}"


def parse_seat(seat: str):
    """'C7' -> ('C', 7). Raises ValueError for invalid ids."""
    if not isinstance(seat, str) or len(seat) < 2:
        raise ValueError(f"Invalid seat: {seat!r}")
    row, num = seat[0].upper(), seat[1:]
    if row not in ROWS or not num.isdigit() or not 1 <= int(num) <= SEATS_PER_ROW:
        raise ValueError(f"Invalid seat: {seat!r}")
    return row, int(num)


def all_seats():
    return [seat_id(r, n) for r in ROWS for n in range(1, SEATS_PER_ROW + 1)]


def row_index(row: str) -> int:
    return ROWS.index(row)


def zone_of(row: str) -> str:
    for zone, rows in ZONES.items():
        if row in rows:
            return zone
    raise ValueError(row)


def price_of(seat: str) -> int:
    row, _ = parse_seat(seat)
    return ZONE_PRICES[zone_of(row)]


def section_of(num: int) -> int:
    for i, (lo, hi) in enumerate(SECTIONS):
        if lo <= num <= hi:
            return i
    raise ValueError(num)


def is_aisle(num: int) -> bool:
    return num in AISLE_SEATS


def candidate_blocks(booked: set, group_size: int):
    """All runs of `group_size` free, side-by-side seats in one row.

    A block never crosses an aisle, so the group really sits together.
    Returns a list of seat-id lists, e.g. [['D5', 'D6'], ...].
    """
    blocks = []
    for row in ROWS:
        for lo, hi in SECTIONS:
            for start in range(lo, hi - group_size + 2):
                seats = [seat_id(row, n) for n in range(start, start + group_size)]
                if not any(s in booked for s in seats):
                    blocks.append(seats)
    return blocks


def layout():
    """Layout description sent to the frontend."""
    return {
        "rows": list(ROWS),
        "seats_per_row": SEATS_PER_ROW,
        "sections": SECTIONS,
        "zones": {z: list(r) for z, r in ZONES.items()},
        "prices": ZONE_PRICES,
    }
