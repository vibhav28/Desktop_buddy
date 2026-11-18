"""Entry point: start the Qt app, show the character, keep it up to date."""

import sys

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu

from chopper import settings as settings_store
from chopper.chat_bubble import ChatBubble
from chopper.character_window import CharacterWindow
from chopper.peek import PeekController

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
        self.app.aboutToQuit.connect(self._shutdown)

        self.settings = settings_store.load()
        self.window = CharacterWindow(self.settings, settings_store.save)
        self.window.show()

        # Ask the window to re-check the clock every minute. Nothing is
        # redrawn unless the answer actually changed.
        self.bubble = ChatBubble()
        self.window.on_open_chat = self.toggle_chat
        self.window.on_moved = self.reposition_chat

        self.peek = PeekController(self.window, self.settings, settings_store.save, self)
        self.peek.also_hide = [self.bubble]
        self.window.peek_controller = self.peek

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.window.refresh_appearance)
        self.timer.start(APPEARANCE_CHECK_MS)

        self.tray = QSystemTrayIcon(QIcon(_tray_icon_pixmap()), self)
        self.tray.setToolTip("Chopper")
        tray_menu = QMenu()
        show_action = QAction("Show Chopper", self)
        show_action.triggered.connect(self._show_window)
        tray_menu.addAction(show_action)

        talk_action = QAction("Talk to Chopper", self)
        talk_action.triggered.connect(self.toggle_chat)
        tray_menu.addAction(talk_action)

        # Always reachable from the menu bar, so peek mode can never
        # leave you with no way to get Chopper back.
        self.peek_action = QAction("Peek mode (hide until hovered)", self)
        self.peek_action.setCheckable(True)
        self.peek_action.setChecked(self.peek.enabled)
        self.peek_action.triggered.connect(self.peek.set_enabled)
        tray_menu.addAction(self.peek_action)

        tray_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.app.quit)
        tray_menu.addAction(quit_action)
        self.tray.setContextMenu(tray_menu)
        self.tray.show()

    def _shutdown(self):
        """Let any in-flight reply finish or stop before Qt tears down."""
        self.bubble.shutdown()

    def reposition_chat(self):
        """Keep the bubble beside Chopper while he is dragged around."""
        if not self.bubble.isVisible():
            return
        screen = self.window.screen() or self.app.primaryScreen()
        self.bubble.position_near(self.window.geometry(),
                                  screen.availableGeometry())

    def toggle_chat(self):
        """Open the bubble beside Chopper, or close it if already open."""
        if self.bubble.isVisible():
            self.bubble.hide()
            return
        screen = self.window.screen() or self.app.primaryScreen()
        self.bubble.position_near(self.window.geometry(),
                                  screen.availableGeometry())
        self.bubble.refresh_status()
        self.bubble.show()
        self.bubble.raise_()
        self.bubble.activateWindow()
        self.bubble.input.setFocus()

    def _show_window(self):
        """Show Chopper, and switch peek mode off if it was hiding him."""
        if self.peek.enabled:
            self.peek.set_enabled(False)
            self.peek_action.setChecked(False)
        self.window.show()

    def run(self):
        return self.app.exec()


def main():
    return ChopperApp().run()


if __name__ == "__main__":
    sys.exit(main())
