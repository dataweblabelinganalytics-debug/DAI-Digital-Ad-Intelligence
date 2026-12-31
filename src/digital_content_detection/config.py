from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class AppConfig:
    root: Path
    raw: dict[str, Any]

    def path(self, key: str) -> Path:
        value = self.raw.get("paths", {}).get(key)
        if not value:
            raise ValueError(f"Missing config path: paths.{key}")
        path = Path(value).expanduser()
        return path if path.is_absolute() else (self.root / path).resolve()

    def setting(self, group: str, key: str, default: Any = None) -> Any:
        return self.raw.get(group, {}).get(key, default)


def load_config(path: Path) -> AppConfig:
    path = path.expanduser().resolve()
    try:
        from dotenv import dotenv_values
        env_path = path.parent.parent / ".env"
        if env_path.exists():
            # Fill only missing process variables; explicit process environment wins.
            import os
            for key, value in dotenv_values(env_path).items():
                if key and value is not None:
                    os.environ.setdefault(key, value)
    except ImportError:
        pass
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    if not isinstance(raw, dict):
        raise ValueError("Configuration root must be a YAML mapping")
    return AppConfig(root=path.parent.parent, raw=raw)
