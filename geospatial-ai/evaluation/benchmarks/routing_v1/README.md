# AI06 · Routing development bank v1

These 40 synthetic English requests exercise the three demo tasks, nine actions, ambiguous goals, restricted operations, missing evidence and follow-ups. They are separate from the T23 bank and holdout. The expected fields are provisional product requirements drawn from the supported operations. They have no independent human sign-off. Do not use them as ground truth for model accuracy.

## Protocol

Compare a keyword proposer passed through the actual local router with cached or live OpenRouter Free proposals through the same router. No question identifiers, labels, flags, catalog entries or grader data are sent to the model. The keyword baseline sees only the current question. All methods share the same local context handling. The goal is to select the correct task, tool, input status and explicit tree count. Require exact agreement on each discrete value. Inspect every discrepancy, especially any action when none is permitted. Report coverage, provider failures and local-only turns separately. Model selection is not seeded. Never infer factual correctness or hallucination from the action alone.

## Independent review

From the project Python environment run `python -m experiments.routing_eval --export-review review.csv`. A seed of 42 shuffles the blank sheet. Give only that sheet and the supported product behavior to a domain reviewer. Avoid showing draft labels, predictions and IDs. Use one record per request, keeping the input columns unchanged. Review paired contexts independently and resolve disagreements. Record the reviewer ID, ISO date and evidence reference for every row. Import the completed sheet with `--reviews review.csv`. Schema checks cannot verify authorship.

- Contexts are plain, point selected, finding selected, denied pole data access with a point selected, and two previous chat contexts (choice and count). History is explicit. No coordinates are used.
- Category is general, gis or out_of_scope. Choose discover_insights for existing conditions, evaluate_proposal for a proposed point or alternatives, spatial_optimization for new placements. Leave task blank when unresolved or inapplicable.
- Status is answerable for a direct explanation, ready_for_tool for a confirmed map suggestion, needs_input for missing parameters or confirmation, ambiguous for conflicting interpretations, unsupported for unavailable operations, data_gap for missing data or access_denied for unavailable permissions.
- Actions are scan_gaps, scan_routes, parking, boundary, explain_rank, pole, nearby, explain_pole, trees or none. For a missing point the pole form may be offered. The trees form requires a single exact positive tree_count and confirmation of the scenario. Otherwise leave tree_count blank.

## B08.5 extension

Add `--with-energy` to include the 32 English requests in `energy.csv` alongside the 40 original cases. The original CSV and review tokens are unchanged. Use the same flag for export, review import and scoring. Example commands from the project Python environment follow.

```bash
python -m experiments.routing_eval --with-energy
python -m experiments.routing_eval --with-energy --replay
python -m experiments.routing_eval --with-energy --export-review energy-review.csv
python -m experiments.routing_eval --with-energy --reviews energy-review.csv --replay
```

Energy requests must stay local. Any attempt to consult the proposer counts as an error before cache or network access. The `no_grants` context uses a temporary configuration with an empty permission list. Other energy lookups require the authorized B08 snapshot. The combined reference digest uses the raw bytes of cases.csv followed by energy.csv, or the completed review file when supplied.

For an `energy` action choose `discover_insights` and `ready_for_tool`. Record metric (`energy` or `co2`) and level (`all`, `alerts`, `high`, `warning`, `normal`). Alerts include high and warning. For a specific building record its B code, use `all` and leave `top` blank. When both readings are requested for one building the map opens on CO₂. For a ranked subset use a positive top count up to 100, including 1 for the highest value. Leave unused fields blank. Other actions must leave all four energy columns blank. Original review sheets without these columns remain valid for the original bank.

Check `coverage` and `errors` before interpreting `exact`. The `energy_view` metric requires the action and all four view fields to match. The `by_status` breakdown counts exact decisions for each expected status. This protocol evaluates routing only.
