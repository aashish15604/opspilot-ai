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
    print(f"\nModel turns used: {out['steps']} (limit {MAX_STEPS})")
    print("\nDIAGNOSIS:")
    print(out["diagnosis"] or f"(none: {out.get('stopped')})")


anyio.run(main)