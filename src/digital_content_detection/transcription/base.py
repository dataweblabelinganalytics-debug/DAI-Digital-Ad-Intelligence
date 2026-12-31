from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .schemas import ProviderCapabilities, ProviderResult


class TranscriptionProvider(ABC):
    name: str
    version: str = "1.0"
    capabilities: ProviderCapabilities

    @abstractmethod
    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None: ...

    @abstractmethod
    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str],
                   state_path: Path | None = None) -> ProviderResult: ...

    def close(self) -> None:
        pass
