# Phase 2 - Multiple tools, weather, JWT (ADK only, read-only)

## Summary
- `tools/tracker.py`: four read-only Tracker tools (`list_tasks`, `get_task`, `list_habits`, `list_habit_entries`) behind one `_get` helper: cached JWT, one retry on 401, errors returned as dicts, `owner_id` dropped.
- `tools/weather.py`: one `get_weather(city, days, country_code)` tool hiding two Open-Meteo calls (geocode, forecast); in-memory geocode cache; three outcomes (match / ambiguous / not_found); compact result with `source` attribution.
- `agent/05_tools_agent.py`: all five tools in one ADK `Agent` (Haiku 5.5). `scripts/setup_test_data.py` seeds the test account through the API only.
- `agent/06_two_tools_raw.py`: one-off raw-SDK experiment (kept, not extended: from here on ADK only).

## Diagram
Layered map (private page): https://claude.ai/artifact/RGmd9msxR5BZEqsRsSn5aT

```mermaid
flowchart LR
  Q([Question]):::human --> R[ADK Runner loop]
  R --> M[Haiku 5.5]:::llm
  M -- tool requests --> R
  R --> T1[tracker tools GET only]:::tool
  R --> T2[get_weather]:::tool
  T1 --> A[(Tracker API, JWT 30 min)]:::ext
  T2 --> W[(Open-Meteo)]:::ext
  R <--> S[(Session)]:::state
  classDef llm fill:#cfe8ff,stroke:#1f6feb;
  classDef tool fill:#d6f5d6,stroke:#2da44e;
  classDef state fill:#fff3bf,stroke:#bf8700;
  classDef human fill:#ffe0e0,stroke:#cf222e;
  classDef ext fill:#eadcff,stroke:#8250df;
```

## Decisions
| Decision | Rejected | Why |
|---|---|---|
| Read-only tools only | Include update/delete now | No guardrails until Phase 6. Approved by Reza. |
| Framework-free `tools/` | Tools inside the agent file | Testable with no model; reused by ADK now and MCP in Phase 3. |
| One `get_weather(city)` | geocode + forecast as two tools; model-supplied coordinates | Fewer tokens and failure points; the model could invent coordinates. |
| Best match + resolved place + 2 alternatives | Always ask "which one?" | Less annoying; the model still discloses ambiguity (verified with Springfield). |
| Token kept until 401, then re-login once | Track the 30-minute expiry by clock | Simpler, cannot drift. |
| Tools return error dicts | Raise | A raise crashes the ADK run (Phase 1). |
| Today's date in the instruction | Let the model guess | The model has no clock. |

## Verified live
- Tool choice: 0 tools (France), 1 tool (tasks), 2 tools in ONE turn (tasks + weather).
- Tool menu tax: 5 tools + instruction = about 1,220 input tokens on a call that uses no tool (Phase 1, one tool: about 430).
- Tracker unreachable: model retried once on its own (3 model calls, about 3,900 tokens in), then said so honestly; no invented count.
- Unknown city: `not_found`, answered cleanly. Ambiguous city (Springfield): used Missouri, named it, offered Illinois and Massachusetts.
- Raw SDK: answering only one of two `tool_use` blocks gives HTTP 400 ("tool_use ids were found without tool_result blocks immediately after"). Resolves Phase 1 open question 1.
- Open-Meteo: spec file exists on GitHub (`openapi/forecast.yml`), none on the API host; geocoding has no spec file. Docs page said `timezone` is required with `daily`; live call without it returned 200 (GMT).
- Tracker's own OpenAPI spec has empty response schemas; token lifetime 30 minutes; 401 on bad token, 404 on missing id.

## Cost (cached Haiku 5.5 rates, confirm on the live pricing page)
About $0.0001-$0.0005 per question. The whole 3-question demo was about $0.001.

**Correction (Phase 4):** these figures are UNDER-stated. They counted only `candidates_token_count` and missed `thoughts_token_count` - thinking tokens, which are billed as output. Measured on one call: 391 thinking vs 109 visible, so real output was about 3.5x what was reported. See `docs/pattern-cheatsheet.md`.

## Open questions / carried forward
1. The model, not our code, decides to retry a failing tool. Cap the loop in Phase 4 (`max_llm_calls`, default 500).
2. Tool-menu tax grows with every tool. Revisit with `tool_filter` (Phase 3 MCP / Phase 6).
3. The model guessed `country_code="DE"` for Berlin. Fine here, wrong for "Berlin, New Hampshire". Evals in Phase 4/11.
4. Optional: add `response_model` to the Tracker endpoints so its spec documents responses (separate repo).
5. `list_tasks` has no `skip` (paging). Add if a test user ever has more tasks than `limit`.
6. Terminal shows garbled `°` and `–` on Windows; cosmetic (`set PYTHONUTF8=1`).
