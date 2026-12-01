"""Phase 3a: the Tracker + weather tools exposed as an MCP server.

Same five functions as Phase 2. The difference is only the packaging: instead of
being imported into the agent's own process, they now live in a separate program
that ANY MCP client can connect to (our ADK agent, Claude Code, an IDE...).

Note what we do NOT do here: re-implement anything. tools/tracker.py and
tools/weather.py stay the single source of truth; this file only publishes them.

Run it:
    python mcp_server\\tracker_server.py            # stdio: for a parent process to launch
    python mcp_server\\tracker_server.py --http     # Streamable HTTP on port 8765 (Phase 3d)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so "import tools" finds C:\git\my-agentic\tools

from mcp.server import MCPServer

from tools.tracker import get_task, list_habit_entries, list_habits, list_tasks
from tools.weather import get_weather

# The server object. The name is what clients see as the server's identity.
mcp = MCPServer("tracker")

# Register the existing functions as MCP tools. The SDK reads each function's
# signature (for the JSON Schema) and docstring (for the description) - exactly
# what ADK did in Phase 2, which is why the same functions work unchanged.
for fn in (list_tasks, get_task, list_habits, list_habit_entries, get_weather):
    mcp.tool()(fn)


if __name__ == "__main__":
    if "--http" in sys.argv:
        # Streamable HTTP: the transport you would actually deploy.
        mcp.run(transport="streamable-http", host="127.0.0.1", port=8765)
    else:
        # stdio: the client launches this file as a subprocess and talks over the pipes.
        # NOTHING may be printed to stdout here, or the protocol stream is corrupted.
        # print("MCP server starting on stdio...")
        mcp.run()
