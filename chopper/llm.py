"""Talking to the local language model through Ollama.

Ollama runs a small HTTP server on this machine at port 11434. Nothing in
here reaches the internet. If Ollama is not running, is_available()
returns False and the UI can say so instead of the app crashing.
"""

import json

import requests

OLLAMA_HOST = "http://localhost:11434"
CHAT_ENDPOINT = f"{OLLAMA_HOST}/api/chat"

DEFAULT_MODEL = "llama3.2:3b"
REQUEST_TIMEOUT_S = 120
HISTORY_WINDOW = 10          # how many past messages ride along
MAX_REPLY_TOKENS = 180       # hard ceiling; the prompt alone is not enough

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
accurate, but stay just as short. Being wrong is worse than being boring."""


class OllamaUnavailable(RuntimeError):
    """The local model server could not be reached."""


def is_available(timeout=2):
    """True if the Ollama server answers. Used for the offline indicator."""
    try:
        requests.get(OLLAMA_HOST, timeout=timeout)
        return True
    except requests.RequestException:
        return False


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


def stream_reply(messages, model=DEFAULT_MODEL, think=False):
    """Yield the reply piece by piece, as the model writes it.

    Streaming matters for how fast Chopper feels. Waiting three seconds
    for a whole paragraph feels slow; watching words appear immediately
    does not, even when the total time is the same.
    """
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "think": think,
        "options": {"num_predict": MAX_REPLY_TOKENS},
    }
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
        piece = chunk.get("message", {}).get("content", "")
        if piece:
            yield piece
        if chunk.get("done"):
            break


def complete(messages, model=DEFAULT_MODEL, think=False):
    """The whole reply in one string. Handy for tests and scripts."""
    return "".join(stream_reply(messages, model=model, think=think))
