"""The gate between what Chopper asks for and what actually happens.

Nothing reaches a tool handler except through PermissionManager.run().
Every refusal here is enforced in Python, not in a prompt, because a
prompt is a request and this is a rule.
"""

import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from chopper import tools
from chopper.storage import DB_DIR, DB_FILE

APPROVAL_TTL_SECONDS = 60

AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,
    tool        TEXT NOT NULL,
    arguments   TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    outcome     TEXT NOT NULL,
    detail      TEXT
);
"""


class InvalidRequest(Exception):
    """The request is malformed, unknown, or breaks a parameter rule."""


class NotApproved(Exception):
    """The request is valid but nobody said yes to this exact action."""


@dataclass(frozen=True)
class ActionRequest:
    """One thing the model has asked to do."""

    tool: str
    arguments: dict = field(default_factory=dict)

    def fingerprint(self):
        """A short hash of the exact tool and arguments.

        This is what an approval is bound to. Change any argument and the
        fingerprint changes, so the old approval no longer matches.
        """
        payload = json.dumps(
            {"tool": self.tool, "arguments": self.arguments}, sort_keys=True
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Approval:
    """A yes, for one exact action, for a short while."""

    fingerprint: str
    granted_at: float

    def covers(self, request, now=None):
        now = now if now is not None else time.time()
        return (
            self.fingerprint == request.fingerprint()
            and (now - self.granted_at) <= APPROVAL_TTL_SECONDS
        )


def init_audit():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_FILE) as conn:
        conn.executescript(AUDIT_SCHEMA)


def _record(request, outcome, detail=""):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            "INSERT INTO audit (at, tool, arguments, fingerprint, outcome, detail)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                request.tool,
                json.dumps(request.arguments, sort_keys=True),
                request.fingerprint(),
                outcome,
                detail,
            ),
        )


def recent_audit(limit=20):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT at, tool, arguments, outcome, detail FROM audit"
            " ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def normalise(request):
    """A copy of the request with arguments coerced to their declared types.

    Call this before validate() on anything that came from the model.
    It changes representation, never meaning: the allowlist, ranges and
    choices are all still enforced afterwards by validate().
    """
    tool = tools.get(request.tool)
    if tool is None or not isinstance(request.arguments, dict):
        return request                  # validate() will reject it properly
    cleaned = dict(request.arguments)
    for param in tool.params:
        if param.name in cleaned:
            cleaned[param.name] = param.coerce(cleaned[param.name])
    return ActionRequest(request.tool, cleaned)


def validate(request):
    """Return the Tool, or raise InvalidRequest. Never returns something unsafe."""
    if not isinstance(request.arguments, dict):
        raise InvalidRequest("arguments must be an object")

    tool = tools.get(request.tool)
    if tool is None:
        raise InvalidRequest(f"There is no tool called {request.tool!r}")

    allowed = {p.name for p in tool.params}
    extra = set(request.arguments) - allowed
    if extra:
        raise InvalidRequest(
            f"{request.tool} does not accept: {', '.join(sorted(extra))}"
        )

    for param in tool.params:
        if param.name not in request.arguments:
            if param.required:
                raise InvalidRequest(f"{request.tool} needs {param.name}")
            continue
        try:
            param.check(request.arguments[param.name])
        except ValueError as exc:
            raise InvalidRequest(str(exc)) from exc

    return tool


def needs_approval(tool, settings=None):
    """Low-risk tools can be made automatic in settings. Nothing else can."""
    if tool.risk in tools.ALWAYS_ASK:
        return True
    auto_low_risk = bool((settings or {}).get("auto_approve_low_risk", False))
    return not auto_low_risk


def describe(request):
    """The exact sentence to show the user. Raises if the request is invalid."""
    tool = validate(request)
    return tool.describe(request.arguments)


def run(request, approval=None, settings=None, now=None):
    """The only way a tool ever executes.

    Validates, checks approval against this exact action, records the
    outcome, then calls the handler.
    """
    try:
        tool = validate(request)
    except InvalidRequest as exc:
        _record(request, "rejected", str(exc))
        raise

    if needs_approval(tool, settings):
        if approval is None or not approval.covers(request, now=now):
            _record(request, "blocked", "no valid approval for this action")
            raise NotApproved(
                f"Nobody approved: {tool.describe(request.arguments)}"
            )

    result = tool.handler(**request.arguments)
    _record(request, "executed", str(result))
    return result
