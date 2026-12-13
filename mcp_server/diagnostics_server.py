from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.tools.diagnostics import get_pool_status as _get_pool_status
from mcp_server.tools.log_search import search_logs as _search_logs

mcp = MCPServer(
    "opspilot-diagnostics",
    instructions="Read-only diagnostic tools for the simulated payment service.",
)


@mcp.tool()
def search_logs(keyword: str | None = None, level: str | None = None, limit: int = 20) -> dict:
    """Search the simulated payment-service log (read-only).

    keyword: optional word to look for, such as "timeout".
    level: optional severity, one of INFO, WARNING or ERROR.
    limit: maximum lines to return (1 to 50).
    Returns the total number of matches and the matching log lines.
    """
    try:
        return _search_logs(keyword, level, limit)
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.tool()
def get_pool_status() -> dict:
    """Report the simulated payment service's database connection pool (read-only).

    Returns pool size, active connections, whether the pool is at its maximum,
    the database connection limit, and the database CPU percentage.
    """
    return _get_pool_status()


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=8001)