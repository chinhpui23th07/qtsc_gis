"""Local-only Ask AI lookups over the same whole-site selection as Discover."""

import asyncio
import re
from pathlib import Path

from geospatial_ai.agents.assistant import validate_chat
from geospatial_ai.schemas.energy import LevelFilter
from geospatial_ai.schemas.assistant import ChatReply, ChatRequest, EnergyView, Status

ELECTRICITY = re.compile(
    r"\b(?:energy|electricity(?! poles?\b)|electric(?:al)? (?:use|consumption)|kwh|"
    r"power (?:usage|use|consumption|demand))\b"
)
CARBON = re.compile(r"\b(?:co[₂2]|carbon(?: dioxide)?|emissions?)\b")
BUILDING = re.compile(r"\bb[0-9]{3}\b", re.I)
MODEL = "Local · Energy & Carbon"


def energy_question(question: str) -> bool:
    text = " ".join(question.casefold().split())
    return bool(ELECTRICITY.search(text) or CARBON.search(text))


def public_context(body: ChatRequest) -> ChatRequest:
    # A local lookup ends the previous model conversation, including pending clarifications.
    for i in range(len(body.history) - 1, -1, -1):
        if energy_question(body.history[i].question):
            return body.model_copy(update={"history": body.history[i + 1:]})
    return body


def _reply(body: ChatRequest, status: Status, message: str, view: EnergyView | None = None) -> ChatReply:
    general = status == "answerable"
    return ChatReply(request_id=body.request_id, model=MODEL, message=message, status=status,
                     category="general" if general else "gis", task=None if general else "discover_insights",
                     action="energy" if view else "none", energy_view=view)


def _parse(body: ChatRequest, root: Path) -> ChatReply | EnergyView:
    text = " ".join(body.question.casefold().split()).strip(" .?!")

    def has(pattern: str) -> bool:
        return bool(re.search(r"\b(?:" + pattern + r")\b", text))

    carbon = bool(CARBON.search(text))
    electricity = bool(ELECTRICITY.search(text))
    if re.fullmatch(r"(?:what is|define|explain) (?:co[₂2]|carbon dioxide|grid co[₂2]|kwh|energy|electricity)", text):
        definition = ("CO₂ is carbon dioxide. Discover estimates daily grid CO₂ by multiplying "
                      "grid electricity by its emission factor." if carbon else
                      "Discover measures daily electricity use in kilowatt-hours (kWh).")
        return _reply(body, "answerable", definition)
    if has(r"poem|song|story|joke|recipe|sports?|drinks?|kinetic|potential energy"):
        return ChatReply(request_id=body.request_id, model=MODEL, category="out_of_scope", status="unsupported",
                         message="This tool covers daily building electricity and grid CO₂ at QTSC.")
    if has(r"not|don['’]t|never|avoid|exclude|except|without|instead of"):
        return _reply(body, "ambiguous", "Which electricity or grid CO₂ results would you like to see? "
                      "Choose a building, a ranking or a single alert level.")
    if has(r"optimi[sz]\w*|minimi[sz]\w*|reduc\w*|lower\w*|cut\w*|sav\w*|recommend\w*|suggest\w*|"
           r"should|what can (?:i|we) do|what[- ]if|simulat\w*|install\w*|improv\w*|forecast\w*|predict\w*|future|tomorrow|"
           r"flood\w*|fires?|control|turn off|switch off|subscribe|notify|send"):
        return _reply(body, "unsupported", "Discover supports daily readings, rankings and threshold alerts only. "
                     "It cannot plan changes, predict outcomes or run automated actions.")
    if has(r"live|real[- ]?time|now|current\w*|today|yesterday|hour\w*|week\w*|month\w*|year\w*|"
           r"histor\w*|trend\w*|chang\w*|spikes?|anomal\w*|unusual\w*|increase\w*|decrease\w*|"
           r"sensors?|iot|mqtt|indoor|ppm|air quality|concentration|traffic|vehicles?|transport|"
           r"costs?|bills?|price|per (?:person|capita|square)|intensity"):
        return _reply(body, "data_gap", "Only one day of building electricity use and grid CO₂ is available. "
                     "Alerts compare daily totals with fixed thresholds.")
    if has(r"selected|drawn|polygon|near\w*|this area|my area|radius|zone|district"):
        return _reply(body, "needs_input", "Ask AI covers all of QTSC. For a smaller area, open Discover, "
                     "choose Energy & Carbon and draw the area.")
    ids = {key.upper() for key in BUILDING.findall(text)}
    if has(r"tma"):
        from geospatial_ai.adapters.qtsc_energy import SETTINGS, EnergySettings

        settings = EnergySettings.model_validate_json((root / SETTINGS).read_bytes())
        ids.add(settings.reference_building_id)
    if has(r"trees?|parking|poles?|boundar\w*|routes?|roads?|streets?") or len(ids) > 1:
        return _reply(body, "ambiguous", "Ask for one building ID or one QTSC-wide electricity or grid CO₂ ranking.")
    if carbon and electricity and not ids:
        return _reply(body, "ambiguous", "Which ranking should I show first, electricity use or grid CO₂?")
    if (has(r"lowest|least|bottom|average|mean|median|sum|combined|compare|comparison|power plants?|"
           r"renewable\w*|solar|gas|peak|cause\w*|efficien\w*|footprint|offset\w*")
            or (has("total") and not ids) or (has("why") and not (ids and has(r"high|warning|normal|flagged")))):
        return _reply(body, "unsupported", "Ask for a building reading, a descending ranking or a threshold alert.")
    match = re.search(r"\btop[ -]?([0-9]+)\b", text)
    top = int(match[1]) if match else 1 if has(r"most|highest|largest|biggest") else None
    remainder = text[:match.start()] + text[match.end():] if match else text
    remainder = re.sub(r"\b(?:co2|tma (?:tower )?lab 6)\b", "", BUILDING.sub("", remainder))
    if (has(r"top (?:one|two|three|four|five|six|seven|eight|nine|ten)")
            or re.search(r"[0-9<>%]", remainder) or (top is not None and not 1 <= top <= 100)
            or (ids and top is not None)):
        return _reply(body, "ambiguous", "Use one building ID such as B137, the configured alert levels "
                     "or a top count from 1 to 100 for the available day.")
    if re.search(r"\b(?:in|at|within|for)\s+(?!qtsc\b|the\b|all\b|building|high\b|normal\b|warn|alert|"
                 r"co[₂2]\b|electric|energy|top\b|grid\b|carbon\b|emission|b\d{3}\b|tma\b)[a-z]+", text):
        return _reply(body, "needs_input", "Specify a building ID such as B137 or ask for all of QTSC.")
    if not ids and not has(r"buildings?|qtsc|rank\w*|list|show|map|find|display|top|highest|most|largest|"
                           r"biggest|high|excessive|critical|warning\w*|normal|alerts?|thresholds?|exceed\w*|"
                           r"flagged|consum\w*|usage|use|levels?|readings?|where|which") and not re.fullmatch(
            r"(?:what about )?(?:co[₂2]|carbon(?: dioxide)?|electricity|energy|emissions?)", text):
        return _reply(body, "ambiguous", "Do you want a building reading, a ranking or threshold alerts for QTSC?")
    high = has(r"high|excessive|critical|red")
    warning = has(r"warnings?|amber")
    normal = has(r"normal")
    if normal and (high or warning or has(r"alerts?")):
        return _reply(body, "ambiguous", "Choose Normal, Warning, High or Alerts (Warning and High).")
    level: LevelFilter = "all"
    if not ids:
        if high and warning:
            level = "alerts"
        elif high or warning or normal:
            level = "high" if high else "warning" if warning else "normal"
        elif has(r"alerts?|thresholds?|exceed\w*|flagged"):
            level = "alerts"
    return EnergyView(metric="co2" if carbon else "energy", building_id=next(iter(ids), None),
                      level=level, top=top)


async def local_answer(body: ChatRequest, root: Path) -> ChatReply:
    # Only this local branch recognizes building IDs. It never calls a model.
    validate_chat(body.model_copy(update={"question": BUILDING.sub("building", body.question), "history": []}))

    from pyproj.exceptions import ProjError
    from shapely.errors import GEOSException

    from geospatial_ai.insights.energy import UNITS
    from geospatial_ai.orchestration.energy import discover_energy_area
    from geospatial_ai.schemas.discovery import DiscoveryRequest

    try:
        view = _parse(body, root)
        if isinstance(view, ChatReply):
            return view
        report, _, _ = await asyncio.to_thread(discover_energy_area, DiscoveryRequest(scope="whole_site"), root)
    except (PermissionError, LookupError):
        return _reply(body, "access_denied", "Cannot verify access to the QTSC building data.")
    except (OSError, ValueError, GEOSException, ProjError):
        return _reply(body, "data_gap", "Cannot verify the daily readings or thresholds. Try again later.")

    carbon = view.metric == "co2"
    both = ELECTRICITY.search(body.question.casefold()) and CARBON.search(body.question.casefold())
    title = f"QTSC · {report.source['day_local']}"
    ranking = report.rankings["co2_kg_day" if carbon else "energy_kwh_day"]
    if not ranking.items:
        return _reply(body, "data_gap", f"{title} · No buildings in this selection.")
    if view.building_id:
        lines = []
        for key, table in report.rankings.items():
            if not both and table is not ranking:
                continue
            item = next((row for row in table.items if row.reading.building_id == view.building_id), None)
            if not item:
                return _reply(body, "data_gap", f"{title} · No reading for this building ID.")
            lines.append(f"{item.value:,.2f} {UNITS[key]} (#{item.rank}, {item.level.title()}). {item.reason}")
        return _reply(body, "ready_for_tool", f"{title} · {view.building_id}. " + " ".join(lines), view)

    rows = ranking.select(view.level)
    leaders = ranking.select(view.level, top=view.top)
    limits = ranking.thresholds
    units = UNITS[ranking.metric]
    label = "Grid CO₂" if carbon else "Electricity"
    summary = (f"{title} · {label}. {view.level.title()} · {len(rows)} of {len(ranking.items)} buildings. "
               f"Warning ≥ {limits.warning_from:,.2f}, High ≥ {limits.high_from:,.2f} {units}.")
    if leaders:
        preview = ", ".join(f"#{row.rank} {row.reading.building_id} ({row.value:,.2f})" for row in leaders[:5])
        summary += f" {preview} {units}."
        if len(leaders) > 5:
            summary += f" Open the map to see all {len(leaders)} matches."
    return _reply(body, "ready_for_tool", summary, view)
