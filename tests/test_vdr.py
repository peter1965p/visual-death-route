import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from vdr import daten, rechnen
from vdr.fenster import Fenster


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


def test_sprit():
    assert rechnen.liter(200, 8) == 16
    assert rechnen.reichweite(40, 8) == 500
    u = rechnen.umweg_lohnt(50, 1.75, 1.55, 120, 8)
    assert round(u["ersparnis"], 2) == 10.00 and round(u["umweg"], 2) == 14.88 and u["unterm_strich"] < 0
    assert rechnen.gemessener_verbrauch([{"liter": 40, "km": 500}, {"liter": 10, "km": 0}]) == 8
    assert rechnen.gemessener_verbrauch([]) is None


def test_kosten_spanne():
    unten, oben = rechnen.kosten(461, 8, 7, 1.85)
    assert round(unten, 2) == 59.70 and round(oben, 2) == 68.23


def test_punkt_und_komma(qapp):
    from PySide6.QtCore import QLocale, Qt
    from PySide6.QtTest import QTest
    from vdr.fenster import zahl

    for text in ("1.85", "1,85"):
        z = zahl(0.5, 4, 1.75, " €/l", 3, 0.01)
        z.setLocale(QLocale("de_DE"))
        z.show()
        z.setFocus()
        z.selectAll()
        QTest.keyClicks(z, text)
        QTest.keyClick(z, Qt.Key_Return)
        assert z.value() == 1.85, text


def test_routen_ohne_doppelte():
    from vdr import netz

    r = [{"km": 485, "ueber": "A48 · A1"}, {"km": 461, "ueber": "A1"}, {"km": 462, "ueber": "A1"}]
    assert [x["km"] for x in netz.sortieren(r)] == [461, 485]
    assert netz.autobahnen([("A 1;E 29", 100), ("A 48", 33), ("B 257", 50), ("A 565", 2)]) == "A1 · A48"
    assert netz.entpacken("_izlhA~rlgdF_{geC~ywl@_kwzCn`{nI") == [[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]


def test_fahrweise_vorschlag():
    w = rechnen.fahrweisen(462, 380, 295, 7, 8, 1.85)
    assert [x["verbrauch"] for x in w] == [7, 7.5, 8]
    assert w[0]["minuten"] > w[1]["minuten"] == 295 > w[2]["minuten"] and w[0]["euro"] < w[2]["euro"]
    assert rechnen.vorschlag(w, stundenwert=0)[0] == 0 and rechnen.vorschlag(w, stundenwert=100)[0] == 2
    nummer, grund = rechnen.vorschlag(w)
    assert nummer in (0, 1, 2) and "€" in grund and "." not in grund[:-1]


def test_verkehr_nur_auf_der_route_und_in_fahrtrichtung():
    from vdr import verkehr

    linie = [[50.0, 7.0], [50.1, 7.0], [50.2, 7.0]]
    hin = [[7.0, 50.05], [7.0, 50.07], [7.0, 50.09]]  # [Länge, Breite] wie vom Dienst
    gegen = list(reversed(hin))
    woanders = [[8.0, 50.05], [8.0, 50.09]]

    def m(kennung, g, **mehr):
        return {"identifier": kennung, "art": "warning", "geometry": {"coordinates": g}, "title": kennung, **mehr}

    treffer = verkehr.passend({"A1": [m("hin", hin, delayTimeValue="16"), m("gegen", gegen), m("fern", woanders),
                                      m("später", hin, future=True)]}, linie)
    assert [t["titel"] for t in treffer] == ["hin"] and "+16 min" in verkehr.bericht(treffer)


def test_google_link():
    link = rechnen.google_link([(50.1, 6.8), (49.7, 6.5), (51.9, 7.6)])
    assert "origin=50.100000%2C6.800000" in link and "waypoints=49.700000%2C6.500000" in link
    with pytest.raises(ValueError):
        rechnen.google_link([(1, 2)])


def test_neuerer_stand_gewinnt(tmp_path):
    s = daten.Speicher(tmp_path)
    k = s.setzen("ziel", {"name": "alt", "adresse": "x"})
    alt = {k: {**s.eintraege[k], "daten": {"name": "uralt", "adresse": "x"}, "geaendert": 1.0}}
    assert k in s.zusammenfuehren(alt) and s.holen(k)["name"] == "alt"
    neu = {k: {**s.eintraege[k], "geloescht": True, "geaendert": s.eintraege[k]["geaendert"] + 5}}
    assert s.zusammenfuehren(neu) == {} and s.alle("ziel") == []
    assert daten.Speicher(tmp_path).holen(k) is None


def test_fenster_merkt_sich_alles(qapp, tmp_path):
    s = daten.Speicher(tmp_path)
    f = Fenster(s, karte=False, abgleich=False)
    f.von.setValue(7.4)
    f.t_liter.setValue(40)
    f.t_km.setValue(500)
    f.tankung_speichern()
    g = Fenster(daten.Speicher(tmp_path), karte=False, abgleich=False)
    assert g.von.value() == 7.4 and g.buch.count() == 1
    g.uebernehmen()
    assert g.von.value() == g.bis.value() == 8.0


def test_fahrweise_auswahl(qapp, tmp_path):
    f = Fenster(daten.Speicher(tmp_path), karte=False, abgleich=False)
    assert f._mitte() == 7.5
    f.fahrweise_route.setCurrentIndex(0)
    assert f.fahrweise.currentIndex() == 0 and f._mitte() == 7
    g = Fenster(daten.Speicher(tmp_path), karte=False, abgleich=False)
    assert g.fahrweise.currentIndex() == g.fahrweise_route.currentIndex() == 0


def test_kosten_je_monat_und_jahr(qapp, tmp_path):
    t = [{"datum": "2026-11-27", "liter": 51.32, "preis": 1.55},  # alter Eintrag ohne Betrag
         {"datum": "2026-12-01", "liter": 40, "preis": 1.75, "betrag": 70.01},
         {"datum": "2026-12-02", "liter": 10, "preis": 1.7, "betrag": 17.0},
         {"datum": "2027-01-05", "liter": 20, "preis": 2.0, "betrag": 40.0}]
    a = rechnen.auswertung(t)
    assert a[2026][11]["betrag"] == 79.55 and a[2026][12] == {"anzahl": 2, "liter": 50, "betrag": 87.01}
    assert a[2027][1]["betrag"] == 40.0
    f = Fenster(daten.Speicher(tmp_path), karte=False, abgleich=False)
    f.t_liter.setValue(40)
    f.t_betrag.setValue(68.0)
    assert abs(f.t_preis.value() - 1.7) < 0.001 and f.t_betrag.value() == 68.0
    f.tankung_speichern()
    assert f.monate.rowCount() == 1 and f.monate.item(0, 3).text() == "68,00 €" and f.jahre.rowCount() == 1
