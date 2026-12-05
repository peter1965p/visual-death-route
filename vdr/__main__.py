import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import update_ui
from .fenster import Fenster


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Visual Death Route")
    app.setDesktopFileName("visual-death-route")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "icon.png")))
    fenster = Fenster()
    fenster.show()
    QTimer.singleShot(5000, lambda: update_ui.suchen(fenster, fenster.status.setText))
    code = app.exec()
    if getattr(fenster, "neustart", False):  # nach dem Update mit dem neuen Code neu starten
        os.environ["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
        os.execv(sys.executable, [sys.executable, "-m", "vdr"])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
