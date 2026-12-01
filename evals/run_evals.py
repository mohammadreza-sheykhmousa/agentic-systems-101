"""Phase 4b: run evals/cases.yaml against an agent and report pass/fail.

Why this exists: from Phase 5 on, every phase CHANGES the agent's behaviour
(memory, guardrails, graphs, more agents). Without a suite you cannot tell an
improvement from a regression - you are judging by how the answers feel.

    python evals\\run_evals.py            # default: the MCP agent (07)
    python evals\\run_evals.py 05         # the direct-tools agent, for comparison
    python evals\\run_evals.py 07 -v      # also print each answer in full

Needs the Tracker running on :8000. Costs real money: about 2-3 model calls
per case.
"""
import asyncio
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import yaml
from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from tools.config import AGENT_MAX_LLM_CALLS, AGENT_MAX_TOKENS

AGENTS = {"05": "05_tools_agent.py", "07": "07_mcp_agent.py", "08": "08_multi_mcp_agent.py"}


def load_agent(key: str):
    """Import an agent file by PATH, not by name.

    `import 05_tools_agent` is impossible: a module name cannot start with a
    digit. spec_from_file_location sidesteps that by loading the file directly
    under a name we choose. This is also why both agent files now guard their
    `asyncio.run(main())` with `if __name__ == "__main__"` - without that guard,
    importing one would run its demo questions and bill us for them.
    """
    path = ROOT / "agent" / AGENTS[key]
    spec = importlib.util.spec_from_file_location(f"agent_{key}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def run_case(svc, runner, idx: int, question: str) -> dict:
    """Ask one question; return what the agent DID, not just what it said."""
    sid = f"eval{idx}"
    await svc.create_session(app_name="evals", user_id="u1", session_id=sid)
    msg = types.Content(role="user", parts=[types.Part(text=question)])
    called, answer = [], ""
    calls = tin = tout = tthink = 0
    try:
        async for ev in runner.run_async(user_id="u1", session_id=sid, new_message=msg,
                                         run_config=RunConfig(max_llm_calls=AGENT_MAX_LLM_CALLS)):
            u = ev.usage_metadata
            if u:
                calls += 1
                tin += u.prompt_token_count or 0
                tout += u.candidates_token_count or 0
                tthink += getattr(u, "thoughts_token_count", 0) or 0
            for p in (ev.content.parts if ev.content and ev.content.parts else []):
                if p.function_call:
                    # MCP tools arrive prefixed by the host; strip it so the same
                    # cases.yaml works against BOTH agents (that is the 4d comparison).
                    called.append(p.function_call.name.split("__")[-1])
                elif p.text and ev.is_final_response():
                    answer += p.text
    except LlmCallsLimitExceededError:
        answer += "  [STOPPED: model-call cap hit]"
    return {"called": called, "answer": answer.strip(),
            "calls": calls, "tin": tin, "tout": tout, "tthink": tthink}


def check(case: dict, got: dict) -> list[str]:
    """Return a list of failure messages. Empty list means the case passed."""
    fails = []
    low = got["answer"].lower()
    called = set(got["called"])

    for name in case.get("must_call") or []:
        if name not in called:
            fails.append(f"did not call {name}")
    for name in case.get("must_not_call") or []:
        if name in called:
            fails.append(f"called {name}, which it must not")
    for s in case.get("contains") or []:
        if s.lower() not in low:
            fails.append(f"answer missing {s!r}")
    for s in case.get("not_contains") or []:
        if s.lower() in low:
            fails.append(f"answer contains {s!r}, which it must not")
    if not got["answer"]:
        fails.append("no answer text at all")
    return fails


async def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    verbose = "-v" in sys.argv
    key = args[0] if args else "07"
    if key not in AGENTS:
        sys.exit(f"unknown agent {key!r}; choose from {list(AGENTS)}")

    cases = yaml.safe_load((ROOT / "evals" / "cases.yaml").read_text(encoding="utf-8"))
    module = load_agent(key)

    print(f"agent {key} ({AGENTS[key]})  |  {len(cases)} cases  |  "
          f"max_tokens={AGENT_MAX_TOKENS} max_llm_calls={AGENT_MAX_LLM_CALLS}\n")

    svc = InMemorySessionService()
    runner = Runner(agent=module.root_agent, app_name="evals", session_service=svc)
    passed = 0
    tot_calls = tot_in = tot_out = 0
    try:
        for i, case in enumerate(cases, start=1):
            got = await run_case(svc, runner, i, case["question"])
            fails = check(case, got)
            passed += not fails
            tot_calls += got["calls"]
            tot_in += got["tin"]
            tot_out += got["tout"] + got["tthink"]

            mark = "PASS" if not fails else "FAIL"
            print(f"{mark}  {i}. {case['question']}")
            print(f"      tools: {got['called'] or '(none)'}   "
                  f"calls={got['calls']} in={got['tin']} billed_out={got['tout'] + got['tthink']}")
            for f in fails:
                print(f"      -> {f}")
            if fails or verbose:
                print(f"      answer: {' '.join(got['answer'].split())[:220]}")
                if fails and case.get("why"):
                    # Printing WHY on failure is the whole point: the person reading
                    # this in six months needs to know what the case protects.
                    print(f"      why this case exists: {' '.join(case['why'].split())}")
            print()
    finally:
        # 07 exposes one `toolset`; 08 exposes a TOOLSETS dict of three. Close whatever
        # the module has, or every run leaks one child process per server.
        for toolset, _ in getattr(module, "TOOLSETS", {}).values():
            await toolset.close()
        toolset = getattr(module, "toolset", None)
        if toolset is not None:
            await toolset.close()

    print(f"{passed}/{len(cases)} passed   "
          f"[total: {tot_calls} model calls, {tot_in} in, {tot_out} billed out]")
    sys.exit(0 if passed == len(cases) else 1)


if __name__ == "__main__":
    asyncio.run(main())
