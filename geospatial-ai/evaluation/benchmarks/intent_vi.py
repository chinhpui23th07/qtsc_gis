"""Compatibility entry point for the archived Vietnamese benchmark."""

from functools import partial
from pathlib import Path

from . import intent_en as bank
from .intent_en import Case, HumanReview, normalized, read_cases, similarity_flags

BANK = Path(__file__).with_name("intent_vi_v1")
FIXTURES = BANK.parents[2] / "tests/fixtures/geo_intent_vi.json"
development_inputs = partial(bank.development_inputs, bank=BANK)
check_coverage = partial(bank.check_coverage, bank=BANK)
audit = partial(bank.audit, bank=BANK, fixture_path=FIXTURES)


if __name__ == "__main__":
    bank.main(BANK, FIXTURES)
