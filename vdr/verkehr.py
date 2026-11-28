"""Verkehrsmeldungen der Autobahn GmbH (frei, ohne Anmeldung, nur deutsche Autobahnen), passend zur Route."""

import math
from concurrent.futures import ThreadPoolExecutor

import httpx

from .netz import KENNUNG

DIENST = "https://verkehr.autobahn.de/o/autobahn/{}/services/{}"
ARTEN = {"warning": "warning", "closure": "closure", "roadworks": "roadworks"}
NAEHE_KM = 0.35


def laden(autobahnen: list[str]) -> tuple[dict, list[str]]:
    """Alle Meldungen der genannten Autobahnen. Gibt ({Autobahn: [Meldung]}, fehlgeschlagene Abfragen) zurück."""
    ergebnis, fehler = {a: [] for a in autobahnen}, []

    def holen(auftrag):
        autobahn, art = auftrag
        try:
            r = httpx.get(DIENST.format(autobahn, art), headers=KENNUNG, timeout=25)
            r.raise_for_status()
            return autobahn, art, r.json()[ARTEN[art]]
        except (httpx.HTTPError, ValueError, KeyError):
            return autobahn, art, None

    with ThreadPoolExecutor(6) as pool:
        for autobahn, art, liste in pool.map(holen, [(a, art) for a in autobahnen for art in ARTEN]):
            if liste is None:
                fehler.append(f"{autobahn}/{art}")
            else:
                ergebnis[autobahn] += [{**m, "art": art} for m in liste]
    return ergebnis, fehler


class Strecke:
    """Findet schnell den nächsten Punkt der Route (Raster mit Zellen von etwa einem Kilometer)."""

    def __init__(self, linie: list[list[float]]):
        self.punkte, self.raster = [], {}
        for a, b in zip(linie, linie[1:] + linie[-1:]):  # Lücken auf höchstens 100 m auffüllen
            teile = max(1, int(self.abstand(a, b) / 0.1) + 1)
            for i in range(teile):
                self.punkte.append((a[0] + (b[0] - a[0]) * i / teile, a[1] + (b[1] - a[1]) * i / teile))
        for nummer, p in enumerate(self.punkte):
            self.raster.setdefault(self.zelle(p), []).append(nummer)

    @staticmethod
    def zelle(p):
        return int(p[0] * 100), int(p[1] * 60)

    @staticmethod
    def abstand(a, b) -> float:
        return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * math.cos(math.radians(a[0])))

    def stellen(self, p) -> list[int]:
        """Alle Punktnummern der Route in der Nähe von p (bei „hin und zurück“ gibt es zwei Durchfahrten)."""
        x, y = self.zelle(p)
        return sorted(n for dx in (-1, 0, 1) for dy in (-1, 0, 1) for n in self.raster.get((x + dx, y + dy), ())
                      if self.abstand(p, self.punkte[n]) <= NAEHE_KM)

    def betrifft(self, geometrie: list[list[float]]) -> int | None:
        """Liegt die Meldung (Punkte [Breite, Länge] in Fahrtrichtung) auf der Route? Dann deren Position, sonst None."""
        if len(geometrie) < 2:
            return None
        proben = [geometrie[round(i * (len(geometrie) - 1) / 4)] for i in range(5)]
        treffer = [s for s in (self.stellen(p) for p in proben) if s]
        if len(treffer) < 3:  # kurz gekreuzt oder nur an einer Anschlussstelle berührt
            return None
        for anfang in treffer[0]:
            ende = min(treffer[-1], key=lambda n: abs(n - anfang))
            if ende > anfang:  # gleiche Richtung wie die Fahrt
                return anfang
        return None


def passend(meldungen: dict, linie: list[list[float]]) -> list[dict]:
    """Aktuelle Meldungen auf der Route in Fahrtrichtung, in Fahrtreihenfolge."""
    strecke, gefunden, gesehen = Strecke(linie), [], set()
    for autobahn, liste in meldungen.items():
        for m in liste:
            if m.get("future") or m.get("identifier") in gesehen:
                continue
            geometrie = [[lat, lon] for lon, lat in (m.get("geometry") or {}).get("coordinates", [])]
            stelle = strecke.betrifft(geometrie)
            if stelle is None:
                continue
            gesehen.add(m.get("identifier"))
            minuten = int(m.get("delayTimeValue") or 0)
            # „A -> B“ meint die Fahrbahn selbst, alles andere eine Auf- oder Abfahrt
            gesperrt = m["art"] == "closure" and "->" in (m.get("subtitle") or "")
            gefunden.append({"art": m["art"], "stelle": stelle, "minuten": minuten, "gesperrt": gesperrt,
                             "anschluss": m["art"] == "closure" and not gesperrt,
                             "titel": m.get("title", autobahn).strip(), "richtung": (m.get("subtitle") or "").strip(),
                             "text": "\n".join(z for z in m.get("description", []) if z.strip()),
                             "punkt": geometrie[0]})
    return sorted(gefunden, key=lambda m: m["stelle"])


def bericht(treffer: list[dict]) -> str:
    sperren = [m for m in treffer if m["gesperrt"]]
    staus = [m for m in treffer if m["art"] == "warning"]
    bau = [m for m in treffer if m["art"] == "roadworks"]
    verlust = sum(m["minuten"] for m in staus)
    anschluesse = sum(m["anschluss"] for m in treffer)
    zeilen = [f"🚦 Autobahn jetzt: {len(sperren)} Vollsperrungen · {len(staus)} Meldungen, +{verlust} min · "
              f"{len(bau)} Baustellen · {anschluesse} Anschlussstellen gesperrt"]
    for m in sperren:
        ende = next((z for z in m["text"].splitlines() if z.startswith("Ende:")), "")
        zeilen.append(f"⛔ {m['titel']} ({m['richtung']}) {ende}".rstrip())
    for m in staus:
        zeilen.append(f"⚠ {m['titel']} ({m['richtung']})" + (f" +{m['minuten']} min" if m["minuten"] else ""))
    return "\n".join(zeilen)
