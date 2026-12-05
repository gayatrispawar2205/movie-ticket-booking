"""Central configuration: theatre layout, pricing and file paths."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Files (can be overridden with environment variables, e.g. for tests / stress test)
DATA_FILE = os.environ.get("MTB_DATA_FILE", os.path.join(BASE_DIR, "backend", "data", "db.json"))
MODEL_FILE = os.environ.get("MTB_MODEL_FILE", os.path.join(BASE_DIR, "models", "seat_recommender.joblib"))

# Theatre layout: 10 rows (A = closest to screen) x 14 seats.
# Two aisles split every row into three sections: seats 1-4 | 5-10 | 11-14
ROWS = "ABCDEFGHIJ"
SEATS_PER_ROW = 14
SECTIONS = [(1, 4), (5, 10), (11, 14)]
AISLE_SEATS = {1, 4, 5, 10, 11, 14}  # seats next to an aisle or a wall

# Zones and prices (INR)
ZONES = {
    "front": "ABC",
    "middle": "DEFG",
    "back": "HIJ",
}
ZONE_PRICES = {"front": 150, "middle": 220, "back": 280}

# The row in the middle of each zone (0-based index) - used as the "ideal" row
ZONE_IDEAL_ROW = {"front": 1, "middle": 4.5, "back": 8}

MAX_GROUP_SIZE = 6
