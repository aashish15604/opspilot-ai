from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "logs" / "payment-service.log"
ALLOWED_LEVELS = {"INFO", "WARNING", "ERROR"}


def search_logs(keyword: str | None = None, level: str | None = None, limit: int = 20) -> dict:
    """Search the simulated log. Read-only."""
    if level is not None:
        level = level.upper()
        if level not in ALLOWED_LEVELS:
            raise ValueError(f"level must be one of {sorted(ALLOWED_LEVELS)}")
    limit = max(1, min(limit, 50))  # never return more than 50 lines

    matches = []
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        parts = line.split(" ", 4)  # date, time, level, service, message
        if len(parts) < 5:
            continue
        if level and parts[2] != level:
            continue
        if keyword and keyword.lower() not in line.lower():
            continue
        matches.append(line)

    return {"total_matches": len(matches), "lines": matches[:limit]}