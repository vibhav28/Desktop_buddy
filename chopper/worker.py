"""Running the model on a background thread.

Qt has one unbreakable rule: only the main thread may touch widgets.
Calling the model takes seconds, so doing it on the main thread would
freeze the whole app, including dragging Chopper around.

So the work happens on a separate thread, and results come back as
Qt signals. Signals are delivered on the main thread automatically,
which is what makes this safe.
"""

from PySide6.QtCore import QThread, Signal

from chopper import llm


class ReplyWorker(QThread):
    """Streams one reply from the model, emitting pieces as they arrive."""

    chunk = Signal(str)        # a piece of the reply
    done = Signal()            # the reply finished normally
    failed = Signal(str)       # something went wrong, here is the message

    def __init__(self, messages, model=None, parent=None):
        super().__init__(parent)
        self._messages = messages
        self._model = model or llm.DEFAULT_MODEL
        self._stopping = False

    def stop(self):
        """Ask the worker to give up. Checked between pieces."""
        self._stopping = True

    def run(self):
        """This is the only method that runs on the background thread.

        Never touch a widget from in here. Emit a signal instead.
        """
        try:
            for piece in llm.stream_reply(self._messages, model=self._model):
                if self._stopping:
                    break
                self.chunk.emit(piece)
            self.done.emit()
        except llm.OllamaUnavailable:
            self.failed.emit(
                "I can't reach the local model. Is Ollama running?"
            )
        except Exception as exc:                      # noqa: BLE001
            self.failed.emit(f"Something went wrong: {exc}")
