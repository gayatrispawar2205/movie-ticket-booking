"""Train and evaluate the seat recommendation model.

    python -m ml.train_recommender             # default: 10,000 simulated booking requests
    python -m ml.train_recommender --n 4000    # faster

Compares four approaches on held-out requests:
    * Conditional logit choice model  (used by the app)
    * Random Forest classifier        (ML comparison)
    * Rule-based heuristic            (hand-written baseline)
    * Random choice                   (sanity-check floor)

Outputs:
    models/seat_recommender.joblib   trained model loaded by the web app
    reports/model_metrics.json       evaluation numbers
    reports/model_report.md          readable summary table
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402

from backend.choice_model import ConditionalLogit  # noqa: E402
from backend.config import BASE_DIR, MODEL_FILE  # noqa: E402
from backend.features import FEATURE_NAMES, rule_based_score  # noqa: E402
from backend.theater import price_of  # noqa: E402
from ml.simulate_customers import generate  # noqa: E402

REPORTS = os.path.join(BASE_DIR, "reports")
METHODS = {
    "conditional_logit": "Conditional logit (ours, used in app)",
    "random_forest": "Random Forest classifier",
    "rule_based": "Rule-based heuristic",
    "random": "Random choice",
}


def allowed_mask(s):
    """Same hard budget rule the live app applies (backend.recommender.apply_budget_rule)."""
    max_price = s["prefs"]["max_price"]
    if not max_price:
        return np.ones(len(s["blocks"]), dtype=bool)
    mask = np.array([price_of(b[0]) <= max_price for b in s["blocks"]])
    return mask if mask.any() else np.ones(len(s["blocks"]), dtype=bool)


def evaluate(scores_list, situations, ks=(1, 3, 5)):
    hits = {k: 0 for k in ks}
    valid = 0
    for scores, s in zip(scores_list, situations):
        scores = np.where(allowed_mask(s), scores, -np.inf)
        order = np.argsort(-scores, kind="stable")
        for k in ks:
            hits[k] += int(s["chosen"] in order[:k])
        best = s["blocks"][order[0]]
        nums = sorted(int(x[1:]) for x in best)
        valid += (not any(x in s["booked"] for x in best)                  # seats free
                  and len({x[0] for x in best}) == 1                       # same row
                  and nums == list(range(nums[0], nums[0] + len(nums)))    # side by side
                  and bool(allowed_mask(s)[order[0]]))                     # budget respected
    n = len(situations)
    out = {f"top{k}": round(100 * hits[k] / n, 2) for k in ks}
    out["valid_allocation_pct"] = round(100 * valid / n, 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10000, help="number of simulated booking requests")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    t0 = time.time()

    print(f"Simulating {args.n:,} booking requests ...")
    situations = generate(args.n, seed=args.seed)
    split = int(0.8 * len(situations))
    train, test = situations[:split], situations[split:]
    print(f"  train: {len(train):,} requests | test: {len(test):,} requests (held out)")

    print("Training conditional logit choice model ...")
    clogit = ConditionalLogit().fit([s["X"] for s in train], [s["chosen"] for s in train])

    print("Training Random Forest (comparison) ...")
    X_rf = np.vstack([s["X"] for s in train])
    y_rf = np.concatenate([(np.arange(len(s["X"])) == s["chosen"]).astype(int) for s in train])
    rf = RandomForestClassifier(n_estimators=200, min_samples_leaf=10, n_jobs=-1, random_state=args.seed)
    rf.fit(X_rf, y_rf)

    rng = np.random.default_rng(args.seed)
    scores = {
        "conditional_logit": [clogit.utilities(s["X"]) for s in test],
        "random_forest": [rf.predict_proba(s["X"])[:, 1] for s in test],
        "rule_based": [np.array([rule_based_score(b, s["prefs"], s["booked"]) for b in s["blocks"]]) for s in test],
        "random": [rng.random(len(s["X"])) for s in test],
    }
    results = {name: evaluate(sc, test) for name, sc in scores.items()}

    metrics = {
        "n_requests": len(situations),
        "n_train": len(train),
        "n_test": len(test),
        "avg_candidate_blocks_per_request": round(float(np.mean([len(s["X"]) for s in test])), 1),
        "results": results,
        "model_weights": dict(sorted(zip(FEATURE_NAMES, map(lambda v: round(float(v), 3), clogit.coef_)),
                                     key=lambda kv: -abs(kv[1]))),
        "train_seconds": round(time.time() - t0, 1),
    }

    os.makedirs(os.path.dirname(MODEL_FILE), exist_ok=True)
    os.makedirs(REPORTS, exist_ok=True)
    joblib.dump({"model": clogit, "feature_names": FEATURE_NAMES, "metrics": metrics}, MODEL_FILE)
    with open(os.path.join(REPORTS, "model_metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)
    write_report(metrics)

    print("\nHeld-out results: was the seat block the customer really chose in our top K?")
    print(f"{'method':<40}{'top-1':>8}{'top-3':>8}{'top-5':>8}{'valid':>9}")
    for name, label in METHODS.items():
        r = results[name]
        print(f"{label:<40}{r['top1']:>7}%{r['top3']:>7}%{r['top5']:>7}%{r['valid_allocation_pct']:>8}%")
    print(f"\nAvg free blocks per request: {metrics['avg_candidate_blocks_per_request']}  |  "
          f"time: {metrics['train_seconds']}s")
    print(f"Model saved to {MODEL_FILE}")


def write_report(m):
    r = m["results"]
    lines = [
        "# Seat Recommender - Evaluation Report",
        "",
        f"* Simulated booking requests: **{m['n_requests']:,}** "
        f"(train {m['n_train']:,} / held-out test {m['n_test']:,})",
        f"* Average free seat blocks to choose from per request: **{m['avg_candidate_blocks_per_request']}**",
        "",
        "**Top-K accuracy**: how often the block the customer actually chose was among the top K suggestions.",
        "**Valid allocation**: top suggestion is free, side by side in one row, and within budget when possible.",
        "",
        "| Method | Top-1 | Top-3 | Top-5 | Valid allocation |",
        "|---|---|---|---|---|",
    ]
    for name, label in METHODS.items():
        x = r[name]
        lines.append(f"| {label} | {x['top1']}% | {x['top3']}% | {x['top5']}% | {x['valid_allocation_pct']}% |")
    lines += ["", "## Learned weights (standardised features)", "", "| Feature | Weight |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in m["model_weights"].items()]
    lines += [
        "",
        "_Data is simulated (see `ml/simulate_customers.py`). Simulated customers have hidden tastes and",
        "random mood the model never sees, so 100% top-1 is impossible by design. These numbers show how well",
        "the model learns realistic choice behaviour; they are not measured on real cinema data._",
    ]
    with open(os.path.join(REPORTS, "model_report.md"), "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
