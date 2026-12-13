"""Scoring and statistics for evaluate.py. Pure Python, no dependencies."""
import math
import random


def set_prf(predicted, gold):
    """Precision, recall and F1 of a predicted answer set against the gold
    set. An empty prediction for a non-empty gold set scores 0."""
    p, g = set(predicted), set(gold)
    if not p and not g:
        return 1.0, 1.0, 1.0
    tp = len(p & g)
    precision = tp / len(p) if p else 0.0
    recall = tp / len(g) if g else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def reciprocal_rank(ranking, gold_item, k=3):
    """1/rank of the gold item within the top k, or 0 if it isn't there."""
    for i, item in enumerate(ranking[:k], start=1):
        if item == gold_item:
            return 1.0 / i
    return 0.0


def wilson_ci(successes, n, z=1.96):
    """95% Wilson score interval for a proportion. Better behaved than the
    normal approximation near 0% and 100%."""
    if n == 0:
        return 0.0, 0.0
    phat = successes / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    half = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def bootstrap_ci(values, n_resamples=2000, seed=0, alpha=0.05):
    """Percentile bootstrap interval for the mean of `values`."""
    if not values:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(n_resamples))
    lo = means[int((alpha / 2) * n_resamples)]
    hi = means[min(n_resamples - 1, int((1 - alpha / 2) * n_resamples))]
    return lo, hi


def mcnemar_exact(a_correct, b_correct):
    """Exact two-sided McNemar test on paired outcomes of systems A and B.

    Returns (b, c, p) where b = questions only A got right and c = questions
    only B got right. Under the null hypothesis that A and B are equally
    accurate, b ~ Binomial(b + c, 0.5)."""
    b = sum(1 for x, y in zip(a_correct, b_correct) if x and not y)
    c = sum(1 for x, y in zip(a_correct, b_correct) if y and not x)
    n = b + c
    if n == 0:
        return b, c, 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return b, c, min(1.0, 2 * tail)


def percentile(values, q):
    """q-th percentile (0-100) with linear interpolation."""
    if not values:
        return 0.0
    s = sorted(values)
    pos = (len(s) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)
