import json

import pytest

from engine.iobroker_import import ImportError_, apply_mapping, foreign_ids, parse_export, suggest, suggest_homematic
from conftest import shutter

EXPORT = {
    "_id": "system.adapter.shuttercontrol.0",
    "native": {
        "HolidayDP": "javascript.0.eigene_datenpunkte.Rollade_Urlaub",
        "publicHolInstance": "feiertage.0",
        "latitude": "48.0",
        "events": [
            shutter(name="hm-rpc.2.00111A49A3318C.4.LEVEL", shutterName="Rollade Wohnzimmer:4.LEVEL",
                    triggerID="hm-rpc.0.OEQ0222368.1.STATE",
                    tempSensor="hm-rpc.2.000A98A9A9BA57.1.ACTUAL_TEMPERATURE"),
            shutter(name="hm-rpc.2.00DEADBEEF0000.4.LEVEL", shutterName="Alt"),
        ],
    },
}

ENTITIES = [
    {"entity_id": "cover.wohnzimmer_rollade", "state": "open", "device_class": "shutter",
     "identifiers": "{('homematicip_local', '00111A49A3318C@ccu2-HmIP-RF')}"},
    {"entity_id": "binary_sensor.wz_fenster", "state": "off", "device_class": "window",
     "identifiers": "{('homematicip_local', 'OEQ0222368@ccu2-BidCos-RF')}"},
    {"entity_id": "binary_sensor.wz_fenster_batterie", "state": "off", "device_class": "battery",
     "identifiers": "{('homematicip_local', 'OEQ0222368@ccu2-BidCos-RF')}"},
    {"entity_id": "sensor.griff", "state": "closed", "device_class": "enum",
     "identifiers": "{('homematicip_local', '0007DA49A788CD@ccu2-HmIP-RF')}"},
    {"entity_id": "binary_sensor.griff_fensterzustand", "state": "off", "device_class": "window",
     "identifiers": "{('homematicip_local', '0007DA49A788CD@ccu2-HmIP-RF')}"},
    {"entity_id": "sensor.regler_temperatur", "state": "21", "device_class": "temperature",
     "identifiers": "{('homematicip_local', '000A98A9A9BA57@ccu2-HmIP-RF')}"},
    {"entity_id": "sensor.regler_rel_luftfeuchte", "state": "55", "device_class": "humidity",
     "identifiers": "{('homematicip_local', '000A98A9A9BA57@ccu2-HmIP-RF')}"},
]


def test_parse_full_object_and_native():
    assert parse_export(json.dumps(EXPORT))["HolidayDP"]
    assert parse_export(json.dumps(EXPORT["native"]))["events"]
    with pytest.raises(ImportError_):
        parse_export("{}")
    with pytest.raises(ImportError_):
        parse_export("kein json")


def test_foreign_ids_and_mapping():
    config = parse_export(json.dumps(EXPORT))
    ids = {i["id"]: i["kind"] for i in foreign_ids(config)}
    assert ids["hm-rpc.0.OEQ0222368.1.STATE"] == "window"
    assert ids["javascript.0.eigene_datenpunkte.Rollade_Urlaub"] == "global"
    mapped = apply_mapping(config, {
        "hm-rpc.2.00111A49A3318C.4.LEVEL": "cover.wohnzimmer_rollade",
        "hm-rpc.0.OEQ0222368.1.STATE": "binary_sensor.wz_fenster",
    })
    first, second = mapped["events"]
    assert first["name"] == "cover.wohnzimmer_rollade"
    assert first["shutterName"] == "Rollade Wohnzimmer"
    assert first["triggerID"] == "binary_sensor.wz_fenster"
    assert first["tempSensor"] == ""
    assert second["enabled"] is False
    assert mapped["HolidayDP"] == ""
    assert mapped["publicHolInstance"] == ""
    assert "latitude" not in mapped


def test_homematic_suggestions_by_serial():
    assert suggest_homematic("hm-rpc.2.00111A49A3318C.4.LEVEL", ENTITIES) == "cover.wohnzimmer_rollade"
    assert suggest_homematic("hm-rpc.0.OEQ0222368.1.STATE", ENTITIES) == "binary_sensor.wz_fenster"
    # a window handle (0/1/2 in ioBroker) gets the enum sensor, not the binary sensor
    assert suggest_homematic("hm-rpc.2.0007DA49A788CD.1.STATE", ENTITIES) == "sensor.griff"
    assert suggest_homematic("hm-rpc.2.000A98A9A9BA57.1.ACTUAL_TEMPERATURE", ENTITIES) == "sensor.regler_temperatur"
    assert suggest_homematic("hm-rpc.0.JEQ0000000.1.STATE", ENTITIES) is None
    assert suggest_homematic("javascript.0.x", ENTITIES) is None


def test_name_suggestion_uses_id_words():
    candidates = {"input_boolean.rollladen_urlaub": "Rollladen Urlaub", "input_boolean.gaeste": "Gäste"}
    assert suggest("Urlaub", candidates, "javascript.0.eigene_datenpunkte.Rollade_Urlaub") == "input_boolean.rollladen_urlaub"


def test_replacement_contact_by_room():
    hm = "{('homematicip_local', 'X@ccu2-HmIP-RF')}"
    entities = [
        {"entity_id": "binary_sensor.buro_fenster_buro", "device_class": "window", "identifiers": hm},
        {"entity_id": "binary_sensor.buro_terrassentur_fensterzustand", "device_class": "window", "identifiers": hm},
        {"entity_id": "binary_sensor.flur_haustur", "device_class": "window", "identifiers": hm},
        {"entity_id": "binary_sensor.kinderzimmer_tur", "device_class": "door", "identifiers": "{('matter', '1')}"},
        {"entity_id": "binary_sensor.kinderzimmer_balkontur_griff", "device_class": "window", "identifiers": hm},
    ]
    from engine.iobroker_import import suggest_replacement_contact as s
    used = {"binary_sensor.buro_fenster_buro"}
    assert s("Fenster/Tür Rollade Büro Tür:4.LEVEL", entities, used) == "binary_sensor.buro_terrassentur_fensterzustand"
    assert s("Fenster/Tür Rollade Kinderzimmer:4.LEVEL", entities, used) == "binary_sensor.kinderzimmer_balkontur_griff"
    assert s("Fenster/Tür Rollade Bad", entities, used) is None
