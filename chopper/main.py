"""Entry point: start the Qt app and show the character window."""

import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu

from chopper.character_window import CharacterWindow

ASSETS = Path(__file__).parent / "assets" / "private"


def current_appearance_image():
    """Return the PNG path for the current hour, or None if it is missing."""
    hour = datetime.now().hour
    name = "chopper_day.png" if 7 <= hour < 19 else "chopper_night.png"
    path = ASSETS / name
    return str(path) if path.exists() else None


def _tray_icon_pixmap():
    pixmap = QPixmap(22, 22)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(255, 140, 90))
    painter.setPen(QColor(0, 0, 0, 0))
    painter.drawEllipse(2, 2, 18, 18)
    painter.end()
    return pixmap


class ChopperApp(QObject):
    def __init__(self):
        super().__init__()
        self.app = QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)

        self.window = CharacterWindow(current_appearance_image())
        self.window.show()

        self.tray = QSystemTrayIcon(QIcon(_tray_icon_pixmap()))
        self.tray.setToolTip("Chopper")
        tray_menu = QMenu()
        show_action = QAction("Show Chopper")
        quit_action = QAction("Quit")
        show_action.triggered.connect(self.window.show)
        quit_action.triggered.connect(self.app.quit)
        tray_menu.addAction(show_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)
        self.tray.setContextMenu(tray_menu)
        self.tray.show()

    def run(self):
        return self.app.exec()


def main():
    return ChopperApp().run()


if __name__ == "__main__":
    sys.exit(main())
