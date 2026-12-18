"""Review daily electricity and grid CO₂ rankings without opening the map."""

import argparse

from geospatial_ai.insights.energy import UNITS
from geospatial_ai.orchestration.energy import discover_energy

METRICS = {"energy": "energy_kwh_day", "co2": "co2_kg_day"}
TITLES = {"energy": "Electricity use", "co2": "Grid CO₂ emissions"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metric", choices=["both", *METRICS], default="both")
    parser.add_argument("--level", choices=["all", "alerts", "high", "warning", "normal"], default="alerts")
    parser.add_argument("--top", type=int, default=5, help="Limit per list, including ties")
    parser.add_argument("--building", help="Inspect one building, keeping its full-site rank")
    args = parser.parse_args()
    if args.top < 1:
        parser.error("Use a positive limit.")
    try:
        result = discover_energy()
    except (OSError, LookupError, ValueError):
        parser.error("Check local access, the B08.1 snapshot and the daily thresholds.")
    print(f"{result.source['project']} · {result.source['day_local']} · "
          f"{result.source['row_count']} buildings · {result.rules.version}")
    for name, metric in METRICS.items():
        if args.metric not in ("both", name):
            continue
        ranking = result.rankings[metric]
        print(f"\n{TITLES[name]} ({UNITS[metric]})")
        print(f"High ≥ {ranking.thresholds.high_from:,} · Warning ≥ {ranking.thresholds.warning_from:,}")
        print(" · ".join(f"{len(ranking.select(level))} {level}" for level in ("high", "warning", "normal")))
        if args.building:
            selection = [f for f in ranking.items if f.reading.building_id == args.building]
            if not selection:
                parser.error("Building not found in this snapshot.")
        else:
            selection = ranking.select(args.level, top=args.top)
        if not selection:
            print("No buildings match the filter.")
        for f in selection:
            print(f"#{f.rank:<3}  {f.reading.building_id}  {f.value:>10,.2f}  {f.level.upper():<7}  {f.reason}")


if __name__ == "__main__":
    main()
