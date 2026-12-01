"""Phase 3b: the same agent as 05_tools_agent.py, but the tools arrive over MCP.

The ONLY difference from Phase 2 is where the tools come from:

    05_tools_agent.py:  tools=[list_tasks, get_task, ...]   <- Python objects, same process
    07_mcp_agent.py:    tools=[McpToolset(...)]             <- a separate program, over a pipe

The instruction, the model, the questions and the run loop are unchanged on purpose:
anything that differs in the output is caused by MCP and nothing else.

Run (from the project root, with the Tracker running on :8000):
    python agent\\07_mcp_agent.py                       # runs three built-in questions
    python agent\\07_mcp_agent.py "your own question"   # runs just yours

You do NOT start the MCP server yourself. ADK launches it as a child process.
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

MCP_SERVER = ROOT / "mcp_server" / "tracker_server.py"

# StdioServerParameters = "the recipe for launching the server".
#   command: WHICH program to run. sys.executable is the python.exe running THIS file,
#            so the child inherits the same venv. Hardcoding "python" would be a bug:
#            it would pick whatever python is first on PATH, probably without mcp installed.
#   args:    the arguments. No "--http" here, so tracker_server.py falls through to mcp.run() = stdio.
server_recipe = StdioServerParameters(
    command=sys.executable,
    args=[str(MCP_SERVER)],
)

# StdioConnectionParams wraps the recipe and adds ADK's own timeout.
# The 5.0s default covers starting python + importing ADK's deps; our get_weather call
# can take longer than that on a slow network, so we give it room.
toolset = McpToolset(
    connection_params=StdioConnectionParams(server_params=server_recipe, timeout=30.0),
    # tool_filter: the allow-list. Without it the agent gets EVERY tool the server publishes,
    # today and after someone adds more. Naming them is both a cost control (the tool menu is
    # re-sent on every model call) and a safety control (Phase 6 write tools cannot sneak in).
    tool_filter=["list_tasks", "get_task", "list_habits", "list_habit_entries", "get_weather"],
)

root_agent = Agent(
    model=AnthropicLlm(model=AGENT_MODEL, max_tokens=AGENT_MAX_TOKENS),
    name="root_agent",
    instruction=(
        "You are a task and habit assistant for one user. "
        "You can only READ data: you cannot create, change or delete anything. "
        "Use your tools to answer questions about the user's tasks, habits and the weather. "
        "Answer general-knowledge questions directly, without tools. "
        f"Today's date is {TODAY}. "
        "When you use weather data, say which place you used. "
        "If a tool returns an error or not_found, say so plainly and do not guess."
    ),
    # One toolset object stands in for five functions. ADK calls tools/list on the server
    # at the first run and turns each MCP tool into something the model can see.
    tools=[toolset],
)

QUESTIONS = [
    "What is the capital of France?",
    "How many of my tasks are not done?",
    "Will the weather in Berlin affect my open tasks in the next 3 days?",
]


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
                # Thinking tokens are BILLED as output and count against max_tokens,
                # but they are not in candidates_token_count. Miss them and your
                # cost report is wrong and truncation looks inexplicable.
                tokens_think += getattr(u, "thoughts_token_count", 0) or 0
            if str(getattr(ev, "finish_reason", "")).endswith("MAX_TOKENS"):
                truncated = True
            for p in (ev.content.parts if ev.content and ev.content.parts else []):
                if p.function_call:
                    print(f"   -> call   {p.function_call.name}({dict(p.function_call.args or {})})")
                elif p.function_response:
                    # Phase 2 printed response["status"]. An MCP result is a LIST of content
                    # blocks, not our dict, so "status" is not at the top level any more.
                    # We print a short preview instead: seeing the real shape IS the lesson.
                    preview = " ".join(str(p.function_response.response).split())[:110]
                    print(f"   <- result {p.function_response.name}: {preview}")
                elif p.text and ev.is_final_response():
                    print("   ANSWER:", p.text.strip())
    except LlmCallsLimitExceededError:
        print(f"   STOPPED: more than {AGENT_MAX_LLM_CALLS} model calls for one question.")
    if truncated:
        print(f"   !! answer CUT OFF: hit max_tokens ({AGENT_MAX_TOKENS}). Thinking + answer must fit.")
    print(f"   [model calls={model_calls}  tokens in={tokens_in} "
          f"out={tokens_out} thinking={tokens_think} billed_out={tokens_out + tokens_think}]")


async def main() -> None:
    svc = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name="tracker", session_service=svc)
    try:
        for n, q in enumerate(sys.argv[1:] or QUESTIONS, start=1):
            await ask(svc, runner, n, q)
    finally:
        # Required outside `adk web`: this closes the pipes and ends the child process.
        # Without it the server keeps running after we exit - a leaked process every run.
        await toolset.close()


# The guard matters: without it, `import 07_mcp_agent` from the eval runner would
# RUN the three demo questions. With it, the file is both a script and a module.
if __name__ == "__main__":
    asyncio.run(main())
