"""Import of an ioBroker.shuttercontrol configuration export.

The adapter's admin page saves the instance configuration as JSON (the "native" part of the
instance object, with the shutter rows in "events"). Object ids of ioBroker (hm-rpc.0....)
are replaced by Home Assistant entity ids through a mapping the user confirms.
"""
from __future__ import annotations

import copy
import difflib
import json
import re
from typing import Any

from .defaults import GLOBAL_ENTITY_KEYS, SHUTTER_ENTITY_KEYS

SHUTTER_NAME_SUFFIX = re.compile(r"(:\d+)?\.(LEVEL|STATE)$")
EXAMPLE_IDS = {"hm-rpc.0.MEQ1234567.2.LEVEL", "hm-rpc.0.MEQ1234567.2.STATE"}


class ImportError_(ValueError):
    """The text is not a shuttercontrol configuration."""


def parse_export(text: str) -> dict[str, Any]:
    """Return the adapter configuration ("native" with "events") from an export."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise ImportError_(f"Kein gültiges JSON: {err}") from err
    if isinstance(data, dict) and isinstance(data.get("native"), dict):
        data = data["native"]
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise ImportError_("Keine shuttercontrol-Konfiguration (es fehlt die Liste \"events\").")
    return data


def foreign_ids(config: dict[str, Any]) -> list[dict[str, str]]:
    """All ioBroker object ids of a configuration, with a description, in a stable order."""
    seen: dict[str, dict[str, str]] = {}

    def add(object_id: Any, kind: str, label: str) -> None:
        if not isinstance(object_id, str) or not object_id or object_id in EXAMPLE_IDS:
            return
        if object_id not in seen:
            seen[object_id] = {"id": object_id, "kind": kind, "label": label}

    for row in config.get("events", []):
        name = row.get("shutterName") or row.get("name")
        add(row.get("name"), "cover", f"Rollladen {name}")
    for row in config.get("events", []):
        name = row.get("shutterName") or row.get("name")
        add(row.get("triggerID"), "window", f"Fenster/Tür {name}")
        add(row.get("tempSensor"), "sensor", f"Innentemperatur {name}")
        add(row.get("outsideTempSensor"), "sensor", f"Außentemperatur {name}")
        add(row.get("lightSensor"), "sensor", f"Lichtsensor {name}")
    labels = {
        "HolidayDP": "Urlaub",
        "schoolfreeDP": "Schulferien",
        "triggerAutoLiving": "Auslöser Automatik Wohnbereich",
        "triggerAutoSleep": "Auslöser Automatik Schlafbereich",
        "triggerAutoChildren": "Auslöser Automatik Kinderbereich",
        "lightsensorUpDown": "Helligkeitssensor",
        "alarmWind1": "Alarm Wind 1",
        "alarmWind2": "Alarm Wind 2",
        "alarmRain": "Alarm Regen",
        "alarmFrost": "Alarm Frost",
        "alarmFire": "Alarm Feuer",
    }
    for key in GLOBAL_ENTITY_KEYS:
        add(config.get(key), "global", labels.get(key, key))
    return list(seen.values())


def apply_mapping(config: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    """Replace the ioBroker ids by entity ids; ids without an entity become empty.

    A shutter whose actor has no entity is kept but disabled.
    """
    result = copy.deepcopy(config)
    for key in GLOBAL_ENTITY_KEYS:
        if result.get(key):
            result[key] = mapping.get(result[key], "")
    for row in result.get("events", []):
        for key in SHUTTER_ENTITY_KEYS:
            if row.get(key):
                row[key] = mapping.get(row[key], "")
        if not row.get("name"):
            row["enabled"] = False
        if isinstance(row.get("shutterName"), str):
            # ioBroker fills the name from the object, e.g. "Rollade Büro:4.LEVEL"
            row["shutterName"] = SHUTTER_NAME_SUFFIX.sub("", row["shutterName"]).strip()
    # ioBroker adapter instances have no meaning in Home Assistant
    result["publicHolInstance"] = ""
    result["schoolfreeInstance"] = ""
    result.pop("latitude", None)
    result.pop("longitude", None)
    return result


def _id_words(object_id: str) -> str:
    """Last part of an ioBroker id as words, e.g. "Rollade_Urlaub" -> "rollade urlaub"."""
    tail = object_id.rsplit(".", 1)[-1]
    return tail.replace("_", " ").replace("-", " ").lower()


def suggest(label: str, candidates: dict[str, str], object_id: str | None = None) -> str | None:
    """Best matching entity id for a label (candidates: entity_id -> friendly name)."""
    if not candidates:
        return None
    lowered = {eid: name.lower() for eid, name in candidates.items()}
    target = label.lower()
    for prefix in ("rollladen ", "fenster/tür ", "innentemperatur ", "außentemperatur ", "lichtsensor "):
        if target.startswith(prefix):
            target = target[len(prefix):]
    targets = [target]
    if object_id and not object_id.startswith("hm-rpc."):
        targets.append(_id_words(object_id))
    best, score = None, 0.0
    for eid, name in lowered.items():
        words = eid.split(".", 1)[-1].replace("_", " ")
        ratio = max(
            difflib.SequenceMatcher(None, t, other).ratio() for t in targets for other in (name, words)
        )
        if ratio > score:
            best, score = eid, ratio
    return best if score >= 0.6 else None


HM_ID = re.compile(r"^hm-rpc\.\d+\.([^.]+)\.(\d+)\.([A-Z_]+)$")
HANDLE_STATES = {"closed", "tilted", "open"}


def suggest_homematic(object_id: str, entities: list[dict[str, Any]]) -> str | None:
    """Entity of the same Homematic device for an hm-rpc id.

    ``entities`` holds dicts with entity_id, device_class, state and identifiers (the device
    identifiers as one string, e.g. "('homematicip_local', 'OEQ0222368@ccu2-BidCos-RF')").
    The device serial in the ioBroker id is the same as in the identifiers of the integrations
    Homematic(IP) Local and homematic.
    """
    match = HM_ID.match(object_id)
    if not match:
        return None
    serial, _channel, datapoint = match.groups()
    serial = serial.lower()
    same = [e for e in entities if serial in str(e.get("identifiers", "")).lower()]

    def domain(e: dict[str, Any]) -> str:
        return str(e["entity_id"]).split(".", 1)[0]

    def pick(found: list[dict[str, Any]]) -> str | None:
        return min((str(e["entity_id"]) for e in found), key=len) if found else None

    if datapoint == "LEVEL":
        return pick([e for e in same if domain(e) == "cover"])
    if datapoint == "STATE":
        # a window handle reports closed/tilted/open (0/1/2 in ioBroker), a contact true/false
        handles = [e for e in same if domain(e) == "sensor" and e.get("state") in HANDLE_STATES]
        if handles:
            return pick(handles)
        return pick(
            [
                e
                for e in same
                if domain(e) == "binary_sensor" and e.get("device_class") in ("window", "door", "opening")
            ]
        )
    if datapoint in ("ACTUAL_TEMPERATURE", "TEMPERATURE"):
        return pick([e for e in same if domain(e) == "sensor" and e.get("device_class") == "temperature"])
    if datapoint in ("CURRENT_ILLUMINATION", "ILLUMINATION", "BRIGHTNESS", "LUX"):
        found = [e for e in same if domain(e) == "sensor" and e.get("device_class") == "illuminance"]
        plain = [
            e
            for e in found
            if not any(w in str(e["entity_id"]) for w in ("hochste", "niedrigste", "durchschnitt", "highest", "lowest", "average"))
        ]
        return pick(plain or found)
    return None


_UMLAUTS = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})
_NOISE = {"rollade", "rollladen", "rolladen", "level", "state"}


def _tokens(text: str) -> set[str]:
    words = re.split(r"[^a-z0-9]+", text.lower().translate(_UMLAUTS))
    return {w for w in words if len(w) > 2 and w not in _NOISE}


def suggest_replacement_contact(label: str, entities: list[dict[str, Any]], used: set[str]) -> str | None:
    """A Homematic window contact for a contact whose ioBroker device is not in Home Assistant.

    Devices are often replaced when moving (e.g. a contact by a window handle). Candidates are
    Homematic window contacts that no other id uses; the one sharing the most words of the
    shutter's name (room, "tür") with its entity id wins. A tie gives no suggestion.
    """
    if label.lower().startswith("fenster/tür "):
        label = label[len("fenster/tür "):]
    words = _tokens(label)
    scores: dict[str, int] = {}
    for e in entities:
        eid = str(e["entity_id"])
        if eid in used or not eid.startswith("binary_sensor."):
            continue
        if "homematic" not in str(e.get("identifiers", "")).lower():
            continue
        if e.get("device_class") not in ("window", "door", "opening"):
            continue
        score = sum(1 for w in words if w in eid)
        if score:
            scores[eid] = score
    if not scores:
        return None
    best = max(scores.values())
    winners = [eid for eid, score in scores.items() if score == best]
    return winners[0] if len(winners) == 1 else None
