"""The transparent, draggable window that shows Chopper on screen."""

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QAction, QPainter, QColor
from PySide6.QtWidgets import QWidget, QMenu, QApplication


class CharacterWindow(QWidget):
    """Frameless, transparent, always-on-top window showing the character."""

    WIDTH = 200
    HEIGHT = 230

    def __init__(self, image_path=None):
        super().__init__()
        self._drag_offset = None
        self._image = QPixmap(image_path) if image_path else None

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(self.WIDTH, self.HEIGHT)
        self._place_top_left()

    def _place_top_left(self):
        screen = self.screen().availableGeometry()
        margin = 20
        x = screen.left() + margin
        y = screen.top() + margin
        self.move(x, y)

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

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_pos)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        hide_action = QAction("Hide", self)
        quit_action = QAction("Quit Chopper", self)
        hide_action.triggered.connect(self.hide)
        quit_action.triggered.connect(QApplication.quit)
        menu.addAction(hide_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        menu.exec(event.globalPos())
