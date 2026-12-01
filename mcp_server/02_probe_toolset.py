"""Phase 3c: ask ADK's McpToolset what tools it got - WITHOUT running the model.

This is the Phase 2a habit again: inspect the plumbing before paying for a model call.
McpToolset.get_tools() does the whole connection + tools/list + filtering, so every
failure mode of the MCP layer shows up here, for free.

    python mcp_server\\02_probe_toolset.py
"""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

# --- the three knobs you will break on purpose -------------------------------
COMMAND = sys.executable                                  # EXPERIMENT B: try "pythonn"
SERVER = str(ROOT / "mcp_server" / "tracker_server.py")   # EXPERIMENT B: try a wrong filename
TIMEOUT = 30.0                                            # EXPERIMENT: try 0.001
FILTER = ["list_tasks", "get_task", "list_habits",        # EXPERIMENT C: misspell one
          "list_habit_entries", "get_weather"]
# -----------------------------------------------------------------------------


async def main() -> None:
    toolset = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(command=COMMAND, args=[SERVER]),
            timeout=TIMEOUT,
        ),
        tool_filter=FILTER,
    )
    print(f"asked for {len(FILTER)} tools: {FILTER}")
    try:
        tools = await toolset.get_tools()
        print(f"ADK returned {len(tools)}: {[t.name for t in tools]}")
    except Exception as e:
        # Printing the TYPE matters as much as the message: the type tells you which
        # layer failed (process launch? MCP handshake? our own code?).
        print(f"FAILED  {type(e).__name__}: {str(e)[:300]}")
    finally:
        await toolset.close()


asyncio.run(main())
