"""Source checkout launcher for the Phase 1 sandbox and offline test suite."""
import os
from pathlib import Path
import runpy
import site
import sys
import tempfile

ROOT = Path(__file__).resolve().parent


def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("Phase 1 tests must stay offline")


def main():
    if Path.cwd().resolve() != ROOT or not (ROOT / "pyproject.toml").is_file():
        raise SystemExit("Run from the project root")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "src"))
    # The development machine has some optional packages outside its venv.
    # Use the venv first and never run .pth files in the fallback directories.
    for path in (site.getusersitepackages(), str(Path(sys.base_prefix) / "Lib/site-packages")):
        if Path(path).is_dir() and path not in sys.path:
            sys.path.append(path)
    area = ROOT / "work/dai/phase1"
    for path in (ROOT / "work", area.parent, area):
        if path.resolve() != path or (path.exists() and getattr(path.lstat(), "st_file_attributes", 0) & 1024):
            raise SystemExit("Refusing linked workspace")
    area.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(area)
    os.environ.update(TEMP=str(area), TMP=str(area), TMPDIR=str(area), HF_HOME=str(area),
                      HF_HUB_OFFLINE="1", XDG_CACHE_HOME=str(area), PYTHONDONTWRITEBYTECODE="1",
                      PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    if sys.argv[1:2] == ["--test"]:
        sys.addaudithook(offline)
        import pytest
        raise SystemExit(pytest.main(["-q", "-p", "no:cacheprovider", "--tb=short", *sys.argv[2:]]))
    module = "digital_content_detection.logging_api"
    if sys.argv[1:2] in (["maintenance"], ["contract"], ["contract_v2"], ["bundle"], ["capture"]):
        module += "." + sys.argv.pop(1)
    runpy.run_module(module, run_name="__main__")


if __name__ == "__main__":
    main()
