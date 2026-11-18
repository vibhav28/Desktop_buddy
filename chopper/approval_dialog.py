"""The dialog that asks before anything happens.

Three rules this dialog follows, all from the PRD:
  1. It shows the exact action and the exact target. No summaries, no
     "Chopper would like to tidy up your files".
  2. Deny is the default. Pressing Escape or closing the window is a no.
  3. It is the only thing that can produce an Approval object.
"""

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
)

from chopper.permissions import Approval, APPROVAL_TTL_SECONDS

STYLE = """
QDialog { background: #fffcf8; }
#title { font-size: 14px; font-weight: 700; color: #2b2422; }
#action {
    font-size: 13px; color: #1f2933;
    background: #fff0f2; border: 1px solid rgba(255,150,160,160);
    border-radius: 10px; padding: 10px 12px;
}
#risk { font-size: 11px; color: #a05048; }
#note { font-size: 11px; color: #8a807b; }
QPushButton { border: none; border-radius: 13px; padding: 7px 16px;
              font-weight: 600; }
#deny { background: rgba(0,0,0,22); color: #3b3330; }
#approve { background: rgba(255,120,135,230); color: white; }
"""

RISK_WORDS = {
    "low": "Low risk.",
    "file_change": "This changes files on your Mac.",
    "destructive": "This removes or overwrites something.",
    "external": "This sends something out of your Mac.",
    "network": "This uses the internet.",
    "system": "This changes a system setting.",
}


class ApprovalDialog(QDialog):
    """Returns an Approval only if the user actively says yes."""

    def __init__(self, tool, description, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Chopper is asking")
        self.setModal(True)
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(380)
        self._approved = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        title = QLabel("Chopper wants to do this:", self)
        title.setObjectName("title")
        layout.addWidget(title)

        action = QLabel(description, self)
        action.setObjectName("action")
        action.setWordWrap(True)
        action.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(action)

        risk = QLabel(RISK_WORDS.get(tool.risk, tool.risk), self)
        risk.setObjectName("risk")
        layout.addWidget(risk)

        note = QLabel(
            f"Approving allows exactly this action, for "
            f"{APPROVAL_TTL_SECONDS} seconds. Nothing else.", self)
        note.setObjectName("note")
        note.setWordWrap(True)
        layout.addWidget(note)

        row = QHBoxLayout()
        row.addStretch(1)
        deny = QPushButton("Don't", self)
        deny.setObjectName("deny")
        deny.clicked.connect(self.reject)
        row.addWidget(deny)

        approve = QPushButton("Do it", self)
        approve.setObjectName("approve")
        approve.clicked.connect(self._approve)
        row.addWidget(approve)
        layout.addLayout(row)

        deny.setDefault(True)      # Enter denies, not approves
        deny.setFocus()

    def _approve(self):
        self._approved = True
        self.accept()

    @staticmethod
    def ask(request, tool, description, parent=None):
        """Show the dialog. Returns an Approval, or None for no.

        Closing the window, pressing Escape or clicking Don't all mean no.
        """
        dialog = ApprovalDialog(tool, description, parent)
        dialog.exec()
        if not dialog._approved:
            return None
        return Approval(request.fingerprint(), time.time())
