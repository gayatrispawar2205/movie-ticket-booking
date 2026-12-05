"""Seat recommender: ranks free seat blocks for a customer's preferences.

Pipeline for one request:
  1. find every block of N free, side-by-side seats (never across an aisle)
  2. hard rule: drop over-budget blocks if any within-budget block exists
  3. score the rest with the trained choice model (models/seat_recommender.joblib),
     or with the rule-based heuristic if the model file is missing
  4. return the top K with a price and human-readable reasons
"""
import os

import numpy as np

from backend.config import MODEL_FILE
from backend.features import (BASE_FEATURES, FEATURE_NAMES, block_features,
                              normalize_prefs, request_matrix, rule_based_score)
from backend.theater import candidate_blocks, price_of


def apply_budget_rule(blocks, prefs):
    """Keep only within-budget blocks when at least one exists."""
    if not prefs.get("max_price"):
        return blocks
    within = [b for b in blocks if price_of(b[0]) <= prefs["max_price"]]
    return within or blocks


class SeatRecommender:
    def __init__(self, model_path: str = MODEL_FILE):
        self.model = None
        if model_path and os.path.exists(model_path):
            import joblib
            bundle = joblib.load(model_path)
            if bundle.get("feature_names") == FEATURE_NAMES:
                self.model = bundle["model"]

    @property
    def mode(self) -> str:
        return "ml (conditional logit)" if self.model is not None else "rule-based"

    def score_blocks(self, blocks, prefs, booked):
        if not blocks:
            return np.array([])
        if self.model is not None:
            return self.model.choice_probabilities(request_matrix(blocks, prefs, booked))
        return np.array([rule_based_score(b, prefs, booked) for b in blocks])

    def recommend(self, booked: set, prefs: dict, top_k: int = 5):
        """Return up to top_k recommended blocks, best first."""
        prefs = normalize_prefs(prefs)
        blocks = apply_budget_rule(candidate_blocks(booked, prefs["group_size"]), prefs)
        if not blocks:
            return []
        scores = self.score_blocks(blocks, prefs, booked)
        order = np.argsort(-scores, kind="stable")[:top_k]
        results = []
        for rank, i in enumerate(order, start=1):
            block = blocks[i]
            results.append({
                "rank": rank,
                "seats": block,
                "score": round(float(scores[i]), 4),
                "total_price": sum(price_of(s) for s in block),
                "reasons": explain(block, prefs, booked),
            })
        return results


def explain(block, prefs, booked):
    """Short human-readable reasons shown in the UI."""
    f = dict(zip(BASE_FEATURES, block_features(block, prefs, booked)))
    reasons = []
    if prefs["group_size"] > 1:
        reasons.append(f"{prefs['group_size']} seats together")
    if prefs["zone"] != "any" and f["zone_distance"] == 0:
        reasons.append(f"In your preferred {prefs['zone']} zone")
    if f["center_offset"] <= 0.25:
        reasons.append("Centre view of the screen")
    if f["is_aisle"]:
        reasons.append("Next to the aisle")
    if prefs["max_price"] and not f["over_budget"]:
        reasons.append("Within your budget")
    if f["neighbors_booked"] == 0:
        reasons.append("No strangers right beside you")
    return reasons
