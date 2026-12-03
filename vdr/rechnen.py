"""Sprit rechnen – ohne Fenster und ohne Netz."""

from urllib.parse import urlencode

# Richtwerte; der echte Verbrauch ergibt sich aus den eigenen Tankungen.
FAHRZEUGE = {
    "Audi A4 B5 1.6 (1996)": {"von": 7.0, "bis": 8.0, "tank": 62.0, "sorte": "Super E5"},
    "Eigenes Fahrzeug": {"von": 6.0, "bis": 7.0, "tank": 50.0, "sorte": "Super E5"},
}

def liter(km: float, verbrauch: float) -> float:
    return km * verbrauch / 100


def kosten(km: float, von: float, bis: float, preis: float) -> tuple[float, float]:
    """Fahrtkosten als Spanne (günstigster, teuerster Verbrauch)."""
    von, bis = sorted((von, bis))
    return liter(km, von) * preis, liter(km, bis) * preis


# Name, angenommenes Durchschnittstempo auf der Autobahn (km/h)
FAHRWEISEN = (("Sparsam (um 100)", 95), ("Normal (um 120)", 110), ("Flott (um 140)", 125))


def fahrweisen(km: float, autobahn_km: float, minuten: float, von: float, bis: float, preis: float) -> list[dict]:
    """Sparsam rechnet mit dem unteren, Flott mit dem oberen Verbrauch. Die Fahrzeit ändert sich nur auf der Autobahn."""
    von, bis = sorted((von, bis))
    ergebnis = []
    for (name, tempo), verbrauch in zip(FAHRWEISEN, (von, (von + bis) / 2, bis)):
        zeit = minuten + autobahn_km * (60 / tempo - 60 / FAHRWEISEN[1][1])
        ergebnis.append({"name": name, "verbrauch": verbrauch, "minuten": zeit, "euro": liter(km, verbrauch) * preis})
    return ergebnis


def vorschlag(weisen: list[dict], stundenwert: float = 8.0) -> tuple[int, str]:
    """Empfiehlt die Fahrweise, bei der Sprit plus Zeit (mit „stundenwert“ Euro je Stunde) am wenigsten kostet."""
    nummer = min(range(len(weisen)), key=lambda i: weisen[i]["euro"] + weisen[i]["minuten"] / 60 * stundenwert)
    gewaehlt, spar, normal, flott = weisen[nummer], weisen[0], weisen[1], weisen[2]

    def geld(wert: float) -> str:
        return f"{wert:.2f}".replace(".", ",") + " €"

    if nummer == 1:
        grund = (f"Sparsam brächte {geld(normal['euro'] - spar['euro'])} für {spar['minuten'] - normal['minuten']:.0f} min mehr, "
                 f"Flott kostet {geld(flott['euro'] - normal['euro'])} extra für {normal['minuten'] - flott['minuten']:.0f} min weniger.")
    else:
        euro, zeit = gewaehlt["euro"] - normal["euro"], gewaehlt["minuten"] - normal["minuten"]
        grund = f"Gegenüber Normal: {geld(abs(euro))} {'billiger' if euro < 0 else 'teurer'}, {abs(zeit):.0f} min {'länger' if zeit > 0 else 'kürzer'}."
    return nummer, grund


def reichweite(liter_im_tank: float, verbrauch: float) -> float:
    return liter_im_tank / verbrauch * 100 if verbrauch > 0 else 0.0


def umweg_lohnt(menge: float, preis_hier: float, preis_dort: float, mehr_km: float, verbrauch: float) -> dict:
    """Was bleibt vom günstigeren Preis übrig, wenn die zusätzlichen Kilometer bezahlt sind?"""
    ersparnis = menge * (preis_hier - preis_dort)
    umweg = liter(mehr_km, verbrauch) * preis_dort
    return {"ersparnis": ersparnis, "umweg": umweg, "unterm_strich": ersparnis - umweg}


def gemessener_verbrauch(tankungen: list[dict]) -> float | None:
    """Liter je 100 km aus Volltankungen. „km“ = gefahrene Strecke seit dem letzten Volltanken."""
    gueltig = [t for t in tankungen if t.get("km", 0) > 0 and t.get("liter", 0) > 0]
    km = sum(t["km"] for t in gueltig)
    return sum(t["liter"] for t in gueltig) / km * 100 if km else None


def betrag(t: dict) -> float:
    """Bezahlter Betrag einer Tankung: der von der Quittung, bei alten Einträgen Liter × Preis."""
    wert = t.get("betrag")
    return float(wert) if wert is not None else round(t.get("liter", 0) * t.get("preis", 0), 2)


def auswertung(tankungen: list[dict]) -> dict:
    """{Jahr: {Monat: {"anzahl", "liter", "betrag"}}}, in Cent summiert, damit nichts durch Rundung verrutscht."""
    aus: dict = {}
    for t in tankungen:
        jahr, monat = int(t["datum"][:4]), int(t["datum"][5:7])
        m = aus.setdefault(jahr, {}).setdefault(monat, {"anzahl": 0, "liter": 0.0, "cent": 0})
        m["anzahl"] += 1
        m["liter"] += t.get("liter", 0)
        m["cent"] += round(betrag(t) * 100)
    for monate in aus.values():
        for m in monate.values():
            m["betrag"] = m.pop("cent") / 100
    return aus


def google_link(punkte: list[tuple[float, float]]) -> str:
    """Route für Google Maps (Handy): Start, Ziel und höchstens neun Zwischenstopps."""
    if len(punkte) < 2:
        raise ValueError("Start und Ziel fehlen.")
    text = [f"{lat:.6f},{lon:.6f}" for lat, lon in punkte]
    werte = {"api": 1, "origin": text[0], "destination": text[-1], "travelmode": "driving"}
    if text[1:-1]:
        werte["waypoints"] = "|".join(text[1:-1][:9])
    return "https://www.google.com/maps/dir/?" + urlencode(werte)
