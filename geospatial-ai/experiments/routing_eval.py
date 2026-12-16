"""AI06 routing evaluation. Offline by default, no server or map required."""

import argparse
import asyncio
import hashlib
import json
import re
import tempfile
from collections import Counter
from pathlib import Path
from shutil import copyfile
from time import perf_counter

from pydantic import Field

from evaluation.benchmarks.routing import BANK, ENERGY_BANK, Case, Label, export_review, read_bank, reviewed
from evaluation.metrics.routing import score
from geospatial_ai.agents import assistant as cloud
from geospatial_ai.orchestration.assistant import suggest
from geospatial_ai.schemas._base import Contract
from geospatial_ai.schemas.assistant import ChatRequest

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "evaluation/local/ai06"
MAX_CALLS = 3
# A change in prompt, transport or inference settings invalidates old proposals.
PROVIDER_VERSION = hashlib.sha256(Path(cloud.__file__).read_bytes()).hexdigest()


def keyword(question: str) -> str:
    """Small deterministic control independent of the expected labels and T23."""
    for pattern, action in (
        (r"what is|define|hello|hi|concept", "general"),
        (r"song|poem|recipe", "out_of_scope"),
        (r"flood\w*|chargers?", "unsupported"),
        (r"rank\w*|finding", "explain_rank"),
        (r"nearby|alternative", "nearby"),
        (r"explain|why", "explain_pole"),
        (r"poles?", "pole"),
        (r"parking", "parking"),
        (r"boundary|perimeter", "boundary"),
        (r"plant\w*|shade|tree sites", "trees"),
        (r"walking|pedestrian", "scan_routes"),
        (r"trees?|treeless", "scan_gaps"),
    ):
        if re.search(r"\b(?:" + pattern + r")\b", question, re.I):
            return action
    return "clarify"


class NotSampled(Exception):
    pass


class Record(Contract):
    key: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: str
    model: str = Field(pattern=r"^[a-zA-Z0-9_./:-]{1,150}$")
    elapsed_ms: int = Field(ge=0)


class Proposals:
    """Budget actual attempts, replay only validated actions, never persist free text."""

    def __init__(self, mode: str, budget: int, cache: Path):
        if mode not in ("baseline", "live", "replay") or not 0 <= budget <= MAX_CALLS:
            raise ValueError("Invalid evaluation mode or call budget.")
        self.mode = mode
        self.remaining = budget if mode == "live" else 0
        self.cache = cache
        self.calls = 0
        self.hits = 0
        self.origin = "local"
        self.proposal = None
        self.elapsed_ms = None

    async def __call__(self, body: ChatRequest, root: Path, tools: str) -> tuple[cloud.Suggestion, str]:
        if self.mode == "baseline":
            self.origin = "keyword"
            self.proposal = keyword(body.question)
            return cloud.Suggestion(action=self.proposal, message="Offline proposal."), "keyword"
        payload = [PROVIDER_VERSION, cloud.MODEL, cloud.PROMPT, tools, body.question,
                   [t.model_dump() for t in body.history]]
        key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        path = self.cache / (key + ".json")
        if path.is_file():
            saved = Record.model_validate_json(path.read_bytes())
            if saved.key != key:
                raise ValueError("Mismatched cache entry.")
            choice = cloud.Suggestion(action=saved.action, message="Replayed proposal.")
            self.origin = "cache"
            self.hits += 1
        else:
            if not self.remaining:
                raise NotSampled
            self.origin = "live"
            self.calls += 1
            self.remaining -= 1
            started = perf_counter()
            try:
                # Use the actual provider implementation. The denied context alters only GIS access.
                choice, model = await cloud.propose(body, ROOT, tools)
            except cloud.AssistantError:
                self.remaining = 0
                raise
            finally:
                self.elapsed_ms = round((perf_counter() - started) * 1000)
            saved = Record(key=key, action=choice.action, model=model, elapsed_ms=self.elapsed_ms)
            self.cache.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as stream:
                stream.write(saved.model_dump_json() + "\n")
        self.proposal = saved.action
        self.elapsed_ms = saved.elapsed_ms
        return choice, saved.model


async def reject_provider(*args):
    """A routing regression must never send an energy case to a provider or its cache."""
    raise cloud.AssistantError("unexpected_provider")


def no_grants_root(folder: Path) -> Path:
    # Keep the catalog configuration valid so missing permissions differ from a missing snapshot.
    sandbox = folder / "no-grants"
    configs = sandbox / "configs"
    configs.mkdir(parents=True)
    for name in ("qtsc_discovery.json", "qtsc_energy_demo.json"):
        copyfile(ROOT / "configs" / name, configs / name)
    (configs / "qtsc_discovery_grants.local.json").write_text("{}", encoding="utf-8")
    return sandbox


async def evaluate(cases: list[Case], provider: Proposals, root: Path = ROOT) -> dict:
    results = {}
    rows = []
    errors = []
    skipped = []
    local = set()
    with tempfile.TemporaryDirectory(prefix="ai06-") as empty:
        roots = {"denied": Path(empty)}
        if any(case.context == "no_grants" for case in cases):
            roots["no_grants"] = no_grants_root(Path(empty))
        for case in cases:
            provider.origin, provider.proposal, provider.elapsed_ms = "local", None, None
            try:
                reply = await suggest(case.request(), roots.get(case.context, root),
                                      provider=reject_provider if case.local_only else provider)
            except NotSampled:
                skipped.append(case.id)
                continue
            except cloud.AssistantError as exc:
                errors.append({"id": case.id, "code": str(exc), "elapsed_ms": provider.elapsed_ms})
                continue
            label = Label.from_reply(reply)
            results[case.id] = label
            if provider.origin == "local":
                local.add(case.id)
            rows.append({"id": case.id, "origin": provider.origin, "model": reply.model,
                         "proposal": provider.proposal, "elapsed_ms": provider.elapsed_ms,
                         "prediction": label.model_dump()})
    external = [c for c in cases if c.id not in local and not c.local_only]
    external_results = {k: v for k, v in results.items() if k not in local}
    return {
        "mode": provider.mode, "attempts": provider.calls, "cache_hits": provider.hits,
        "local_only": sorted(local), "errors": errors, "skipped": skipped,
        "models": dict(Counter(row["model"] for row in rows)),
        "all_routes": score(cases, results),
        "energy_routes": score([c for c in cases if c.local_only],
                               {c.id: results[c.id] for c in cases if c.local_only and c.id in results}),
        "provider_routes": score(external, external_results),
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", type=int, choices=range(1, MAX_CALLS + 1), help="Maximum new provider attempts")
    mode.add_argument("--replay", action="store_true", help="Use saved proposals and local rules only")
    mode.add_argument("--export-review", type=Path, help="Create a shuffled blank CSV and exit")
    parser.add_argument("--reviews", type=Path, help="Score with a fully annotated independent CSV")
    parser.add_argument("--with-energy", action="store_true", help="Include the local Energy & Carbon cases")
    parser.add_argument("--output", type=Path, help="Create a new JSON report instead of printing it")
    args = parser.parse_args()
    if args.export_review and (args.reviews or args.output):
        parser.error("Export and scoring are separate operations.")
    if args.output and args.output.exists():
        parser.error("Choose a new report path.")
    try:
        cases = read_bank(with_energy=args.with_energy)
        if args.export_review:
            export_review(cases, args.export_review)
            return
        if args.reviews:
            cases = reviewed(cases, args.reviews)
        provider = Proposals("live" if args.live else "replay" if args.replay else "baseline",
                             args.live or 0, CACHE)
        report = asyncio.run(evaluate(cases, provider))
        report["reference"] = "review_file" if args.reviews else "unreviewed_draft"
        reference = (args.reviews or BANK).read_bytes()
        if args.with_energy and not args.reviews:
            reference += ENERGY_BANK.read_bytes()
        report["reference_sha256"] = hashlib.sha256(reference).hexdigest()
        report["with_energy"] = args.with_energy
        report["provider_version"] = PROVIDER_VERSION
        data = json.dumps(report, indent=2) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as target:
                target.write(data)
            print(f"Saved {args.output}. Provider attempts: {provider.calls}. Cache hits: {provider.hits}.")
        else:
            print(data, end="")
        if report["errors"]:
            raise SystemExit(1)
    except (KeyError, OSError, ValueError, AttributeError) as exc:
        parser.error(f"Invalid input or unreadable file ({type(exc).__name__}). Check bank, reviews and cache.")


if __name__ == "__main__":
    main()
