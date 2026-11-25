"""Execution accuracy: does the model's result match the gold result?

Rules (docs/success_criteria.md, section 2 and the change log):
- Numbers are rounded to 2 decimal places; numbers written as text count as numbers ('17' = 17).
- Row order is ignored unless the question is marked ordered=True.
- Extra columns in the model's result are allowed: every gold column must appear in the model's
  result with the same values in the same rows.
- A query that was blocked, failed or returned nothing usable counts as wrong (pass None).
"""
from collections import Counter
from itertools import permutations


def normalise(value):
    """Make equal answers compare equal: round numbers to 2 dp, turn numeric text into numbers."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        try:
            return round(float(text), 2)
        except ValueError:
            return text
    if isinstance(value, (int, float)):         # bool is an int too, which is fine
        return round(float(value), 2)
    return value


def score(gold_rows, pred_rows, ordered=False):
    """Compare two results, each a list of row tuples. Returns (correct, reason)."""
    if pred_rows is None:
        return False, "no result (query blocked or failed)"
    if len(pred_rows) != len(gold_rows):
        return False, f"row count differs: gold {len(gold_rows)}, model {len(pred_rows)}"
    if not gold_rows:
        return True, "both empty"

    gold = [tuple(normalise(v) for v in row) for row in gold_rows]
    pred = [tuple(normalise(v) for v in row) for row in pred_rows]
    n_gold, n_pred = len(gold[0]), len(pred[0])
    if n_pred < n_gold:
        return False, f"too few columns: gold {n_gold}, model {n_pred}"

    # Try every way of matching gold columns to model columns (tiny numbers here: gold has 1-2 columns).
    for cols in permutations(range(n_pred), n_gold):
        projected = [tuple(row[c] for c in cols) for row in pred]
        if ordered and projected == gold:
            return True, "match"
        if not ordered and Counter(projected) == Counter(gold):
            return True, "match"
    return False, "values differ" + (" (or order differs)" if ordered else "")