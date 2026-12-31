from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class JsonlLogger:
    def __init__(self, path: Path, run_id: str):
        self.path = path
        self.run_id = run_id
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, *, file_id: str | None, stage: str, level: str,
            duration_ms: int | None, error_code: str | None,
            message: str, exception: str | None = None,
            details: dict[str, Any] | None = None) -> None:
        item: dict[str, Any] = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "file_id": file_id,
            "stage": stage,
            "level": level.upper(),
            "duration_ms": duration_ms,
            "error_code": error_code,
            "message": message,
        }
        if exception:
            item["exception"] = exception
        if details:
            item["details"] = details
        with self._lock, self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
        getattr(logging, level.lower(), logging.info)(message)


def configure_console() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
