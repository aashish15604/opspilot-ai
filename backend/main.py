import json
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi import Path as PathParam
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import BaseModel, Field

from agent import graph as graph_module
from agent.graph import ApprovalError, audit, build_graph, decide, start_incident, thread_config
from backend.auth import User, current_user, require_engineer
from mcp_server.simulation.state import reset_state
from mcp_server.tools.diagnostics import get_pool_status

load_dotenv()

DEFAULT_DB = Path(__file__).resolve().parent.parent / "storage" / "opspilot.sqlite"
IncidentId = Annotated[str, PathParam(pattern=r"^[A-Za-z0-9-]{3,40}$")]


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = Path(os.environ.get("OPSPILOT_DB") or DEFAULT_DB)
    db.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(db)) as saver:
        yield {"graph": build_graph(saver)}  # available as request.state.graph


app = FastAPI(title="OpsPilot AI", lifespan=lifespan)


# ---------- request shapes ----------

class IncidentCreate(BaseModel):
    description: str = Field(min_length=10, max_length=2000)


class DecisionRequest(BaseModel):
    fingerprint: str = Field(min_length=1, max_length=64)
    decision: Literal["approve", "reject"]
    # No "approver" field on purpose: the approver is the logged-in user.


# ---------- helpers ----------
def simulation_view() -> dict:
    return {**get_pool_status(), "demo_mode": os.environ.get("OPSPILOT_DEMO") == "1"}

def read_events() -> list[dict]:
    path = graph_module.AUDIT_FILE
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def root_error(e: BaseException) -> str:
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]  # unwrap the nested groups async code produces
    return f"{type(e).__name__}: {str(e)[:300]}"


def describe(incident_id: str, snapshot, events: list[dict]) -> dict:
    v = snapshot.values
    names = {e.get("event") for e in events}
    status = v.get("status") if v else "queued"
    if "investigation_crashed" in names and status in ("queued", "investigating"):
        status = "investigation_failed"
    decision = None
    if v.get("decision"):
        decision = {
            "decision": v["decision"],
            "approver": v.get("approver"),
            "reason": v.get("decision_reason"),
        }
    return {
        "incident_id": incident_id,
        "status": status,
        "waiting_at": list(snapshot.next),
        "incident": v.get("incident"),
        "diagnosis": v.get("diagnosis"),
        "proposal": v.get("proposal"),
        "decision": decision,
        "execution": v.get("execution"),
    }


async def run_investigation(graph, incident_id: str, text: str) -> None:
    try:
        await start_incident(graph, incident_id, text)
    except Exception as e:  # recorded, never silent
        audit("investigation_crashed", incident_id, error=root_error(e))


# ---------- endpoints ----------

@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
@app.get("/me")
async def me(user: User = Depends(current_user)) -> dict:
    return {"name": user.name, "role": user.role}  # never returns the key itself
@app.get("/simulation")
async def simulation(user: User = Depends(current_user)) -> dict:
    return simulation_view()


@app.post("/simulation/reset")
async def reset_simulation(user: User = Depends(require_engineer)) -> dict:
    if os.environ.get("OPSPILOT_DEMO") != "1":
        raise HTTPException(status_code=403, detail="Resetting is only available in demo mode")
    reset_state()
    audit("simulation_reset", "SIMULATION", by=user.name)
    return simulation_view()


@app.post("/incidents", status_code=202)
async def create_incident(
    body: IncidentCreate,
    background: BackgroundTasks,
    request: Request,
    user: User = Depends(require_engineer),
) -> dict:
    incident_id = "INC-" + uuid.uuid4().hex[:8].upper()
    audit("incident_reported", incident_id, reporter=user.name)
    background.add_task(run_investigation, request.state.graph, incident_id, body.description)
    return {"incident_id": incident_id, "status": "queued"}


@app.get("/incidents")
async def list_incidents(request: Request, user: User = Depends(current_user)) -> list[dict]:
    events = read_events()
    reported: dict[str, str] = {}
    for e in events:
        if e.get("event") in ("incident_reported", "incident_started"):
            reported.setdefault(e["incident_id"], e["time"])
    out = []
    for incident_id, when in reversed(list(reported.items())):  # newest first
        snapshot = await request.state.graph.aget_state(thread_config(incident_id))
        mine = [e for e in events if e.get("incident_id") == incident_id]
        info = describe(incident_id, snapshot, mine)
        out.append(
            {
                "incident_id": incident_id,
                "status": info["status"],
                "reported_at": when,
                "description": info["incident"],
            }
        )
    return out


@app.get("/incidents/{incident_id}")
async def get_incident(
    incident_id: IncidentId, request: Request, user: User = Depends(current_user)
) -> dict:
    snapshot = await request.state.graph.aget_state(thread_config(incident_id))
    mine = [e for e in read_events() if e.get("incident_id") == incident_id]
    if not snapshot.values and not mine:
        raise HTTPException(status_code=404, detail="unknown incident")
    return describe(incident_id, snapshot, mine)


@app.post("/incidents/{incident_id}/decision")
async def decide_incident(
    incident_id: IncidentId,
    body: DecisionRequest,
    request: Request,
    user: User = Depends(require_engineer),
) -> dict:
    graph = request.state.graph
    snapshot = await graph.aget_state(thread_config(incident_id))
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="unknown incident")
    try:
        await decide(graph, incident_id, body.fingerprint, body.decision, user.name)
    except ApprovalError as e:
        raise HTTPException(status_code=409, detail=str(e))
    snapshot = await graph.aget_state(thread_config(incident_id))
    mine = [e for e in read_events() if e.get("incident_id") == incident_id]
    return describe(incident_id, snapshot, mine)


@app.get("/incidents/{incident_id}/events")
async def incident_events(incident_id: IncidentId, user: User = Depends(current_user)) -> list[dict]:
    mine = [e for e in read_events() if e.get("incident_id") == incident_id]
    if not mine:
        raise HTTPException(status_code=404, detail="unknown incident")
    return mine