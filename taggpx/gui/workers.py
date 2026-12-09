# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Running blocking work (ExifTool, network) off the GUI thread."""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

_alive: set[QObject] = set()  # keeps bridges alive until their result is delivered


class _Bridge(QObject):
    ok = Signal(object)
    err = Signal(object)
    progress = Signal(object)


class _Task(QRunnable):
    def __init__(self, fn: Callable, bridge: _Bridge) -> None:
        super().__init__()
        self.fn = fn
        self.bridge = bridge

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as e:  # reported to the GUI
            if not isinstance(e, (RuntimeError, OSError, ValueError)):
                traceback.print_exc()
            self.bridge.err.emit(e)
        else:
            self.bridge.ok.emit(result)


def run_async(fn: Callable[[], Any], on_ok: Callable[[Any], None] | None = None,
              on_err: Callable[[Exception], None] | None = None,
              pool: QThreadPool | None = None) -> None:
    """Runs fn() in a worker thread; on_ok / on_err are called in the GUI thread.

    Must be called from the GUI thread (the bridge object lives there)."""
    bridge = _Bridge()
    _alive.add(bridge)

    def done(cb, value):
        _alive.discard(bridge)
        bridge.deleteLater()
        if cb:
            cb(value)

    bridge.ok.connect(lambda v: done(on_ok, v))
    bridge.err.connect(lambda e: done(on_err, e))
    (pool or QThreadPool.globalInstance()).start(_Task(fn, bridge))


class Batch(QObject):
    """Processes items one by one in a worker thread, reporting each one.

    started(index, item) before each item, done(item, result_or_exception)
    after it, finished(stopped) at the end. stop() asks to stop after the
    current item.
    """

    started = Signal(int, object)
    done = Signal(object, object)
    finished = Signal(bool)

    def __init__(self, items: list, work: Callable[[Any], Any], parent=None) -> None:
        super().__init__(parent)
        self.items = items
        self.work = work
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def start(self, pool: QThreadPool | None = None) -> None:
        batch = self

        class _Run(QRunnable):
            def run(self) -> None:
                stopped = False
                for i, item in enumerate(batch.items):
                    if batch._stop:
                        stopped = True
                        break
                    batch.started.emit(i, item)
                    try:
                        result = batch.work(item)
                    except Exception as e:
                        result = e
                    batch.done.emit(item, result)
                batch.finished.emit(stopped)

        (pool or QThreadPool.globalInstance()).start(_Run())
