"""Explain a change of objective using the two measurements for each segment."""

from geospatial_ai.schemas.cross_layer import ComparedGap, CorridorOverlap
from geospatial_ai.schemas.gap import RoadGap


def _ranks(lengths: dict[str, float]) -> dict[str, int]:
    """Only positive lengths compete. Exact ties share a rank, then skip positions."""
    ranks = {}
    previous = None
    rank = 0
    for key in sorted(lengths, key=lambda k: (-lengths[k], k)):
        value = lengths[key]
        if value <= 0:
            break
        if value != previous:
            rank = len(ranks) + 1
            previous = value
        ranks[key] = rank
    return ranks


def compare_gaps(
    gaps: tuple[RoadGap, ...], overlaps: dict[str, CorridorOverlap] | None,
) -> tuple[ComparedGap, ...]:
    totals = {gap.seg_id: gap.gap_m for gap in gaps}
    if overlaps is not None and overlaps.keys() != totals.keys():
        raise ValueError("Corridor measurements must match all road segment IDs.")
    baseline = _ranks(totals)
    nearby = _ranks({key: item.length_m for key, item in (overlaps or {}).items()})
    return tuple(ComparedGap(
        gap=gap, gap_rank=baseline.get(gap.seg_id),
        corridor=overlaps[gap.seg_id] if overlaps is not None else None,
        corridor_rank=nearby.get(gap.seg_id),
    ) for gap in gaps)


def format_metres(value: float) -> str:
    return "less than 0.01 m" if 0 < value < 0.005 else f"{value:.2f} m"


def explain_comparison(rows: tuple[ComparedGap, ...], corridor_radius_m: float) -> str:
    """Describe the leaders without assuming pedestrian demand."""
    first = [row for row in rows if row.gap_rank == 1]
    second = [row for row in rows if row.corridor_rank == 1]
    if not first:
        return "There are no positive road gaps to rank in the selected area."
    leaders = ", ".join(row.gap.seg_id for row in first)
    summary = f"The largest total gap is {format_metres(first[0].gap.gap_m)} ({leaders}). "
    if not second:
        return summary + "No positive gap length lies within the mapped route corridors."
    near_leaders = ", ".join(row.gap.seg_id for row in second)
    summary += (
        f"Within {corridor_radius_m:g} m of demo walking routes, "
        f"the largest total is {format_metres(second[0].corridor.length_m)} ({near_leaders})."
    )
    if len(first) == 1 and first[0].corridor_rank != 1:
        row = first[0]
        if row.corridor.length_m == 0:
            summary += f" None of the gaps on {row.gap.seg_id} overlap those corridors."
        else:
            summary += f" The gaps on {row.gap.seg_id} total {format_metres(row.corridor.length_m)} there."
    return summary
