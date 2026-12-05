"""Default movies and shows used when the data file does not exist yet.
(Movie titles are fictional.)"""


def default_data():
    movies = [
        {"id": "m1", "title": "The Last Monsoon", "genre": "Drama", "language": "Hindi",
         "duration_min": 142, "rating": "U/A"},
        {"id": "m2", "title": "Neon Skies", "genre": "Sci-Fi", "language": "English",
         "duration_min": 128, "rating": "U/A"},
        {"id": "m3", "title": "Deccan Express", "genre": "Action", "language": "Marathi",
         "duration_min": 135, "rating": "A"},
    ]
    shows = []
    times = ["10:30", "14:15", "18:45", "22:00"]
    n = 1
    for movie in movies:
        for screen, t in enumerate(times[:3] if movie["id"] != "m2" else times, start=1):
            shows.append({"id": f"s{n}", "movie_id": movie["id"], "time": t,
                          "screen": f"Screen {((n - 1) % 3) + 1}"})
            n += 1
    return {"movies": movies, "shows": shows, "bookings": [], "next_booking_no": 1}
