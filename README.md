# Shuttercontrol für Home Assistant

Nachbau des ioBroker-Adapters [ioBroker.shuttercontrol](https://github.com/simatec/ioBroker.shuttercontrol)
(Stand 3.0.2, MIT) als eigene Home-Assistant-Integration. Ziel ist dasselbe Verhalten wie im
ioBroker: gleiche Einstellungen, gleiche Fahrzeiten, gleiche Regeln für Fenster, Sonnenschutz,
Helligkeit, Alarme und Handbetrieb. Die Konfiguration des Adapters lässt sich direkt importieren.

## Installation

1. In HACS → Benutzerdefinierte Repositories dieses Repo als „Integration“ hinzufügen und
   installieren (oder `custom_components/shuttercontrol` nach `/config/custom_components/` kopieren).
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Shuttercontrol**.

## Import aus ioBroker

1. Im ioBroker-Admin unter *Objekte* `system.adapter.shuttercontrol.0` öffnen und als JSON
   exportieren (oder die Einstellungen des Adapters exportieren).
2. Bei der Einrichtung „Konfiguration aus ioBroker importieren“ wählen und den Inhalt einfügen.
3. Jeder ioBroker-Datenpunkt (Rollladen-Aktor, Fensterkontakt, Temperatur, Helligkeit, Urlaub,
   Automatik-Auslöser, Alarme) wird einer Entität zugeordnet. Für Homematic-Geräte
   (`hm-rpc.*`) wird die Entität über die Seriennummer vorgeschlagen (Integration
   *Homematic(IP) Local*). Ein Fenstergriff (0/1/2) bekommt den Sensor mit
   `closed`/`tilted`/`open`, ein Kontakt den `binary_sensor`. Gibt es das ioBroker-Gerät in
   Home Assistant nicht mehr (ersetzt), wird ein noch freier Homematic-Kontakt desselben Raums
   vorgeschlagen.
4. Danach Feiertag/schulfrei-Entitäten wählen (ersetzt die Adapter *feiertage* und *schoolfree*;
   jede Entität, die „an“ ist, zählt) und den **Probelauf** eingeschaltet lassen.

Datenpunkte ohne Zuordnung bleiben leer. Ein Rollladen ohne Aktor wird deaktiviert.
Breite/Länge kommen aus Home Assistant.

## Probelauf

Im Probelauf rechnet die Integration alles wie im Echtbetrieb, fährt aber keine Rollläden. Jede
Fahrt, die sie gemacht hätte, steht im Log (`[Probelauf] …`) und im Sensor **Letzte Fahrt**
(Attribut `fahrten`, die letzten 50). So lässt sich die Integration parallel zu ioBroker oder zu
den bisherigen Automationen laufen lassen und vergleichen. Der Schalter
**Probelauf (nur protokollieren)** schaltet um.

Einschränkung: Da die Rollläden im Probelauf nicht fahren, stimmen Folgeentscheidungen, die von
der Position abhängen (z. B. „steht schon auf Sonnenschutzhöhe“), nicht immer mit dem Echtbetrieb
überein.

## Umstieg von ioBroker bzw. den YAML-Automationen

1. Integration im Probelauf einige Tage neben dem bisherigen System laufen lassen, `fahrten`
   vergleichen.
2. Den bisherigen Steuerweg abschalten (ioBroker-Instanz stoppen bzw. die Automationen
   „Rollladen Automatik: …“ deaktivieren).
3. Probelauf ausschalten.

## Entitäten

Gerät **Shuttercontrol**:

| Entität | ioBroker |
|---|---|
| Tasten Alle/Wohn-/Schlaf-/Kinderbereich auf, zu, Sonnenschutz, Automatik | `control.*` (Buttons) |
| Schalter Automatik Wohn-/Schlaf-/Kinderbereich, Urlaub, Schulfrei, Weihnachten | `control.autoLiving` usw. |
| Schalter Probelauf | neu |
| Sensoren Fahrzeiten je Bereich, Sonnenaufgang/-untergang, Goldene Stunde, Azimut, Höhe | `info.*` |
| Binärsensor Weihnachtszeit | `info.Xmas` |
| Sensor Letzte Fahrt (mit Fahrtenliste und Zeitplan) | neu |

Je Rollladen ein Gerät mit Status (`currentAction` und Attributen wie im Adapter), Sollposition
und den Schaltern Automatik auf / Automatik zu / Sonnenschutz (`shutters.autoUp.*` usw.).

## Einstellungen ändern

Optionen der Integration:

- **Allgemeine Einstellungen**: alle globalen Werte mit den Schlüsselnamen des Adapters
  (z. B. `W_shutterUpLivingMin`, `astroDelayUp`, `sunProtEndElevation`).
- **Rollläden**: die Zeilen des Adapters; `name` ist die Cover-Entität, `triggerID` der
  Fensterkontakt, `tempSensor`/`outsideTempSensor`/`lightSensor` die Sensoren.
- **Erneut aus ioBroker importieren**.

## Unterschiede zum Adapter

- Positionen: 0 = zu, 100 = offen wie in Home Assistant und bei Homematic im ioBroker.
- Ein Fensterkontakt (`true`/`false`) und ein Fenstergriff (`0`/`1`/`2`) werden gegenseitig
  übersetzt, falls ein Gerät beim Umzug ersetzt wurde.
- Handbetrieb wird erst erkannt, wenn der Rollladen stillsteht (nicht während `opening`/`closing`).
- Laufzeitdaten (Handbetrieb, Sonnenschutz aktiv usw.) bleiben über Neustarts erhalten.

## Geplant

Feinere Sonnenstand-Nachregelung gegen Überhitzung (Profilwinkel/Eindringtiefe, Kalibrierkurve je
Rollladen, Nachregeln im Raster mit Mindeständerung und Fahrtenlimit).

## Tests

```bash
pip install pytest
pytest tests
```

Die Logik in `custom_components/shuttercontrol/engine` kommt ohne Home Assistant aus und wird mit
einer simulierten Plattform getestet.

## Lizenz

MIT. Die Logik folgt ioBroker.shuttercontrol von simatec (MIT).
