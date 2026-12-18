"""Compare ranks by source ID, never by row order or rounded length."""

from uuid import uuid4

from geospatial_ai.insights.cross_layer import format_metres
from geospatial_ai.schemas.cross_layer import ComparedGap
from geospatial_ai.schemas.discovery import DiscoveryResult
from geospatial_ai.schemas.insight import insight_id_for
from geospatial_ai.schemas.sensitivity import (
    TREE_RADII_M, RadiusScore, RankComparison, SensitivityResult, SensitivityRow,
    SensitivitySettings,
)


def _comparison(rows: tuple[SensitivityRow, ...], i: int) -> RankComparison:
    before, after = TREE_RADII_M[i:i + 2]
    first = tuple(sorted(r.seg_id for r in rows if r.scores[i].rank == 1))
    second = tuple(sorted(r.seg_id for r in rows if r.scores[i + 1].rank == 1))
    changed = tuple(sorted(r.seg_id for r in rows
                           if r.scores[i].rank != r.scores[i + 1].rank))
    if not first and not second:
        summary = "No positive lengths were ranked at either radius."
    elif not second:
        summary = "No positive lengths remain at the larger radius."
    elif first != second:
        summary = f"The leading set changed from {', '.join(first)} to {', '.join(second)}."
    elif changed:
        summary = f"First place stayed with {', '.join(first)}, but other ranks changed."
    else:
        summary = "All ranks stayed the same at these two radii."
    if len(first) == len(second) == 1 and first != second:
        by_id = {row.seg_id: row.scores for row in rows}
        for key in (first[0], second[0]):
            a, b = by_id[key][i:i + 2]
            summary += f" {key} went from {format_metres(a.length_m)} to {format_metres(b.length_m)}."
    return RankComparison(
        before_m=before, after_m=after, leaders_before=first, leaders_after=second,
        changed_segment_ids=changed,
        explanation=(
            f"Only the assumed tree buffer changed from {before} m to {after} m. "
            f"Longer buffers can only reduce or preserve the measured gaps. {summary}"
        ),
    )


def build_sensitivity(
    discovery: DiscoveryResult, settings: SensitivitySettings,
    scenarios: dict[int, tuple[ComparedGap, ...]],
) -> SensitivityResult:
    """Keep measured zeros in the table when a segment leaves the ranking."""
    if set(scenarios) != set(TREE_RADII_M):
        raise ValueError("All three tree radii are required.")
    corridor = settings.objective == "corridor_gap"
    columns = []
    for radius in TREE_RADII_M:
        scores = {}
        for item in scenarios[radius]:
            key = item.gap.seg_id
            if key in scores:
                raise ValueError("Duplicate road segment.")
            if corridor:
                if item.corridor is None:
                    raise ValueError("A missing corridor score is not a measured zero.")
                length, rank = item.corridor.length_m, item.corridor_rank
            else:
                length, rank = item.gap.gap_m, item.gap_rank
            scores[key] = RadiusScore(tree_radius_m=radius, length_m=length, rank=rank)
        if columns and scores.keys() != columns[0].keys():
            raise ValueError("The road segment set changed between scenarios.")
        columns.append(scores)

    source = next(l.dataset for l in discovery.layers if l.dataset.role == "roads")
    kind = "cross_layer" if corridor else "spatial_gap"
    rows = []
    for key in sorted(columns[0], key=lambda k: (-columns[0][k].length_m, k)):
        scores = tuple(column[key] for column in columns)
        identity = (insight_id_for(discovery.project, kind, source.dataset_id, key)
                    if any(score.rank for score in scores) else None)
        rows.append(SensitivityRow(seg_id=key, insight_id=identity, scores=scores))
    table = tuple(rows)
    limitation = (
        "Results apply only at the three tested radii. Tree proximity does not measure shade."
    )
    if corridor:
        limitation += " Demo routes have limited coverage and do not measure pedestrian traffic."
    return SensitivityResult(
        run_id=uuid4(), discovery=discovery, settings=settings, status="evaluated",
        rows=table, comparisons=tuple(_comparison(table, i) for i in range(2)),
        limitation=limitation,
    )
