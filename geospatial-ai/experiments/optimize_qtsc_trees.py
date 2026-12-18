"""Offline comparison on a single QTSC scenario. Output only aggregate results."""

import argparse
import json
from time import perf_counter

from geospatial_ai.adapters.qtsc_discovery import ROOT, load_config
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.api.tree_plan import plan_qtsc_trees
from geospatial_ai.orchestration.tree_optimization import compare_trees
from geospatial_ai.orchestration.tree_shade import prepare_qtsc_shade
from geospatial_ai.schemas.tree_plan import TreeRequest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--time", default="12:00", help="Local time on June 1, 2030")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("Use a positive number of trees.")
    start = perf_counter()
    config = load_config(ROOT)
    request = TreeRequest(
        request_id="offline-optimization",
        question=f"Find locations for {args.count} trees at QTSC to maximize shaded sidewalk area "
                 f"at {args.time} on June 1, 2030.",
    )
    plan = plan_qtsc_trees(request, ROOT, config.project, config.working_crs)
    if plan.status != "metadata_matched":
        parser.error(plan.message)
    run = prepare_qtsc_shade(plan, grants=read_grants(ROOT))
    result = compare_trees(run, seed=args.seed)
    pool = run.screening.result
    rows = []
    for row in result.layouts:
        stats = {"method": row.method, "placed": row.placed, "seconds": row.seconds,
                 "complete": row.change is not None}
        if row.change:
            stats.update(after_m2=row.change.after.area, added_m2=row.change.added.area,
                         planting_segments=len({pool.candidates[key].segment_id for key in row.ids}))
        rows.append(stats)
    print(json.dumps({
        "instant": run.instant.isoformat(), "requested": pool.requested, "eligible": result.eligible,
        "screening_witness_size": len(pool.witness), "seed": result.seed,
        "sidewalk_m2": run.scene.sidewalks.area, "before_m2": run.scene.before.area,
        "layouts": rows, "best_methods": result.best_methods,
        "solver_status": result.status, "upper_m2": result.upper_m2,
        "nodes": result.nodes, "node_limit": result.node_limit,
        "scoring_seconds": result.scoring_seconds, "total_seconds": perf_counter() - start,
        "versions": run.screening.versions,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
