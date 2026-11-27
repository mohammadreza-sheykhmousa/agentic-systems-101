# Phase 1 - Foundations (raw loop, then the same agent in ADK)

## Summary
- **1a (raw Anthropic SDK, `.venv`)**: `01_baseline.py` (no tools: the model cannot see the task list), `02_one_tool.py` (one tool call by hand), `03_loop.py` (the bare loop with `MAX_STEPS`).
- **1b (Google ADK 2.15.0, `.venv-adk2`)**: `04_adk_agent.py` - the same agent as `Agent(model=AnthropicLlm("claude-haiku-5-5"), tools=[list_tasks])`, run by `Runner` + `InMemorySessionService`.
- Core idea: agent = model + tools + loop. The model only *asks* (`tool_use` / `function_call`); code runs the tool and returns a result; the whole transcript is resent each call, so cost grows per step.

## Diagram
```mermaid
flowchart LR
  U([You: question]):::human --> R[Runner = the loop]
  R --> M[Claude Haiku 5.5]:::llm
  M -- tool request --> R
  R --> T[list_tasks function]:::tool
  T --> X[(Tracker API :8000)]:::ext
  R <--> S[(Session = transcript)]:::state
  R --> A([Final answer]):::human
  classDef llm fill:#cfe8ff,stroke:#1f6feb;
  classDef tool fill:#d6f5d6,stroke:#2da44e;
  classDef state fill:#fff3bf,stroke:#bf8700;
  classDef human fill:#ffe0e0,stroke:#cf222e;
  classDef ext fill:#eadcff,stroke:#8250df;
```

## Decisions
| Decision | Alternative rejected | Why |
|---|---|---|
| Raw loop first (1a), then ADK (1b) | ADK straight away | See what the Runner hides before trusting it. |
| Claude Haiku 5.5 through ADK `AnthropicLlm` | Gemini; direct platform only | Reza's choice; verified live. |
| Dedicated test user, key in `.env` | Real account | Agent never touches real data. |
| `output_config={"effort": "low"}` in raw calls | Default (`medium`) | Thinking bills as output; cheaper. |
| Tools return `{"status": ...}` dicts | Raising exceptions | A raised error crashes the run; a returned error lets the model react. |

## Observed (live)
- ADK adds ~50-75 input tokens per call vs raw (430 vs 381, 612 vs 536).
- Cost per run is about $0.0001-0.0002 (cached Haiku 5.5 rates; confirm on the live pricing page).
- Unknown `tool_use_id` -> HTTP 400 `BadRequestError`, deterministic, retry is pointless.
- ADK default `RunConfig.max_llm_calls` = 500 (overridable with `ADK_MAX_LLM_CALLS`).
- A tool that **raises** crashes the ADK run (final event has `content=None`); a tool that **returns** an error dict lets the model retry (it retried once) and explain. The model misdiagnosed a 404 as "service not running" - models over-interpret errors.

## Open questions / carried forward
1. Tool with no `tool_result` -> 400? Expected, not yet tested live (Phase 2, two tools in one turn).
2. 500 default call cap is too loose; set a real cap in Phase 4.
3. `require_confirmation` vs `DatabaseSessionService` (Phases 5/6).
4. Confirm Haiku 5.5 prices on the live pricing page before the spend cap is fixed (suggested $5/month).
5. Tool errors should carry a hint (`http_status`, meaning) to reduce misdiagnosis.
