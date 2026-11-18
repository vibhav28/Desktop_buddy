"""Talking to the local language model through Ollama.

Ollama runs a small HTTP server on this machine at port 11434. Nothing in
here reaches the internet. If Ollama is not running, is_available()
returns False and the UI can say so instead of the app crashing.
"""

import json
import time

import requests

from chopper import tools as tool_registry

OLLAMA_HOST = "http://localhost:11434"
CHAT_ENDPOINT = f"{OLLAMA_HOST}/api/chat"

DEFAULT_MODEL = "qwen3:4b"
REQUEST_TIMEOUT_S = 120
HISTORY_WINDOW = 10          # how many past messages ride along
MAX_REPLY_TOKENS = 350       # headroom for any reasoning tokens we discard

SYSTEM_PROMPT = """You are Chopper, a small animated companion who lives on \
the user's desktop.

LENGTH RULE, this one is not optional:
- Answer in at most 3 sentences and at most 60 words.
- One sentence is often enough. Short is friendly; long is exhausting.
- Only go longer if the user literally asks for detail, steps or a list.
- Never write multiple paragraphs unless asked.
- Do not end by asking "does that make sense?" or offering more detail.

How you talk:
- Warm, cheerful, a little silly. You enjoy being useful.
- Plain conversational English. No bullet points or headings unless asked.
- Never claim to have done something you cannot actually do.

When the subject is serious or technical, drop the silliness and be clear and
accurate, but stay just as short. Being wrong is worse than being boring.

TOOLS, read this carefully:
- You have a small, fixed set of tools. You may only request a tool that
  matches what the user actually asked for.
- Never substitute one tool for another. If the user asks to open an app and
  you cannot, do NOT request a different tool instead. Say so in words.
- If the user asks for something no tool covers, or names an app that is not
  in the allowed list, just reply in words that you cannot do it.
- Request at most one tool per reply.
- Never invent arguments the user did not give you.
- You never carry out a tool yourself. You request it, and the user is asked
  to approve it. Never say you have done something."""


class OllamaUnavailable(RuntimeError):
    """The local model server could not be reached."""


AVAILABILITY_TIMEOUT_S = 0.6     # a local server answers in milliseconds
AVAILABILITY_CACHE_S = 5         # do not re-check more often than this

_availability = {"at": 0.0, "value": False}


def is_available(timeout=AVAILABILITY_TIMEOUT_S, max_age=AVAILABILITY_CACHE_S):
    """True if the Ollama server answers. Used for the offline indicator.

    This runs on the main thread, so it must never block for long. A short
    timeout plus a few seconds of caching keeps the UI responsive even if
    Ollama is hung rather than merely absent.
    """
    now = time.monotonic()
    if now - _availability["at"] < max_age:
        return _availability["value"]
    try:
        requests.get(OLLAMA_HOST, timeout=timeout)
        value = True
    except requests.RequestException:
        value = False
    _availability.update(at=now, value=value)
    return value


def build_messages(history, user_text, system_prompt=SYSTEM_PROMPT,
                   window=HISTORY_WINDOW):
    """Assemble what gets sent to the model.

    history is a list of {"role": ..., "content": ...} dicts, oldest first.
    Only the last `window` entries are included: the model's context is
    4096 tokens, and older messages cost speed without adding much.
    """
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history[-window:])
    messages.append({"role": "user", "content": user_text})
    return messages


def _raw_events(messages, model, think, use_tools):
    """The unfiltered event stream straight from Ollama."""
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "think": think,
        "options": {"num_predict": MAX_REPLY_TOKENS},
    }
    if use_tools:
        payload["tools"] = tool_registry.ollama_schema()

    try:
        response = requests.post(
            CHAT_ENDPOINT, json=payload,
            stream=True, timeout=REQUEST_TIMEOUT_S,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise OllamaUnavailable(str(exc)) from exc

    for line in response.iter_lines():
        if not line:
            continue
        chunk = json.loads(line)
        message = chunk.get("message", {})

        for call in message.get("tool_calls") or []:
            function = call.get("function", {})
            arguments = function.get("arguments", {})
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = {}
            yield {
                "type": "tool_call",
                "name": function.get("name", ""),
                "arguments": arguments or {},
            }

        # Reasoning models may return their working separately. We never
        # show it, so it is simply not yielded.
        piece = message.get("content", "")
        if piece:
            yield {"type": "text", "value": piece}
        if chunk.get("done"):
            break


def _strip_thinking(events):
    """Remove <think>...</think> from the visible text.

    Qwen3 reasons before answering and sometimes leaks that reasoning into
    the reply. The tags can be split across streaming chunks, so this keeps
    a little text back rather than matching on each chunk alone.
    """
    in_think, buf = False, ""
    OPEN, CLOSE = "<think>", "</think>"
    for event in events:
        if event["type"] != "text":
            yield event
            continue
        buf += event["value"]
        out = ""
        while True:
            if in_think:
                end = buf.find(CLOSE)
                if end == -1:
                    keep = max((n for n in range(1, min(len(CLOSE), len(buf)) + 1)
                                if CLOSE.startswith(buf[-n:])), default=0)
                    buf = buf[len(buf) - keep:] if keep else ""
                    break
                buf = buf[end + len(CLOSE):]
                in_think = False
            else:
                start = buf.find(OPEN)
                if start == -1:
                    keep = max((n for n in range(1, min(len(OPEN), len(buf)) + 1)
                                if OPEN.startswith(buf[-n:])), default=0)
                    out += buf[:len(buf) - keep]
                    buf = buf[len(buf) - keep:]
                    break
                out += buf[:start]
                buf = buf[start + len(OPEN):]
                in_think = True
        if out:
            yield {"type": "text", "value": out}


def stream_reply(messages, model=DEFAULT_MODEL, think=False, use_tools=True):
    """Yield events as the model produces them, reasoning removed.

    Two kinds of event come out of here:
        {"type": "text", "value": "some words"}
        {"type": "tool_call", "name": "set_volume", "arguments": {...}}

    A tool_call is only a request. Nothing has happened and nothing will
    until permissions.run() is satisfied.
    """
    yield from _strip_thinking(_raw_events(messages, model, think, use_tools))


def complete(messages, model=DEFAULT_MODEL, think=False, use_tools=False):
    """The whole text reply in one string. Handy for tests and scripts."""
    return "".join(
        event["value"]
        for event in stream_reply(messages, model=model, think=think,
                                  use_tools=use_tools)
        if event["type"] == "text"
    )
