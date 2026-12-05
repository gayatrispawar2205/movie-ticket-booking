"""Conditional logit (multinomial discrete-choice) model.

Standard model for "which option did a person choose from a set"
(McFadden, 1974). Every candidate seat block j gets a utility
    u_j = w . x_j
and the probability that the customer picks block j is
    P(j) = exp(u_j) / sum_k exp(u_k)       (softmax over the free blocks)

Weights w are learned by maximising the likelihood of the blocks that
customers actually chose (L2-regularised, optimised with L-BFGS).
"""
import numpy as np
from scipy.optimize import minimize


class ConditionalLogit:
    def __init__(self, l2: float = 1e-3, max_iter: int = 500):
        self.l2 = l2
        self.max_iter = max_iter
        self.mean_ = None
        self.std_ = None
        self.coef_ = None

    def _scale(self, X):
        return (X - self.mean_) / self.std_

    def fit(self, X_groups, chosen):
        """X_groups: list of (n_candidates_i, n_features) arrays, one per request.
        chosen: index of the chosen candidate in each request."""
        allX = np.vstack(X_groups)
        self.mean_ = allX.mean(axis=0)
        self.std_ = allX.std(axis=0)
        self.std_[self.std_ == 0] = 1.0
        groups = [self._scale(X) for X in X_groups]
        n = len(groups)

        def objective(w):
            loss, grad = 0.0, np.zeros_like(w)
            for X, c in zip(groups, chosen):
                u = X @ w
                u -= u.max()
                p = np.exp(u)
                p /= p.sum()
                loss -= np.log(p[c] + 1e-12)
                grad -= X[c] - p @ X
            return loss / n + self.l2 * w @ w, grad / n + 2 * self.l2 * w

        res = minimize(objective, np.zeros(groups[0].shape[1]), jac=True,
                       method="L-BFGS-B", options={"maxiter": self.max_iter})
        self.coef_ = res.x
        return self

    def utilities(self, X):
        return self._scale(np.asarray(X, dtype=float)) @ self.coef_

    def choice_probabilities(self, X):
        """Probability each candidate is the customer's pick (sums to 1)."""
        u = self.utilities(X)
        u -= u.max()
        p = np.exp(u)
        return p / p.sum()
