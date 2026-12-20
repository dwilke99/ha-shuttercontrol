"""Find entities that fit as source for public holidays and school holidays."""
from __future__ import annotations

import re
from typing import Any

DOMAINS = ("calendar", "binary_sensor", "input_boolean", "switch", "schedule", "sensor")

SCHOOL = re.compile(r"schulferien|ferien|schulfrei|school.?free|school.?holiday|school.?vacation|vacation")
PUBLIC = re.compile(r"feiertag|public.?holiday|bank.?holiday|holiday")
WORKDAY = re.compile(r"workday|arbeitstag|werktag")
# device sensors that only carry a matching word, e.g. "..._ferien_batterie"
NOISE = re.compile(r"batter|battery|update|signal|rssi|duty")


def _text(entity: dict[str, Any]) -> str:
    return f"{entity.get('entity_id', '')} {entity.get('name', '')}".lower()


def holiday_candidates(entities: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Sort entities into candidates for school holidays and public holidays.

    ``entities`` holds dicts with entity_id, name and platform (the integration, if known).
    Each candidate gets ``inverted``: True for a workday sensor, which is on on normal days.
    Calendars come first, because tomorrow can be read from them.
    """
    school: list[dict[str, Any]] = []
    public: list[dict[str, Any]] = []
    for entity in entities:
        entity_id = str(entity.get("entity_id", ""))
        domain = entity_id.split(".", 1)[0]
        if domain not in DOMAINS:
            continue
        text = _text(entity)
        if NOISE.search(text):
            continue
        platform = str(entity.get("platform") or "")
        if SCHOOL.search(text):
            school.append({**entity, "inverted": False})
        elif platform == "workday" or WORKDAY.search(text):
            if domain == "binary_sensor":
                public.append({**entity, "inverted": True})
        elif platform == "holiday" or PUBLIC.search(text):
            public.append({**entity, "inverted": False})

    def order(entity: dict[str, Any]) -> tuple[int, str]:
        return (0 if str(entity["entity_id"]).startswith("calendar.") else 1, str(entity["entity_id"]))

    return {"school": sorted(school, key=order), "public": sorted(public, key=order)}


def describe(candidates: list[dict[str, Any]], none_text: str) -> str:
    """Markdown list of candidates for the form description."""
    if not candidates:
        return none_text
    lines = []
    for entity in candidates:
        note = " (umgekehrt / inverted)" if entity.get("inverted") else ""
        lines.append(f"- {entity.get('name') or entity['entity_id']}: `{entity['entity_id']}`{note}")
    return "\n".join(lines)
