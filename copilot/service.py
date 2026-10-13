"""后台分析服务（绝不进引擎 10Hz tick 路径）。"""

from __future__ import annotations

import threading
import time
import logging

logger = logging.getLogger("copilot.service")


class CancelToken:
    def __init__(self):
        self._cancelled = False
        self._lock = threading.Lock()

    def set(self):
        with self._lock:
            self._cancelled = True

    def reset(self):
        with self._lock:
            self._cancelled = False

    def is_set(self):
        with self._lock:
            return self._cancelled


class AnalysisService:
    def __init__(self):
        self._in_flight = False
        self._cancel = CancelToken()
        self._thread = None
        self._stop = threading.Event()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._cancel.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)

    def _loop(self):
        while not self._stop.is_set():
            try:
                self._stop.wait(timeout=2.0)
            except Exception as e:
                logger.error(f"service loop error: {e}")
                time.sleep(1.0)
