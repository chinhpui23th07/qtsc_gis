"""Audit the T35a question bank. Never print held-out questions or answers."""

import argparse
import csv
import json
import re
import unicodedata
from collections import Counter
from datetime import date
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path
from typing import Literal, Self

from pydantic import ValidationError, model_validator

from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.geo_intent import GeoIntentSchema

BANK = Path(__file__).with_name("intent_en_v1")
FIXTURES = BANK.parents[2] / "tests/fixtures/geo_intent_en.json"
Challenge = Literal["paraphrase", "ambiguous", "insufficient", "conflict"]


class HumanReview(Contract):
    source: Literal["human_annotation"]
    reviewed_by: Text
    reviewed_on: date
    evidence_ref: Text
    reference: GeoIntentSchema


class Case(Contract):
    id: Text
    family: Text
    challenge: Challenge
    source: Literal["proposal_4_5", "proposal_4_10", "synthetic"]
    utterance: Text
    status: Literal["unverified", "verified"]
    review: HumanReview | None

    @model_validator(mode="after")
    def check_review(self) -> Self:
        if (self.status == "verified") != (self.review is not None):
            raise ValueError("Review and status disagree")
        if self.review and self.review.reference.utterance != self.utterance:
            raise ValueError("Review belongs to a different question")
        return self


def normalized(text: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold()))


def read_cases(path: Path) -> list[Case]:
    cases = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            cases.append(Case.model_validate_json(line))
        except ValidationError as exc:
            fields = [error["loc"] for error in exc.errors(include_input=False)]
            raise ValueError(f"{path.name} line {line_number}, invalid fields {fields}") from None
    return cases


def development_inputs(*, bank: Path = BANK) -> list[tuple[str, str]]:
    """Only utterances go to the parser. IDs are for joining outputs later."""
    return [(case.id, case.utterance) for case in read_cases(bank / "dev.jsonl")]


def check_coverage(dev: list[Case], *, bank: Path = BANK) -> dict[str, int]:
    """Check the design matrix independently of any human intent labels."""
    with (bank / "scenarios.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    expected = {f"D{i:02d}" for i in range(1, 61)}
    if len(rows) != len(expected) or {row["family"] for row in rows} != expected:
        raise ValueError("Expected one scenario per family D01 through D60")
    if any(not row[k].strip() for row in rows for k in ("scenario", "domain")):
        raise ValueError("Missing scenario or domain")
    targets = {"DIS": 15, "OPT": 15, **{f"EP{i:02d}": 3 for i in range(1, 11)}}
    if Counter(row["coverage"] for row in rows) != targets:
        raise ValueError("Unexpected distribution of development scenarios")
    variants = Counter((c.family, c.id) for c in dev)
    if variants != Counter((f, f + suffix) for f in expected for suffix in "ab"):
        raise ValueError("Expected exactly two variants per development family")
    return {group: count * 2 for group, count in targets.items()}


def similarity_flags(dev: list[Case], holdout: list[Case]) -> dict:
    """Flag near duplicates for review. Keep held-out text and identifiers private."""
    def fold(text: str) -> str:
        plain = unicodedata.normalize("NFD", normalized(text)).replace("đ", "d")
        return re.sub(r"\d+", "#", "".join(c for c in plain if not unicodedata.combining(c)))

    folded = {c.id: fold(c.utterance) for c in dev + holdout}

    def similar(a: Case, b: Case) -> bool:
        comparison = SequenceMatcher(None, folded[a.id], folded[b.id])
        return comparison.quick_ratio() >= 0.70 and comparison.ratio() >= 0.70

    return {
        "dev_pairs": [
            [a.id, b.id] for a, b in combinations(dev, 2)
            if a.family != b.family and similar(a, b)
        ],
        "cross_split_count": sum(similar(a, b) for a in dev for b in holdout),
    }


def audit(dev: list[Case], holdout: list[Case], *, require_reviewed: bool = False,
          bank: Path = BANK, fixture_path: Path = FIXTURES) -> dict:
    fixtures = json.loads(fixture_path.read_text(encoding="utf-8"))["cases"]
    seen_text = {normalized(case["utterance"]) for case in fixtures.values()}
    seen_ids = set()
    families = {}
    summary = {}
    for split, cases in (("dev", dev), ("holdout", holdout)):
        counts = Counter()
        for case in cases:
            key = normalized(case.utterance)
            if case.id in seen_ids:
                raise ValueError(f"Duplicate ID {case.id}")
            if not key or key in seen_text:
                raise ValueError(f"Empty or duplicate question including T22 at {case.id}")
            seen_ids.add(case.id)
            seen_text.add(key)
            if families.setdefault(case.family, (split, case.challenge)) != (split, case.challenge):
                raise ValueError(f"Family crosses splits or challenges at {case.id}")
            counts[case.family] += 1
        if {c.challenge for c in cases} != {"paraphrase", "ambiguous", "insufficient", "conflict"}:
            raise ValueError(f"Missing challenge coverage in {split}")
        if any(size < 2 for size in counts.values()):
            raise ValueError(f"Missing paraphrase in {split}")
        pending = sum(c.status == "unverified" for c in cases)
        summary[split] = dict(questions=len(cases), families=len(counts), unverified=pending)
    summary["dev"]["coverage"] = check_coverage(dev, bank=bank)
    if require_reviewed and any(item["unverified"] for item in summary.values()):
        raise ValueError("Unverified questions remain. No benchmark score permitted.")
    return summary


def main(bank: Path = BANK, fixtures: Path = FIXTURES) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-reviewed", action="store_true")
    parser.add_argument("--similarity", action="store_true", help="Report potential near duplicates")
    args = parser.parse_args()
    try:
        dev = read_cases(bank / "dev.jsonl")
        holdout = read_cases(bank / "holdout.jsonl")
        result = audit(dev, holdout, require_reviewed=args.require_reviewed,
                       bank=bank, fixture_path=fixtures)
        if args.similarity:
            result["similarity"] = similarity_flags(dev, holdout)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
