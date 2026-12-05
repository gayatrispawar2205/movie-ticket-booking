# Seat Recommender - Evaluation Report

* Simulated booking requests: **10,000** (train 8,000 / held-out test 2,000)
* Average free seat blocks to choose from per request: **36.3**

**Top-K accuracy**: how often the block the customer actually chose was among the top K suggestions.
**Valid allocation**: top suggestion is free, side by side in one row, and within budget when possible.

| Method | Top-1 | Top-3 | Top-5 | Valid allocation |
|---|---|---|---|---|
| Conditional logit (ours, used in app) | 39.8% | 68.6% | 80.2% | 100.0% |
| Random Forest classifier | 34.7% | 63.65% | 75.5% | 100.0% |
| Rule-based heuristic | 35.15% | 64.2% | 76.9% | 100.0% |
| Random choice | 9.35% | 25.6% | 36.2% | 100.0% |

## Learned weights (standardised features)

| Feature | Weight |
|---|---|
| over_budget | -3.29 |
| aisle_x_pref | 1.24 |
| zone_distance | -1.142 |
| ideal_row_distance | -1.089 |
| center_x_pref | -1.071 |
| rel_ideal_row_distance | -1.056 |
| row_pos | 0.632 |
| row_fill | 0.478 |
| price | -0.316 |
| rel_price | -0.316 |
| center_offset | -0.246 |
| rel_center_offset | -0.245 |
| rel_neighbors_booked | -0.229 |
| neighbors_booked | -0.228 |
| is_aisle | -0.143 |
| budget_slack | 0.025 |
| middle_section | 0.01 |
| group_size | -0.0 |
| zone_any | 0.0 |
| prefer_center | -0.0 |
| prefer_aisle | -0.0 |

_Data is simulated (see `ml/simulate_customers.py`). Simulated customers have hidden tastes and
random mood the model never sees, so 100% top-1 is impossible by design. These numbers show how well
the model learns realistic choice behaviour; they are not measured on real cinema data._
