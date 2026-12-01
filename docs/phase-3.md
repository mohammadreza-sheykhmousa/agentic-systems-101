# Phase 3 - MCP (Model Context Protocol)

## Summary
- `mcp_server/00_raw_server.py`: an MCP server written **by hand**, standard library only - JSON-RPC 2.0 lines in on stdin, lines out on stdout. Proves there is no magic (same teaching order as Phase 1: raw loop, then framework).
- `mcp_server/00_raw_client.py`: drives that hand-written server with the **official** MCP client. Interoperability proven, no model, $0.
- `mcp_server/tracker_server.py`: the real deliverable. Publishes the five Phase 2 tools over MCP. **Wraps, does not copy** - `tools/` stays the single source of truth.
- `mcp_server/01_tracker_client.py`: model-free test client (the Phase 2a habit: prove tools work before paying for a model).
- `mcp_server/02_probe_toolset.py`: asks ADK's `McpToolset` what it got, without running the model - every MCP-layer failure shows up here for free.
- `agent/07_mcp_agent.py`: the Phase 2 agent with one line changed - `tools=[McpToolset(...)]` instead of five Python functions.

## The three roles, in this project
| Role | What it does | File here |
|---|---|---|
| Host | the app the user runs; owns the model and the decisions | `agent/07_mcp_agent.py` (also `01_tracker_client.py`, which is a host with **no model**) |
| Client | one connection to one server; speaks JSON-RPC only | created inside `McpToolset`; explicit as `Client(params)` in the test clients |
| Server | a separate program publishing tools; no model, no choices | `mcp_server/tracker_server.py` |

`tracker_server.py` is a server **and** a client: to ADK it serves tools; to the FastAPI Tracker it is an HTTP client with a JWT. "Client" is a role in a relationship, not a property of a file.

## Transports
| | stdio | Streamable HTTP |
|---|---|---|
| Who starts the server | the client, as a child process | you, separately |
| Addressed by | nothing - it is your child | a URL (`/mcp`) |
| Clients at once | one (its parent) | many |
| Reachable remotely | no | yes - needs auth |
| Use | local dev, desktop hosts | production, sharing |

Same JSON messages either way; only the delivery channel differs. Verified: `tracker_server.py --http` runs **uvicorn** (the same program that serves the Tracker) on `127.0.0.1:8765`; `GET /` -> 404 (no page exists), `GET /mcp` from a browser -> 400 (right path, wrong language), a real client at `Client("http://127.0.0.1:8765/mcp")` -> all 5 tools and real data.

## Decisions
| Decision | Rejected | Why |
|---|---|---|
| Hand-written server before the SDK | SDK only | Same reason as Phase 1's raw loop: see the mechanism first. Cost $0. |
| `tracker_server.py` imports `tools/` | Reimplement tools in the server | One source of truth; the Phase 2 error-dict design carries over unchanged. |
| Always set `tool_filter` | Publish everything | Cost (the menu ships on every model call) **and** safety (Phase 6 write tools cannot leak in). |
| `command=sys.executable` | `command="python"` | `"python"` picks whatever is first on PATH, probably without `mcp` installed. |
| `StdioConnectionParams(timeout=30.0)` | the 5.0s default | The default covers process launch, not a slow network call like `get_weather`. |
| `await toolset.close()` in a `finally` | let it exit | Required outside `adk web`; otherwise a leaked child process per run. |

## Verified live
- **Identical behaviour, ~40% more input tokens.** Same questions, same model, same tool choices, same parallel pair in Q3:

  | | Phase 2 (`05`) | Phase 3b (`07`) |
  |---|---|---|
  | Q1 (no tool used) | 1222 in | 1720 in (+41%) |
  | Q2 | 2 calls, 2683 in | 2 calls, 3765 in (+40%) |
  | Q3 | 2 calls, 3199 in | 2 calls, 4293 in (+34%) |

- **Root cause of the +40% (found by dumping the real request, $0):** ADK treats MCP tool descriptions as **untrusted input**.
  1. It appends a paragraph to the system instruction (471 -> 802 chars) telling the model that text between `<<<BEGIN_UNTRUSTED_TOOL_DESCRIPTION>>>` and `<<<END_UNTRUSTED_TOOL_DESCRIPTION>>>` is data, never instructions.
  2. It wraps every MCP tool description in those markers (tool JSON 1890 -> 2425 chars).

  The JSON **schemas** themselves are near-identical between the two paths, so the cost is the fencing, not verbosity. This is a prompt-injection defence: in Phase 2 we wrote the docstrings; in Phase 3 they arrive from another program. Those marker strings tokenize badly (all-caps, underscores, brackets), which is why +866 chars costs more than ~250 tokens.
- **Phase 4d resolved the cost question: MCP changes price, not behaviour.** Both agents scored 6/6 on `evals/cases.yaml`, used 12 model calls, and chose the same tools in every case. Input tokens: 15,795 direct vs 22,323 over MCP (+41%).
- **The surcharge is per MODEL CALL, not per question** (~500 tokens each: fencing + the security paragraph, re-sent every call). Deltas divided by that case's model calls: 498, 541, 522, 502, 500 - and 633 for the one case holding two tool results, because MCP results arrive as pretty-printed JSON text rather than dicts. So MCP's cost scales with how much the agent PLANS. Phase 7 (fewer model calls) cuts this tax too.
- Output tokens went the other way (1,575 direct vs 1,434 MCP). One run each, so this is noise, not a finding - the reason Phase 11c adds repeated runs with variance.
- MCP returns tools **alphabetically**; the Phase 2 list kept our order.
- A tool result over MCP is a **list of content blocks**, not our dict: `{'content': [{'type':'text','text':'{\n "status": "success", ...'}]}`. Our dict survives as pretty-printed *text*, indentation included.
- `structured_content` stays empty: a bare `-> dict` annotation is too vague for the SDK to build an `outputSchema`.
- A docstring assigned **after** the function (`get_weather.__doc__ = f"..."`) is read correctly by both ADK and the MCP SDK - the config-driven "1 to 7 (default 3)" arrives intact.
- `tool_filter` containing a name the server does not publish is **silently ignored** - no error, no warning. Asking for 3 tools with one typo returned 2.
- The 2026-07-28 era requires `resultType`, `ttlMs` and `cacheScope` on every result (discovered by failing pydantic validation), and replaces `initialize` with `server/discover`.
- `get_task(999999)` -> `is_error=False`, `{"status":"not_found"}`. The Phase 2 decision that "not found" is a normal answer survives the protocol boundary.
- An intermittent `get_weather` failure was traced to `httpx.ConnectTimeout: _ssl.c:1063: The handshake operation timed out` against `api.open-meteo.com`, reproducible with `curl` outside MCP (`connect=0.034s total=19.3s`, exit 35) while `geocoding-api.open-meteo.com` worked. Not our code. The error-dict design meant the server did not crash and the other four tools kept working.

## Cost
Phase 3a and the whole root-cause investigation cost **$0** (no model). Phase 3b was two runs of three questions, comparable to a Phase 2 run (~$0.001 each), plus the ~40% MCP surcharge on input tokens.

## Production notes
- **[Inference] The 40% is the price of MCP's openness.** Any tool you did not write is attacker-controlled text landing in your prompt. The fencing is cheap insurance; with several third-party servers it is the first thing to check is present. It is a mitigation, not a guarantee - never let a tool description grant real authority.
- **[Inference] A silently-ignored `tool_filter` typo is a production hazard.** The agent starts, looks healthy, and is quietly missing a capability. Assert the returned tool count at startup.
- **[Source: ADK docs]** Define `McpToolset` synchronously in `agent.py` for production; direct MCP has "high context bloat"; always set `tool_filter`; call `await toolset.close()` in non-`adk web` runners.
- **[Inference] Over HTTP the port is an attack surface.** It needs authentication (`auth_scheme` / `auth_credential`) before it is exposed. The real prize is that the server alone holds `TRACKER_PASSWORD` - compromise the agent and the credentials are not in it. That is Phase 3d, deferred.

## Open questions / carried forward
1. **Phase 3c (break-it experiments) and 3d (HTTP with the secret held only by the server) were deferred** at Reza's request - see `plan-changelog.md`. `02_probe_toolset.py` is in place with the knobs documented, so 3c can be run at any time for $0.
2. Our per-run token accounting is suspect: Q3 answers truncate mid-sentence in **both** agents (so MCP is not the cause; `AGENT_MAX_TOKENS=500` is the suspect) while the reported totals (380 and 270) never reach the cap. Resolve before Phase 11 (observability), where these numbers become the product.
3. The tool-menu tax now includes the untrusted-description fencing. It grows per tool, twice over.
4. Carried from Phase 2: the model guesses `country_code`; `list_tasks` has no `skip`; tool confirmation vs `DatabaseSessionService` (Phases 5/6); optional `response_model` on the Tracker endpoints.
5. `requirements-adk2.txt` was UTF-16 (a PowerShell `pip freeze` artifact) and predated the MCP install; regenerated as UTF-8 in this phase.
