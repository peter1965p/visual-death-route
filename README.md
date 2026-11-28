# Visual Death Route

**Routenplaner für Linux mit Spritrechner, Tankbuch und Abgleich mit der eigenen PostgreSQL.**

Aus derselben Reihe wie [Visual Death Studio](https://github.com/peter1965p/visual-death-studio) und [Visual Death Art](https://github.com/peter1965p/visual-death-art).

![Visual Death Route](docs/fenster.png)

- Karte (OpenStreetMap), Route mit Zwischenstopps, hin und zurück
- Mehrere Wege zur Auswahl (OSRM und Valhalla) mit Kilometern, Zeit und Preis
- Fahrtkosten A → B als Spanne aus deinem Verbrauch (von/bis), dazu der Preis mit günstigerem Sprit
- Spritkosten und Reichweite, voreingestellt: Audi A4 B5 1.6 (Richtwerte, mit dem Tankbuch nachmessen)
- Verkehrsmeldungen der Autobahn GmbH (Sperrungen, Stau, Baustellen) in Fahrtrichtung – nur deutsche Autobahnen
- Fahrweise-Vorschlag: um 100, 120 oder 140 mit Zeit und Kosten
- „Lohnt sich der Tank-Umweg?“
- Route per QR-Code oder Link an Google Maps aufs Handy
- Daten lokal, auf Wunsch Abgleich mit PostgreSQL (der neuere Stand gewinnt)

Keine Verkehrslage auf Landstraßen und im Ausland, keine Sprachansagen. Suche und Route nutzen die freien Dienste Nominatim, OSRM, Valhalla und verkehr.autobahn.de;
sie erhalten die eingegebenen Orte und sind nur für sparsame Nutzung gedacht.

## Starten

```bash
python3 -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python -m vdr
```

## PostgreSQL (freiwillig)

Rolle und Datenbank anlegen, dann `~/.config/visual-death-route/datenbank.json`:

```json
{"host": "mein-server", "port": 5432, "dbname": "deathroute", "user": "deathroute"}
```

Das Passwort gehört in den Schlüsselbund: `secret-tool store --label="Visual Death Route" service deathroute username postgres`.
Die Verbindung verlangt TLS. Die Sichten `ziele` und `tankungen` sind für SQL-Abfragen gedacht.

Karte: [Leaflet](https://leafletjs.com) (BSD, liegt bei). Tests: `venv/bin/python -m pytest`

## Lizenz

MIT
