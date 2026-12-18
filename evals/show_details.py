import json
import sys
from pathlib import Path

path = Path(__file__).resolve().parent / "results" / "benchmark.jsonl"
wanted = sys.argv[1] if len(sys.argv) > 1 else None
for line in path.read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    if r.get("status") != "ok" or r.get("model") != "gemini-3.5-flash-lite":
        continue
    if wanted and r["scenario"] != wanted:
        continue
    print(f"\n{r['scenario']}  ({r['time']})")
    print("  action    :", r["action"], "| new size:", r["new_pool_size"], "| rejected submissions:", r["rejected_submissions"])
    print("  tools     :", r["tools_used"])
    for call in r.get("tool_calls", []):
        print("     call   :", call["tool"], call["args"])
    print("  citations :", r["citations"])
    for e in r.get("evidence", []):
        print("     evidence:", e)