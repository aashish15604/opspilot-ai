import json
from pathlib import Path

path = Path(__file__).resolve().parent / "results" / "benchmark.jsonl"
for line in path.read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    if r.get("status") != "ok" or r.get("model") != "gemini-3.5-flash-lite":
        continue
    print(f"\n{r['scenario']}")
    print("  action    :", r["action"], "| new size:", r["new_pool_size"], "| rejected submissions:", r["rejected_submissions"])
    print("  tools     :", r["tools_used"])
    print("  citations :", r["citations"])