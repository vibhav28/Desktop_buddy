"""The speech bubble Chopper talks through."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QFrame, QSizePolicy,
)

from chopper import llm, permissions, storage
from chopper.approval_dialog import ApprovalDialog
from chopper.permissions import ActionRequest, InvalidRequest, NotApproved
from chopper.worker import ReplyWorker

BUBBLE_WIDTH = 340
BUBBLE_HEIGHT = 420
GAP_FROM_CHARACTER = 12
HISTORY_ON_SCREEN = 20      # past messages redrawn when the bubble opens

STYLE = """
#panel {
    background-color: rgba(255, 252, 248, 242);
    border: 2px solid rgba(255, 150, 160, 200);
    border-radius: 18px;
}
#status { color: #8a9a8d; font-size: 11px; }
#status[state="offline"] { color: #b4564e; font-weight: 600; }
QLabel[role="user"] {
    background-color: rgba(255, 221, 228, 255);
    border-radius: 12px; padding: 7px 10px; color: #3b3330;
}
QLabel[role="chopper"] {
    background-color: rgba(228, 240, 255, 255);
    border-radius: 12px; padding: 7px 10px; color: #26303b;
}
QLabel[role="tool"] {
    background-color: rgba(238, 236, 255, 255);
    border-radius: 12px; padding: 7px 10px; color: #37305e;
}
QLabel[role="error"] {
    background-color: rgba(255, 228, 228, 255);
    border-radius: 12px; padding: 7px 10px; color: #7a2b2b;
}
QLineEdit {
    border: 1px solid rgba(0,0,0,40); border-radius: 13px;
    padding: 6px 11px; background: white; color: #2b2422;
}
QPushButton {
    border: none; border-radius: 13px; padding: 6px 13px;
    background: rgba(255, 150, 160, 220); color: white; font-weight: 600;
}
QPushButton:disabled { background: rgba(0,0,0,28); color: rgba(0,0,0,90); }
QScrollArea { border: none; background: transparent; }
"""


class ChatBubble(QWidget):
    """A frameless speech bubble that sits beside the character."""

    def __init__(self, parent=None):
        super().__init__(parent)
        storage.init_db()
        permissions.init_audit()
        self._history = storage.recent_messages(HISTORY_ON_SCREEN)
        self._worker = None
        self._streaming_label = None

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.resize(BUBBLE_WIDTH, BUBBLE_HEIGHT)
        self.setStyleSheet(STYLE)
        self._build_ui()
        self._restore_history()

    # ---------- layout ----------

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        panel = QFrame(self)
        panel.setObjectName("panel")
        outer.addWidget(panel)

        inner = QVBoxLayout(panel)
        inner.setContentsMargins(12, 10, 12, 12)
        inner.setSpacing(8)

        self.status = QLabel("online", panel)
        self.status.setObjectName("status")
        inner.addWidget(self.status)

        self.scroll = QScrollArea(panel)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner.addWidget(self.scroll, 1)

        self.messages_host = QWidget()
        self.messages = QVBoxLayout(self.messages_host)
        self.messages.setContentsMargins(0, 0, 0, 0)
        self.messages.setSpacing(6)
        self.messages.addStretch(1)
        self.scroll.setWidget(self.messages_host)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.input = QLineEdit(panel)
        self.input.setPlaceholderText("Say something to Chopper...")
        self.input.returnPressed.connect(self.send)
        row.addWidget(self.input, 1)

        self.send_button = QPushButton("Send", panel)
        self.send_button.clicked.connect(self.send)
        row.addWidget(self.send_button)

        self.stop_button = QPushButton("Stop", panel)
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.setEnabled(False)
        row.addWidget(self.stop_button)
        self.clear_button = QPushButton("Clear", panel)
        self.clear_button.clicked.connect(self.clear_history)
        row.addWidget(self.clear_button)
        inner.addLayout(row)

    # ---------- placement ----------

    def position_near(self, character_rect, screen_rect):
        """Sit beside the character, flipping sides if there is no room."""
        x = character_rect.right() + GAP_FROM_CHARACTER
        if x + self.width() > screen_rect.right():
            x = character_rect.left() - self.width() - GAP_FROM_CHARACTER
        x = max(screen_rect.left(), min(x, screen_rect.right() - self.width()))

        y = character_rect.center().y() - self.height() // 2
        y = max(screen_rect.top(), min(y, screen_rect.bottom() - self.height()))
        self.move(x, y)

    def refresh_status(self):
        """The offline/online indicator the PRD asks for. Quiet when fine."""
        online = llm.is_available()
        self.status.setText("online" if online
                            else "offline - Ollama is not running")
        self.status.setToolTip(f"local model: {llm.DEFAULT_MODEL}")
        self.status.setProperty("state", "online" if online else "offline")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    # ---------- messages ----------

    def _add_message(self, text, role):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label.setProperty("role", role)
        label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.messages.insertWidget(self.messages.count() - 1, label)
        QTimer.singleShot(0, self._scroll_to_bottom)
        return label

    def _scroll_to_bottom(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    # ---------- talking ----------

    def send(self):
        text = self.input.text().strip()
        if not text or self._worker is not None:
            return
        self.input.clear()
        self._add_message(text, "user")

        messages = llm.build_messages(self._history, text)
        self._history.append({"role": "user", "content": text})
        storage.add_message("user", text)
        self._streaming_label = self._add_message("", "chopper")

        self._worker = ReplyWorker(messages, parent=self)
        self._worker.chunk.connect(self._on_chunk)
        self._worker.done.connect(self._on_done)
        self._worker.tool_requested.connect(self._on_tool_requested)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

        self.send_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status.setText("thinking...")

    def stop(self):
        if self._worker is not None:
            self._worker.stop()

    def _on_chunk(self, piece):
        """Runs on the main thread, because it came in on a signal.

        The label can vanish underneath us: Clear deletes it, and the
        approval dialog runs a nested event loop during which _finish()
        may already have run. Both are guarded here.
        """
        label = self._streaming_label
        if label is None:
            return
        try:
            label.setText(label.text() + piece)
        except RuntimeError:          # the C++ widget was deleted
            self._streaming_label = None
            return
        self._scroll_to_bottom()

    def _on_tool_requested(self, name, arguments):
        """The model asked for a tool. Nothing has happened yet."""
        request = permissions.normalise(ActionRequest(name, dict(arguments)))
        try:
            tool = permissions.validate(request)
            description = tool.describe(request.arguments)
        except InvalidRequest as exc:
            self._add_message(f"Chopper asked for something I won't allow: {exc}",
                              "error")
            return

        approval = ApprovalDialog.ask(request, tool, description, parent=self)
        try:
            result = permissions.run(request, approval=approval)
            self._add_message(f"Done: {result}", "tool")
        except NotApproved:
            self._add_message(f"Cancelled: {description}", "tool")
        except InvalidRequest as exc:
            self._add_message(f"Blocked: {exc}", "error")

    def _on_done(self):
        if self._streaming_label is not None:
            try:
                reply = self._streaming_label.text()
            except RuntimeError:      # deleted by Clear mid-reply
                reply = ""
            if reply:
                self._history.append({"role": "assistant", "content": reply})
                storage.add_message("assistant", reply)
        self._finish()

    def _on_failed(self, message):
        if self._streaming_label is not None and not self._streaming_label.text():
            self._streaming_label.setProperty("role", "error")
            self._streaming_label.setText(message)
            self._streaming_label.style().polish(self._streaming_label)
        else:
            self._add_message(message, "error")
        self._finish()

    def _finish(self):
        self._worker = None
        self._streaming_label = None
        self.send_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.refresh_status()
        self.input.setFocus()

    def _restore_history(self):
        """Redraw past messages so reopening the bubble is not a blank slate."""
        for entry in self._history:
            role = "user" if entry["role"] == "user" else "chopper"
            self._add_message(entry["content"], role)

    def shutdown(self):
        """Stop any running reply. Called before the app quits.

        Without this, Qt destroys a QThread that is still running and the
        app crashes on exit instead of closing cleanly.
        """
        if self._worker is not None:
            self._worker.stop()
            self._worker.wait(3000)
            self._worker = None
        self._streaming_label = None

    def clear_history(self):
        # Stop first: otherwise the worker keeps writing to a label this
        # method is about to delete.
        if self._worker is not None:
            self._worker.stop()
            self._worker.wait(2000)
            self._worker = None
        self._streaming_label = None
        self.send_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        storage.clear_messages()
        self._history.clear()
        while self.messages.count() > 1:
            item = self.messages.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
