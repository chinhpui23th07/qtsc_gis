"""Run B02 offline on an explicit point in the local project's projected CRS."""

import argparse
import json
from datetime import datetime
from pathlib import Path

from geospatial_ai.orchestration.pole import evaluate_demo_pole
from geospatial_ai.schemas.pole import PolePoint, PoleRules
from geospatial_ai.semantic.catalog import LocalCatalog

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("x", type=float, help="Easting in metres")
    parser.add_argument("y", type=float, help="Northing in metres")
    parser.add_argument("--full", action="store_true", help="Include projected evidence geometry")
    args = parser.parse_args()
    settings = json.loads((ROOT / "configs/qtsc_demo.json").read_text())
    rules = PoleRules.model_validate_json((ROOT / "configs/pole_demo_rules.json").read_bytes())
    folder = ROOT / "data/demo/qtsc-v1"
    # Offline-only allowlist pinned to the reviewed local B01 files.
    grants = set(json.loads((ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    catalog = LocalCatalog.from_json(folder / "catalog.json", grants=grants)
    result = evaluate_demo_pole(
        PolePoint(coordinates=(args.x, args.y), crs=settings["crs"]), rules,
        folder=folder, catalog=catalog, area=settings["area"], crs=settings["crs"],
        snapshot=datetime.fromisoformat(settings["snapshot"]),
    )
    if args.full:
        print(result.model_dump_json(indent=2))
        return
    print("QTSC demo only. Underground lines are illustrative.")
    for name in ("site", "utility_2d", "building_2d", "clearance_3d"):
        check = getattr(result, name)
        print(f"{name} [{check.status}] {check.reason}")
        for item in check.evidence:
            print(f"  {item.feature.feature_id}  {item.distance_m:.6f} m  "
                  f"(demo radius {check.threshold_m:g} m)")


if __name__ == "__main__":
    main()
