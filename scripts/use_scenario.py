import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from mcp_server.simulation.scenario import SCENARIOS_DIR, active_scenario, set_active_scenario
from mcp_server.simulation.state import load_state, reset_state

arg = sys.argv[1] if len(sys.argv) > 1 else "list"

if arg == "list":
    names = sorted(p.name for p in SCENARIOS_DIR.iterdir() if p.is_dir()) if SCENARIOS_DIR.exists() else []
    print("Available scenarios:", ", ".join(names) or "(none)")
    print("Active scenario    :", active_scenario() or "(default)")
    raise SystemExit

try:
    set_active_scenario(None if arg == "none" else arg)
except ValueError as e:
    raise SystemExit(f"Error: {e}")
reset_state()  # a new scenario always starts from its own starting numbers
print("Active scenario:", active_scenario() or "(default)")
print("Starting state :", load_state())