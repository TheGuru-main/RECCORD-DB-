"""Chi-square hypothesis test for labeller agreement. Pure logic, standard library only.

Question: do labellers choose types more consistently than chance would predict?
H0 (null): the labeller and the type are independent (choices are random).
H1: they are not independent (labellers agree on types).
Test: Pearson's chi-square on a labeller-by-type table, compared with the critical value for its degrees
of freedom at alpha = 0.05 and 0.01. A type is kept when its labels pass the test.
"""

from __future__ import annotations

from collections import Counter

CRITICAL = {
    0.05: {1: 3.841, 2: 5.991, 3: 7.815, 4: 9.488, 5: 11.070, 6: 12.592, 7: 14.067, 8: 15.507, 9: 16.919,
           10: 18.307, 11: 19.675, 12: 21.026, 13: 22.362, 14: 23.685, 15: 24.996, 16: 26.296, 17: 27.587,
           18: 28.869, 19: 30.144, 20: 31.410},
    0.01: {1: 6.635, 2: 9.210, 3: 11.345, 4: 13.277, 5: 15.086, 6: 16.812, 7: 18.475, 8: 20.090, 9: 21.666,
           10: 23.209, 11: 24.725, 12: 26.217, 13: 27.688, 14: 29.141, 15: 30.578, 16: 32.000, 17: 33.409,
           18: 34.805, 19: 36.191, 20: 37.566},
}


def table(decisions):
    """decisions: list of (labeller, type). Returns (labellers, types, counts matrix)."""
    labellers = sorted({l for l, _ in decisions})
    types = sorted({t for _, t in decisions})
    c = Counter(decisions)
    matrix = [[c.get((l, t), 0) for t in types] for l in labellers]
    return labellers, types, matrix


def chi_square(matrix) -> tuple:
    """Returns (statistic, degrees_of_freedom). Expected counts come from row and column totals."""
    rows = [sum(r) for r in matrix]
    cols = [sum(matrix[i][j] for i in range(len(matrix))) for j in range(len(matrix[0]))]
    n = sum(rows)
    stat = 0.0
    for i, r in enumerate(matrix):
        for j, observed in enumerate(r):
            expected = rows[i] * cols[j] / n if n else 0
            if expected > 0:
                stat += (observed - expected) ** 2 / expected
    df = (len(matrix) - 1) * (len(matrix[0]) - 1)
    return round(stat, 4), df


def test(decisions, alpha: float = 0.05) -> dict:
    """Decides whether labellers agree on types. Needs at least two labellers and two types."""
    labellers, types, matrix = table(decisions)
    if len(labellers) < 2 or len(types) < 2:
        return {"reject_null": False, "statistic": 0.0, "df": 0, "alpha": alpha,
                "reason": "Need at least two labellers and two types."}
    stat, df = chi_square(matrix)
    crit = CRITICAL[alpha].get(df)
    if crit is None:
        return {"reject_null": False, "statistic": stat, "df": df, "alpha": alpha,
                "reason": "Degrees of freedom beyond the table; collect a larger sample."}
    reject = stat > crit
    return {"reject_null": reject, "statistic": stat, "df": df, "alpha": alpha, "critical": crit,
            "reason": "Labellers agree on types more than chance predicts." if reject
            else "No evidence that labellers agree beyond chance."}


def keep_types(decisions, alpha: float = 0.05) -> dict:
    """Types whose labels are reliable: a type is kept when the overall test rejects the null
    and at least two labellers chose it."""
    overall = test(decisions, alpha)
    kept, dropped = [], []
    counts = Counter(t for _, t in decisions)
    labellers_for = {}
    for l, t in decisions:
        labellers_for.setdefault(t, set()).add(l)
    for t in sorted(counts):
        if overall["reject_null"] and len(labellers_for[t]) >= 2:
            kept.append(t)
        else:
            dropped.append(t)
    return {"kept": kept, "dropped": dropped, "overall": overall}
