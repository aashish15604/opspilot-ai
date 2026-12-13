import sys
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

DB = Path(__file__).resolve().parent.parent / "storage" / "pause_demo.sqlite"
CONFIG = {"configurable": {"thread_id": "restart-demo"}}


class State(TypedDict, total=False):
    proposal: dict
    decision: str
    result: str


def propose(state: State) -> dict:
    return {"proposal": {"action": "increase_pool_size", "new_pool_size": 40}}


def approval(state: State) -> dict:
    decision = interrupt({"proposal": state["proposal"]})
    return {"decision": str(decision)}


def execute(state: State) -> dict:
    print("   [node] execute  <-- the fix would run here")
    return {"result": "executed"}


def reject(state: State) -> dict:
    print("   [node] reject")
    return {"result": "not executed"}


def route(state: State) -> str:
    return "execute" if state["decision"] == "approve" else "reject"  # fail closed


def build(saver):
    b = StateGraph(State)
    b.add_node("propose", propose)
    b.add_node("approval", approval)
    b.add_node("execute", execute)
    b.add_node("reject", reject)
    b.add_edge(START, "propose")
    b.add_edge("propose", "approval")
    b.add_conditional_edges("approval", route, {"execute": "execute", "reject": "reject"})
    b.add_edge("execute", END)
    b.add_edge("reject", END)
    return b.compile(checkpointer=saver)


def main(action: str) -> None:
    DB.parent.mkdir(exist_ok=True)

    if action == "reset":
        DB.unlink(missing_ok=True)
        print("Database file removed. Ready for a fresh start.")
        return

    with SqliteSaver.from_conn_string(str(DB)) as saver:
        graph = build(saver)
        snapshot = graph.get_state(CONFIG)

        if action == "start":
            if snapshot.values:
                print("A thread already exists. Run 'reset' first.")
                return
            out = graph.invoke({"result": "pending"}, CONFIG)
            print("paused?", "__interrupt__" in out)
            print("waiting at node:", graph.get_state(CONFIG).next)
            print("The program will now exit. The pause is saved in:", DB.name)

        elif action == "status":
            print("waiting at node:", snapshot.next)
            print("saved result   :", snapshot.values.get("result"))

        elif action in ("approve", "reject"):
            if not snapshot.next:
                print("Nothing is waiting for approval on this thread.")
                return
            out = graph.invoke(Command(resume=action), CONFIG)
            print("final result:", out["result"])

        else:
            print("Unknown action. Use: reset, start, status, approve, reject")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "status")