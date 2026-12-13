import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import anyio

from agent.investigator import MAX_STEPS, investigate

INCIDENT = "Incident INC-1042: the payment service is returning HTTP 500 errors. Customers cannot pay."


async def main() -> None:
    out = await investigate(INCIDENT)
    print("TOOL CALLS")
    for t in out["trace"]:
        status = "ERROR" if t["is_error"] else "ok"
        print(f"  step {t['step']}: {t['tool']}({t['args']}) -> {status}")
        if t["note"]:
            print(f"      {t['note'][:200]}")
    print(f"\nModel turns used: {out['steps']} (limit {MAX_STEPS})")

    d = out["diagnosis"]
    if not d:
        print("\nNO ACCEPTED DIAGNOSIS:", out.get("stopped"))
        return
    print("\nROOT CAUSE:", d["root_cause"])
    print("\nEVIDENCE:")
    for line in d["evidence"]:
        print("  -", line)
    print("\nCITATIONS:", d["citations"])
    print("\nPROPOSED ACTION:", d["proposed_action"], "| new_pool_size:", d["new_pool_size"])
    print("RISKS:", d["risks"])
    print("CONFIDENCE:", d["confidence"])


anyio.run(main)