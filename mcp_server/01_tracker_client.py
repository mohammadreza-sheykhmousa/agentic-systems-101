"""Phase 3a: test the Tracker MCP server with a plain client. NO MODEL, so this costs nothing.

This is the Phase 2a lesson again: prove the tools work before letting a model near them.

    python mcp_server\\01_tracker_client.py
"""
import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVER = Path(__file__).with_name("tracker_server.py")


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])

    async with Client(params, read_timeout_seconds=30) as client:
        listing = await client.list_tools()
        print(f"{len(listing.tools)} tools published by the server:")
        for t in listing.tools:
            first_line = (t.description or "").strip().splitlines()[0]
            print(f"  - {t.name}{tuple(t.input_schema.get('properties', {}))}: {first_line}")

        # A tool result is a LIST of content blocks. Our tools return a dict, which the SDK
        # turns into one text block of JSON. (structured_content stays empty because a bare
        # "-> dict" annotation is not specific enough for the SDK to build an output schema.)
        async def call(name, args, note=""):
            r = await client.call_tool(name, args)
            # " ".join(x.split()) collapses the server's pretty-printed JSON onto one line
            text = " ".join(" ".join(b.text.split()) for b in r.content if b.type == "text")
            print(f"\ncall {name}({args}) {note}\n  is_error={r.is_error}  {text[:220]}")

        await call("list_tasks", {"limit": 3})
        await call("get_weather", {"city": "Berlin", "days": 2})
        await call("get_task", {"task_id": 999999}, "(expect not_found, NOT a crash)")


asyncio.run(main())
