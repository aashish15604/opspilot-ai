from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.tools.remediation import increase_pool_size as _increase_pool_size

mcp = MCPServer(
    "opspilot-remediation",
    instructions="Simulated remediation tools. Changes only the pretend payment service.",
)


@mcp.tool()
def increase_pool_size(new_size: int, idempotency_key: str) -> dict:
    """Increase the simulated payment service's database connection pool size.

    Changes the pretend service only, and must be called only after a human
    engineer has approved it.
    new_size: the new pool size. Must be larger than the current size and at most 40.
    idempotency_key: a unique label for this request. Repeating the same key
    returns the first result and changes nothing.
    """
    try:
        return _increase_pool_size(new_size, idempotency_key)
    except ValueError as e:
        raise ToolError(str(e)) from e


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=8002)