"""Write strings.json and the translations of the integration.

Run from the repository root: python scripts/gen_translations.py
"""
from __future__ import annotations

import json
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "custom_components" / "shuttercontrol"

AREAS = {
    "living": ("Living", "Wohnbereich", "Living area"),
    "sleep": ("Sleep", "Schlafbereich", "Sleeping area"),
    "children": ("Children", "Kinderbereich", "Children's area"),
}

# key -> (German, English)
GENERAL = {
    "astroDelayUp": ("Verzögerung nach Sonnenaufgang / Ende goldene Stunde", "Delay after sunrise / end of golden hour"),
    "astroDelayDown": ("Verzögerung nach Sonnenuntergang / goldener Stunde", "Delay after sunset / golden hour"),
    "driveDelayUpAstro": ("Pause zwischen zwei Rollläden bei Astro-Fahrten", "Pause between two shutters on astro drives"),
    "sunProtEndElevation": ("Sonnenschutz beenden unter Sonnenhöhe", "End sun protection below sun elevation"),
    "betweenPositionTime": ("Zeit, zu der aus der Zwischenposition ganz geschlossen wird", "Time to close completely from the intermediate position"),
    "LateAllDown": ("Abends alle Rollläden zusätzlich spät schließen", "Additionally close all shutters late in the evening"),
    "LateAllDownTime": ("Zeit für das späte Schließen", "Time of the late closing"),
    "SummerStart": ("Sommer beginnt (TT.MM.)", "Summer starts (DD.MM.)"),
    "SummerEnd": ("Sommer endet (TT.MM.)", "Summer ends (DD.MM.)"),
    "XMasStart": ("Weihnachtszeit beginnt (TT.MM.)", "Christmas time starts (DD.MM.)"),
    "XMasEnd": ("Weihnachtszeit endet (TT.MM.)", "Christmas time ends (DD.MM.)"),
    "noGoTime": ("Sperrzeit nach einer Fahrt, in der nicht automatisch hochgefahren wird", "Time after a drive without automatic opening"),
    "satIsWeek": ("Samstag zählt als Werktag", "Saturday counts as a weekday"),
    "HolidayDP": ("Schalter Urlaub (Wochenendzeiten an allen Tagen)", "Holiday switch (weekend times every day)"),
    "schoolfreeDP": ("Schalter Schulfrei", "School-free switch"),
    "currentShutterState": ("Handbetrieb erst nach einer Wartezeit prüfen", "Check manual mode only after a waiting time"),
    "currentShutterStateTime": ("Wartezeit (Laufzeit des Rollladens)", "Waiting time (run time of the shutter)"),
    "shutterStateRound": ("Positionen runden auf", "Round positions to"),
    "blockManuMode": ("Handbetrieb nicht sperren, wenn die Position einer Automatikhöhe entspricht", "Do not lock manual mode when the position equals an automatic height"),
}
BRIGHTNESS = {
    "lightsensorUpDown": ("Helligkeitssensor", "Brightness sensor"),
    "lightsensorDown": ("Schließen unter", "Close below"),
    "lightsensorDownTime": ("Schließen frühestens ab", "Close not before"),
    "lightsensorUp": ("Öffnen über", "Open above"),
    "lightsensorUpTime": ("Öffnen frühestens ab", "Open not before"),
}
ALARM_NAMES = {
    "Wind1": ("Wind 1", "Wind 1"), "Wind2": ("Wind 2", "Wind 2"), "Rain": ("Regen", "Rain"),
    "Frost": ("Frost", "Frost"), "Fire": ("Feuer", "Fire"),
}
SHUTTER_MAIN = {
    "shutterName": ("Name", "Name"),
    "name": ("Rollladen", "Cover"),
    "enabled": ("Aktiv", "Enabled"),
    "typeUp": ("Hochfahren mit", "Open with"),
    "typeDown": ("Runterfahren mit", "Close with"),
    "heightUp": ("Höhe offen", "Height open"),
    "heightDown": ("Höhe geschlossen", "Height closed"),
    "delete": ("Diesen Rollladen löschen", "Delete this shutter"),
}
SECTIONS = {
    "window": (("Fenster / Tür", "Window / door"), {
        "triggerID": ("Fenster- oder Türkontakt", "Window or door contact"),
        "triggerState": ("Zustand geschlossen", "State when closed"),
        "triggerStateTilted": ("Zustand gekippt", "State when tilted"),
        "triggerDrive": ("Höhe bei offenem Fenster", "Height with open window"),
        "triggerDriveTildet": ("Höhe bei gekipptem Fenster", "Height with tilted window"),
        "triggerChange": ("Beim Öffnen/Schließen des Fensters fahren", "Drive when the window opens/closes"),
        "autoDrive": ("Automatikfahrten bei offenem Fenster", "Automatic drives with open window"),
        "driveAfterClose": ("Verpasste Fahrt nach dem Schließen nachholen", "Catch up a missed drive after closing"),
        "useOpenWindowLevel": ("Nach dem Schließen bei offenem Fenster auf Lüftungshöhe", "Ventilation height when closed with open window"),
        "ignoreTriggerAutoState": ("Beim Öffnen/Schließen des Fensters auch fahren, wenn „Automatisch hoch/runter“ aus ist",
                                   "Drive on window changes even when automatic up/down is off"),
        "trigDelyUp": ("Verzögerung beim Öffnen", "Delay on opening"),
        "trigDelyDown": ("Verzögerung beim Schließen", "Delay on closing"),
    }),
    "sun": (("Sonnenschutz", "Sun protection"), {
        "type": ("Art des Sonnenschutzes", "Kind of sun protection"),
        "heightDownSun": ("Höhe im Sonnenschutz", "Height in sun protection"),
        "direction": ("Himmelsrichtung des Fensters (Winkel zur Sonne, Azimut)", "Direction of the window (azimuth)"),
        "directionRange": ("Winkelbereich links und rechts davon (±)", "Angle range to both sides (±)"),
        "tempSensor": ("Innentemperatur", "Inside temperature"),
        "tempInside": ("Sonnenschutz ab Innentemperatur", "Protect above inside temperature"),
        "hysteresisInside": ("Hysterese innen", "Hysteresis inside"),
        "outsideTempSensor": ("Außentemperatur", "Outside temperature"),
        "tempOutside": ("Sonnenschutz ab Außentemperatur", "Protect above outside temperature"),
        "hysteresisOutside": ("Hysterese außen", "Hysteresis outside"),
        "lightSensor": ("Lichtsensor", "Light sensor"),
        "valueLight": ("Sonnenschutz ab Helligkeit", "Protect above brightness"),
        "hysteresisLight": ("Hysterese Helligkeit", "Hysteresis brightness"),
        "sunProtectEndDely": ("Verzögerung beim Beenden (Helligkeit)", "Delay on ending (brightness)"),
        "KeepSunProtect": ("Sonnenschutz bis zum Abend halten", "Keep sun protection until the evening"),
        "heatProtection": ("Hitzeschutz: ganz schließen", "Heat protection: close completely"),
        "tempHeatProtection": ("Hitzeschutz ab Außentemperatur", "Heat protection above outside temperature"),
    }),
    "extras": (("Weitere Einstellungen", "More settings"), {
        "betweenPosition": ("Abends erst in die Zwischenposition", "Intermediate position in the evening first"),
        "betweenPositionLevel": ("Höhe der Zwischenposition", "Height of the intermediate position"),
        "LateDown": ("Am späten Schließen teilnehmen", "Take part in the late closing"),
        "inSummerNotDown": ("Im Sommer nicht schließen", "Do not close in summer"),
        "useXmasLevel": ("Weihnachtshöhe nutzen", "Use Christmas height"),
        "XmasLevel": ("Weihnachtshöhe", "Christmas height"),
        "elevation": ("Sonnenhöhe für „Runterfahren mit Sonnenhöhe“", "Sun elevation for closing by elevation"),
        "lightValueDown": ("Eigene Helligkeit zum Schließen", "Own brightness for closing"),
        "lightValueUp": ("Eigene Helligkeit zum Öffnen", "Own brightness for opening"),
        "enableAlarmWind1": ("Alarm Wind 1", "Alarm wind 1"),
        "enableAlarmWind2": ("Alarm Wind 2", "Alarm wind 2"),
        "enableAlarmRain": ("Alarm Regen", "Alarm rain"),
        "enableAlarmFrost": ("Alarm Frost", "Alarm frost"),
        "enableAlarmFire": ("Alarm Feuer", "Alarm fire"),
    }),
}

SECTION_HELP = {
    "window": {
        "ignoreTriggerAutoState": (
            "Wie im ioBroker-Adapter: sonst fährt der Rollladen beim Fenster nur, wenn sein Schalter "
            "„Automatisch hoch“ bzw. „Automatisch runter“ an ist.",
            "As in the ioBroker adapter: otherwise the shutter only drives on window changes when its "
            "automatic up/down switch is on.",
        ),
    },
    "sun": {
        "type": (
            "Bei allen Arten „… und Richtung“ zählt der Winkel unten: Sonnenschutz nur, solange die Sonne "
            "auf das Fenster scheint.",
            "For every kind \"... and direction\" the angle below counts: sun protection only while the sun "
            "shines on the window.",
        ),
        "direction": (
            "Wohin das Fenster zeigt: 0° = Nord, 90° = Ost, 180° = Süd, 270° = West.",
            "Where the window faces: 0° = north, 90° = east, 180° = south, 270° = west.",
        ),
        "directionRange": (
            "Sonnenschutz, solange der Sonnenstand (Azimut) zwischen Richtung − Bereich und Richtung + "
            "Bereich liegt. Beispiel: 180° und 50° = Sonne zwischen 130° und 230°.",
            "Sun protection while the sun azimuth is between direction − range and direction + range. "
            "Example: 180° and 50° = sun between 130° and 230°.",
        ),
    },
    "extras": {
        "elevation": (
            "Nur für „Runterfahren mit Sonnenhöhe“: abends schließen, wenn die Sonne unter diesen Winkel sinkt.",
            "Only for \"close with sun elevation\": close in the evening when the sun sinks below this angle.",
        ),
    },
}


def build(lang: str) -> dict:
    i = 0 if lang == "de" else 1

    def t(pair: tuple[str, str]) -> str:
        return pair[i]

    extras_data = {
        "publicHolidayTodayEntity": t(("Feiertag heute", "Public holiday today")),
        "publicHolidayTomorrowEntity": t(("Feiertag morgen (optional)", "Public holiday tomorrow (optional)")),
        "publicHolidayInverted": t(("Umgekehrt: die Entität ist an normalen Tagen an (Workday-Sensor)",
                                    "Inverted: the entity is on on normal days (workday sensor)")),
        "schoolfreeTodayEntity": t(("Schulferien heute", "School holiday today")),
        "schoolfreeTomorrowEntity": t(("Schulferien morgen (optional)", "School holiday tomorrow (optional)")),
        "schoolfreeInverted": t(("Umgekehrt: die Entität ist an Schultagen an", "Inverted: the entity is on on school days")),
        "dryRun": t(("Probelauf: nur protokollieren, keine Rollläden fahren", "Dry run: only log, do not move covers")),
    }
    extras = {
        "title": t(("Feiertage, Schulferien, Probelauf", "Holidays and dry run")),
        "description": t((
            "Wähle Entitäten, die an Feiertagen bzw. in den Schulferien „an“ sind. An solchen Tagen gelten die "
            "Wochenendzeiten (Schulferien nur für Bereiche, bei denen das eingeschaltet ist).\n\n"
            "Ist „morgen“ leer, wird der nächste Tag bei einem Kalender aus dessen Terminen und bei einem "
            "Workday-Sensor über dessen Datumsprüfung gelesen.\n\n"
            "**Passende Entitäten für Feiertage:**\n{feiertage}\n\n"
            "**Passende Entitäten für Schulferien:**\n{ferien}\n\n"
            "Für Schulferien eignet sich ein Kalender, z. B. die Integration „Remote-Kalender“ mit einer "
            "Ferien-ICS-Adresse deines Bundeslands.",
            "Choose entities that are on on public holidays and during school holidays. Weekend times apply on "
            "such days (school holidays only for areas that have it enabled).\n\n"
            "If \"tomorrow\" is empty, the next day is read from the events of a calendar or from the date check "
            "of a workday sensor.\n\n"
            "**Entities that fit for public holidays:**\n{feiertage}\n\n"
            "**Entities that fit for school holidays:**\n{ferien}\n\n"
            "A calendar fits well for school holidays, e.g. the Remote Calendar integration with an ICS address.",
        )),
        "data": extras_data,
    }
    import_step = {
        "title": t(("ioBroker-Konfiguration importieren", "Import ioBroker configuration")),
        "description": t((
            "Füge den Inhalt der Datei system.adapter.shuttercontrol.0.json ein (ioBroker Admin → Objekte → "
            "Objekt exportieren, oder der Export aus den Adaptereinstellungen). {error}",
            "Paste the content of system.adapter.shuttercontrol.0.json (ioBroker admin, object export or the "
            "export of the adapter settings). {error}",
        )),
        "data": {"export": "Export (JSON)"},
    }
    mapping_step = {
        "title": t(("ioBroker-Datenpunkte zuordnen", "Map ioBroker states")),
        "description": t((
            "Ordne die {anzahl} Datenpunkte den Entitäten in Home Assistant zu. Vorschläge kommen bei Homematic "
            "über die Seriennummer. Ohne Zuordnung bleibt das Feld leer; ein Rollladen ohne Aktor wird "
            "deaktiviert.\n\n{liste}",
            "Map the {anzahl} states to Home Assistant entities. Homematic suggestions use the serial number. "
            "Unmapped fields stay empty; a shutter without an actor is disabled.\n\n{liste}",
        )),
    }
    errors = {
        "invalid_export": t(("Das ist keine gültige shuttercontrol-Konfiguration.", "This is not a valid shuttercontrol configuration.")),
        "not_a_list": t(("Die Rollläden müssen eine Liste sein.", "The shutters must be a list.")),
        "cover_required": t(("Bitte einen Rollladen wählen.", "Please choose a cover.")),
    }

    steps: dict = {}
    for key, (area, de, en) in AREAS.items():
        name = t((de, en))
        steps[f"area_{key}"] = {
            "title": t((f"Zeiten {de}", f"Times {en}")),
            "description": t((
                "Gilt für Rollläden, die mit diesem Bereich hoch- oder runterfahren. Hochgefahren wird zur "
                "Astrozeit, aber nicht vor der frühesten und nicht nach der spätesten Zeit. Runtergefahren wird "
                "zur Astrozeit, spätestens zur eingestellten Zeit.",
                "Applies to shutters that open or close with this area. They open at the astro time, but not "
                "before the earliest and not after the latest time. They close at the astro time, at the latest "
                "at the configured time.",
            )),
            "data": {
                f"{key}Automatic": t(("Art der Zeitsteuerung", "Kind of time control")),
                f"W_shutterUp{area}Min": t(("Werktag: frühestens hoch", "Weekday: open not before")),
                f"W_shutterUp{area}Max": t(("Werktag: spätestens hoch", "Weekday: open at the latest")),
                f"W_shutterDown{area}": t(("Werktag: spätestens runter", "Weekday: close at the latest")),
                f"WE_shutterUp{area}Min": t(("Wochenende/Feiertag: frühestens hoch", "Weekend/holiday: open not before")),
                f"WE_shutterUp{area}Max": t(("Wochenende/Feiertag: spätestens hoch", "Weekend/holiday: open at the latest")),
                f"WE_shutterDown{area}": t(("Wochenende/Feiertag: spätestens runter", "Weekend/holiday: close at the latest")),
                f"driveDelayUp{area}": t(("Pause zwischen zwei Rollläden", "Pause between two shutters")),
                f"triggerAuto{area}": t((f"Schalter für „{de} (Automatik)“", f"Switch for \"{en} (automatic)\"")),
                f"schoolfree{area}Area": t(("In den Schulferien Wochenendzeiten nutzen", "Use weekend times during school holidays")),
            },
        }
        del name
    steps["general"] = {
        "title": t(("Astro und Allgemeines", "Astro and general")),
        "data": {k: t(v) for k, v in GENERAL.items()},
    }
    steps["brightness"] = {
        "title": t(("Helligkeit", "Brightness")),
        "description": t((
            "Für Rollläden, die mit dem Helligkeitssensor hoch- oder runterfahren.",
            "For shutters that open or close with the brightness sensor.",
        )),
        "data": {k: t(v) for k, v in BRIGHTNESS.items()},
    }
    alarm_data = {}
    for key, names in ALARM_NAMES.items():
        alarm_data[f"alarm{key}"] = t((f"Alarm {names[0]}: Entität", f"Alarm {names[1]}: entity"))
        alarm_data[f"alarm{key}Level"] = t((f"Alarm {names[0]}: Höhe", f"Alarm {names[1]}: height"))
    steps["alarms"] = {
        "title": t(("Alarme", "Alarms")),
        "description": t((
            "Ist die Entität an, fahren die Rollläden, bei denen der Alarm eingeschaltet ist, auf die Höhe.",
            "While the entity is on, the shutters with the alarm enabled drive to the height.",
        )),
        "data": alarm_data,
    }
    steps["shutters"] = {
        "title": t(("Rollläden", "Shutters")),
        "data": {"shutter": t(("Rollladen bearbeiten", "Edit shutter"))},
    }
    steps["shutter"] = {
        "title": "{name}",
        "description": t((
            "Höhen wie in Home Assistant: 0 % = zu, 100 % = offen.\n\n"
            "Sonne gerade: Azimut {azimut}°, Höhe {hoehe}°.",
            "Heights as in Home Assistant: 0 % = closed, 100 % = open.\n\n"
            "Sun now: azimuth {azimut}°, elevation {hoehe}°.",
        )),
        "data": {k: t(v) for k, v in SHUTTER_MAIN.items()},
        "sections": {
            name: {
                "name": t(title),
                "data": {k: t(v) for k, v in fields.items()},
                "data_description": {k: t(v) for k, v in SECTION_HELP.get(name, {}).items()},
            }
            for name, (title, fields) in SECTIONS.items()
        },
    }
    steps["expert"] = {
        "title": t(("Experte", "Expert")),
        "menu_options": {
            "global_settings": t(("Allgemeine Einstellungen als Text", "Global settings as text")),
            "shutters_json": t(("Rollläden als Text", "Shutters as text")),
            "import_export": t(("Erneut aus ioBroker importieren", "Import again from ioBroker")),
        },
    }
    steps["global_settings"] = {
        "title": t(("Allgemeine Einstellungen als Text", "Global settings as text")),
        "description": t(("Die Schlüssel entsprechen den Einstellungen des ioBroker-Adapters.", "Keys are the settings of the ioBroker adapter.")),
        "data": {"settings": t(("Einstellungen", "Settings"))},
    }
    steps["shutters_json"] = {
        "title": t(("Rollläden als Text", "Shutters as text")),
        "description": t(("Eine Zeile pro Rollladen, Felder wie im ioBroker-Adapter; „name“ ist die Cover-Entität.", "One row per shutter, fields as in the ioBroker adapter; \"name\" is the cover entity.")),
        "data": {"events": t(("Rollläden", "Shutters"))},
    }
    steps["init"] = {
        "title": "Shuttercontrol",
        "menu_options": {
            "shutters": t(("Rollläden", "Shutters")),
            "area_living": t(("Zeiten Wohnbereich", "Times living area")),
            "area_sleep": t(("Zeiten Schlafbereich", "Times sleeping area")),
            "area_children": t(("Zeiten Kinderbereich", "Times children's area")),
            "general": t(("Astro und Allgemeines", "Astro and general")),
            "brightness": t(("Helligkeit", "Brightness")),
            "alarms": t(("Alarme", "Alarms")),
            "extras": t(("Feiertage, Schulferien, Probelauf", "Holidays and dry run")),
            "expert": t(("Experte (Text, Import)", "Expert (text, import)")),
        },
    }
    steps["extras"] = extras
    steps["import_export"] = import_step
    steps["mapping"] = mapping_step

    return {
        "config": {
            "step": {
                "user": {
                    "title": "Shuttercontrol",
                    "description": t(("Wie soll eingerichtet werden?", "How do you want to set up?")),
                    "menu_options": {
                        "import_export": t(("Konfiguration aus ioBroker importieren", "Import configuration from ioBroker")),
                        "empty": t(("Leer beginnen", "Start empty")),
                    },
                },
                "import_export": import_step,
                "mapping": mapping_step,
                "extras": extras,
            },
            "error": errors,
            "abort": {"already_configured": t(("Shuttercontrol ist bereits eingerichtet.", "Shuttercontrol is already set up."))},
        },
        "options": {"step": steps, "error": errors},
    }


def main() -> None:
    (TARGET / "translations").mkdir(exist_ok=True)
    for name, lang in (("strings.json", "en"), ("translations/en.json", "en"), ("translations/de.json", "de")):
        (TARGET / name).write_text(json.dumps(build(lang), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
