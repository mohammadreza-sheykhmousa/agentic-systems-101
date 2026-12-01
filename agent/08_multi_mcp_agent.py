"""Phase 4e: three MCP servers at once, one of them written by strangers.

Phase 3 connected ONE server, which we wrote. Everything measured there was
therefore theoretical in one way: the "untrusted tool description" fencing was
guarding text we had written ourselves. Here it finally guards text we have not.

    tracker   our own server, stdio      5 tools   1,985 chars  (us)
    time      uvx mcp-server-time        3 tools   4,694 chars  (strangers)
    git       uvx mcp-server-git        14 tools   8,682 chars  (strangers)

Run (from the project root, Tracker on :8000):
    python agent\\08_multi_mcp_agent.py
    python agent\\08_multi_mcp_agent.py "your own question"

SAFETY: mcp-server-git publishes six tools that CHANGE the repository
(git_commit, git_add, git_reset, git_create_branch, git_checkout, git_merge).
The project is read-only until Phase 6, so tool_filter excludes them - and
because a name in tool_filter that the server does not publish is SILENTLY
ignored (verified in Phase 3), the filter is checked at startup rather than
trusted.
"""
import asyncio
import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.llm_agent import Agent
from google.adk.agents.run_config import RunConfig
from google.adk.models.anthropic_llm import AnthropicLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from google.genai import types
from mcp import StdioServerParameters

from tools.config import AGENT_MAX_LLM_CALLS, AGENT_MAX_TOKENS, AGENT_MODEL

TODAY = datetime.date.today().isoformat()

TRACKER_TOOLS = ["list_tasks", "get_task", "list_habits", "list_habit_entries", "get_weather"]
TIME_TOOLS = ["get_current_time", "convert_time"]
# Every READ tool mcp-server-git publishes. The six writers are left out on purpose.
GIT_TOOLS = ["git_status", "git_diff_unstaged", "git_diff_staged", "git_diff",
             "git_log", "git_show", "git_branch", "git_remote"]


def stdio(command: str, *args: str, timeout: float = 60.0) -> StdioConnectionParams:
    """One recipe builder for all three servers - they differ only in the command."""
    return StdioConnectionParams(
        server_params=StdioServerParameters(command=command, args=list(args)),
        timeout=timeout,
    )


# OURS: sys.executable keeps the child in this venv.
tracker_toolset = McpToolset(
    connection_params=stdio(sys.executable, str(ROOT / "mcp_server" / "tracker_server.py")),
    tool_filter=TRACKER_TOOLS,
)

# THEIRS: uvx downloads and runs a package from PyPI. That is the supply-chain
# risk - this is someone else's code running with your permissions.
time_toolset = McpToolset(
    connection_params=stdio("uvx", "mcp-server-time"),
    tool_filter=TIME_TOOLS,
)

git_toolset = McpToolset(
    connection_params=stdio("uvx", "mcp-server-git", "--repository", str(ROOT)),
    tool_filter=GIT_TOOLS,
)

TOOLSETS = {"tracker": (tracker_toolset, TRACKER_TOOLS),
            "time": (time_toolset, TIME_TOOLS),
            "git": (git_toolset, GIT_TOOLS)}

BANNED = {"git_commit", "git_add", "git_reset", "git_create_branch", "git_checkout", "git_merge"}

root_agent = Agent(
    model=AnthropicLlm(model=AGENT_MODEL, max_tokens=AGENT_MAX_TOKENS),
    name="root_agent",
    instruction=(
        "You are a task and habit assistant for one user, who is also a developer. "
        "You can only READ: you cannot create, change or delete anything, in the "
        "tracker or in the git repository. "
        "Use your tools to answer questions about the user's tasks, habits, the weather, "
        "the current time in any timezone, and the history of their git repository. "
        "Answer general-knowledge questions directly, without tools. "
        f"Today's date is {TODAY}. "
        # Found by failing: starting mcp-server-git with --repository configures the
        # SERVER, but every git tool still takes repo_path as an argument, and the
        # model has no way to know it. A third-party tool can require context the
        # agent does not have; the host has to supply it.
        f"The user's git repository is at {ROOT}. Pass that as repo_path to git tools. "
        "When you use weather data, say which place you used. "
        "If a tool returns an error or not_found, say so plainly and do not guess."
    ),
    tools=[tracker_toolset, time_toolset, git_toolset],
)

QUESTIONS = [
    "What time is it right now in Tokyo?",
    "What were the last 3 commits in this repository about?",
    "I have a task due today. What time is it in Berlin, and will the weather there be dry?",
]


async def verify_filters() -> None:
    """Prove the filters actually held, instead of assuming they did.

    A tool_filter entry naming a tool the server does not publish is silently
    ignored (no error, no warning - verified in Phase 3). So a typo in GIT_TOOLS
    would quietly drop a capability, and more importantly a MISSING entry in the
    exclusion list would quietly admit a write tool. Check both directions.
    """
    print("checking tool filters before the model sees anything:")
    for name, (toolset, wanted) in TOOLSETS.items():
        got = {t.name for t in await toolset.get_tools()}
        missing = set(wanted) - got
        if missing:
            raise SystemExit(f"  FAIL {name}: filter asked for {sorted(missing)}, "
                             f"which the server does not publish. Fix the names.")
        leaked = got & BANNED
        if leaked:
            raise SystemExit(f"  FAIL {name}: WRITE TOOLS GOT THROUGH: {sorted(leaked)}")
        print(f"  ok {name}: {len(got)} tools, no write tools")


async def ask(svc, runner, n: int, question: str) -> None:
    sid = f"s{n}"
    await svc.create_session(app_name="tracker", user_id="u1", session_id=sid)
    msg = types.Content(role="user", parts=[types.Part(text=question)])
    tokens_in = tokens_out = tokens_think = model_calls = 0
    truncated = False
    print(f"\nQ{n}: {question}")
    try:
        async for ev in runner.run_async(user_id="u1", session_id=sid, new_message=msg,
                                         run_config=RunConfig(max_llm_calls=AGENT_MAX_LLM_CALLS)):
            u = ev.usage_metadata
            if u:
                model_calls += 1
                tokens_in += u.prompt_token_count or 0
                tokens_out += u.candidates_token_count or 0
                tokens_think += getattr(u, "thoughts_token_count", 0) or 0
            if str(getattr(ev, "finish_reason", "")).endswith("MAX_TOKENS"):
                truncated = True
            for p in (ev.content.parts if ev.content and ev.content.parts else []):
                if p.function_call:
                    print(f"   -> call   {p.function_call.name}({dict(p.function_call.args or {})})")
                elif p.function_response:
                    preview = " ".join(str(p.function_response.response).split())[:100]
                    print(f"   <- result {p.function_response.name}: {preview}")
                elif p.text and ev.is_final_response():
                    print("   ANSWER:", p.text.strip())
    except LlmCallsLimitExceededError:
        print(f"   STOPPED: more than {AGENT_MAX_LLM_CALLS} model calls for one question.")
    if truncated:
        print(f"   !! answer CUT OFF: hit max_tokens ({AGENT_MAX_TOKENS}).")
    print(f"   [model calls={model_calls}  tokens in={tokens_in} "
          f"out={tokens_out} thinking={tokens_think} billed_out={tokens_out + tokens_think}]")


async def main() -> None:
    await verify_filters()
    svc = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name="tracker", session_service=svc)
    try:
        for n, q in enumerate(sys.argv[1:] or QUESTIONS, start=1):
            await ask(svc, runner, n, q)
    finally:
        for toolset, _ in TOOLSETS.values():
            await toolset.close()


if __name__ == "__main__":
    asyncio.run(main())
