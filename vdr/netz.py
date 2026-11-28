"""Orte suchen (Nominatim) und Routen berechnen (OSRM). Freie Dienste: sparsam benutzen."""

import threading
import time

import httpx

KENNUNG = {"User-Agent": "VisualDeathRoute/0.1 (Linux-Desktop-App)"}
SUCHE = "https://nominatim.openstreetmap.org/search"
ROUTE = "https://router.project-osrm.org/route/v1/driving/"
VALHALLA = "https://valhalla1.openstreetmap.de/route"
_sperre, _zuletzt, _merker = threading.Lock(), [0.0], {}


class Fehler(Exception):
    pass


def _holen(url: str, werte: dict):
    try:
        r = httpx.get(url, params=werte, headers=KENNUNG, timeout=30)
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise Fehler(f"Kartendienst nicht erreichbar ({type(e).__name__}).") from e


def ort(text: str) -> dict:
    schluessel = " ".join(text.lower().split())
    if not schluessel:
        raise Fehler("Ort fehlt.")
    with _sperre:  # Nominatim erlaubt höchstens eine Anfrage je Sekunde
        if schluessel not in _merker:
            time.sleep(max(0.0, 1.1 - (time.monotonic() - _zuletzt[0])))
            treffer = _holen(SUCHE, {"q": text, "format": "jsonv2", "limit": 1, "accept-language": "de"})
            _zuletzt[0] = time.monotonic()
            if not treffer:
                raise Fehler(f"Nicht gefunden: {text}")
            t = treffer[0]
            _merker[schluessel] = {"text": text, "name": t["display_name"], "lat": float(t["lat"]), "lon": float(t["lon"])}
        return _merker[schluessel]


def autobahnen(abschnitte: list[tuple[str, float]]) -> str:
    """Kurzbeschreibung: die prägenden Autobahnen in Fahrtreihenfolge, aus (Straßenname, km)."""
    km = {}
    for name, laenge in abschnitte:
        teile = name.split(";")[0].split()
        if len(teile) >= 2 and teile[0] == "A" and teile[1].isdigit():
            schluessel = f"A{teile[1]}"
            km[schluessel] = km.get(schluessel, 0) + laenge
    return " · ".join(k for k, v in km.items() if v > 8) or "ohne Autobahn"


def autobahn_km(abschnitte: list[tuple[str, float]]) -> float:
    return sum(km for name, km in abschnitte if name.startswith("A "))


def alle_autobahnen(abschnitte: list[tuple[str, float]]) -> list[str]:
    """Jede befahrene Autobahn, auch kurze Stücke – für die Verkehrsmeldungen."""
    namen = []
    for name, _ in abschnitte:
        teile = name.split(";")[0].split()
        if len(teile) >= 2 and teile[0] == "A" and teile[1].isdigit() and f"A{teile[1]}" not in namen:
            namen.append(f"A{teile[1]}")
    return namen


def _osrm(punkte: list[dict]) -> list[dict]:
    wege = ";".join(f"{p['lon']:.6f},{p['lat']:.6f}" for p in punkte)
    d = _holen(ROUTE + wege, {"overview": "full", "geometries": "geojson", "steps": "true",
                              "alternatives": "3" if len(punkte) == 2 else "false"})
    if d.get("code") != "Ok":
        raise Fehler("Keine Route gefunden.")
    ergebnis = []
    for r in d["routes"]:
        namen = [(s.get("ref", ""), s["distance"] / 1000) for leg in r["legs"] for s in leg["steps"]]
        ergebnis.append({"dienst": "OSRM", "km": r["distance"] / 1000, "minuten": r["duration"] / 60,
                         "ueber": autobahnen(namen), "autobahn_km": autobahn_km(namen),
                         "autobahnen": alle_autobahnen(namen),
                         "linie": [[lat, lon] for lon, lat in r["geometry"]["coordinates"]]})
    return ergebnis


def entpacken(text: str, stellen: int = 6) -> list[list[float]]:
    """Linienformat „encoded polyline“ in [Breite, Länge] zurückrechnen."""
    punkte, i, werte = [], 0, [0, 0]
    while i < len(text):
        for achse in (0, 1):
            zahl, schub = 0, 0
            while True:
                b = ord(text[i]) - 63
                i += 1
                zahl |= (b & 0x1F) << schub
                schub += 5
                if b < 0x20:
                    break
            werte[achse] += ~(zahl >> 1) if zahl & 1 else zahl >> 1
        punkte.append([werte[0] / 10**stellen, werte[1] / 10**stellen])
    return punkte


def _valhalla(punkte: list[dict]) -> list[dict]:
    try:
        r = httpx.post(VALHALLA, headers=KENNUNG, timeout=45, json={
            "locations": [{"lat": p["lat"], "lon": p["lon"]} for p in punkte], "costing": "auto",
            "alternates": 2, "units": "kilometers"})
        r.raise_for_status()
        d = r.json()
        fahrten = [d["trip"]] + [a["trip"] for a in d.get("alternates", [])]
    except (httpx.HTTPError, ValueError, KeyError) as e:
        raise Fehler(f"Zweiter Routendienst nicht erreichbar ({type(e).__name__}).") from e
    ergebnis = []
    for t in fahrten:
        namen = [(next((n for n in m.get("street_names", []) if n.startswith("A ")), ""), m["length"])
                 for leg in t["legs"] for m in leg["maneuvers"]]
        ergebnis.append({"dienst": "Valhalla", "km": t["summary"]["length"], "minuten": t["summary"]["time"] / 60,
                         "ueber": autobahnen(namen), "autobahn_km": autobahn_km(namen),
                         "autobahnen": alle_autobahnen(namen),
                         "linie": [p for leg in t["legs"] for p in entpacken(leg["shape"])]})
    return ergebnis


def sortieren(routen: list[dict]) -> list[dict]:
    """Doppelte zusammenfassen (gleiche Autobahnen, fast gleiche Länge), kürzeste zuerst."""
    eindeutig = []
    for r in sorted(routen, key=lambda r: r["km"]):
        if not any(r["ueber"] == e["ueber"] and abs(r["km"] - e["km"]) < max(3, e["km"] * 0.015) for e in eindeutig):
            eindeutig.append(r)
    return eindeutig


def routen(punkte: list[dict]) -> list[dict]:
    """Alle Wege beider Dienste. Fällt einer aus, reicht der andere."""
    gefunden, fehler = [], None
    for dienst in (_osrm, _valhalla):
        try:
            gefunden += dienst(punkte)
        except Fehler as e:
            fehler = e
    if not gefunden:
        raise fehler
    return sortieren(gefunden)
