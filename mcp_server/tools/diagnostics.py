from mcp_server.simulation.state import load_state


def get_pool_status() -> dict:
    """Report the simulated connection pool status. Read-only."""
    s = load_state()
    return {
        "service": s["service"],
        "pool_size": s["pool_size"],
        "active_connections": s["active_connections"],
        "pool_at_maximum": s["active_connections"] >= s["pool_size"],
        "db_max_connections": s["db_max_connections"],
        "db_cpu_percent": s["db_cpu_percent"],
    }