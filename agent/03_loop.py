import os, httpx, anthropic
from dotenv import load_dotenv
load_dotenv()
client = anthropic.Anthropic()
BASE = os.environ["TRACKER_BASE_URL"]

tools = [{
    "name": "list_tasks",
    "description": "List all of the user's tasks from the Task & Habit Tracker, with id, title and done status.",
    "input_schema": {"type": "object", "properties": {}},
}]

def tracker_token():   # we'll improve JWT handling in Phase 2
    r = httpx.post(f"{BASE}/token", data={"username": os.environ["TRACKER_USERNAME"],
                                          "password": os.environ["TRACKER_PASSWORD"]})
    r.raise_for_status()
    # print("tracker_token:", r.json()["access_token"])
    return r.json()["access_token"]

def list_tasks():
    r = httpx.get(f"{BASE}/tasks", headers={"Authorization": f"Bearer {tracker_token()}"})
    r.raise_for_status()
    return r.text
kw = dict(model="claude-haiku-5-5", max_tokens=1024, output_config={"effort": "low"}, tools=tools)
TOOL_FUNCS = {"list_tasks": list_tasks}   # name the model uses -> your real function
MAX_STEPS = 5                             # a safety cap: never loop forever

def run_agent(question):
    messages = [{"role": "user", "content": question}]
    for step in range(1, MAX_STEPS + 1):
        resp = client.messages.create(messages=messages, **kw)
        print(f"step {step}: {resp.stop_reason} in={resp.usage.input_tokens} out={resp.usage.output_tokens}")
        if resp.stop_reason != "tool_use":           # model is done
            return next((b.text for b in resp.content if b.type == "text"), "")
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:                       # there can be several tool requests
            if b.type == "tool_use":
                out = TOOL_FUNCS[b.name](**b.input)  # YOU run it
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        messages.append({"role": "user", "content": results})   # all results in ONE message
    return "Stopped: step limit reached"

print(run_agent("How many of my tasks are not done yet?"))
