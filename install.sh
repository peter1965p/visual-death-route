#!/bin/sh
# Richtet Visual Death Route für den aktuellen Benutzer ein (ohne root): eigene Python-Umgebung und Startmenü-Eintrag.
set -e
ORT="$(cd "$(dirname "$0")" && pwd)"
case "$ORT" in *" "*) echo "Bitte in einen Ordner ohne Leerzeichen entpacken: $ORT" >&2; exit 1;; esac
command -v python3 >/dev/null || { echo "python3 fehlt." >&2; exit 1; }
python3 -m venv "$ORT/venv"
"$ORT/venv/bin/pip" install -q -r "$ORT/requirements.txt"
MENUE="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$MENUE"
cat > "$MENUE/visual-death-route.desktop" <<ENDE
[Desktop Entry]
Type=Application
Name=Visual Death Route
Comment=Routenplaner mit Spritrechner
Exec=env PYTHONPATH=$ORT $ORT/venv/bin/python -m vdr
Path=$ORT
Icon=$ORT/vdr/icon.png
Categories=Utility;
StartupWMClass=visual-death-route
ENDE
echo "Fertig. Visual Death Route steht im Startmenü. Datenbank-Abgleich (freiwillig): siehe README."
