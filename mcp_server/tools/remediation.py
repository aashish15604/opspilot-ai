from mcp_server.simulation.state import read_all, write_all

MAX_POOL_SIZE = 40  # our own safety ceiling


def increase_pool_size(new_size: int, idempotency_key: str) -> dict:
    """Simulated fix: raise the connection pool size. Changes only the pretend service."""
    if not idempotency_key or not idempotency_key.strip():
        raise ValueError("idempotency_key is required")

    data = read_all()

    # Rule 3: same key again -> return the first result, change nothing
    if idempotency_key in data["executions"]:
        return {**data["executions"][idempotency_key], "replayed": True}

    state = data["state"]
    old_size = state["pool_size"]

    # Rule 2: limits
    if new_size <= old_size:
        raise ValueError(f"new_size must be larger than the current size ({old_size})")
    if new_size > MAX_POOL_SIZE:
        raise ValueError(f"new_size must not exceed {MAX_POOL_SIZE}")
    if new_size > state["db_max_connections"]:
        raise ValueError("new_size must not exceed the database connection limit")

    state["pool_size"] = new_size
    result = {
        "status": "executed",
        "action": "increase_pool_size",
        "old_pool_size": old_size,
        "new_pool_size": new_size,
        "replayed": False,
    }
    data["executions"][idempotency_key] = result

    # Rule 4: state and the record are saved together
    write_all(data)
    return result