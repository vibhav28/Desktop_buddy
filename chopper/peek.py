"""Hover-reveal ("peek") mode.

When peek mode is on, Chopper stays hidden and only comes back when the
mouse moves to the spot where he was last parked. If he was parked near
a screen edge, sliding into that edge brings him back too.

The geometry lives in trigger_rect() as a pure function so it can be
tested without a running app, the same way appearance.py can.
"""

import os

from PySide6.QtCore import QObject, QRect, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication

# Set CHOPPER_DEBUG=1 before launching to print what peek mode is seeing.
DEBUG = os.environ.get("CHOPPER_DEBUG") == "1"

POLL_INTERVAL_MS = 120      # how often we look at the cursor
TRIGGER_MARGIN_PX = 12      # slack around his parked spot
EDGE_SNAP_PX = 60           # parked this close to a screen edge? reach the edge
KEEP_OPEN_MARGIN_PX = 30    # slack around him before he hides again
HIDE_DELAY_TICKS = 5        # ~600 ms of the cursor being away


def trigger_rect(window_rect, screen_rect,
                 margin=TRIGGER_MARGIN_PX, edge_snap=EDGE_SNAP_PX):
    """Where the cursor has to go to bring Chopper back.

    It is the spot he was last parked in, grown by a small margin, so you
    summon him by moving to where he was. If he was parked close to a
    screen edge, the zone stretches out to that edge as well, so sliding
    into the side of the screen works too.
    """
    rect = QRect(window_rect).adjusted(-margin, -margin, margin, margin)
    if rect.left() - screen_rect.left() <= edge_snap:
        rect.setLeft(screen_rect.left())
    if screen_rect.right() - rect.right() <= edge_snap:
        rect.setRight(screen_rect.right())
    if rect.top() - screen_rect.top() <= edge_snap:
        rect.setTop(screen_rect.top())
    if screen_rect.bottom() - rect.bottom() <= edge_snap:
        rect.setBottom(screen_rect.bottom())
    return rect.intersected(screen_rect)


class PeekController(QObject):
    """Watches the cursor and shows or hides the character window."""

    def __init__(self, window, settings, on_settings_changed=None, parent=None):
        super().__init__(parent)
        self._window = window
        self._settings = settings
        self._on_settings_changed = on_settings_changed
        self._parked = window.geometry()
        self._away_ticks = 0
        self._debug_tick = 0
        # Widgets that should disappear along with the character.
        self.also_hide = []

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(POLL_INTERVAL_MS)

        if self.enabled:
            self._hide_all()

    def _hide_all(self):
        self._window.hide()
        for widget in self.also_hide:
            widget.hide()

    @property
    def enabled(self):
        return bool(self._settings.get("peek_mode", False))

    def set_enabled(self, value):
        """Turn peek mode on or off and remember the choice."""
        self._settings["peek_mode"] = bool(value)
        if self._on_settings_changed:
            self._on_settings_changed(self._settings)
        if value:
            self._parked = self._window.geometry()
            self._hide_all()
        else:
            self._window.show()
        self._away_ticks = 0

    def _screen_rect(self):
        screen = self._window.screen() or QApplication.primaryScreen()
        return screen.availableGeometry()

    def _tick(self):
        cursor = QCursor.pos()

        if DEBUG:
            self._debug_tick += 1
            if self._debug_tick % 8 == 0:      # roughly once a second
                zone = trigger_rect(self._parked, self._screen_rect())
                print(
                    f"[peek] enabled={self.enabled} "
                    f"visible={self._window.isVisible()} "
                    f"cursor=({cursor.x()},{cursor.y()}) "
                    f"parked=({self._parked.x()},{self._parked.y()},"
                    f"{self._parked.width()}x{self._parked.height()}) "
                    f"zone=({zone.x()},{zone.y()},{zone.width()}x{zone.height()}) "
                    f"inZone={zone.contains(cursor)}",
                    flush=True,
                )

        if not self.enabled:
            return

        if self._window.isVisible():
            # Remember where he is, so the trigger zone follows any drag.
            self._parked = self._window.geometry()
            keep_open = self._window.geometry().adjusted(
                -KEEP_OPEN_MARGIN_PX, -KEEP_OPEN_MARGIN_PX,
                KEEP_OPEN_MARGIN_PX, KEEP_OPEN_MARGIN_PX,
            )
            if keep_open.contains(cursor):
                self._away_ticks = 0
            else:
                self._away_ticks += 1
                if self._away_ticks >= HIDE_DELAY_TICKS:
                    # Do not yank him away mid-conversation.
                    if any(w.isVisible() for w in self.also_hide):
                        self._away_ticks = 0
                    else:
                        self._window.hide()
                        self._away_ticks = 0
        else:
            if trigger_rect(self._parked, self._screen_rect()).contains(cursor):
                self._window.move(self._parked.topLeft())
                self._window.show()
                self._away_ticks = 0
