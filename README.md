<div align="center">

<img src="vdr/icon.png" width="128" alt="Wappen von Visual Death Route">

# Visual Death Route

**Routenplaner für Linux mit Spritrechner, Autobahn-Verkehr, Tankbuch und Abgleich mit der eigenen PostgreSQL.**

Aus derselben Reihe wie [Visual Death Studio](https://github.com/peter1965p/visual-death-studio) und [Visual Death Art](https://github.com/peter1965p/visual-death-art).

[![Release](https://img.shields.io/github/v/release/peter1965p/visual-death-route?color=f5a623&label=Release)](https://github.com/peter1965p/visual-death-route/releases/latest)
![Python](https://img.shields.io/badge/Python-3.12%2B-4c8dff)
[![Lizenz](https://img.shields.io/badge/Lizenz-MIT-lightgrey)](LICENSE)

</div>

![Visual Death Route](docs/fenster.png)

## Installation

<table align="center">
<tr>
<td align="center" width="300">
<img src="docs/img/tux.svg" alt="Tux, der Linux-Pinguin" height="88"><br>
<b>Linux</b><br>
<sub>Arch · CachyOS · Ubuntu · Debian · Fedora …</sub><br><br>
<a href="https://github.com/peter1965p/visual-death-route/releases/latest/download/VisualDeathRoute-Linux.tar.gz"><img src="https://img.shields.io/badge/tar.gz-herunterladen-f5a623?style=for-the-badge" alt="tar.gz herunterladen"></a>
</td>
</tr>
</table>

```bash
tar xzf VisualDeathRoute-Linux.tar.gz
cd VisualDeathRoute && ./install.sh
```

Braucht Python 3.12 oder neuer.


- Karte (OpenStreetMap), Route mit Zwischenstopps, hin und zurück
- Mehrere Wege zur Auswahl (OSRM und Valhalla) mit Kilometern, Zeit und Preis
- Fahrtkosten A → B als Spanne aus deinem Verbrauch (von/bis), dazu der Preis mit günstigerem Sprit
- **Tankkosten:** Quittung eintragen (Liter und bezahlter Betrag), Reiter „Kosten“ mit Summen je Monat und Jahr
- Spritkosten und Reichweite, voreingestellt: Audi A4 B5 1.6 (Richtwerte, mit dem Tankbuch nachmessen)
- Verkehrsmeldungen der Autobahn GmbH (Sperrungen, Stau, Baustellen) in Fahrtrichtung – nur deutsche Autobahnen
- Fahrweise-Vorschlag: um 100, 120 oder 140 mit Zeit und Kosten
- „Lohnt sich der Tank-Umweg?“
- Route per QR-Code oder Link an Google Maps aufs Handy
- Daten lokal, auf Wunsch Abgleich mit PostgreSQL (der neuere Stand gewinnt)

Keine Verkehrslage auf Landstraßen und im Ausland, keine Sprachansagen. Suche und Route nutzen die freien Dienste Nominatim, OSRM, Valhalla und verkehr.autobahn.de;
sie erhalten die eingegebenen Orte und sind nur für sparsame Nutzung gedacht.

## Aus dem Quellcode starten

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

## Updates

Beim Start sucht das Programm nach einer neueren Version, eingespielt wird erst nach deiner Zustimmung, danach startet es neu. Von Hand: Knopf „⟳ Version“. Ein Git-Ordner wird nur vorwärts aktualisiert, eigene Änderungen bleiben unangetastet.
