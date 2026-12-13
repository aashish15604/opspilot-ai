import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from mcp_server.tools.diagnostics import get_pool_status
from mcp_server.tools.log_search import search_logs

print("POOL STATUS:", get_pool_status(), "\n")

result = search_logs(keyword="timeout", level="ERROR")
print("ERROR lines with 'timeout':", result["total_matches"])
for line in result["lines"]:
    print("  ", line)

print("\nAll ERROR lines:", search_logs(level="ERROR")["total_matches"])

try:
    search_logs(level="BANANA")
except ValueError as e:
    print("\nBad level correctly rejected:", e)