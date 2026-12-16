# English intent benchmark v1

[120 development questions](QUESTIONS.md) · [Scenario matrix](scenarios.csv) · [T23 diagnostics](../../reports/T23.md)

## Scope

The English bank is the active bank for the Spatial Insight Engine. The original Vietnamese files remain available for historical comparisons. D01–D60 preserve the development scenarios, with two independently presented English phrasings per scenario. Each question is a synthetic adaptation. Proper names and identifiers retain their original spelling. Do not combine the two languages as independent evidence.

| Design category | Families | Questions |
|---|---:|---:|
| Discover Insights (DIS) | 15 | 30 |
| Evaluate Proposal (EP01–EP10, three families each) | 30 | 60 |
| Spatial Optimization (OPT) | 15 | 30 |

The separate English holdout contains 12 synthetic requests in six pairs. The development runner passes only question text to each parser. IDs, challenge tags, scenario names, coverage groups and reviews stay outside model inputs. The holdout is separated by convention and is stored in the same project. It is unsuitable for an independent blind evaluation. For that purpose, collect unseen English questions from domain practitioners.

## Review procedure

1. Present each utterance individually in shuffled order. Hide the second variant, parser predictions, IDs and design metadata. Assign an independent domain reviewer.
2. Choose `discover_insights` for current conditions, `evaluate_proposal` for a proposed change or its evidence, or `spatial_optimization` for a search or allocation objective. If multiple tasks are equally plausible, record a null task and a task clarification. Coverage categories are for planning only.
3. Provide an exact [GeoIntentSchema](../../../src/geospatial_ai/schemas/geo_intent.py) reference. Quote actions, entities, geography, time, goals, metrics, constraints and priorities verbatim. Separate object counts from identifiers, money, duration and distance. Keep comparison operators and units. Record `missing`, `ambiguous` or `conflict` only when an answer is needed. Missing GIS measurements may block execution even when the question itself is clear.
4. Compare the two annotations in each family. Resolve disagreements with a domain reviewer. Leave unresolved records at `status=unverified` with `review=null`. Never use AI output or the examples in tests as approved labels.
5. For an approved record, set `status=verified` and supply a review with `source=human_annotation`, reviewer ID in `reviewed_by`, ISO date in `reviewed_on`, a record identifier in `evidence_ref` and the full `reference`. Version and hash the reviewed copy separately. Human review is required to verify identity and meaning.

## Evaluation protocol

Run from `geospatial-ai/`. The structural audit checks matching variants, normalized duplicates, distribution and family isolation. Similarity at or above 0.70 after accent and digit normalization flags possible duplicates. Inspect meaning separately. The three contrast groups D06/D13, D30/D31 and D53/D54 deliberately vary the threshold, distance model or objective.

```bash
.venv/bin/python -m evaluation.benchmarks.intent_en --similarity
.venv/bin/python -m experiments.intent_dev
.venv/bin/python -m experiments.intent_dev --score
```

The last command requires complete reviews in both splits and scores only development inputs. It currently refuses to score. Freeze model, instructions, code, run parameters and approved reference versions before a separate held-out run. Treat changes prompted by development errors as tuning.

| Proposed pilot criterion | Method |
|---|---|
| 100% valid | Round-trip through the schema and match the original question exactly. |
| ≥85% task accuracy | Count exact task matches, including null when appropriate. |
| ≥85% parameter micro-F1 | Compare field and value pairs. Split lists into individual entries and preserve count values and quotes. |
| ≥80% clarification micro-F1 | Compare field and reason pairs. |
| ≥80% pair consistency | Require both predictions to match their own reviewed task and clarification set. |
| Zero count or unit errors | Compare object counts and recognized units by field. Review unmatched units and spelling variants manually. |

Micro-F1 uses twice the number of matches divided by the total number of predicted and reference entries. Each match is local to one question. A zero denominator yields null. Invalid outputs count as missing predictions. Passing the schema or agreeing across two phrasings does not establish accuracy.

## Initial unreviewed snapshot

| File | SHA-256 |
|---|---|
| dev.jsonl | `5dcb2f52018e9ea34a85ef12a0e095bc4f42c40e8d7bc25814bf986f28341424` |
| holdout.jsonl | `a0180abf372a43a0430b5eea875aff8e31d90ae590ab94235eccc3f92175803c` |
