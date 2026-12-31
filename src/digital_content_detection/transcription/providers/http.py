from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from ..exceptions import ProviderError


def request_bytes(url: str, *, method: str, headers: dict[str, str], data: bytes | None,
                  timeout: int, retries: int = 0, retry_429: bool = True) -> tuple[bytes, dict[str, str], int]:
    attempt = 0
    while True:
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read(), dict(response.headers.items()), response.status
        except urllib.error.HTTPError as e:
            status = e.code
            # Do not put provider response bodies in logs/errors: they can echo inputs or credentials.
            if status == 401 or status == 403:
                raise ProviderError("AUTHENTICATION_FAILED", f"Provider rejected credentials or permissions (HTTP {status})") from e
            if status == 402:
                raise ProviderError("QUOTA_EXHAUSTED", "Provider reports payment or quota exhaustion") from e
            if status == 429:
                if retry_429 and attempt < retries:
                    try:
                        delay = float(e.headers.get("Retry-After", ""))
                    except (TypeError, ValueError):
                        delay = 0
                    time.sleep(min(max(delay, 0.5), 30) + random.uniform(0, 0.25))
                    attempt += 1
                    continue
                raise ProviderError("RATE_LIMITED", "Provider rate limit reached", retryable=True) from e
            if status == 413:
                raise ProviderError("FILE_TOO_LARGE", "Provider rejected the audio file as too large") from e
            if status >= 500:
                raise ProviderError("PROVIDER_SERVER_ERROR", f"Provider returned HTTP {status}; request was not automatically resubmitted", retryable=True) from e
            raise ProviderError("PROVIDER_REQUEST_FAILED", f"Provider rejected the request (HTTP {status})") from e
        except TimeoutError as e:
            raise ProviderError("PROVIDER_TIMEOUT", "Provider request timed out; request was not automatically resubmitted", retryable=True) from e
        except urllib.error.URLError as e:
            raise ProviderError("PROVIDER_NETWORK_ERROR", f"Provider connection failed: {type(e.reason).__name__}", retryable=True) from e


def request_json(url: str, *, method: str, headers: dict[str, str], payload: dict[str, Any] | None,
                 timeout: int, retries: int = 0, retry_429: bool = True) -> tuple[Any, dict[str, str], int]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    merged = {"Accept": "application/json", **headers}
    if payload is not None:
        merged.setdefault("Content-Type", "application/json")
    raw, response_headers, status = request_bytes(url, method=method, headers=merged, data=data,
                                                   timeout=timeout, retries=retries, retry_429=retry_429)
    try:
        return json.loads(raw.decode("utf-8")), response_headers, status
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ProviderError("INVALID_PROVIDER_JSON", "Provider returned a non-JSON response") from e


def multipart_request(url: str, *, headers: dict[str, str], fields: dict[str, Any],
                      file_field: str, file_path: Path, timeout: int, retries: int = 0,
                      retry_429: bool = True) -> tuple[Any, dict[str, str], int]:
    boundary = "----DCDS" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for name, value in fields.items():
        if value is None:
            continue
        values = value if isinstance(value, list) else [value]
        for one in values:
            chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{one}\r\n".encode("utf-8"))
    safe_filename = file_path.name.replace('"', "_").replace("\r", "_").replace("\n", "_")
    chunks.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{safe_filename}\"\r\n"
                   "Content-Type: audio/wav\r\n\r\n").encode("utf-8"))
    with file_path.open("rb") as f:
        chunks.append(f.read())
    chunks.append(f"\r\n--{boundary}--\r\n".encode("ascii"))
    data = b"".join(chunks)
    merged = {"Accept": "application/json", **headers,
              "Content-Type": f"multipart/form-data; boundary={boundary}"}
    raw, response_headers, status = request_bytes(url, method="POST", headers=merged, data=data,
                                                   timeout=timeout, retries=retries, retry_429=retry_429)
    try:
        return json.loads(raw.decode("utf-8")), response_headers, status
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ProviderError("INVALID_PROVIDER_JSON", "Provider returned a non-JSON response") from e


def read_state(path: Path | None) -> dict[str, Any]:
    if not path or not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_state(path: Path | None, state: dict[str, Any]) -> None:
    if not path:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    temp.replace(path)


def poll_until_done(*, poll_url: str, headers: dict[str, str], state_path: Path | None,
                    timeout_seconds: int, poll_interval: int, request_timeout: int,
                    retries: int) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        item, _, _ = request_json(poll_url, method="GET", headers=headers, payload=None,
                                  timeout=request_timeout, retries=retries)
        state = str(item.get("status", item.get("status_name", ""))).casefold()
        if state in {"completed", "done", "success", "succeeded"}:
            return item
        if state in {"error", "failed", "failure"}:
            raise ProviderError("PROVIDER_JOB_FAILED", "Asynchronous provider job failed")
        time.sleep(max(1, poll_interval))
    raise ProviderError("PROVIDER_POLL_TIMEOUT", "Provider job polling time limit reached; job state was retained", retryable=True)
