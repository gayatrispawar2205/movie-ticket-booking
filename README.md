# 🎬 CineSeat AI: Movie Ticket Booking System with ML Seat Recommendations

A full-stack movie ticket booking system built with **Python, Flask and Bootstrap**. It **recommends the best seats** for each customer using a machine-learning **discrete-choice model**, books seats **safely when many users book at the same time**, and shows **reservation analytics** on a dashboard.

![Booking page](docs/screenshots/booking.png)

## ✨ Features

| Feature | What it does |
|---|---|
| 🪑 **Interactive seat map** | 10 rows × 14 seats with two aisles and three price zones (Front ₹150, Middle ₹220, Back ₹280). Click seats to select them. |
| 🤖 **ML seat recommendations** | Enter group size, zone, budget, and centre/aisle preference. You get the top 5 seat blocks, each with reasons ("Centre view", "Within your budget", …). |
| ⚡ **AI auto-booking** | One click finds the best block and books it in a single locked step. |
| 🔒 **No double-booking** | Thread-safe, all-or-nothing booking. Tested with 150 users booking at once (see below). |
| 💾 **Structured JSON storage** | Movies, shows and bookings live in one JSON file. Writes are atomic, so the file is never half-written. |
| 📊 **Analytics dashboard** | Occupancy by show, revenue, popular rows/zones, seat heatmap, group sizes, and how often people use the AI picks. |
| 📱 **Responsive UI** | Bootstrap 5 layout that works on desktop and mobile. |
| ✅ **Tested** | 15 unit/API tests plus a concurrency stress test. |

## 📈 Results

### Seat recommender (2,000 held-out booking requests)

Each request had on average **36 possible seat blocks** to choose from. *Top-K accuracy* measures how often the block the customer actually picked was among our top K suggestions.

| Method | Top-1 | Top-3 | Top-5 | Valid allocation* |
|---|---|---|---|---|
| **Conditional logit (used in app)** | **39.8%** | **68.6%** | **80.2%** | **100%** |
| Random Forest classifier | 34.7% | 63.7% | 75.5% | 100% |
| Rule-based heuristic | 35.2% | 64.2% | 76.9% | 100% |
| Random choice | 9.4% | 25.6% | 36.2% | 100% |

\*Valid allocation means the seats are free, side by side in one row, never split by an aisle, and within budget whenever such seats exist.

> **About the data:** there is no public dataset of real cinema seat choices, so customers are **simulated** (`ml/simulate_customers.py`). Each simulated customer has preferences they state (zone, budget, …) plus hidden tastes and random mood that the model never sees, which makes 100% top-1 impossible by design. The numbers show how well the model learns realistic choice behaviour. They are not measurements on real cinema data.

### Concurrency stress test (150 simultaneous users, real HTTP requests)

| Test | Result |
|---|---|
| 150 users grab the **same 2 seats** at the same instant | **1 succeeded, 149 correctly rejected (HTTP 409)** ✅ |
| 150 customers book across all shows at once | 149 booked (471 seats), 34 seat conflicts resolved automatically by retry |
| Double-booked seats after both tests | **0** ✅ |
| Latency under load | p50 171 ms · p95 293 ms |

![Dashboard](docs/screenshots/dashboard.png)

## 🧠 How the AI works

1. **Candidates**: for a group of N people, find every run of N free, side-by-side seats in one row (never across an aisle).
2. **Hard rule**: if any within-budget block exists, drop over-budget blocks.
3. **Features** (21 per block): distance from the preferred zone, distance from the ideal row, how central it is, aisle seat, price vs budget, strangers sitting right beside you, how full the row is, preference × feature interactions, and *relative* features that compare the block with the best one still available.
4. **Model**: a **conditional logit** (McFadden's discrete-choice model) scores each block, and a softmax over all free blocks gives the probability that a customer picks it. Weights are learned by maximum likelihood (L-BFGS, L2-regularised) from 8,000 simulated booking decisions.
5. **Why not Random Forest?** I tried it too (see table). A classifier judges each block on its own. The choice model compares blocks within the same request, which is exactly the decision a customer makes, and it scored higher on every metric.

The app falls back to the rule-based heuristic if the model file is missing.

## 🗂️ Project structure

```
movie-ticket-booking/
├── backend/
│   ├── app.py            # Flask app: web pages + REST API
│   ├── booking.py        # Booking service: book, auto-book, cancel (thread-safe)
│   ├── store.py          # JSON data store with lock + atomic writes
│   ├── recommender.py    # Ranks seat blocks with the trained model
│   ├── choice_model.py   # Conditional logit model (numpy/scipy)
│   ├── features.py       # Feature engineering + rule-based baseline
│   ├── theater.py        # Seat layout, zones, prices, candidate blocks
│   ├── analytics.py      # Reservation-pattern analytics
│   ├── seed.py           # Default movies and shows
│   ├── config.py         # Layout, prices, file paths
│   └── data/             # db.json is created here on first run
├── ml/
│   ├── simulate_customers.py   # Customer behaviour simulator
│   └── train_recommender.py    # Train + evaluate + save model and report
├── scripts/
│   ├── stress_test.py    # 150+ concurrent users test
│   └── demo_data.py      # Fill the app with demo bookings
├── frontend/
│   ├── templates/        # index.html (booking), dashboard.html
│   └── static/           # app.js, dashboard.js, style.css
├── models/seat_recommender.joblib   # trained model (included)
├── reports/              # model_report.md, model_metrics.json, stress_test_results.json
├── tests/test_app.py     # pytest suite
└── requirements.txt
```

## 🚀 How to run

You need **Python 3.9 or newer**. Run every command from the project folder.

### 1. Set up (one time)

**Windows (Command Prompt / PowerShell)**
```bash
cd movie-ticket-booking
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux**
```bash
cd movie-ticket-booking
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. (Optional) Add demo bookings so the dashboard has data
```bash
python -m scripts.demo_data --reset
```

### 3. Start the app
```bash
python -m backend.app
```
Open **http://127.0.0.1:5000** to book tickets and **http://127.0.0.1:5000/dashboard** for analytics.
Press `Ctrl + C` to stop the server.

### 4. Run the tests
```bash
python -m pytest -q
```

### 5. Run the concurrency stress test
```bash
python -m scripts.stress_test              # 150 users
python -m scripts.stress_test --users 300  # more users
```
It starts its own server on a temporary data file, so your real bookings are not touched.

### 6. Retrain the recommender (optional; a trained model is already included)
```bash
python -m ml.train_recommender            # 10,000 simulated requests, ~2 minutes
python -m ml.train_recommender --n 4000   # faster
```
This updates `models/seat_recommender.joblib` and the reports in `reports/`.

### Reset everything
Stop the server and delete `backend/data/db.json`. A fresh one is created on the next start.

## 🔌 REST API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Status and which recommender is active |
| GET | `/api/movies` | Movies with their shows |
| GET | `/api/shows/<show_id>/seats` | Layout, prices and booked seats |
| POST | `/api/shows/<show_id>/recommend` | Top seat blocks for preferences |
| POST | `/api/bookings` | Book specific seats (409 if any seat is taken) |
| POST | `/api/bookings/auto` | AI picks the best seats and books them |
| GET | `/api/bookings?user=Name` | List bookings (optionally for one user) |
| DELETE | `/api/bookings/<booking_id>` | Cancel a booking |
| GET | `/api/analytics` | Dashboard statistics |

Example:
```bash
curl -X POST http://127.0.0.1:5000/api/shows/s1/recommend \
  -H "Content-Type: application/json" \
  -d '{"group_size": 3, "zone": "middle", "max_price": 220, "prefer_center": true}'
```

Preference fields: `group_size` (1–6), `zone` (`front` / `middle` / `back` / `any`), `max_price` (per seat, or `null`), `prefer_center`, `prefer_aisle`.

## ⚠️ Limitations and next steps

- The JSON store and in-process lock are designed for a **single server process**. To run several workers you'd move to PostgreSQL with row-level locks (`SELECT … FOR UPDATE`).
- The recommender is trained on simulated customers. With a real cinema, the same pipeline would train on logged booking decisions instead.
- No payment or login. Users are identified by name only.

## 🛠️ Tech stack

Python · Flask · NumPy · SciPy · scikit-learn · JSON · Bootstrap 5 · JavaScript · Chart.js · pytest
