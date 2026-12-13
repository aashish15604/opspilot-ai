import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import anyio
from mcp import Client
from mcp.types import TextContent

from mcp_server.simulation.state import reset_state

URL = "http://127.0.0.1:8002/mcp"


def show(result) -> None:
    print("   is_error:", result.is_error)
    for block in result.content:
        if isinstance(block, TextContent):
            print("   text:", block.text.replace("\n", " "))


async def call(client: Client, label: str, new_size: int, key: str) -> None:
    print(f"\n{label}")
    try:
        show(await client.call_tool("increase_pool_size", {"new_size": new_size, "idempotency_key": key}))
    except Exception as e:
        print("   raised:", type(e).__name__, "-", e)


async def main() -> None:
    reset_state()
    async with Client(URL) as client:
        tools = await client.list_tools()
        print("Tools offered:", [t.name for t in tools.tools])

        await call(client, "1. first call (20 -> 40)", 40, "INC-TEST-1")
        await call(client, "2. same key again (expect replayed)", 40, "INC-TEST-1")
        await call(client, "3. smaller size", 10, "INC-TEST-2")
        await call(client, "4. too large", 500, "INC-TEST-3")
        await call(client, "5. empty key", 30, " ")
    reset_state()
    print("\nState reset to defaults.")


anyio.run(main)