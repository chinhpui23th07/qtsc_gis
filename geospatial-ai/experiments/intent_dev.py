"""Run English development diagnostics. Do not expose any held-out inputs to parsers."""

import argparse
import json
from collections import Counter

from evaluation.baselines.keyword import keyword_baseline
from evaluation.benchmarks.intent_en import BANK, audit, development_inputs, read_cases
from evaluation.metrics.intent import score
from geospatial_ai.agents.goals import answer_goal, decompose_goal, goal_question
from geospatial_ai.agents.intent import parse_intent
from geospatial_ai.schemas.geo_intent import GeoIntentSchema


def evaluate(parser, inputs):
    predictions = {}
    for key, text in inputs:
        try:
            result = GeoIntentSchema.model_validate_json(parser(text).model_dump_json())
            predictions[key] = result if result.utterance == text else None
        except ValueError:
            predictions[key] = None
    return predictions


def diagnostics(predictions):
    valid = [p for p in predictions.values() if p is not None]
    disagreements = [
        key[:-1] for key, first in predictions.items()
        if key.endswith("a") and first and (second := predictions.get(key[:-1] + "b"))
        and first.task != second.task
    ]
    return {
        "inputs": len(predictions),
        "valid": len(valid),
        "unclassified": sum(p.task is None for p in valid),
        "needs_clarification": sum(bool(p.clarifications) for p in valid),
        "reasons": dict(Counter(c.reason for p in valid for c in p.clarifications)),
        "invalid_ids": [key for key, value in predictions.items() if value is None],
        "task_disagreements_between_variants": disagreements,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--question", help="Parse one English request locally")
    cli.add_argument("--answer", action="append", default=[], metavar="FIELD=VALUE",
                     help="Answer one pending field. Repeat for additional turns.")
    modes.add_argument("--score", action="store_true", help="Require approved labels")
    args = cli.parse_args()
    if args.answer and args.question is None:
        cli.error("--answer requires --question")
    if args.question is not None:
        try:
            result = decompose_goal(parse_intent(args.question))
            for reply in args.answer:
                field, _, value = reply.partition("=")
                result = answer_goal(result, field, value)
        except ValueError as error:
            cli.error(str(error))
        print(json.dumps({**result.model_dump(), "question": goal_question(result)},
                         ensure_ascii=False, indent=2))
        return
    inputs = development_inputs()
    references = None
    if args.score:
        references = read_cases(BANK / "dev.jsonl")
        try:
            audit(references, read_cases(BANK / "holdout.jsonl"), require_reviewed=True)
        except ValueError as error:
            cli.error(str(error))
    report = {}
    for name, parser in (("keyword", keyword_baseline), ("english_rules", parse_intent)):
        predictions = evaluate(parser, inputs)
        report[name] = score(references, predictions) if references else diagnostics(predictions)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
