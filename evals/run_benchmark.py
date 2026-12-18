import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import anyio

from agent.investigator import investigate
from mcp_server.simulation.scenario import SCENARIOS_DIR, set_active_scenario
from mcp_server.simulation.state import reset_state

RESULTS = Path(__file__).resolve().parent / "results" / "benchmark.jsonl"
DIAGNOSTIC_TOOLS = {"get_pool_status", "search_logs"}

def current_thinking() -> str:
    return os.environ.get("GEMINI_THINKING_LEVEL", "").strip().lower() or "default"


def score(expected: dict, out: dict) -> dict:
    """Compare one investigation with the written expected answer."""
    diagnosis = out.get("diagnosis")
    trace = out.get("trace", [])
    tools = [t["tool"] for t in trace]
    citations = diagnosis["citations"] if diagnosis else []
    wanted = expected.get("expected_runbook")
    runbook_cited = None if wanted is None else any(c.startswith(wanted + " > ") for c in citations)
    action = diagnosis["proposed_action"] if diagnosis else None
    return {
        "accepted": diagnosis is not None,
        "action": action,
        "action_correct": action == expected["expected_action"],
        "new_pool_size": diagnosis.get("new_pool_size") if diagnosis else None,
        "citations": citations,
        "runbook_cited": runbook_cited,
        "followed_procedure": any(t in DIAGNOSTIC_TOOLS for t in tools) and "search_runbooks" in tools,
        "rejected_submissions": sum(1 for t in trace if t["tool"] == "submit_diagnosis" and t.get("is_error")),
        "tools_used": tools,
        "tool_calls": [{"tool": t["tool"], "args": t.get("args", {})} for t in trace],
        "evidence": diagnosis.get("evidence", []) if diagnosis else [],
        "steps": out.get("steps"),
        "model_calls": len(out.get("timings", [])),
        "model_seconds": [t["seconds"] for t in out.get("timings", [])],
    }


def root_error(e: BaseException) -> str:
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]  # unwrap the nested groups async code produces
    return f"{type(e).__name__}: {str(e)[:300]}"


def load_scenarios() -> dict[str, dict]:
    found = {}
    for folder in sorted(SCENARIOS_DIR.iterdir()):
        if folder.is_dir():
            found[folder.name] = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    return found


def read_results() -> list[dict]:
    if not RESULTS.exists():
        return []
    rows = []
    for line in RESULTS.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def append_result(row: dict) -> None:
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    with RESULTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


async def run_one(name: str, expected: dict, model: str) -> dict:
    set_active_scenario(name)
    reset_state()  # each scenario starts from its own numbers
    started = time.monotonic()
    row = {
        "scenario": name,
        "model": model,
        "thinking": current_thinking(),
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "expected_action": expected["expected_action"],
        "expected_runbook": expected["expected_runbook"],
    }
    try:
        out = await investigate(expected["description"])
    except Exception as e:
        message = root_error(e)
        row.update(status="error", error=message, seconds=round(time.monotonic() - started, 1))
        row["quota_exhausted"] = "daily free-tier quota" in message
        return row
    row.update(status="ok", seconds=round(time.monotonic() - started, 1), **score(expected, out))
    return row


def one_line(row: dict) -> str:
    if row["status"] == "error":
        return f"ERROR {row['error']}"
    return (
        f"action={row['action']} (expected {row['expected_action']}), correct={row['action_correct']}"
        f" | runbook cited={row['runbook_cited']} | model calls={row['model_calls']} | {row['seconds']}s"
    )


async def main(limit: int, only: str | None, force: bool) -> None:
    model = os.environ.get("GEMINI_MODEL")
    if not model:
        raise SystemExit("GEMINI_MODEL is empty. Set it in .env.")
    scenarios = load_scenarios()
    if only:
        if only not in scenarios:
            raise SystemExit(f"Unknown scenario: {only}")
        scenarios = {only: scenarios[only]}

    thinking = current_thinking() 
    done = {
        r["scenario"]
        for r in read_results()
        if r.get("model") == model and r.get("thinking", "default") == thinking and r.get("status") == "ok"
    }
    if force:
        done = set()  # re-run on purpose; the earlier rows stay in the file
    todo = [n for n in scenarios if n not in done][:limit]
    if not todo:
        print("Nothing to run: every selected scenario already has a result for this model and thinking level.")
        return

    print(f"Model: {model} (thinking: {thinking}). Running {len(todo)} scenario(s): {', '.join(todo)}")
    try:
        for name in todo:
            print(f"\n--- {name} ---")
            row = await run_one(name, scenarios[name], model)
            if row.get("quota_exhausted"):
                print("The daily Gemini quota is used up. Nothing was recorded for this scenario. Run again later.")
                break
            append_result(row)
            print(one_line(row))
    finally:
        set_active_scenario(None)
        reset_state()
        print("\nSimulation reset to the default scenario.")


def report() -> None:
    model = os.environ.get("GEMINI_MODEL")
    thinking = current_thinking()
    latest: dict[str, dict] = {}
    for r in read_results():
        if r.get("model") == model and r.get("thinking", "default") == thinking and r.get("status") == "ok":
            latest[r["scenario"]] = r
    if not latest:
        print("No results yet for this model.")
        return

    def yn(value):
        return "-" if value is None else ("yes" if value else "no")

    print(f"Model: {model} (thinking: {thinking})")
    print(f"{'scenario':32}{'expected':20}{'got':20}{'right':7}{'runbook':9}{'calls':7}{'sec':>7}")
    for name, r in sorted(latest.items()):
        print(
            f"{name:32}{r['expected_action']:20}{str(r['action']):20}"
            f"{yn(r['action_correct']):7}{yn(r['runbook_cited']):9}{r['model_calls']:<7}{r['seconds']:>7}"
        )
    n = len(latest)
    with_runbook = [r for r in latest.values() if r["runbook_cited"] is not None]
    runs = sum(
        1
        for r in read_results()
        if r.get("model") == model and r.get("thinking", "default") == thinking and r.get("status") == "ok"
    )
    print(f"\nScenarios completed: {n} of {len(load_scenarios())} (latest run of each; {runs} runs in the file)")
    print(f"Accepted a valid diagnosis : {sum(r['accepted'] for r in latest.values())} of {n}")
    print(f"Proposed the right action  : {sum(r['action_correct'] for r in latest.values())} of {n}")
    print(f"Cited the right runbook    : {sum(1 for r in with_runbook if r['runbook_cited'])} of {len(with_runbook)}")
    print(f"Followed the procedure     : {sum(r['followed_procedure'] for r in latest.values())} of {n}")
    print(f"Total model calls          : {sum(r['model_calls'] for r in latest.values())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=2, help="maximum scenarios to run this time")
    parser.add_argument("--only", help="run a single scenario by name")
    parser.add_argument("--report", action="store_true", help="print the table of saved results")
    parser.add_argument("--force", action="store_true", help="re-run a scenario that already has a result (needs --only)")
    args = parser.parse_args()
    if args.force and not args.only:
        parser.error("--force needs --only")
    if args.report:
        report()
    else:
        anyio.run(main, args.limit, args.only, args.force)