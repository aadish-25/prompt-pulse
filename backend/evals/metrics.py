"""Plain metric helpers for the hand-labelled evaluation. No I/O, no app imports."""
import math
from collections import Counter


def safe_div(a: float, b: float) -> float | None:
    return a / b if b else None


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% Wilson score interval for a proportion. Honest error bars for small n."""
    if n == 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def prf(tp: int, fp: int, fn: int) -> dict:
    """Precision, recall and F1 from counts, each with a Wilson interval."""
    precision = safe_div(tp, tp + fp)
    recall = safe_div(tp, tp + fn)
    if precision is None or recall is None:
        f1 = None
    else:
        f1 = safe_div(2 * precision * recall, precision + recall) or 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": precision, "precision_ci95": wilson(tp, tp + fp),
        "recall": recall, "recall_ci95": wilson(tp, tp + fn),
        "f1": f1,
    }


def binary_report(pairs: list[tuple[bool, bool]]) -> dict:
    """pairs: (gold, predicted). Positive class is True."""
    tp = sum(g and p for g, p in pairs)
    fp = sum(p and not g for g, p in pairs)
    fn = sum(g and not p for g, p in pairs)
    tn = sum(not g and not p for g, p in pairs)
    out = prf(tp, fp, fn)
    out.update({"tn": tn, "n": len(pairs), "accuracy": safe_div(tp + tn, len(pairs))})
    return out


def match_groups(gold_groups: list[set[str]], predicted: set[str]) -> tuple[int, int, int]:
    """Count tp/fp/fn for one item. Each gold group is a set of names that mean the
    same thing ("CS50" / "Harvard CS50"); a prediction that hits any name in a group
    matches that group once. Names must already be normalised."""
    unmatched = list(range(len(gold_groups)))
    tp = fp = 0
    for name in sorted(predicted):
        hit = next((i for i in unmatched if name in gold_groups[i]), None)
        if hit is None:
            # A second spelling of a group already matched is a duplicate, not a false positive.
            if any(name in g for g in gold_groups):
                continue
            fp += 1
        else:
            unmatched.remove(hit)
            tp += 1
    return tp, fp, len(unmatched)


def set_report(items: list[tuple[list[set[str]], set[str]]]) -> dict:
    """Micro-averaged precision/recall over every (gold groups, predicted names) item."""
    tp = fp = fn = exact = 0
    for gold_groups, predicted in items:
        a, b, c = match_groups(gold_groups, predicted)
        tp, fp, fn = tp + a, fp + b, fn + c
        exact += b == 0 and c == 0
    out = prf(tp, fp, fn)
    out.update({"n": len(items), "exact_match": safe_div(exact, len(items))})
    return out


def multiclass_report(pairs: list[tuple[str, str]], labels: list[str]) -> dict:
    """Accuracy, per-class precision/recall, macro-F1 and a confusion matrix (gold -> predicted -> count)."""
    n = len(pairs)
    correct = sum(g == p for g, p in pairs)
    confusion = {g: {p: 0 for p in labels} for g in labels}
    for g, p in pairs:
        confusion.setdefault(g, {}).setdefault(p, 0)
        confusion[g][p] += 1
    per_class = {}
    f1s = []
    for label in labels:
        tp = sum(g == label and p == label for g, p in pairs)
        fp = sum(g != label and p == label for g, p in pairs)
        fn = sum(g == label and p != label for g, p in pairs)
        stats = prf(tp, fp, fn)
        stats["support"] = tp + fn
        per_class[label] = stats
        if stats["support"]:
            f1s.append(stats["f1"] or 0.0)
    return {
        "n": n,
        "accuracy": safe_div(correct, n),
        "accuracy_ci95": wilson(correct, n),
        "macro_f1": safe_div(sum(f1s), len(f1s)),
        "gold_distribution": dict(Counter(g for g, _ in pairs)),
        "per_class": per_class,
        "confusion": confusion,
    }
