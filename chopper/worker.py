"""Running the model on a background thread.

Qt has one unbreakable rule: only the main thread may touch widgets.
Calling the model takes seconds, so doing it on the main thread would
freeze the whole app, including dragging Chopper around.

So the work happens on a separate thread, and results come back as Qt
signals. Signals are delivered on the main thread automatically, which
is what makes this safe.
"""

from PySide6.QtCore import QThread, Signal

from chopper import llm


class ReplyWorker(QThread):
    """Streams one reply from the model, emitting pieces as they arrive."""

    chunk = Signal(str)            # a piece of text
    tool_requested = Signal(str, dict)   # the model asked for a tool
    done = Signal()                # finished normally
    failed = Signal(str)           # something went wrong

    def __init__(self, messages, model=None, parent=None):
        super().__init__(parent)
        self._messages = messages
        self._model = model or llm.DEFAULT_MODEL
        self._stopping = False
        self._seen_calls = set()

    def stop(self):
        """Ask the worker to give up. Checked between events."""
        self._stopping = True

    def run(self):
        """The only method that runs on the background thread.

        Never touch a widget from in here. Emit a signal instead.
        """
        try:
            for event in llm.stream_reply(self._messages, model=self._model):
                if self._stopping:
                    break
                if event["type"] == "text":
                    self.chunk.emit(event["value"])
                elif event["type"] == "tool_call":
                    # Streaming can repeat accumulated tool calls across
                    # chunks, and the model sometimes asks twice. One
                    # dialog per distinct request, at most one per reply.
                    key = (event["name"],
                           tuple(sorted(event["arguments"].items())))
                    if key in self._seen_calls or self._seen_calls:
                        continue
                    self._seen_calls.add(key)
                    self.tool_requested.emit(event["name"], event["arguments"])
            self.done.emit()
        except llm.OllamaUnavailable:
            self.failed.emit("I can't reach the local model. Is Ollama running?")
        except Exception as exc:                      # noqa: BLE001
            self.failed.emit(f"Something went wrong: {exc}")
