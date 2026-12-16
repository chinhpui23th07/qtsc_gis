"""Synthetic development inputs for AI06. Draft expectations never enter model requests."""

import csv
import hashlib
import json
import random
from datetime import date
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from geospatial_ai.orchestration.assistant_tools import TOOLS
from geospatial_ai.schemas._base import Contract
from geospatial_ai.schemas.assistant import Category, ChatReply, ChatRequest, EnergyView, Status, Tool, Turn
from geospatial_ai.schemas.energy import LevelFilter
from geospatial_ai.schemas.geo_intent import Task

BANK = Path(__file__).with_name("routing_v1") / "cases.csv"
ENERGY_BANK = BANK.with_name("energy.csv")
VIEW_FIELDS = set(EnergyView.model_fields)
HISTORY = {
    "choice": Turn(question="We want to plant 45 trees at QTSC.", message=(
        "Do you want to find new planting locations, evaluate proposed sites, "
        "or discover existing tree gaps?")),
    "count": Turn(question="Where should I plant at most 35 trees?",
                  message="How many new trees should I plan for? Give one exact number."),
}


class Label(Contract):
    category: Category
    task: Task | None
    status: Status
    action: Tool | Literal["none", "energy"]
    tree_count: int | None
    metric: Literal["energy", "co2"] | None = None
    level: LevelFilter | None = None
    building_id: str | None = None
    top: int | None = None

    @model_validator(mode="after")
    def compatible(self) -> Self:
        fields = self.model_dump(include=VIEW_FIELDS, exclude_none=True)
        if fields and not {"metric", "level"} <= fields.keys():
            raise ValueError("An energy view needs a metric and a level.")
        ChatReply(request_id="check", model="check", message="check", energy_view=fields or None,
                  **self.model_dump(exclude=VIEW_FIELDS))
        if self.action in TOOLS and TOOLS[self.action].task != self.task:
            raise ValueError("Action and task disagree.")
        if (self.action == "trees") != (self.tree_count is not None):
            raise ValueError("Only a tree form has a confirmed count.")
        return self

    @classmethod
    def from_row(cls, row: dict) -> Self:
        return cls(category=row["category"], task=row["task"] or None, status=row["status"],
                   action=row["action"], tree_count=row["tree_count"] or None,
                   **{name: row.get(name) or None for name in VIEW_FIELDS})

    @classmethod
    def from_reply(cls, reply: ChatReply) -> Self:
        view = reply.energy_view.model_dump() if reply.energy_view else {}
        return cls(**reply.model_dump(include=set(cls.model_fields) - VIEW_FIELDS), **view)


class Case(Contract):
    id: str = Field(pattern=r"^[0-9]{2}$")
    context: Literal["plain", "point", "finding", "choice", "count", "denied", "no_grants"]
    local_only: bool = False
    question: str
    expected: Label

    def request(self) -> ChatRequest:
        prior = HISTORY.get(self.context)
        return ChatRequest(request_id="evaluation", question=self.question, history=[prior] if prior else [],
                           has_point=self.context in ("point", "denied"), has_finding=self.context == "finding")

    def review_input(self) -> dict[str, str]:
        request = self.request()
        return {"question": request.question, "context": self.context,
                "history": json.dumps([t.model_dump() for t in request.history], sort_keys=True)}

    def token(self) -> str:
        return hashlib.sha256(json.dumps(self.review_input(), sort_keys=True).encode()).hexdigest()


def read_bank(path: Path = BANK, *, with_energy: bool = False) -> list[Case]:
    cases = []
    for bank in ([path, ENERGY_BANK] if with_energy else [path]):
        with bank.open(encoding="utf-8", newline="") as source:
            cases.extend(Case(id=row["id"], question=row["question"], context=row["context"],
                              local_only=bank == ENERGY_BANK, expected=Label.from_row(row))
                         for row in csv.DictReader(source))
    if not cases or len({c.id for c in cases}) != len(cases) or len({c.token() for c in cases}) != len(cases):
        raise ValueError("Empty bank, duplicate ID or duplicate request.")
    return cases


def export_review(cases: list[Case], path: Path) -> None:
    order = list(cases)
    random.Random(42).shuffle(order)
    with path.open("x", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=[
            "token", "question", "context", "history", *Label.model_fields,
            "reviewed_by", "reviewed_on", "evidence_ref",
        ])
        writer.writeheader()
        for case in order:
            writer.writerow({"token": case.token(), **case.review_input()})


def reviewed(cases: list[Case], path: Path) -> list[Case]:
    pending = {c.token(): c for c in cases}
    labels = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            case = pending.pop(row["token"], None)
            if not case or any(row[k] != v for k, v in case.review_input().items()):
                raise ValueError("Duplicate, unknown or modified review input.")
            if not row["reviewed_by"].strip() or not row["evidence_ref"].strip():
                raise ValueError("Reviewer and evidence reference are required.")
            date.fromisoformat(row["reviewed_on"])
            labels[case.id] = Label.from_row(row)
    if pending:
        raise ValueError("All cases need independent review.")
    return [c.model_copy(update={"expected": labels[c.id]}) for c in cases]
