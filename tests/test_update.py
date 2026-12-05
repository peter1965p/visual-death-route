import json

from vdr import update


def test_nur_neuere_version():
    antwort = lambda _: json.dumps({"tag_name": "v0.3.0", "assets": []}).encode()
    assert update.pruefen(antwort, "0.2.0")["version"] == "v0.3.0"
    assert update.pruefen(antwort, "0.3.0") is None


def test_falsche_pruefsumme_aendert_nichts(tmp_path):
    (tmp_path / "vdr").mkdir()
    try:
        update.paket_einspielen(b"kaputt", "0" * 64 + "  " + update.PAKET, tmp_path)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Prüfsumme nicht geprüft")
    assert (tmp_path / "vdr").is_dir()
