"""Runs long jobs (voices, Blender renders, export) off the UI thread."""
import threading, traceback
from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    log = Signal(str)
    progress = Signal(str, float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args
        self.cancel = threading.Event()
        self.pipeline = None

    def run(self):
        try:
            res = self.fn(self, *self.args)
            self.done.emit(res)
        except Exception as ex:  # shown in the log + a message box
            name = type(ex).__name__
            msg = str(ex) if name in ("Cancelled", "RuntimeError", "ValueError") else f"{name}: {ex}\n{traceback.format_exc()[-1500:]}"
            self.failed.emit(msg)

    def stop(self):
        self.cancel.set()
        if self.pipeline:
            self.pipeline.stop()
