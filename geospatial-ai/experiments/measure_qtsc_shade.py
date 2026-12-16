"""Measure the B07.3 feasibility witness at one local instant. No optimization."""

import argparse
import json
from math import isclose

from geospatial_ai.adapters.qtsc_discovery import ROOT, load_config
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.api.tree_plan import plan_qtsc_trees
from geospatial_ai.orchestration.tree_shade import prepare_qtsc_shade
from geospatial_ai.schemas.tree_plan import TreeRequest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--time", required=True, help="Local time on June 1, 2030, e.g. 12:00")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("Use a positive number of trees.")
    config = load_config(ROOT)
    plan = plan_qtsc_trees(TreeRequest(
        request_id="offline-shade",
        question=f"Find locations for {args.count} trees at QTSC to maximize shaded sidewalk area "
                 f"at {args.time} on June 1, 2030.",
    ), ROOT, config.project, config.working_crs)
    if plan.status != "metadata_matched":
        parser.error(plan.message)
    run = prepare_qtsc_shade(plan, grants=read_grants(ROOT))
    result = run.screening.result
    if result.status != "sufficient_demo":
        parser.error(f"Cannot evaluate the requested {result.requested} trees: {result.status}.")
    change = run.evaluate(result.witness)
    if not isclose(change.after.area - change.before.area, change.added.area, abs_tol=1e-6, rel_tol=0):
        raise ValueError("Inconsistent sidewalk area balance.")
    print(json.dumps({
        "stage": "feasibility_witness_only", "instant": run.instant.isoformat(),
        "requested": result.requested, "evaluated": len(result.witness),
        "azimuth_true_deg": run.scene.sun.azimuth_deg, "elevation_deg": run.scene.sun.elevation_deg,
        "convergence_deg": run.scene.sun.convergence_deg,
        "sidewalk_m2": run.scene.sidewalks.area, "before_m2": change.before.area,
        "proposed_on_sidewalk_m2": change.proposed.area, "after_m2": change.after.area,
        "additional_m2": change.added.area, "versions": run.screening.versions,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
