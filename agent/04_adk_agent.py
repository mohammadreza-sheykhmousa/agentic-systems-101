import asyncio, os, httpx
from dotenv import load_dotenv
load_dotenv()

from google.adk.agents.llm_agent import Agent
from google.adk.models.anthropic_llm import AnthropicLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

BASE = os.environ["TRACKER_BASE_URL"]

def _token():
    r = httpx.post(f"{BASE}/token", data={"username": os.environ["TRACKER_USERNAME"],
                                          "password": os.environ["TRACKER_PASSWORD"]})
    r.raise_for_status()
    return r.json()["access_token"]

def list_tasks() -> dict:
    """List all of the user's tasks from the Task & Habit Tracker, with id, title, done status and due date."""
    try:
        r = httpx.get(f"{BASE}/tasks", headers={"Authorization": f"Bearer {_token()}"})
        r.raise_for_status()
        return {"status": "success", "tasks": r.json()}
    except httpx.HTTPError as e:
        return {"status": "error", "message": str(e)}       
    
root_agent = Agent(
    model=AnthropicLlm(model="claude-haiku-5-5", max_tokens=1024),
    name="root_agent",
    instruction="You are a task assistant. Use your tools to answer questions about the user's tasks.",
    tools=[list_tasks],
)

async def main():
    svc = InMemorySessionService()
    await svc.create_session(app_name="tracker", user_id="u1", session_id="s1")
    runner = Runner(agent=root_agent, app_name="tracker", session_service=svc)
    msg = types.Content(role="user", parts=[types.Part(text="How many of my tasks are not done yet?")])
    async for ev in runner.run_async(user_id="u1", session_id="s1", new_message=msg):
        kinds = [("call:" + p.function_call.name) if p.function_call
                 else ("result:" + p.function_response.name) if p.function_response
                 else "text" for p in (ev.content.parts if ev.content and ev.content.parts else [])]
        print("event:", kinds, "final" if ev.is_final_response() else "")
        if ev.is_final_response():
            for p in ev.content.parts:
                print("TEXT:", repr(p.text))


asyncio.run(main())

