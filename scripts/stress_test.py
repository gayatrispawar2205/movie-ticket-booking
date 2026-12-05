"""Concurrency stress test: many users booking at the same moment.

    python -m scripts.stress_test               # 150 users
    python -m scripts.stress_test --users 300

It starts its own server on a temporary data file (your real data is not
touched), then runs two tests with real HTTP requests in parallel threads:

  1. Contention test - every user tries to grab the SAME two seats at once.
     Exactly one must succeed; everyone else must get HTTP 409.
  2. Realistic rush - each user picks a show and group size, asks for
     recommendations and books the top one (or uses AI auto-book). If someone
     else got those seats first (409), they ask again and retry.

Finally it checks every confirmed booking: no seat may appear twice.
Results are saved to reports/stress_test_results.json.
"""
import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def start_server(port, data_file):
    env = {**os.environ, "PORT": str(port), "MTB_DATA_FILE": data_file}
    proc = subprocess.Popen([sys.executable, "-m", "backend.app"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if requests.get(f"{url}/api/health", timeout=0.5).ok:
                return proc, url
        except requests.RequestException:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("Server did not start")


def contention_test(url, users):
    def attempt(i):
        r = requests.post(f"{url}/api/bookings", json={"show_id": "s1", "user": f"rush{i}", "seats": ["E7", "E8"]})
        return r.status_code
    with ThreadPoolExecutor(max_workers=min(users, 64)) as pool:
        codes = Counter(pool.map(attempt, range(users)))
    return {"users": users, "succeeded": codes.get(201, 0), "rejected_409": codes.get(409, 0),
            "other": sum(v for k, v in codes.items() if k not in (201, 409)),
            "passed": codes.get(201, 0) == 1 and codes.get(409, 0) == users - 1}


def realistic_rush(url, users, seed):
    shows = [s["id"] for m in requests.get(f"{url}/api/movies").json() for s in m["shows"]]

    def customer(i):
        rnd = random.Random(seed + i)
        show = rnd.choice(shows)
        prefs = {"group_size": rnd.choice([1, 2, 2, 2, 3, 4, 4, 5, 6]),
                 "zone": rnd.choice(["front", "middle", "middle", "back", "back", "any"]),
                 "prefer_center": rnd.random() < 0.5, "prefer_aisle": rnd.random() < 0.3,
                 "max_price": rnd.choice([None, None, 150, 220, 280])}
        user = f"user{i:03d}"
        latencies, retries = [], 0
        use_auto = rnd.random() < 0.4
        for attempt in range(6):
            t = time.perf_counter()
            if use_auto:
                r = requests.post(f"{url}/api/bookings/auto", json={"show_id": show, "user": user, "preferences": prefs})
                latencies.append(time.perf_counter() - t)
            else:
                recs = requests.post(f"{url}/api/shows/{show}/recommend", json=prefs).json()["recommendations"]
                if not recs:
                    return {"status": "sold_out", "retries": retries, "latencies": latencies}
                pick = recs[0]
                r = requests.post(f"{url}/api/bookings", json={
                    "show_id": show, "user": user, "seats": pick["seats"], "preferences": prefs,
                    "source": "recommended", "recommendation_rank": pick["rank"]})
                latencies.append(time.perf_counter() - t)
            if r.status_code == 201:
                return {"status": "booked", "retries": retries, "latencies": latencies,
                        "seats": len(r.json()["booking"]["seats"])}
            if r.status_code == 409 and "no " in r.json().get("message", "") and use_auto:
                return {"status": "sold_out", "retries": retries, "latencies": latencies}
            retries += 1
        return {"status": "gave_up", "retries": retries, "latencies": latencies}

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=min(users, 64)) as pool:
        results = list(pool.map(customer, range(users)))
    wall = time.perf_counter() - t0
    lat = sorted(x * 1000 for r in results for x in r["latencies"])
    status = Counter(r["status"] for r in results)
    return {
        "users": users,
        "booked": status.get("booked", 0),
        "sold_out_for_group": status.get("sold_out", 0),
        "gave_up": status.get("gave_up", 0),
        "conflicts_retried": sum(r["retries"] for r in results),
        "seats_sold": sum(r.get("seats", 0) for r in results),
        "wall_time_s": round(wall, 2),
        "latency_ms_p50": round(statistics.median(lat), 1) if lat else None,
        "latency_ms_p95": round(lat[int(0.95 * (len(lat) - 1))], 1) if lat else None,
    }


def integrity_check(url):
    bookings = [b for b in requests.get(f"{url}/api/bookings").json() if b["status"] == "confirmed"]
    seen = Counter((b["show_id"], s) for b in bookings for s in b["seats"])
    doubles = [k for k, v in seen.items() if v > 1]
    return {"confirmed_bookings": len(bookings), "seats_checked": sum(seen.values()),
            "double_booked_seats": len(doubles), "passed": not doubles}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=150)
    ap.add_argument("--port", type=int, default=5055)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    tmpdir = tempfile.mkdtemp()
    proc, url = start_server(args.port, os.path.join(tmpdir, "stress_db.json"))
    try:
        print(f"Server running at {url} (temporary data file)\n")
        print(f"[1/3] Contention: {args.users} users grab seats E7+E8 at the same moment ...")
        c = contention_test(url, args.users)
        print(f"      {c['succeeded']} succeeded, {c['rejected_409']} rejected -> {'PASS' if c['passed'] else 'FAIL'}")

        print(f"[2/3] Realistic rush: {args.users} concurrent customers across all shows ...")
        r = realistic_rush(url, args.users, args.seed)
        print(f"      booked {r['booked']}/{r['users']} ({r['seats_sold']} seats), "
              f"{r['conflicts_retried']} conflicts resolved by retry, "
              f"{r['sold_out_for_group']} found no seats together for their group")
        print(f"      latency p50 {r['latency_ms_p50']} ms, p95 {r['latency_ms_p95']} ms, total {r['wall_time_s']} s")

        print("[3/3] Integrity: checking every confirmed booking for double-booked seats ...")
        i = integrity_check(url)
        print(f"      {i['seats_checked']} seats in {i['confirmed_bookings']} bookings, "
              f"{i['double_booked_seats']} double-booked -> {'PASS' if i['passed'] else 'FAIL'}")

        out = {"contention": c, "rush": r, "integrity": i}
        os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
        with open(os.path.join(ROOT, "reports", "stress_test_results.json"), "w") as f:
            json.dump(out, f, indent=2)
        print("\nSaved reports/stress_test_results.json")
        sys.exit(0 if c["passed"] and i["passed"] else 1)
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
