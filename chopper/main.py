"""Entry point: start the Qt app, show the character, keep it up to date."""

import sys

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu

from chopper import settings as settings_store
from chopper.character_window import CharacterWindow

APPEARANCE_CHECK_MS = 60_000     # re-check the clock once a minute


def _tray_icon_pixmap():
    """A small orange dot so the menu bar icon is visible."""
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

        self.settings = settings_store.load()
        self.window = CharacterWindow(self.settings, settings_store.save)
        self.window.show()

        # Ask the window to re-check the clock every minute. Nothing is
        # redrawn unless the answer actually changed.
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.window.refresh_appearance)
        self.timer.start(APPEARANCE_CHECK_MS)

        self.tray = QSystemTrayIcon(QIcon(_tray_icon_pixmap()), self)
        self.tray.setToolTip("Chopper")
        tray_menu = QMenu()
        show_action = QAction("Show Chopper", self)
        quit_action = QAction("Quit", self)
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
