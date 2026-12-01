"""Phase 3a-0: an MCP server written BY HAND. No SDK, standard library only.

Purpose: prove there is no magic. MCP over stdio is just JSON-RPC 2.0 messages,
one per line, read from stdin and written to stdout.

This is the same teaching order as Phase 1: the raw loop first (03_loop.py),
the framework second (04_adk_agent.py). Here the raw server comes first and
tracker_server.py does the real job with the SDK.

Run it by hand (type the JSON lines yourself):
    python mcp_server\\00_raw_server.py
Or let the real MCP client drive it:
    python mcp_server\\00_raw_client.py
"""
import json
import sys

# The tool menu. Exactly the same idea as the TOOLS list we hand-wrote in
# 06_two_tools_raw.py for Anthropic: a name, a description, a JSON Schema of
# the arguments. MCP calls it "inputSchema"; Anthropic called it "input_schema".
TOOLS = [
    {
        "name": "add",
        "description": "Add two numbers and return the sum.",
        "inputSchema": {
            "type": "object",
            "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
            "required": ["a", "b"],
        },
    }
]


def log(*a):
    """Print to STDERR. The spec allows stderr for logging, and FORBIDS anything
    on stdout that is not a protocol message. A stray print() would corrupt the stream."""
    print(*a, file=sys.stderr, flush=True)


def handle(msg: dict) -> dict | None:
    """Take one decoded JSON-RPC message, return the reply (or None if no reply is due)."""
    method = msg.get("method")
    mid = msg.get("id")  # a request has an id; a notification has none, so it gets no reply

    if mid is None:
        log(f"   (notification {method}, no reply)")
        return None

    def ok(result):
        # The 2026-07-28 era REQUIRES these three on every result (found by testing, see docs/phase-3.md):
        #   resultType "complete" = the answer is final (vs "input_required", asking the user something)
        #   ttlMs / cacheScope    = how long the client may cache this answer, and for whom
        result = {"resultType": "complete", "ttlMs": 0, "cacheScope": "private", **result}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def err(code, message):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

    # 1. "Who are you and what can you do?" (the 2026-07-28 era replaces `initialize` with this)
    if method == "server/discover":
        return ok({
            "supportedVersions": ["2026-07-28"],
            "capabilities": {"tools": {}},  # we offer tools; no resources, no prompts
            "instructions": "A hand-written demo server with one tool.",
        })

    # 2. "Show me the menu."
    if method == "tools/list":
        return ok({"tools": TOOLS})

    # 3. "Run this one."
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name")
        args = params.get("arguments", {})
        if name != "add":
            return err(-32602, f"unknown tool: {name}")
        total = args["a"] + args["b"]
        # A tool result is a LIST of content blocks, like Anthropic's content blocks.
        return ok({"content": [{"type": "text", "text": str(total)}],
                   "structuredContent": {"result": total}})

    return err(-32601, f"method not found: {method}")


def main():
    log("raw server started, waiting for JSON lines on stdin")
    for line in sys.stdin:              # blocks until a line arrives; ends at EOF (= shutdown)
        # lstrip("﻿") drops a UTF-8 BOM. PowerShell 5.1 prepends one when you pipe a
        # string into a native program, and it would make json.loads fail. A real MCP client
        # never sends it (00_raw_client.py works without this), so it is leniency for humans.
        line = line.lstrip("﻿").strip()
        if not line:
            continue
        log(f"<- {line[:120]}")
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            log(f"   bad JSON: {e}")
            continue
        reply = handle(msg)
        if reply is not None:
            out = json.dumps(reply)     # json.dumps never emits a raw newline, so one message = one line
            log(f"-> {out[:120]}")
            sys.stdout.write(out + "\n")
            sys.stdout.flush()          # without this, the client waits forever for buffered output
    log("stdin closed, exiting")


main()
