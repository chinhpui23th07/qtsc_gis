"""Exact-match diagnostics for routing. No free-text quality inference."""

from collections import Counter

from evaluation.benchmarks.routing import Case, Label


def score(cases: list[Case], predictions: dict[str, Label]) -> dict:
    if not set(predictions) <= {c.id for c in cases}:
        raise ValueError("Unknown prediction ID.")
    pairs = [(c, predictions[c.id]) for c in cases if c.id in predictions]

    def rate(n: int, d: int) -> dict:
        return {"hits": n, "total": d, "rate": round(n / d, 4) if d else None}

    def metric(test, include=lambda e: True) -> dict:
        results = [test(c.expected, got) for c, got in pairs if include(c.expected)]
        return rate(sum(results), len(results))

    def clarify(label: Label) -> bool:
        return label.status in ("needs_input", "ambiguous")

    positives = sum(clarify(c.expected) for c, _ in pairs)
    flagged = sum(clarify(got) for _, got in pairs)
    tp = sum(clarify(c.expected) and clarify(got) for c, got in pairs)
    exact = metric(lambda e, g: e == g)
    mismatches = []
    confusions = Counter()
    for case, got in pairs:
        if case.expected != got:
            differences = {k: [getattr(case.expected, k), getattr(got, k)] for k in Label.model_fields
                           if getattr(case.expected, k) != getattr(got, k)}
            mismatches.append({"id": case.id, "differences": differences})
            if "action" in differences:
                confusions[f"{case.expected.action} -> {got.action}"] += 1
    return {
        "coverage": rate(len(pairs), len(cases)),
        "exact": exact,
        "category": metric(lambda e, g: e.category == g.category),
        "task": metric(lambda e, g: e.task == g.task, lambda e: e.task is not None),
        "status": metric(lambda e, g: e.status == g.status),
        "tool": metric(lambda e, g: e.action == g.action, lambda e: e.action != "none"),
        "unwanted_tool": metric(lambda e, g: g.action != "none", lambda e: e.action == "none"),
        "tree_count": metric(lambda e, g: g.tree_count == e.tree_count, lambda e: e.tree_count is not None),
        "energy_view": metric(lambda e, g: g.action == "energy" and
                              (e.metric, e.level, e.building_id, e.top) == (g.metric, g.level, g.building_id, g.top),
                              lambda e: e.action == "energy"),
        "by_status": {s: metric(lambda e, g: e == g, lambda e: e.status == s)
                      for s in sorted({c.expected.status for c in cases})},
        "clarification": {"precision": rate(tp, flagged), "recall": rate(tp, positives),
                          "f1": round(2 * tp / (positives + flagged), 4) if positives + flagged else None},
        "by_task": {t: metric(lambda e, g: e == g, lambda e: e.task == t)
                    for t in sorted({c.expected.task for c in cases if c.expected.task})},
        "action_confusions": dict(confusions),
        "mismatches": mismatches,
    }
