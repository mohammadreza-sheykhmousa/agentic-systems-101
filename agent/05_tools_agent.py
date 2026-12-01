"""Phase 2b: the five read-only tools wired into one ADK agent.

Run (from the project root, with .venv-adk2 active and the Tracker running):
    python agent\\05_tools_agent.py                       # runs three built-in questions
    python agent\\05_tools_agent.py "your own question"   # runs just yours
"""
import asyncio
import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # lets "import tools" find C:\git\my-agentic\tools

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.llm_agent import Agent
from google.adk.agents.run_config import RunConfig
from google.adk.models.anthropic_llm import AnthropicLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from tools.config import AGENT_MAX_LLM_CALLS, AGENT_MAX_TOKENS, AGENT_MODEL
from tools.tracker import get_task, list_habit_entries, list_habits, list_tasks
from tools.weather import get_weather

TODAY = datetime.date.today().isoformat()  # the model has no clock, so we tell it the date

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
    tools=[list_tasks, get_task, list_habits, list_habit_entries, get_weather],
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
                    status = (p.function_response.response or {}).get("status")
                    print(f"   <- result {p.function_response.name}: {status}")
                elif p.text and ev.is_final_response():
                    print("   ANSWER:", p.text.strip())
    except LlmCallsLimitExceededError:
        # A cost guard, not a safety guard: tools that already ran stay done (matters for Phase 6 write tools).
        print(f"   STOPPED: more than {AGENT_MAX_LLM_CALLS} model calls for one question.")
    if truncated:
        print(f"   !! answer CUT OFF: hit max_tokens ({AGENT_MAX_TOKENS}). Thinking + answer must fit.")
    print(f"   [model calls={model_calls}  tokens in={tokens_in} "
          f"out={tokens_out} thinking={tokens_think} billed_out={tokens_out + tokens_think}]")


async def main() -> None:
    svc = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name="tracker", session_service=svc)
    for n, q in enumerate(sys.argv[1:] or QUESTIONS, start=1):
        await ask(svc, runner, n, q)


# The guard matters: without it, `import 05_tools_agent` from the eval runner would
# RUN the three demo questions. With it, the file is both a script and a module.
if __name__ == "__main__":
    asyncio.run(main())
