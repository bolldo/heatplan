# Heatplan – Heizplan für Home Assistant

Herstellerunabhängige Heizungssteuerung nach dem Vorbild der FRITZ!Box: Wochenplan mit
Komfort-/Absenktemperatur, Fenster-offen-Erkennung, Boost, Urlaub und Sommerpause – für
**beliebige** `climate`-Entitäten (Zigbee, Homematic, Z-Wave, Shelly, Tado, …).

## Installation

**HACS:** Repository als „Benutzerdefiniertes Repository“ (Typ *Integration*) hinzufügen, installieren, Home Assistant neu starten.

**Manuell:** Ordner `custom_components/heatplan` nach `<config>/custom_components/heatplan` kopieren und neu starten.

Benötigt Home Assistant **2024.12** oder neuer.

## Einrichtung

1. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Heatplan*
2. Raumname, Thermostate (ein oder mehrere), Komfort- und Absenktemperatur wählen.
3. Pro Raum einmal wiederholen.
4. Weitere Einstellungen (Fensterkontakte, Boost, Anwesenheit, Sommer …) unter *Konfigurieren*.

## Wochenplan bearbeiten – Panel „Heizplan“

In der Seitenleiste erscheint **Heizplan**:

- **Raum wählen** über die Chips oben.
- **Zeiten einzeichnen:** Auf einem Tagesbalken mit Maus/Finger ziehen. Ein Start auf
  einem Absenk-Feld malt Komfort, ein Start auf einem Komfort-Feld malt Absenkung (Raster 15 min).
- **Genaue Zeiten:** Wochentag antippen → Komfortzeiträume per Auswahlfeld setzen, hinzufügen, löschen.
- **Übertragen** eines Tages auf Mo–Fr, Sa–So oder alle Tage; **Plan kopieren** auf andere Räume.
- **Urlaub & Ferien:** Zeiträume mit eigener Temperatur.
- Erst **Speichern** übernimmt die Änderungen.

## Entitäten pro Raum

| Entität | Funktion |
|---|---|
| `climate.<raum>` | Raumthermostat. Modus *Auto* = Wochenplan, *Heizen* = dauerhaft manuell, *Aus*. Temperatur ändern in *Auto* gilt bis zum nächsten Schaltpunkt. Presets: Komfort, Eco, Boost, Abwesend (= Urlaubsmodus), Kein (= zurück zum Plan). |
| `switch.<raum>_boost` | Boost für die eingestellte Dauer |
| `switch.<raum>_urlaubsmodus` | Urlaubstemperatur bis zum Ausschalten |
| `sensor.<raum>_heizmodus` | aktueller Modus (Komfort, Absenkung, Fenster offen, …) |
| `sensor.<raum>_nachster_schaltpunkt` | nächster Wechsel laut Wochenplan |
| `binary_sensor.<raum>_fenster_offen` | Fenster offen (Kontakt oder Temperatursturz) |

## Prioritäten

1. Aus
2. Fenster offen (Thermostat aus bzw. eingestellte Temperatur)
3. Boost
4. Modus *Heizen* (manuell, dauerhaft)
5. Manuelle Änderung bis zum nächsten Schaltpunkt (auch direkt am Thermostat, abschaltbar)
6. Sommerpause
7. Urlaubszeitraum aus dem Panel
8. Urlaubsmodus-Schalter
9. Niemand zu Hause → Absenktemperatur
10. Wochenplan: Komfort / Absenkung

## Hinweise

- Befehle werden nur gesendet, wenn sich der Sollwert ändert. Das schont batteriebetriebene
  Thermostate. Werte werden auf Min/Max und die Schrittweite des Thermostats gerundet.
- Thermostate ohne Modus „Aus“ werden auf ihre Minimaltemperatur gestellt.
- Wird ein Thermostat direkt am Gerät verstellt, übernimmt Heatplan den Wert für den ganzen
  Raum bis zum nächsten Schaltpunkt (wie FRITZ!DECT). Falls ein Thermostat eine eigene
  Fenster-offen-Funktion hat, die den Sollwert ändert, diese Option ggf. abschalten.
- Gespeichert wird unter `.storage/heatplan.<entry_id>`.

## Tests

```bash
python3 -m unittest discover tests
```
