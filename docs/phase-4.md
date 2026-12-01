# Phase 4 - Multi-step planning and evals

## Summary
- `agent/08_multi_mcp_agent.py`: three MCP servers at once - ours plus two written by strangers (`mcp-server-time`, `mcp-server-git`), with the six git write tools excluded and the exclusion **checked at startup**.
- `evals/cases.yaml`: six cases, each asserting which tools must and must not be called, not only what the answer says.
- `evals/run_evals.py`: runs the suite against any agent (`05`, `07`, `08`) and reports tools used, pass/fail, model calls and billed tokens.
- `agent/05_tools_agent.py`, `agent/07_mcp_agent.py`: token accounting fixed (thinking tokens), `asyncio.run` guarded so the files are importable.
- `tools/config.py`: `AGENT_MAX_TOKENS` raised off 500, which was truncating answers.

## The three laws measured in this phase

**1. A chain of N dependent steps costs N+1 model calls. Parallel steps cost one.**
"Am I on track with my running habit this week?" needs `list_habits` before `list_habit_entries`, because `habit_id=3` exists only in the first tool's output. That is 3 model calls for 2 tool calls. Phase 2's Q3 fired two *independent* tools in a single call. This is why Phase 7 (graph workflows) exists: when the order is already known, stop paying the model to rediscover it.

**2. MCP changes price, not behaviour - and the surcharge is per MODEL CALL.**
Same six cases, same model, same instruction:

| | tools from | model calls | input tokens | result |
|---|---|---|---|---|
| `05` | Python functions | 12 | 15,795 | 6/6 |
| `07` | our MCP server | 12 | 22,323 (+41%) | 6/6 |
| `08` | + time + git | 12 | **67,747 (4.3x)** | 6/6 |

Identical tool choices in every case, all three times. Dividing each case's `05`->`07` delta by its model-call count gives 498, 541, 522, 502, 500 - about **500 tokens per call** - and 633 for the one case holding two tool results, because MCP results arrive as pretty-printed JSON text rather than dicts.

**3. "High context bloat" [Source: ADK docs] is roughly 3,800 tokens per model call for ten extra tools.**
Case 1 ("capital of France", no tool used) went 1,222 -> 1,720 -> **5,534** input tokens across the three agents. The agent still answered all six cases correctly and never reached for an irrelevant tool, so the cost of extra servers is paid in tokens, not in confusion - at this scale.

## Tool-description sizes (measured)
| Server | Tools | JSON |
|---|---|---|
| ours (`tracker_server.py`) | 5 | 1,985 chars |
| `mcp-server-time` | 3 | **4,694 chars** |
| `mcp-server-git` | 14 | 8,682 chars |

Three of their tools cost more than five of ours. **Tool count is a bad proxy for cost; description length is the thing to measure.**

## The thinking-token bug (found here, applies everywhere)
Answers were being cut off mid-sentence while our counter reported far fewer output tokens than the cap. Root cause, found by dumping every non-empty usage field:

| Call | `candidates_token_count` | `thoughts_token_count` | sum | cap |
|---|---|---|---|---|
| 3 | 109 | **391** | **500** | 500, `finish_reason=MAX_TOKENS` |

Thinking tokens are **billed as output** and **count against `max_tokens`**, but are not in `candidates_token_count`. We were under-reporting output by about 60%, and `docs/phase-2.md`'s cost figures were wrong for the same reason (corrected). Both agents now print `out / thinking / billed_out` and warn explicitly on truncation.

## Decisions
| Decision | Rejected | Why |
|---|---|---|
| Assert which tools were called, not only the answer text | string matching alone | An answer that is right *without* calling a tool is a bug: the model guessed. Only `must_call` catches it. |
| No `contains` on the habit case | pin one expected number | "This week" is genuinely ambiguous (0 of 3 by calendar week, 2 of 3 by rolling 7 days). Both answers are correct; asserting one would make the test lie. Deferred to Phase 11a (LLM-as-judge). |
| A `why` field on every case | terse cases | The person who sees this fail in six months needs to know what it protects. Printed on failure. |
| Unit-test the checker with fabricated results | trust 6/6 | A suite that has never failed proves nothing. Verified it catches right-by-luck, wrong-tool, hallucinated and empty answers, for $0. |
| Verify filters at startup | trust `tool_filter` | A `tool_filter` name the server does not publish is silently ignored (Phase 3). Here the filter is the only thing between the agent and `git_commit`. |
| Guard `asyncio.run` with `__main__` | a separate agent module | Importing an agent file would otherwise run its demo questions and bill us. |
| Strip the `mcp__server__` prefix in the runner | per-agent case files | One `cases.yaml` then runs against all three agents, which is what made the comparison possible. |

## Verified live
- 6/6 on all three agents; identical tool choices; 12 model calls each.
- The write-tool guard was tested by deliberately adding `git_commit` to the read-only list: `FAIL git: WRITE TOOLS GOT THROUGH: ['git_commit']`. It is not decoration.
- `mcp-server-git` publishes 14 tools, 6 of which write (`git_commit`, `git_add`, `git_reset`, `git_create_branch`, `git_checkout`, `git_merge`). Filtered to 8 read tools.
- **A third-party tool can require context the agent does not have.** Starting `mcp-server-git` with `--repository` configures the *server*, but every git tool still takes `repo_path` as an argument. The first run failed with "I don't know which repository you mean". Fixed by naming the path in the system instruction, not by changing any tool.
- Experiment A (a stray `print()` to stdout in an MCP stdio server): produced a pydantic `Invalid JSON` traceback **and all five tools still loaded**. The client rejected the junk line and carried on. The spec's MUST NOT is real, but this client was resilient at startup. [Inference] A `print()` inside a tool, mid-response, is the version that could interleave with a real message.
- Output tokens across agents: 1,575 / 1,434 / 1,431. One run each, so the differences are noise - which is the argument for Phase 11c.

## Cost
One suite run: 12 model calls. Input tokens 15,795 (`05`) to 67,747 (`08`) - roughly 1-5 cents per run depending on the agent. Affordable to run on every change today; Phase 11's judge and repeated runs will change that, and the $5/month cap gets revisited there.

## Production notes
- **[Inference] Dump every non-empty usage field once per project before trusting a cost number.** `total_token_count` not equalling `prompt + candidates` is the tell. A dashboard missing thinking tokens understates output spend by multiples, and truncation then looks inexplicable.
- **[Inference] `tool_filter` is a safety control, and it fails open.** Always assert the resulting tool set at startup, in both directions: names you asked for that are missing, and dangerous names that got through.
- **[Inference] `uvx`/`npx` installs are the supply chain.** `uvx mcp-server-git` downloaded and ran 33 packages from PyPI with the user's permissions. We chose reference servers from the MCP project itself, read what they publish before wiring them in, and excluded every write tool.
- **[Inference] Budget third-party servers by description size, not tool count**, and set `tool_filter` on every one. Ten extra tools cost ~3,800 input tokens on *every* model call here.
- **[Inference] Behaviour held at 20 tools, but that is not evidence it holds at 100.** The agent never picked a wrong tool in 18 case-runs. Re-measure when the suite is bigger, which is Phase 11c.

## Open questions / carried forward
1. Phase 11a-d (LLM-as-judge, rubric scoring, comprehensive suite with variance, quality beside cost) - planned in `plan-changelog.md`, deliberately not built here.
2. Each case is run once. The model is non-deterministic, so a case that passes once is not a passing case.
3. The suite asserts against today's test data (4 open tasks, habits Run and Read). Seeding its own data would make it independent.
4. Phase 3c (break-it experiments beyond Experiment A) and 3d (HTTP with the secret held only by the server) are still deferred; 3d should land with Phase 6 or 12.
5. ChatGPT as a host needs public HTTPS plus OAuth - deferred to after Phase 6 by Reza's decision.
6. Carried from Phase 2: the model guesses `country_code`; `list_tasks` has no `skip`; tool confirmation vs `DatabaseSessionService` (Phases 5/6).
