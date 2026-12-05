"""JSON-file data store with thread-safe, atomic writes.

All data (movies, shows, bookings) lives in one structured JSON file.
Every change happens inside `store.lock`, so concurrent requests can never
book the same seat twice. Writes go to a temp file first and are then
swapped in with os.replace(), so the file is never left half-written.
"""
import json
import os
import tempfile
import threading

from backend.seed import default_data


class JSONStore:
    def __init__(self, path: str):
        self.path = path
        self.lock = threading.RLock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                self.data = json.load(f)
        else:
            self.data = default_data()
            self.save()
        self._build_index()

    def _build_index(self):
        """show_id -> {seat_id: booking_id} for all confirmed bookings."""
        self.seat_index = {s["id"]: {} for s in self.data["shows"]}
        for b in self.data["bookings"]:
            if b["status"] == "confirmed":
                for seat in b["seats"]:
                    self.seat_index.setdefault(b["show_id"], {})[seat] = b["id"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.path))
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    def reset(self, data=None):
        with self.lock:
            self.data = data or default_data()
            self._build_index()
            self.save()
