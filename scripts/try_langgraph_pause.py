import importlib.metadata
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class State(TypedDict, total=False):
    proposal: dict
    decision: str
    result: str


def propose(state: State) -> dict:
    print("   [node] propose")
    return {"proposal": {"action": "increase_pool_size", "new_pool_size": 40}}


def approval(state: State) -> dict:
    print("   [node] approval starts")  # watch how many times this prints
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


builder = StateGraph(State)
builder.add_node("propose", propose)
builder.add_node("approval", approval)
builder.add_node("execute", execute)
builder.add_node("reject", reject)
builder.add_edge(START, "propose")
builder.add_edge("propose", "approval")
builder.add_conditional_edges("approval", route, {"execute": "execute", "reject": "reject"})
builder.add_edge("execute", END)
builder.add_edge("reject", END)
graph = builder.compile(checkpointer=InMemorySaver())

print("langgraph version:", importlib.metadata.version("langgraph"))


def run(thread_id: str, answer: str) -> None:
    config = {"configurable": {"thread_id": thread_id}}
    print(f"\n=== thread {thread_id}, human answer will be {answer!r} ===")
    print("1. start the graph")
    out = graph.invoke({"result": "pending"}, config)
    print("2. paused? ", "__interrupt__" in out)
    print("   waiting at node:", graph.get_state(config).next)
    print("   result so far:", out.get("result"))
    print("3. human answers, resume the same thread")
    out = graph.invoke(Command(resume=answer), config)
    print("4. final result:", out["result"])
    print("   waiting at node:", graph.get_state(config).next)


run("demo-approve", "approve")
run("demo-reject", "reject")
run("demo-typo", "aprove")  # a typo must NOT execute

print("\n=== unknown thread ===")
print("pending node for a thread that never ran:", graph.get_state({"configurable": {"thread_id": "nope"}}).next)