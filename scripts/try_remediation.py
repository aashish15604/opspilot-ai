import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from mcp_server.simulation.state import reset_state
from mcp_server.tools.diagnostics import get_pool_status
from mcp_server.tools.remediation import increase_pool_size

reset_state()
print("1. Before:", get_pool_status()["pool_size"], "pool_at_maximum =", get_pool_status()["pool_at_maximum"])

print("2. First call :", increase_pool_size(40, "INC-1042-v1-pool"))
print("3. Same key   :", increase_pool_size(40, "INC-1042-v1-pool"))
print("4. After      :", get_pool_status()["pool_size"], "pool_at_maximum =", get_pool_status()["pool_at_maximum"])

for label, size, key in [("smaller size", 10, "k2"), ("too large", 500, "k3"), ("empty key", 30, " ")]:
    try:
        increase_pool_size(size, key)
        print(f"BAD: {label} was accepted")
    except ValueError as e:
        print(f"5. {label} rejected:", e)

reset_state()
print("6. Reset ->", get_pool_status()["pool_size"])