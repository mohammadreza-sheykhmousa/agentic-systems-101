"""Phase 3a-0: drive the hand-written server with the REAL MCP client.

If a server we wrote by hand works with the official client, the protocol is
genuinely what we think it is. No model is involved, so this costs nothing.

    python mcp_server\\00_raw_client.py
"""
import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVER = Path(__file__).with_name("00_raw_server.py")


async def main():
    # "Launch this command as a subprocess and talk to it over its stdin/stdout."
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])

    async with Client(params, read_timeout_seconds=10) as client:
        # list_tools() returns a ListToolsResult object, not a plain list: the tools are in .tools
        listing = await client.list_tools()
        print("tools on the server:", [(t.name, t.description) for t in listing.tools])

        result = await client.call_tool("add", {"a": 2, "b": 40})
        print("add(2, 40) ->", result.structured_content, "| text:", result.content[0].text)


asyncio.run(main())
