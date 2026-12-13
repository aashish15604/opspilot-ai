from agent.schemas import MAX_POOL_SIZE as AGENT_CAP
from mcp_server.tools.remediation import MAX_POOL_SIZE as TOOL_CAP


def test_the_agent_and_the_fix_tool_use_the_same_cap():
    assert AGENT_CAP == TOOL_CAP