from pathlib import Path

dirs = [
    "backend/api/routes", "backend/services", "backend/db/models",
    "agent/nodes", "agent/clients",
    "mcp_server/tools", "mcp_server/simulation",
    "rag",
    "data/runbooks", "data/logs", "data/benchmarks",
    "evals/datasets",
    "tests/unit", "tests/integration", "tests/e2e",
    "scripts", "storage",
]
for d in dirs:
    p = Path(d)
    p.mkdir(parents=True, exist_ok=True)
    if not d.startswith(("data", "storage")):
        (p / "__init__.py").touch()
print("Done")