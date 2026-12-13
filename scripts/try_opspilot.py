import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import anyio
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent.graph import AUDIT_FILE, ApprovalError, build_graph, decide, start_incident, thread_config
from mcp_server.simulation.state import load_state, reset_state

STORAGE = Path(__file__).resolve().parent.parent / "storage"
DB = STORAGE / "opspilot.sqlite"
INCIDENT_ID = "INC-1042"
INCIDENT_TEXT = "Incident INC-1042: the payment service is returning HTTP 500 errors. Customers cannot pay."
SCRIPT = r"uv run python scripts\try_opspilot.py"


def show(snapshot) -> None:
    v = snapshot.values
    print("waiting at node :", snapshot.next)
    print("status          :", v.get("status"))
    d = v.get("diagnosis")
    if d:
        print("root cause      :", d["root_cause"])
        print("citations       :", d["citations"])
        print("confidence      :", d["confidence"])
    p = v.get("proposal")
    if p:
        print("proposal        :", p["action"], "to", p["new_pool_size"], "| fingerprint:", p["fingerprint"])
    if v.get("decision"):
        print("decision        :", v["decision"], "by", v.get("approver"), "-", v.get("decision_reason"))
    if v.get("execution"):
        print("execution       :", v["execution"])
    print("simulated pool  :", load_state()["pool_size"])


async def main(args: list[str]) -> None:
    action = args[0] if args else "status"

    if action == "reset":
        for f in STORAGE.glob("opspilot.sqlite*"):
            f.unlink()
        reset_state()
        print("Saved graph state and simulated pool reset. (The audit log is append-only and is kept.)")
        return

    if action == "audit":
        if not AUDIT_FILE.exists():
            print("No audit log yet.")
            return
        for line in AUDIT_FILE.read_text(encoding="utf-8").splitlines()[-20:]:
            print(line)
        return

    STORAGE.mkdir(exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(DB)) as saver:
        graph = build_graph(saver)
        config = thread_config(INCIDENT_ID)

        if action == "start":
            if len(args) > 1 and args[1] == "replay":
                os.environ["OPSPILOT_REPLAY"] = "1"
                print("REPLAY MODE: using a recorded diagnosis. Gemini is not called.")
            print("Investigating... this can take 1-3 minutes. Please wait.")
            try:
                await start_incident(graph, INCIDENT_ID, INCIDENT_TEXT)
            except ValueError as e:
                print(f"{e}. Run 'reset' first.")
                return
            show(await graph.aget_state(config))
            fp = (await graph.aget_state(config)).values.get("proposal", {}).get("fingerprint")
            if fp:
                print(f"\nTo answer, run:\n  {SCRIPT} approve {fp} YOUR-NAME\n  {SCRIPT} reject {fp} YOUR-NAME")

        elif action == "status":
            show(await graph.aget_state(config))

        elif action in ("approve", "reject"):
            if len(args) < 3:
                print(f"Usage: {SCRIPT} {action} FINGERPRINT YOUR-NAME")
                return
            try:
                await decide(graph, INCIDENT_ID, args[1], action, args[2])
            except ApprovalError as e:
                print("REFUSED:", e)
                return
            show(await graph.aget_state(config))

        else:
            print("Use: reset | start | status | approve | reject | audit")


anyio.run(main, sys.argv[1:])