import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SCENARIOS_DIR = ROOT / "data" / "scenarios"
ACTIVE_FILE = ROOT / "storage" / "active_scenario.txt"
_NAME = re.compile(r"^[a-z0-9-]{1,40}$")
_OVERRIDABLE = ("pool_size", "active_connections", "db_max_connections", "db_cpu_percent")


def active_scenario() -> str | None:
    if not ACTIVE_FILE.exists():
        return None
    name = ACTIVE_FILE.read_text(encoding="utf-8").strip()
    if not name:
        return None
    if not _NAME.match(name):
        raise ValueError("invalid scenario name in the active scenario file")
    return name


def set_active_scenario(name: str | None) -> None:
    if name is None:
        ACTIVE_FILE.unlink(missing_ok=True)
        return
    if not _NAME.match(name) or not (SCENARIOS_DIR / name).is_dir():
        raise ValueError(f"unknown scenario: {name}")
    ACTIVE_FILE.parent.mkdir(parents=True, exist_ok=True)
    ACTIVE_FILE.write_text(name, encoding="utf-8")


def scenario_log_path() -> Path | None:
    name = active_scenario()
    if name is None:
        return None
    path = SCENARIOS_DIR / name / "payment-service.log"
    if not path.exists():
        raise ValueError(f"scenario {name} has no log file")
    return path


def scenario_state_overrides() -> dict:
    name = active_scenario()
    if name is None:
        return {}
    path = SCENARIOS_DIR / name / "state.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    # only plain numbers for known keys; the service name can never be overridden
    return {k: raw[k] for k in _OVERRIDABLE if isinstance(raw.get(k), int)}