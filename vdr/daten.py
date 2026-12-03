"""Einträge (Ziele, Fahrzeug, Tankungen): zuerst lokal, dann Abgleich mit PostgreSQL. Der neuere Stand gewinnt."""

import json
import os
import time
import uuid
from pathlib import Path

ORDNER = Path(os.environ.get("VDR_DATEN") or Path.home() / ".config" / "visual-death-route")

SCHEMA = """
create table if not exists eintraege (
    id text primary key,
    art text not null,
    daten jsonb not null,
    geaendert double precision not null,
    geloescht boolean not null default false
);
create or replace view ziele as
    select daten->>'name' as name, daten->>'adresse' as adresse, to_timestamp(geaendert) as stand
    from eintraege where art = 'ziel' and not geloescht;
create or replace view tankungen as
    select (daten->>'datum')::date as datum, (daten->>'liter')::numeric as liter, (daten->>'km')::numeric as km,
           (daten->>'preis')::numeric as preis_je_liter, daten->>'ort' as ort,
           coalesce((daten->>'betrag')::numeric, round((daten->>'liter')::numeric * (daten->>'preis')::numeric, 2)) as betrag
    from eintraege where art = 'tankung' and not geloescht;
"""


class Speicher:
    def __init__(self, ordner: Path = ORDNER):
        self.ordner = ordner
        self.datei = ordner / "daten.json"
        try:
            self.eintraege = json.loads(self.datei.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.eintraege = {}

    def sichern(self):
        self.ordner.mkdir(parents=True, exist_ok=True)
        neu = self.datei.with_suffix(".neu")
        neu.write_text(json.dumps(self.eintraege, ensure_ascii=False, indent=1), encoding="utf-8")
        neu.chmod(0o600)
        neu.replace(self.datei)

    def setzen(self, art: str, daten: dict, kennung: str | None = None) -> str:
        kennung = kennung or f"{art}-{uuid.uuid4().hex}"
        self.eintraege[kennung] = {"art": art, "daten": daten, "geaendert": time.time(), "geloescht": False}
        self.sichern()
        return kennung

    def loeschen(self, kennung: str):
        if kennung in self.eintraege:
            self.eintraege[kennung].update(geloescht=True, geaendert=time.time())
            self.sichern()

    def alle(self, art: str) -> list[tuple[str, dict]]:
        return [(k, e["daten"]) for k, e in self.eintraege.items() if e["art"] == art and not e["geloescht"]]

    def holen(self, kennung: str) -> dict | None:
        e = self.eintraege.get(kennung)
        return e["daten"] if e and not e["geloescht"] else None

    def zusammenfuehren(self, fern: dict) -> dict:
        """Übernimmt neuere Stände vom Server und gibt zurück, was der Server noch braucht."""
        for k, e in fern.items():
            if k not in self.eintraege or e["geaendert"] > self.eintraege[k]["geaendert"]:
                self.eintraege[k] = e
        self.sichern()
        return {k: e for k, e in self.eintraege.items() if k not in fern or e["geaendert"] > fern[k]["geaendert"]}


def einstellung(ordner: Path = ORDNER) -> dict:
    try:
        return json.loads((ordner / "datenbank.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def verbinden(angaben: dict):
    import keyring
    import psycopg

    passwort = keyring.get_password("deathroute", "postgres")
    if not passwort:
        raise RuntimeError("Datenbank-Passwort fehlt im Schlüsselbund (deathroute / postgres).")
    return psycopg.connect(host=angaben["host"], port=angaben.get("port", 5432), dbname=angaben["dbname"],
                           user=angaben["user"], password=passwort, sslmode="require", connect_timeout=6)


def fern_abgleich(lokal: dict, angaben: dict) -> dict:
    """Läuft im Hintergrund: liest den Serverstand, schreibt Neueres hin, gibt den Serverstand zurück."""
    from psycopg.types.json import Jsonb

    with verbinden(angaben) as con:
        con.execute(SCHEMA)
        fern = {k: {"art": a, "daten": d, "geaendert": g, "geloescht": x}
                for k, a, d, g, x in con.execute("select id, art, daten, geaendert, geloescht from eintraege")}
        for k, e in lokal.items():
            if k not in fern or e["geaendert"] > fern[k]["geaendert"]:
                con.execute(
                    "insert into eintraege values (%s, %s, %s, %s, %s) on conflict (id) do update set "
                    "art = excluded.art, daten = excluded.daten, geaendert = excluded.geaendert, "
                    "geloescht = excluded.geloescht where excluded.geaendert > eintraege.geaendert",
                    (k, e["art"], Jsonb(e["daten"]), e["geaendert"], e["geloescht"]))
    return fern
