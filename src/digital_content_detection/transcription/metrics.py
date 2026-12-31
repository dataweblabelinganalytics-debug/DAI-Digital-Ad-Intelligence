from __future__ import annotations

import os
import threading
import time
from typing import Any


class ProcessMetrics:
    """Best-effort per-process CPU and peak RSS sampling; absent psutil is non-fatal."""
    def __init__(self, interval_seconds: float = 0.2):
        self.interval = interval_seconds
        self.started_cpu = time.process_time()
        self.started = time.monotonic()
        self.process = None
        self.peak_rss = None
        self._stop = threading.Event()
        self._thread = None
        try:
            import psutil
            self.process = psutil.Process(os.getpid())
            self.peak_rss = self.process.memory_info().rss
            self._thread = threading.Thread(target=self._sample, daemon=True)
            self._thread.start()
        except Exception:
            self.process = None

    def _sample(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                rss = self.process.memory_info().rss
                self.peak_rss = max(self.peak_rss or 0, rss)
            except Exception:
                return

    def finish(self) -> dict[str, Any]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
        elapsed = max(0, time.monotonic() - self.started)
        cpu_seconds = max(0, time.process_time() - self.started_cpu)
        if self.process:
            try:
                self.peak_rss = max(self.peak_rss or 0, self.process.memory_info().rss)
            except Exception:
                pass
        return {"process_cpu_seconds": round(cpu_seconds, 4),
                "average_cpu_percent_of_one_logical_cpu": round(cpu_seconds / elapsed * 100, 1) if elapsed else None,
                "peak_rss_bytes": self.peak_rss,
                "measurement_method": "psutil 200ms RSS sampling; process CPU time" if self.process else "psutil not installed; CPU time only"}
