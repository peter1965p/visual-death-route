import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .fenster import Fenster


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Visual Death Route")
    app.setDesktopFileName("visual-death-route")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "icon.png")))
    fenster = Fenster()
    fenster.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
