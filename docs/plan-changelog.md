# Plan changelog

Every deviation from the original roadmap, with the reason and who approved it.

## 2026-11-24 - Frameworks enter in Phase 1; both LangChain/LangGraph and ADK

**What changed (approved by Reza in this session):**
- Stack: Claude Haiku is still the model, but it is now called *through the frameworks* as well as through the raw Anthropic SDK. The raw SDK is kept only as the Phase 1 "see the mechanism" step.
- Frameworks: build the same agent in **both LangChain/LangGraph and Google ADK**, side by side, instead of LangGraph only at Phase 6.
- Phase 1 therefore has three parts: 1a raw loop, 1b LangChain `create_agent`, 1c ADK `Agent`.

**Why:** Reza is already familiar with these frameworks and wants to compare them directly.

**Consequences (cost / scope):**
- Roughly doubles the build work per phase. Mitigation: all Tracker/weather tool functions live in one framework-free module (`tools/`), and each implementation only does the wiring.
- LLM cost is unchanged per run, but every comparison run happens twice.
- LangGraph's explicit graph (nodes, edges, human-in-the-loop) is still taught at Phase 6; ADK's graph/workflow agents are compared there.

**Verified live (2026-11-24, Python 3.14.4, pip dry-run):** `langchain 1.5.2`, `langchain-anthropic 1.7.12`, `langgraph 1.2.24`, `google-adk 2.15.0` (with `[extensions]`), `anthropic 2.13.0`, `httpx 0.28.1` resolve together with no conflicts.

**Pending Reza's OK (not yet applied):** whether Phases 2-5 are built in *both* frameworks every time, or in LangChain first with ADK as a comparison at checkpoints.

## 2026-11-24 (later) - ADK only for now; MCP promoted to a core phase

**What changed (requested by Reza):**
- Framework scope: **Google ADK only** for now. This supersedes the "both side by side" entry above. LangChain/LangGraph is *deferred*, not cancelled; we may revisit it as a comparison later.
- The original "LangGraph at Phase 6" phase becomes **"ADK graph workflows"** (explicit control flow in ADK 2.x).
- MCP moves from "optional, after Phase 6" to a **core phase (new Phase 3)**: the Tracker tools are exposed by our own MCP server and the ADK agent consumes them.
- Phases renumbered 1-12 (was 1-11). Old -> new: 1->1, 2->2, (new MCP)->3, 3->4, 4->5, 5->6, 6->7, 7->8, 8->9, 9->10, 10->11, 11->12.
- Phase 1 keeps the raw-SDK loop (Claude) as step 1a, then rebuilds it in ADK (1b).

**Why:** Reza is familiar with ADK and wants MCP in the layout.

**Cost/scope/security notes:** scope is smaller than "both frameworks". MCP adds a second process and an auth boundary (security posture changes; handled in Phase 6). Spend-cap suggestion stays $5; Phase 11 (evals) may need it raised, to be decided then.

**Open risks found while checking docs (2026-11-24):**
1. ADK's tool-confirmation page says it is not supported with `DatabaseSessionService` - this collides with persistent sessions (Phase 5) vs human approval (Phase 6).
2. Python MCP SDK 2.x docs use `MCPServer` (from `mcp.server`), not `FastMCP`; verify on install.
3. `AnthropicLlm` + `claude-haiku-5-5` is not shown in ADK docs (they use `claude-sonnet-4-6`); verify live in Phase 1b.
4. Several ADK memory/deploy features are Google Cloud (Vertex) - we stay local and flag when a feature needs GCP.

## 2026-11-24 (later still) - ADK 1.x and 2.x both allowed, per phase

**What changed (requested by Reza):** use ADK 1.x or ADK 2.x as each phase requires; neither is forbidden.

**Verified live (pip dry-run, Python 3.14.4):**
- `google-adk[extensions,mcp]<2`  -> `google-adk 1.39.1`, `mcp 1.30.0`, `anthropic 2.13.0`
- `google-adk[extensions,mcp]>=2` -> `google-adk 2.15.0`, `mcp 2.3.0`,  `anthropic 2.13.0`
- Both resolve, but they pull **different major versions of the `mcp` SDK**, so they cannot share one environment.

**Decisions / rules:**
1. Two virtual environments: `.venv-adk1` (ADK 1.x) and `.venv-adk2` (ADK 2.x), each with its own pinned `requirements-adk1.txt` / `requirements-adk2.txt`.
2. Default is **ADK 2.15.0** (current; graph workflows in Phase 7 are ADK 2.0+). Use 1.x only where a phase needs it, and record the reason in that phase's doc.
3. Framework-free code (`tools/`, the raw-SDK loop) must not import ADK, so it runs under either environment.
4. MCP server code is written against the `mcp` SDK of the environment it runs in (`mcp 2.x` uses `MCPServer`; `mcp 1.x` API differs). The server and the agent may run in different environments, since they talk over a protocol; Phase 3 demonstrates this.
5. Existing `.venv` (raw SDK only) stays for Phase 1a.

## 2026-11-26 - Phase 1b verification results (no scope change)

- Risk #3 resolved: `AnthropicLlm(model="claude-haiku-5-5", max_tokens=1024)` works in `google-adk 2.15.0` against the Tracker with a function tool. No temperature/sampling 400 was triggered by ADK's defaults.
- Version drift between two runs on the same day: `anthropic` 2.13.0 -> 2.14.0, `httpx` 0.28.1 -> 0.29.0. Reason to pin with `pip freeze` into `requirements-adk2.txt`.
- ADK adds ~49-76 input tokens per call versus the raw loop (430 vs 381 at step 1; 612 vs 536 at step 2). [Inference] its own agent/instruction text.
- `InMemorySessionService.create_session` is async.
- Plan tweak (within-phase, no approval needed): in 1b the tool stays inside the agent file; the shared framework-free `tools/` module is introduced at the start of Phase 2.

## 2026-11-27 - Phase 2 scope decision: read-only tools (approved by Reza)

- Phase 2 tools are **read-only**: Tracker `GET` endpoints plus Open-Meteo weather. The agent *suggests* rescheduling but cannot change data.
- Write tools (create/update/delete) move to Phase 6 (Guardrails), behind confirmation. Reason: no guardrails exist yet; security posture unchanged from Phase 1.
- Verified live against the Tracker (test user): token lifetime 30 minutes, no refresh token; bad token -> 401 `{"detail":"Invalid or expired token"}`; missing task -> 404; `/tasks` items have keys `done, due_date, owner_id, title, id`; the Tracker's OpenAPI spec declares **empty response schemas** (`{}`), so response shapes are only discoverable by a live call.
- Open-Meteo geocoding: a name with no match returns HTTP 200 with no `results` key (not an error). Forecast spec says only `latitude`/`longitude` are required; the docs page claims `timezone` is required with `daily`, but a live call without it returned 200 (GMT).
- Setup note: the test user has 0 habits, so habit tools need seed data (to be added through the Tracker's own `/docs` page, not by the agent).

## 2026-11-30 - Phase 3c and 3d deferred

**What changed (requested by Reza):** Phase 3 closes after 3a (MCP server) and 3b (ADK agent over MCP). The planned **3c** (break-it experiments: stdout pollution, missing server, bad command, `tool_filter` typo, a tool that raises) and **3d** (the same server over Streamable HTTP with `TRACKER_PASSWORD` held only by the server) are **deferred, not cancelled**.

**Why:** Reza asked to move to the next phase.

**Consequences:**
- `mcp_server/02_probe_toolset.py` is committed with the break-it knobs documented in place, so 3c can be run later at $0 with no model.
- The security prize of 3d - the agent holding only a URL while the server alone holds the Tracker credentials - is **not yet demonstrated**. It should be folded into Phase 6 (guardrails) or Phase 12 (deployment), whichever comes first. Until then the agent process can still read `.env`.
- One `tool_filter` finding from 3c arrived early and is recorded in `docs/phase-3.md`: a misspelled tool name is silently ignored.

**Cost/security posture:** unchanged. Still read-only, still local, still one dedicated test user.

## 2026-11-30 (later) - Second host added; consuming an EXTERNAL MCP server added to Phase 4

**What changed (requested by Reza):**
1. **Claude Code added as a second host** for `mcp_server/tracker_server.py`, stdio, `local` scope (`claude mcp add tracker ...`, verified `Connected`). No code changed - the same file now serves two hosts. This is the demonstration Phase 3 was missing: MCP's payoff is reuse across hosts, not a cheaper single agent.
2. **Phase 4 gains a step: consume a THIRD-PARTY MCP server** (previously only vaguely "3d"). This is where Phase 3's findings become real rather than theoretical:
   - the `<<<BEGIN_UNTRUSTED_TOOL_DESCRIPTION>>>` fencing starts guarding text we did not write;
   - two servers can publish the same tool name -> `tool_name_prefix`;
   - "high context bloat" [Source: ADK docs] becomes a measured number against the eval suite.
   Placed in Phase 4 deliberately, so the eval suite exists to measure the damage before we add the risk.

**Security posture (changed, accepted by Reza):** Claude Code sessions in this project can now read the test user's tasks and habits through the MCP server. Read-only, local, dedicated test user, no write tools until Phase 6. Removable with `claude mcp remove tracker`.

**Security posture (NOT changed, pending decision):** adding **ChatGPT** as a host. Verified requirement: ChatGPT does not support stdio and needs a public **HTTPS** Streamable-HTTP endpoint plus **OAuth** (API keys cannot be typed in). That means putting the Tracker on the public internet - it crosses the "deployment only in the last phase" rule and the data-privacy rule. Options put to Reza: (A) skip, (B) short unauthenticated tunnel with throwaway data, (C) do it properly as its own phase after Phase 6. Recommendation: A now, C later. **Reza chose A on 2026-11-30: skip ChatGPT for now, revisit properly after Phase 6.** No tunnel or public exposure has been set up.

**Third-party server caveat to honour when Phase 4 reaches it:** installing one usually means running someone else's code (`npx <package>`) with Reza's permissions - a real supply-chain risk. Pick a reference server from the MCP project itself, read what it does first, keep it read-only.
