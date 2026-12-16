"""Offline QTSC screening check. Print aggregates only, without committing a planting plan."""

import argparse
import json
from collections import Counter
from itertools import combinations
from math import dist

from geospatial_ai.adapters.qtsc_discovery import ROOT, load_config
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.api.tree_plan import plan_qtsc_trees
from geospatial_ai.orchestration.tree_candidates import screen_qtsc_trees
from geospatial_ai.schemas.tree_plan import TreeRequest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, required=True)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("Use a positive number of trees.")
    config = load_config(ROOT)
    request = TreeRequest(
        request_id="offline-screening",
        question=f"Find locations for {args.count} trees at QTSC to maximize shaded sidewalk area "
                 "at noon on June 1, 2030.",
    )
    plan = plan_qtsc_trees(request, ROOT, config.project, config.working_crs)
    if plan.status != "metadata_matched":
        parser.error(plan.message)
    run = screen_qtsc_trees(plan, grants=read_grants(ROOT))
    result = run.result
    sites = result.candidates.values()
    witness = [result.candidates[key] for key in result.witness]
    xy = [site.point.coords[0] for site in witness]
    # Independent pair check of the packing used as evidence, including partial packings.
    minimum = min((dist(a, b) for a, b in combinations(xy, 2)), default=None)
    if minimum is not None and minimum < result.new_spacing_m:
        raise ValueError("Pair audit failed.")
    states = Counter({"eligible_demo": 0, "rejected": 0, "unverified": 0})
    states.update(site.state for site in sites)
    print(json.dumps({
        "stage": "screening_only", "status": result.status, "requested": result.requested,
        "rules": run.rules.model_dump(), "versions": run.versions,
        "matched_segments": run.matched_segments, "missing_segments": run.missing_segments,
        "grid_points": len(sites), "states": states,
        "reasons": Counter(reason for site in sites for reason in site.reasons),
        "required_existing_m": result.existing_spacing_m, "required_new_m": result.new_spacing_m,
        "witness_size": len(witness), "minimum_pair_m": minimum,
        "minimum_existing_m": min((site.existing_distance_m for site in witness), default=None),
        "minimum_edge_m": min((site.edge_m for site in witness), default=None),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
