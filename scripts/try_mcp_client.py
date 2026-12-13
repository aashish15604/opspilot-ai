import anyio
from mcp import Client
from mcp.types import TextContent

URL = "http://127.0.0.1:8001/mcp"


def show(result) -> None:
    print("   is_error:", result.is_error)
    if result.structured_content is not None:
        print("   data:", result.structured_content)
    else:
        for block in result.content:
            if isinstance(block, TextContent):
                print("   text:", block.text)


async def main() -> None:
    async with Client(URL) as client:
        tools = await client.list_tools()
        print("1. Tools offered by the server:")
        for tool in tools.tools:
            print("   -", tool.name)

        print("\n2. get_pool_status")
        show(await client.call_tool("get_pool_status", {}))

        print("\n3. search_logs (keyword=timeout, level=ERROR)")
        show(await client.call_tool("search_logs", {"keyword": "timeout", "level": "ERROR"}))

        print("\n4. search_logs with a bad level (expected to fail)")
        try:
            show(await client.call_tool("search_logs", {"level": "BANANA"}))
        except Exception as e:
            print("   raised:", type(e).__name__, "-", e)


anyio.run(main)