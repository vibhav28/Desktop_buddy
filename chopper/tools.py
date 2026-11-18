"""What Chopper is allowed to ask for.

The model never runs anything. It can only name one of the tools below.
If a tool is not in this file it does not exist, no matter what the model
produces. This is the allowlist, and it is deliberately short.

In MVP 0.4 every handler is a mock: it reports what it would have done
and changes nothing. Real implementations land in 0.5, behind this same
gate.
"""

from dataclasses import dataclass, field
from typing import Callable


class Risk:
    """How consequential a tool is. Decides whether we must ask first."""

    LOW = "low"                 # volume, opening an allowlisted app
    FILE_CHANGE = "file_change" # create, rename, move, copy
    DESTRUCTIVE = "destructive" # delete, download, overwrite
    EXTERNAL = "external"       # send a message, submit a form
    NETWORK = "network"         # any internet request
    SYSTEM = "system"           # wallpaper, system settings


# Everything except LOW always requires an explicit yes.
ALWAYS_ASK = {Risk.FILE_CHANGE, Risk.DESTRUCTIVE, Risk.EXTERNAL,
              Risk.NETWORK, Risk.SYSTEM}


@dataclass(frozen=True)
class Param:
    """One argument a tool accepts, and the limits it must respect."""

    name: str
    kind: type
    required: bool = True
    choices: tuple = ()
    minimum: float | None = None
    maximum: float | None = None

    def coerce(self, value):
        """Normalise a value to this parameter's declared type, strictly.

        Small models routinely send 30 as "30", or "notes" when the
        allowed value is "Notes". Fixing representation here is safe
        because check() still enforces type, range and choices after.
        Anything that cannot be converted cleanly is left alone and
        rejected, so "loud" never becomes a number.
        """
        if self.kind is int and isinstance(value, str):
            text = value.strip()
            if text.lstrip("-").isdigit():
                return int(text)
        elif self.kind is float and isinstance(value, (int, str)):
            if not isinstance(value, bool):
                try:
                    return float(value)
                except (TypeError, ValueError):
                    return value
        elif self.kind is str and isinstance(value, (int, float)):
            if not isinstance(value, bool):
                return str(value)

        # Match a choice regardless of capitalisation, returning the
        # canonical spelling so the approval dialog reads correctly.
        if self.kind is str and self.choices and isinstance(value, str):
            for choice in self.choices:
                if isinstance(choice, str) and choice.lower() == value.strip().lower():
                    return choice
        return value

    def check(self, value):
        """Raise ValueError if this value is not acceptable. No exceptions."""
        if self.kind is int and isinstance(value, bool):
            raise ValueError(f"{self.name} must be a number, not true/false")
        if not isinstance(value, self.kind):
            raise ValueError(
                f"{self.name} must be {self.kind.__name__}, "
                f"got {type(value).__name__}"
            )
        if self.choices and value not in self.choices:
            allowed = ", ".join(str(c) for c in self.choices)
            raise ValueError(f"{self.name} must be one of: {allowed}")
        if self.minimum is not None and value < self.minimum:
            raise ValueError(f"{self.name} must be at least {self.minimum}")
        if self.maximum is not None and value > self.maximum:
            raise ValueError(f"{self.name} must be at most {self.maximum}")


@dataclass(frozen=True)
class Tool:
    name: str
    summary: str                      # one line, shown in the approval dialog
    risk: str
    params: tuple = ()
    handler: Callable = field(default=None, compare=False)

    def describe(self, arguments):
        """The exact sentence the user approves. No vagueness allowed."""
        return self.summary.format(**arguments)


# ---------------------------------------------------------------- mocks


def _mock_set_volume(level):
    return f"[mock] would set system volume to {level}%"


def _mock_open_app(name):
    return f"[mock] would open the app {name!r}"


def _mock_delete_file(path):
    return f"[mock] would move {path!r} to the Trash"


def _mock_web_search(query):
    return f"[mock] would search the web for {query!r}"


REGISTRY = {
    tool.name: tool
    for tool in (
        Tool(
            name="set_volume",
            summary="Set the system volume to {level}%",
            risk=Risk.LOW,
            params=(Param("level", int, minimum=0, maximum=100),),
            handler=_mock_set_volume,
        ),
        Tool(
            name="open_app",
            summary="Open the app {name}",
            risk=Risk.LOW,
            params=(Param("name", str,
                          choices=("Safari", "Notes", "Music", "Terminal")),),
            handler=_mock_open_app,
        ),
        Tool(
            name="delete_file",
            summary="Move {path} to the Trash",
            risk=Risk.DESTRUCTIVE,
            params=(Param("path", str),),
            handler=_mock_delete_file,
        ),
        Tool(
            name="web_search",
            summary="Search the web for: {query}",
            risk=Risk.NETWORK,
            params=(Param("query", str),),
            handler=_mock_web_search,
        ),
    )
}


def get(name):
    """The tool by name, or None. Never raises, never guesses."""
    return REGISTRY.get(name)


def catalogue():
    """A plain description of every tool, for the model's prompt."""
    lines = []
    for tool in REGISTRY.values():
        args = ", ".join(f"{p.name}: {p.kind.__name__}" for p in tool.params)
        lines.append(f"- {tool.name}({args}) - {tool.summary}")
    return "\n".join(lines)


JSON_TYPES = {int: "integer", str: "string", float: "number", bool: "boolean"}


def ollama_schema():
    """The registry, in the shape Ollama's tool-calling API expects.

    This is only how we *describe* the tools to the model. It is not what
    enforces anything: permissions.validate() re-checks every argument in
    Python, because a description is a hint and a check is a rule.
    """
    schema = []
    for tool in REGISTRY.values():
        properties = {}
        required = []
        for param in tool.params:
            entry = {"type": JSON_TYPES.get(param.kind, "string")}
            if param.choices:
                entry["enum"] = list(param.choices)
            if param.minimum is not None:
                entry["minimum"] = param.minimum
            if param.maximum is not None:
                entry["maximum"] = param.maximum
            properties[param.name] = entry
            if param.required:
                required.append(param.name)
        schema.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.summary,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        })
    return schema
