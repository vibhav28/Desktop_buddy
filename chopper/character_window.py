"""The transparent, draggable window that shows Chopper on screen."""

from pathlib import Path

from PySide6.QtCore import Qt, QSize, QPoint, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QPixmap, QAction, QActionGroup, QPainter, QColor
from PySide6.QtWidgets import QWidget, QMenu, QApplication

from chopper import appearance as appear

ASSETS = Path(__file__).parent / "assets" / "private"

# How far the mouse may travel before a click counts as a drag.
DRAG_THRESHOLD_PX = 4
HOP_HEIGHT_PX = 18
HOP_DURATION_MS = 320


class CharacterWindow(QWidget):
    """Frameless, transparent, always-on-top window showing the character."""

    def __init__(self, settings, on_settings_changed=None):
        super().__init__()
        self._settings = settings
        self._on_settings_changed = on_settings_changed
        self._drag_offset = None
        self._press_global = None
        self._moved = False
        self._hop_anim = None
        self.peek_controller = None
        self.on_open_chat = None
        self.on_moved = None
        self._image = None
        self._appearance = None

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        # macOS hides Qt.Tool windows whenever the app is not frontmost.
        # This attribute turns that off (NSWindow.hidesOnDeactivate = false).
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)

        self.resize(self._settings["width"], self._settings["height"])
        self._restore_position()
        self.refresh_appearance()

    # ---------- placement ----------

    def _screen_rect(self):
        """Never trust screen() alone: it is None before the window shows."""
        screen = self.screen() or QApplication.primaryScreen()
        return screen.availableGeometry()

    def _restore_position(self):
        screen = self._screen_rect()
        saved = self._settings.get("position")
        if saved:
            self.move(*self._clamp_to_screen(saved[0], saved[1], screen))
            return
        margin = 20
        self.move(screen.left() + margin, screen.top() + margin)

    def _clamp_to_screen(self, x, y, screen=None):
        """Keep the whole window inside the visible screen area.

        Without this, a position saved near an edge (or on a display that
        is no longer connected) can put Chopper somewhere you cannot
        reach him.
        """
        screen = screen or self._screen_rect()
        x = max(screen.left(), min(x, screen.right() - self.width()))
        y = max(screen.top(), min(y, screen.bottom() - self.height()))
        return x, y

    # ---------- appearance ----------

    def refresh_appearance(self):
        """Pick the right image for right now. Repaint only if it changed."""
        wanted = appear.resolve_appearance(
            self._settings.get("appearance_override", appear.AUTO)
        )
        if wanted == self._appearance:
            return
        self._appearance = wanted
        path = ASSETS / f"chopper_{wanted}.png"
        self._image = QPixmap(str(path)) if path.exists() else None
        self.update()

    def set_override(self, override):
        """Called by the Appearance menu. Automatic, Day or Night."""
        self._settings["appearance_override"] = override
        self._appearance = None          # force refresh_appearance to reload
        self.refresh_appearance()
        self._save()

    # ---------- painting ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._image and not self._image.isNull():
            dpr = self.devicePixelRatio()
            target = QSize(int(self.width() * dpr), int(self.height() * dpr))
            scaled = self._image.scaled(
                target, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            scaled.setDevicePixelRatio(dpr)
            x = int((self.width() - scaled.width() / dpr) / 2)
            y = int((self.height() - scaled.height() / dpr) / 2)
            painter.drawPixmap(x, y, scaled)
        else:
            painter.setBrush(QColor(255, 140, 90, 230))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(self.rect().adjusted(20, 20, -20, -20))

    # ---------- mouse ----------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.pos()
            self._moved = False

    def mouseMoveEvent(self, event):
        if self._drag_offset is None:
            return
        current = event.globalPosition().toPoint()
        if (current - self._press_global).manhattanLength() > DRAG_THRESHOLD_PX:
            self._moved = True
        self.move(current - self._drag_offset)
        if self.on_moved:
            self.on_moved()

    def mouseReleaseEvent(self, event):
        if self._drag_offset is None:
            return
        self._drag_offset = None
        if self._moved:
            x, y = self._clamp_to_screen(self.x(), self.y())
            self.move(x, y)
            self._settings["position"] = [x, y]
            self._save()
        else:
            self._hop()

    def mouseDoubleClickEvent(self, event):
        """Double click opens the chat bubble, per the agreed click mapping."""
        if event.button() == Qt.LeftButton and self.on_open_chat:
            self.on_open_chat()

    def _hop(self):
        """A small jump, so a click gets a reaction."""
        if self._hop_anim and self._hop_anim.state() == QPropertyAnimation.Running:
            return
        start = self.pos()
        peak = QPoint(start.x(), start.y() - HOP_HEIGHT_PX)
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(HOP_DURATION_MS)
        anim.setKeyValueAt(0.0, start)
        anim.setKeyValueAt(0.5, peak)
        anim.setKeyValueAt(1.0, start)
        anim.setEasingCurve(QEasingCurve.OutQuad)
        self._hop_anim = anim
        anim.start()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        # Parented to self, so without this every right-click
        # leaves another menu alive until the app quits.
        menu.setAttribute(Qt.WA_DeleteOnClose)

        appearance_menu = menu.addMenu("Appearance")
        group = QActionGroup(menu)
        group.setExclusive(True)
        current = self._settings.get("appearance_override", appear.AUTO)
        for label, value in (
            ("Automatic", appear.AUTO),
            ("Day", appear.DAY),
            ("Night", appear.NIGHT),
        ):
            action = QAction(label, self)
            action.setCheckable(True)
            action.setChecked(current == value)
            action.triggered.connect(
                lambda checked=False, v=value: self.set_override(v)
            )
            group.addAction(action)
            appearance_menu.addAction(action)

        if self.on_open_chat is not None:
            talk_action = QAction("Talk to Chopper", self)
            talk_action.triggered.connect(lambda: self.on_open_chat())
            menu.addAction(talk_action)

        if self.peek_controller is not None:
            peek_action = QAction("Peek mode (hide until hovered)", self)
            peek_action.setCheckable(True)
            peek_action.setChecked(self.peek_controller.enabled)
            peek_action.triggered.connect(self.peek_controller.set_enabled)
            menu.addAction(peek_action)

        menu.addSeparator()

        hide_action = QAction("Hide", self)
        hide_action.triggered.connect(self.hide)
        menu.addAction(hide_action)

        quit_action = QAction("Quit Chopper", self)
        quit_action.triggered.connect(QApplication.quit)
        menu.addAction(quit_action)

        menu.exec(event.globalPos())

    # ---------- persistence ----------

    def _save(self):
        if self._on_settings_changed:
            self._on_settings_changed(self._settings)
