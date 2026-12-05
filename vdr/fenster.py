"""Das Fenster: links Route, Sprit und Tankbuch, rechts die Karte."""

import datetime as dt
import io
import json
from pathlib import Path

from PySide6.QtCore import QDate, QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QImage, QPixmap
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHeaderView, QTableWidget, QTableWidgetItem, QDateEdit, QDialog, QDoubleSpinBox, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QTabWidget,
                               QVBoxLayout, QWidget)

from . import __version__, update_ui, daten, netz, rechnen, verkehr

KARTE = Path(__file__).parent / "karte"
STIL = """
QWidget { background: #1a1c22; color: #e7e8ec; font-size: 13px; }
#titel { font-size: 21px; font-weight: 700; color: #f5a623; }
#karteText { background: #252833; border: 1px solid #383b47; border-radius: 12px; padding: 10px; }
#gedimmt { color: #9a9eab; }
#preisschild { background: #252833; border: 2px solid #f5a623; border-radius: 12px; padding: 10px; color: #f5a623; font-size: 30px; font-weight: 700; }
QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QListWidget { background: #1d1f26; border: 1px solid #383b47; border-radius: 8px; padding: 5px; }
QLineEdit:focus, QDoubleSpinBox:focus { border-color: #f5a623; }
QPushButton { border: 1px solid #383b47; border-radius: 8px; padding: 7px 12px; }
QPushButton:hover { background: #2c303b; }
QPushButton:disabled { color: #6b7080; }
#primaer { border: 1px solid #f5a623; color: #f5a623; font-weight: 700; font-size: 15px; padding: 9px; }
#zweit { border: 1px solid #5aa0e6; color: #5aa0e6; }
QTabWidget::pane { border: none; }
QTabBar::tab { padding: 8px 16px; border-bottom: 2px solid transparent; color: #9a9eab; }
QTabBar::tab:selected { color: #f5a623; border-bottom-color: #f5a623; }
QListWidget::item:selected { background: #2c303b; color: #f5a623; }
QTableWidget { background: #1d1f26; border: 1px solid #383b47; border-radius: 8px; }
QHeaderView::section { background: #252833; color: #5aa0e6; border: none; padding: 5px 8px; font-weight: 700; }
"""


class _Signale(QObject):
    fertig = Signal(object)
    fehler = Signal(str)


class _Aufgabe(QRunnable):
    def __init__(self, arbeit):
        super().__init__()
        self.arbeit, self.signale = arbeit, _Signale()

    def run(self):
        try:
            self.signale.fertig.emit(self.arbeit())
        except Exception as e:  # jede Störung gehört in die Statuszeile statt ins Nichts
            self.signale.fehler.emit(str(e).splitlines()[0] if str(e) else type(e).__name__)


class Zahl(QDoubleSpinBox):
    """Nimmt Komma und Punkt: „1,85“ und „1.85“ meinen dasselbe."""

    def _deutsch(self, text):
        komma = self.locale().decimalPoint()
        return text.replace(self.suffix(), "\0").replace("." if komma == "," else ",", komma).replace("\0", self.suffix())

    def validate(self, text, stelle):
        return super().validate(self._deutsch(text), stelle)

    def valueFromText(self, text):
        return super().valueFromText(self._deutsch(text))


def zahl(von, bis, wert, endung, stellen=1, schritt=1.0):
    z = Zahl(decimals=stellen, suffix=endung)
    z.setRange(von, bis)
    z.setSingleStep(schritt)
    z.setValue(wert)
    return z


MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")


def deutsch(wert: float) -> str:
    return f"{wert:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def tabelle(kopf) -> QTableWidget:
    t = QTableWidget(0, len(kopf))
    t.setHorizontalHeaderLabels(kopf)
    t.verticalHeader().hide()
    t.setShowGrid(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    return t


def fuellen(t: QTableWidget, zeilen):
    t.setRowCount(len(zeilen))
    for z, zeile in enumerate(zeilen):
        for s, text in enumerate(zeile):
            feld = QTableWidgetItem(text)
            if s:
                feld.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(z, s, feld)


class Fenster(QWidget):
    def __init__(self, speicher: daten.Speicher | None = None, karte: bool = True, abgleich: bool = True):
        super().__init__()
        self.speicher = speicher or daten.Speicher()
        self.ergebnis, self.karte_da, self._laeuft = None, False, []
        self.setWindowTitle("Visual Death Route")
        self.setStyleSheet(STIL)
        self.resize(1320, 840)

        seite = QFrame()
        seite.setFixedWidth(400)
        s = QVBoxLayout(seite)
        s.addWidget(QLabel("Visual Death Route", objectName="titel"))
        reiter = QTabWidget()
        s.addWidget(reiter, 1)
        self.status = QLabel("Bereit.", objectName="gedimmt")
        self.status.setWordWrap(True)
        s.addWidget(self.status)

        def blatt(name):
            w = QWidget()
            l = QVBoxLayout(w)
            l.setContentsMargins(0, 8, 0, 0)
            reiter.addTab(w, name)
            return l

        def knopf(ziel, text, aktion, name=""):
            k = QPushButton(text, objectName=name)
            k.clicked.connect(lambda *_: aktion())
            ziel.addWidget(k)
            return k

        # ---- Route
        r = blatt("Route")
        self.start = QLineEdit(placeholderText="Start, am besten mit Postleitzahl")
        self.stopps = QLineEdit(placeholderText="Zwischenstopps, mit ; getrennt")
        self.ziel = QLineEdit(placeholderText="Ziel")
        for feld in (self.start, self.stopps, self.ziel):
            r.addWidget(feld)
            feld.returnPressed.connect(self.berechnen)
        self.zurueck = QCheckBox("Hin und zurück")
        self.zurueck.setChecked(False)
        r.addWidget(self.zurueck)
        self.k_route = knopf(r, "Route && Verkehr berechnen", self.berechnen, "primaer")
        self.preisschild = QLabel(objectName="preisschild")
        self.preisschild.setWordWrap(True)
        self.preisschild.hide()
        r.addWidget(self.preisschild)
        self.info = QLabel("Start und Ziel eingeben.", objectName="karteText")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.fahrweise_route = QComboBox()
        self.fahrweise_route.addItems([n for n, _ in rechnen.FAHRWEISEN])
        self.fahrweise_route.setCurrentIndex(1)
        r.addWidget(self.fahrweise_route)
        self.wege = QComboBox()
        self.wege.hide()
        self.wege.currentIndexChanged.connect(self.weg_gewaehlt)
        r.addWidget(self.wege)
        rollen = QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame)
        rollen.setWidget(self.info)
        self.info.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        r.addWidget(rollen, 3)
        zeile = QHBoxLayout()
        self.k_handy = knopf(zeile, "📱 Aufs Handy (QR)", self.handy, "zweit")
        knopf(zeile, "Link kopieren", self.link_kopieren)
        r.addLayout(zeile)
        r.addWidget(QLabel("Gespeicherte Ziele", objectName="gedimmt"))
        self.ziele = QListWidget()
        self.ziele.itemDoubleClicked.connect(lambda e: self.ziel.setText(self.speicher.holen(e.data(Qt.UserRole))["adresse"]))
        r.addWidget(self.ziele, 1)
        self.ziele.setMinimumHeight(60)
        self.zielname = QLineEdit(placeholderText="Name zum Speichern, z. B. Arbeit")
        r.addWidget(self.zielname)
        zeile = QHBoxLayout()
        knopf(zeile, "Ziel speichern", self.ziel_speichern)
        knopf(zeile, "Als Start", self.als_start)
        knopf(zeile, "Löschen", lambda: self.entfernen(self.ziele))
        r.addLayout(zeile)

        # ---- Auto und Sprit
        aussen = blatt("Auto && Sprit")
        flaeche = QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame)
        inhalt = QWidget()
        a = QVBoxLayout(inhalt)
        a.setContentsMargins(0, 0, 0, 0)
        flaeche.setWidget(inhalt)
        aussen.addWidget(flaeche)
        form = QFormLayout()
        self.modell = QComboBox()
        self.modell.addItems(list(rechnen.FAHRZEUGE))
        self.von = zahl(1, 40, 7, " l/100 km", 1, 0.1)
        self.bis = zahl(1, 40, 8, " l/100 km", 1, 0.1)
        self.tank = zahl(5, 200, 62, " l", 0)
        self.sorte = QComboBox()
        self.sorte.addItems(["Super E5", "Super E10", "Diesel"])
        self.fahrweise = QComboBox()
        self.fahrweise.addItems([n for n, _ in rechnen.FAHRWEISEN])
        self.fahrweise.setCurrentIndex(1)
        self.preis = zahl(0.5, 4, 1.75, " €/l", 3, 0.01)
        self.fuellung = zahl(0, 200, 62, " l", 0, 5)
        for text, feld in (("Fahrzeug", self.modell), ("Verbrauch von", self.von), ("bis", self.bis), ("Tank", self.tank),
                           ("Sorte", self.sorte), ("Fahrweise", self.fahrweise), ("Preis hier", self.preis),
                           ("Gerade im Tank", self.fuellung)):
            form.addRow(text, feld)
        a.addLayout(form)
        a.addWidget(QLabel("⛽ Lohnt sich der Tank-Umweg (z. B. Luxemburg)?", objectName="gedimmt"))
        form = QFormLayout()
        self.preis_dort = zahl(0.5, 4, 1.55, " €/l", 3, 0.01)
        self.mehr_km = zahl(0, 2000, 120, " km", 0, 5)
        self.menge = zahl(1, 200, 50, " l", 0, 5)
        form.addRow("Preis dort", self.preis_dort)
        form.addRow("Zusätzliche km", self.mehr_km)
        form.addRow("Ich tanke", self.menge)
        a.addLayout(form)
        self.urteil = QLabel(objectName="karteText")
        self.urteil.setWordWrap(True)
        a.addWidget(self.urteil)
        a.addWidget(QLabel("🚗 Fahrweise-Vorschlag", objectName="gedimmt"))
        self.weise = QLabel("Erst eine Route berechnen.", objectName="karteText")
        self.weise.setWordWrap(True)
        a.addWidget(self.weise)
        a.addStretch()

        # ---- Tankbuch
        t = blatt("Tankbuch")
        form = QFormLayout()
        self.datum = QDateEdit(QDate.currentDate(), calendarPopup=True, displayFormat="dd.MM.yyyy")
        self.t_liter = zahl(0, 200, 0, " l", 2)
        self.t_km = zahl(0, 3000, 0, " km", 0, 10)
        self.t_preis = zahl(0.5, 4, 1.55, " €/l", 3, 0.01)
        self.t_betrag = zahl(0, 1000, 0, " €", 2)
        self.t_ort = QLineEdit(placeholderText="z. B. Wasserbillig")
        # Liter und Preis ergeben den Betrag; wer den Betrag von der Quittung eintippt, bekommt den Preis passend gerechnet
        self.t_liter.valueChanged.connect(self.betrag_rechnen)
        self.t_preis.valueChanged.connect(self.betrag_rechnen)
        self.t_betrag.valueChanged.connect(self.preis_rechnen)
        for text, feld in (("Datum", self.datum), ("Getankt", self.t_liter), ("km seit letztem Voll", self.t_km),
                           ("Preis je Liter", self.t_preis), ("Bezahlt (Quittung)", self.t_betrag),
                           ("Ort", self.t_ort)):
            form.addRow(text, feld)
        t.addLayout(form)
        knopf(t, "Tankung eintragen", self.tankung_speichern, "primaer")
        self.messung = QLabel(objectName="karteText")
        self.messung.setWordWrap(True)
        t.addWidget(self.messung)
        self.k_uebernehmen = knopf(t, "Gemessenen Verbrauch übernehmen", self.uebernehmen, "zweit")
        self.buch = QListWidget()
        t.addWidget(self.buch, 1)
        knopf(t, "Ausgewählte Tankung löschen", lambda: self.entfernen(self.buch))

        # ---- Kosten: Monate und Jahre
        k = blatt("Kosten")
        self.jahr = QComboBox()
        self.jahr.currentIndexChanged.connect(lambda *_: self.kosten_zeigen())
        k.addWidget(self.jahr)
        self.summe = QLabel(objectName="preisschild")
        self.summe.setWordWrap(True)
        k.addWidget(self.summe)
        k.addWidget(QLabel("Monate", objectName="gedimmt"))
        self.monate = tabelle(("Monat", "Mal", "Liter", "Bezahlt"))
        k.addWidget(self.monate, 3)
        k.addWidget(QLabel("Alle Jahre", objectName="gedimmt"))
        self.jahre = tabelle(("Jahr", "Mal", "Liter", "Bezahlt"))
        k.addWidget(self.jahre, 1)

        zeile = QHBoxLayout()
        self.k_abgleich = knopf(zeile, "⇅ Mit PostgreSQL abgleichen", self.abgleichen, "zweit")
        self.dunkel = QCheckBox("Dunkle Karte")
        zeile.addWidget(self.dunkel)
        knopf(zeile, f"⟳ Version {__version__}", lambda: update_ui.suchen(self, self.status.setText, laut=True), "zweit")
        s.addLayout(zeile)

        alles = QHBoxLayout(self)
        alles.setContentsMargins(0, 0, 0, 0)
        alles.addWidget(seite)
        if karte:
            self.karte = QWebEngineView()
            profil = QWebEngineProfile("visual-death-route", QGuiApplication.instance())
            profil.setHttpUserAgent(netz.KENNUNG["User-Agent"])
            self.karte.setPage(QWebEnginePage(profil, self.karte))
            html = (KARTE / "karte.html").read_text(encoding="utf-8")
            html = html.replace("/*CSS*/", (KARTE / "leaflet.css").read_text(encoding="utf-8"))
            html = html.replace("/*JS*/", (KARTE / "leaflet.js").read_text(encoding="utf-8"))
            self.karte.loadFinished.connect(self._karte_geladen)
            self.karte.setHtml(html, QUrl("https://visualdeathroute.localhost/"))
        else:
            self.karte = QLabel("Karte aus", alignment=Qt.AlignCenter)
        alles.addWidget(self.karte, 1)

        self.fahrweise_route.currentIndexChanged.connect(lambda i: self.fahrweise.setCurrentIndex(i))
        self.fahrweise.currentIndexChanged.connect(lambda i: self.fahrweise_route.setCurrentIndex(i))
        self.laden()
        self.fahrweise_route.setCurrentIndex(self.fahrweise.currentIndex())
        self.modell.currentTextChanged.connect(self.modell_gewaehlt)
        for feld in (self.von, self.bis, self.tank, self.preis, self.fuellung, self.preis_dort, self.mehr_km, self.menge):
            feld.valueChanged.connect(lambda *_: self.rechnen_neu(merken=True))
        for feld in (self.sorte, self.fahrweise):
            feld.currentTextChanged.connect(lambda *_: self.rechnen_neu(merken=True))
        self.zurueck.toggled.connect(lambda *_: self.ergebnis and self.berechnen())
        self.dunkel.toggled.connect(lambda an: self._js(f"dunkel({json.dumps(an)})"))
        if abgleich:
            self.abgleichen()

    # ---- Hintergrundarbeit
    def _starten(self, arbeit, fertig, knopf, meldung):
        knopf.setEnabled(False)
        self.status.setText(meldung)
        a = _Aufgabe(arbeit)
        self._laeuft.append(a.signale)

        def ende(aktion, wert):
            knopf.setEnabled(True)
            self._laeuft.remove(a.signale)
            aktion(wert)

        a.signale.fertig.connect(lambda w: ende(fertig, w))
        a.signale.fehler.connect(lambda t: ende(self.status.setText, f"⚠ {t}"))
        QThreadPool.globalInstance().start(a)

    def _js(self, befehl):
        if self.karte_da:
            self.karte.page().runJavaScript(befehl)

    def _karte_geladen(self, ok):
        self.karte_da = ok
        self._js(f"dunkel({json.dumps(self.dunkel.isChecked())})")
        self._zeichnen()

    # ---- Daten
    def laden(self):
        a = self.speicher.holen("fahrzeug") or {}
        felder = (self.modell, self.von, self.bis, self.tank, self.preis, self.fuellung, self.preis_dort, self.mehr_km,
                  self.menge, self.sorte, self.fahrweise, self.start)
        for f in felder:
            f.blockSignals(True)
        for f, k in ((self.modell, "modell"), (self.sorte, "sorte"), (self.fahrweise, "fahrweise")):
            if k in a:
                f.setCurrentText(a[k])
        for f, k in ((self.von, "von"), (self.bis, "bis"), (self.tank, "tank"), (self.preis, "preis"), (self.fuellung, "fuellung"),
                     (self.preis_dort, "preis_dort"), (self.mehr_km, "mehr_km"), (self.menge, "menge")):
            if k in a:
                f.setValue(a[k])
        if a.get("start") and not self.start.text():
            self.start.setText(a["start"])
        for f in felder:
            f.blockSignals(False)
        self.ziele.clear()
        for kennung, z in sorted(self.speicher.alle("ziel"), key=lambda e: e[1]["name"].lower()):
            eintrag = QListWidgetItem(f"{z['name']}  –  {z['adresse']}")
            eintrag.setData(Qt.UserRole, kennung)
            self.ziele.addItem(eintrag)
        self.buch.clear()
        for kennung, t in sorted(self.speicher.alle("tankung"), key=lambda e: e[1]["datum"], reverse=True):
            tag = dt.date.fromisoformat(t["datum"]).strftime("%d.%m.%Y")
            km = f"   {t['km']:.0f} km" if t.get("km") else ""
            eintrag = QListWidgetItem(f"{tag}   {deutsch(rechnen.betrag(t))} €   {deutsch(t['liter'])} l{km}   {t['ort']}")
            eintrag.setData(Qt.UserRole, kennung)
            self.buch.addItem(eintrag)
        self.kosten_fuellen()
        self.rechnen_neu()

    def kosten_fuellen(self):
        self.auswertung = rechnen.auswertung([t for _, t in self.speicher.alle("tankung")])
        heute = dt.date.today().year
        vorher = self.jahr.currentData() or heute
        self.jahr.blockSignals(True)
        self.jahr.clear()
        for j in sorted(set(self.auswertung) | {heute}, reverse=True):
            self.jahr.addItem(str(j), j)
        self.jahr.setCurrentIndex(max(0, self.jahr.findData(vorher)))
        self.jahr.blockSignals(False)
        alle = []
        for j in sorted(self.auswertung, reverse=True):
            m = self.auswertung[j].values()
            alle.append((str(j), str(sum(x["anzahl"] for x in m)), deutsch(sum(x["liter"] for x in m)),
                         deutsch(sum(x["betrag"] for x in m)) + " €"))
        fuellen(self.jahre, alle)
        self.kosten_zeigen()

    def kosten_zeigen(self):
        jahr, heute = self.jahr.currentData(), dt.date.today()
        monate = self.auswertung.get(jahr, {})
        fuellen(self.monate, [(MONATE[m - 1], str(w["anzahl"]), deutsch(w["liter"]), deutsch(w["betrag"]) + " €")
                              for m, w in sorted(monate.items())])
        text = f"{jahr}: {deutsch(sum(w['betrag'] for w in monate.values()))} €"
        if jahr == heute.year:
            text = f"{MONATE[heute.month - 1]}: {deutsch(monate.get(heute.month, {}).get('betrag', 0))} €\n" + text
        self.summe.setText(text)

    def betrag_rechnen(self, *_):
        self.t_betrag.blockSignals(True)
        self.t_betrag.setValue(round(self.t_liter.value() * self.t_preis.value(), 2))
        self.t_betrag.blockSignals(False)

    def preis_rechnen(self, wert):
        if self.t_liter.value() > 0 and wert > 0:
            self.t_preis.blockSignals(True)
            self.t_preis.setValue(wert / self.t_liter.value())
            self.t_preis.blockSignals(False)

    def fahrzeug_merken(self):
        self.speicher.setzen("fahrzeug", {
            "modell": self.modell.currentText(), "sorte": self.sorte.currentText(),
            "fahrweise": self.fahrweise.currentText(),
            "von": self.von.value(), "bis": self.bis.value(), "tank": self.tank.value(),
            "preis": self.preis.value(), "fuellung": self.fuellung.value(), "preis_dort": self.preis_dort.value(),
            "mehr_km": self.mehr_km.value(), "menge": self.menge.value(),
            "start": (self.speicher.holen("fahrzeug") or {}).get("start", "")}, "fahrzeug")

    def modell_gewaehlt(self, name):
        w = rechnen.FAHRZEUGE[name]
        self.von.setValue(w["von"])
        self.bis.setValue(w["bis"])
        self.tank.setValue(w["tank"])
        self.sorte.setCurrentText(w["sorte"])
        self.rechnen_neu(merken=True)

    def rechnen_neu(self, merken=False):
        if merken:
            self.fahrzeug_merken()
        u = rechnen.umweg_lohnt(self.menge.value(), self.preis.value(), self.preis_dort.value(), self.mehr_km.value(),
                                self._mitte())
        gut = u["unterm_strich"] > 0
        text = (f"Billiger getankt: {u['ersparnis']:.2f} €\nUmweg kostet: {u['umweg']:.2f} €\n"
                + (f"✅ Lohnt sich: {u['unterm_strich']:.2f} € gespart" if gut
                   else f"❌ Lohnt nicht: {-u['unterm_strich']:.2f} € draufgelegt"))
        self.urteil.setText(text.replace(".", ",") + "\n(ohne Zeit und Verschleiß)")
        gemessen = rechnen.gemessener_verbrauch([t for _, t in self.speicher.alle("tankung")])
        self.messung.setText(f"Gemessen: {gemessen:.1f} l/100 km" if gemessen else
                             "Noch keine Messung. Voll tanken und die km seit dem letzten Volltanken eintragen.")
        self.k_uebernehmen.setEnabled(bool(gemessen))
        self._info()

    def _mitte(self) -> float:
        """Verbrauch der gewählten Fahrweise: unterer Wert, Mitte oder oberer Wert."""
        von, bis = sorted((self.von.value(), self.bis.value()))
        return (von, (von + bis) / 2, bis)[max(0, self.fahrweise.currentIndex())]

    def _fahrweise(self) -> str:
        e = self.ergebnis
        weisen = rechnen.fahrweisen(e["km"], e["autobahn_km"], e["minuten"], self.von.value(), self.bis.value(),
                                    self.preis.value())
        nummer, grund = rechnen.vorschlag(weisen)
        zeilen = []
        for i, w in enumerate(weisen):
            std, rest = divmod(round(w["minuten"]), 60)
            zahlen = f"{w['verbrauch']:.1f} l · {std}:{rest:02d} h · {w['euro']:.2f} €".replace(".", ",")
            zeilen.append(f"{'👉' if i == nummer else '  •'} {w['name']}\n      {zahlen}")
        return ("\n".join(zeilen) + f"\n\nVorschlag: {weisen[nummer]['name']}\n{grund}\n"
                "(Zeit mit 8 € je Stunde bewertet, Zeiten geschätzt, ohne Verkehr)")

    def _info(self):
        if not self.ergebnis:
            return
        vorschlag = self._fahrweise()
        self.weise.setText(vorschlag)
        e = self.ergebnis
        km = e["km"]
        minuten = rechnen.fahrweisen(km, e["autobahn_km"], e["minuten"], self.von.value(), self.bis.value(),
                                     self.preis.value())[max(0, self.fahrweise.currentIndex())]["minuten"]
        von, bis = sorted((self.von.value(), self.bis.value()))
        mitte = self._mitte()
        unten, oben = rechnen.kosten(km, von, bis, self.preis.value())
        dort = rechnen.kosten(km, mitte, mitte, self.preis_dort.value())[0]

        def d(wert, stellen=2):
            return f"{wert:.{stellen}f}".replace(".", ",")

        zurueck = len(e["fahrt"]) > len(e["punkte"])
        titel = "A → B und zurück" if zurueck else "Fahrt A → B"
        spanne = f"{d(von, 1)} l: {d(unten)} € · {d(bis, 1)} l: {d(oben)} €" if bis > von else f"bei {d(von, 1)} l/100 km"
        self.preisschild.setText(
            f"{titel}:  {d(rechnen.kosten(km, mitte, mitte, self.preis.value())[0])} €<br>"
            f"<span style='font-size:13px;color:#e7e8ec'>{self.fahrweise.currentText()}<br>{spanne}<br>"
            f"mit Sprit für {d(self.preis_dort.value(), 3)} €/l: {d(dort)} €</span>")
        self.preisschild.show()
        weit = rechnen.reichweite(min(self.fuellung.value(), self.tank.value()), bis)
        std, rest = divmod(round(minuten), 60)
        verlust = sum(m["minuten"] for m in e["verkehr"])
        gesperrt = any(m["gesperrt"] for m in e["verkehr"])
        meldungen = f"Stand {e['stand']} Uhr\n" + verkehr.bericht(e["verkehr"])
        if e["verkehr_fehlt"]:
            meldungen += f"\n⚠ Unvollständig, nicht abrufbar: {', '.join(e['verkehr_fehlt'])}"
        std_v, rest_v = divmod(round(minuten + verlust), 60)
        zusatz = f"🕒 {std_v} h {rest_v:02d} min mit {verlust} min Stau"
        if gesperrt:
            zusatz += "<br>⛔ Autobahn auf diesem Weg gesperrt – Details unten"
        self.preisschild.setText(self.preisschild.text() + f"<br><span style='font-size:13px;color:#e7e8ec'>{zusatz}</span>")
        orte = "\n".join(f"{'ABCDEFGHIJ'[min(i, 9)]}  {p['name']}" for i, p in enumerate(e["punkte"]))
        preis = self.preis.value()

        def rechnung(v):
            menge = rechnen.liter(km, v)
            return (f"{d(km, 1)} km × {d(v, 1)} l ÷ 100 = {d(menge)} l\n"
                    f"{d(menge)} l × {d(preis, 3)} € = {d(menge * preis)} €")

        je_km = rechnen.kosten(1, mitte, mitte, preis)[0]
        werte = sorted({von, mitte, bis})
        self.info.setText(
            f"{d(km, 0)} km · {std} h {rest:02d} min (ohne Verkehr) · {self.sorte.currentText()}\n\n"
            f"{meldungen}\n\n"
            f"🚗 Fahrweise\n{vorschlag}\n\n"
            "So wird gerechnet:\n" + "\n\n".join(rechnung(v) for v in werte)
            + f"\n\nJe Kilometer: {d(je_km * 100, 1)} Cent\n"
            + (f"✅ Tank reicht (noch etwa {weit - km:.0f} km Reserve)" if weit - km > 50 else
               f"⛽ Unterwegs tanken: der Tank reicht etwa {weit:.0f} km")
            + f"\n\n{orte}")

    # ---- Route
    def berechnen(self):
        if not self.k_route.isEnabled():
            return
        namen = [self.start.text(), *self.stopps.text().split(";"), self.ziel.text()]
        namen = [n.strip() for n in namen if n.strip()]
        if not self.start.text().strip() or not self.ziel.text().strip():
            return self.status.setText("Start und Ziel fehlen.")
        zurueck = self.zurueck.isChecked()

        def arbeit():
            punkte = [netz.ort(n) for n in namen]
            fahrt = punkte + [punkte[0]] if zurueck else punkte
            routen = netz.routen(fahrt)
            meldungen, fehler = verkehr.laden(sorted({a for r in routen for a in r["autobahnen"]}))
            for r in routen:
                r["verkehr"] = verkehr.passend(meldungen, r["linie"])
                r["verkehr_fehlt"] = sorted(f for f in fehler if f.split("/")[0] in r["autobahnen"])
                r["stand"] = f"{dt.datetime.now():%H:%M}"
            return {"routen": routen, "punkte": punkte, "fahrt": fahrt}

        def fertig(e):
            self.ergebnis = {**e["routen"][0], **e}
            if not self.speicher.holen("fahrzeug"):
                self.fahrzeug_merken()
            self.speicher.setzen("fahrzeug", {**self.speicher.holen("fahrzeug"), "start": self.start.text().strip()}, "fahrzeug")
            self.wege.blockSignals(True)
            self.wege.clear()
            for r in e["routen"]:
                std, rest = divmod(round(r["minuten"]), 60)
                verlust = sum(m["minuten"] for m in r["verkehr"])
                zeichen = "⛔ " if any(m["gesperrt"] for m in r["verkehr"]) else ""
                self.wege.addItem(f"{zeichen}{r['km']:.0f} km · {std}:{rest:02d} h" + (f" +{verlust} min" if verlust else "")
                                  + f" · {r['ueber']}")
            self.wege.blockSignals(False)
            self.wege.show()
            self._info()
            self._zeichnen()
            self.status.setText("Route fertig. Bitte prüfen, ob die gefundenen Orte stimmen.")

        self._starten(arbeit, fertig, self.k_route, "Route wird berechnet …")

    def weg_gewaehlt(self, nummer):
        if self.ergebnis and 0 <= nummer < len(self.ergebnis["routen"]):
            self.ergebnis.update(self.ergebnis["routen"][nummer])
            self._info()
            self._zeichnen()

    def _zeichnen(self):
        if self.ergebnis:
            meldungen = [{**{k: m[k] for k in ("punkt", "titel", "minuten")}, "art": "anschluss" if m["anschluss"] else m["art"]}
                         for m in self.ergebnis["verkehr"]]
            self._js(f"zeigen({json.dumps(self.ergebnis['linie'])},{json.dumps(self.ergebnis['punkte'])},{json.dumps(meldungen)})")

    def _link(self):
        if not self.ergebnis:
            self.status.setText("Erst eine Route berechnen.")
            return None
        return rechnen.google_link([(p["lat"], p["lon"]) for p in self.ergebnis["fahrt"]])

    def link_kopieren(self):
        if link := self._link():
            QGuiApplication.clipboard().setText(link)
            self.status.setText("Google-Maps-Link kopiert.")

    def handy(self):
        if not (link := self._link()):
            return
        import qrcode

        puffer = io.BytesIO()
        qrcode.make(link, box_size=7, border=3).save(puffer, format="PNG")
        dialog = QDialog(self)
        dialog.setWindowTitle("Mit dem Handy scannen")
        l = QVBoxLayout(dialog)
        bild = QLabel()
        bild.setPixmap(QPixmap.fromImage(QImage.fromData(puffer.getvalue())))
        l.addWidget(bild)
        l.addWidget(QLabel("Öffnet die Route in Google Maps (mit Verkehr und Ansagen)."))
        dialog.exec()

    def ziel_speichern(self):
        name, adresse = self.zielname.text().strip(), self.ziel.text().strip()
        if not name or not adresse:
            return self.status.setText("Ziel oben und Name unten eintragen.")
        self.speicher.setzen("ziel", {"name": name, "adresse": adresse})
        self.zielname.clear()
        self.laden()

    def als_start(self):
        if e := self.ziele.currentItem():
            self.start.setText(self.speicher.holen(e.data(Qt.UserRole))["adresse"])

    def entfernen(self, liste):
        if e := liste.currentItem():
            self.speicher.loeschen(e.data(Qt.UserRole))
            self.laden()

    def tankung_speichern(self):
        if self.t_liter.value() <= 0:
            return self.status.setText("Wie viele Liter waren es?")
        self.speicher.setzen("tankung", {
            "datum": self.datum.date().toString(Qt.ISODate), "liter": self.t_liter.value(), "km": self.t_km.value(),
            "preis": self.t_preis.value(), "betrag": round(self.t_betrag.value(), 2), "ort": self.t_ort.text().strip()})
        self.t_liter.setValue(0)
        self.t_km.setValue(0)
        self.laden()
        self.status.setText("Eingetragen.")

    def uebernehmen(self):
        if wert := rechnen.gemessener_verbrauch([t for _, t in self.speicher.alle("tankung")]):
            self.von.setValue(wert)
            self.bis.setValue(wert)

    def abgleichen(self):
        angaben = daten.einstellung(self.speicher.ordner)
        if not angaben:
            return self.status.setText("Keine Datenbank eingerichtet (datenbank.json). Daten bleiben lokal.")
        kopie = json.loads(json.dumps(self.speicher.eintraege))

        def fertig(fern):
            self.speicher.zusammenfuehren(fern)
            self.laden()
            self.status.setText(f"Abgeglichen mit PostgreSQL ({dt.datetime.now():%H:%M} Uhr).")

        self._starten(lambda: daten.fern_abgleich(kopie, angaben), fertig, self.k_abgleich, "Abgleich läuft …")

    def closeEvent(self, ereignis):
        angaben = daten.einstellung(self.speicher.ordner)
        if angaben and QThreadPool.globalInstance().waitForDone(100):
            try:
                daten.fern_abgleich(self.speicher.eintraege, angaben)
            except Exception:
                pass  # lokal ist alles gesichert; der nächste Start gleicht ab
        super().closeEvent(ereignis)
