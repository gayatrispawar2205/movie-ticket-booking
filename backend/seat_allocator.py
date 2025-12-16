import json
import threading
import os

lock = threading.Lock()

# Get absolute path to seats.json
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SEATS_FILE = os.path.join(BASE_DIR, "data", "seats.json")

def load_seats():
    with open(SEATS_FILE, "r") as f:
        return json.load(f)

def save_seats(seats):
    with open(SEATS_FILE, "w") as f:
        json.dump(seats, f, indent=2)

def allocate_seat(user_id):
    with lock:
        seats = load_seats()
        for seat in seats:
            if not seat["booked"]:
                seat["booked"] = True
                seat["user"] = user_id
                save_seats(seats)
                return seat["seat_no"]
        return None
