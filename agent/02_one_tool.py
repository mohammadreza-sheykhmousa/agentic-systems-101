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

messages = [{"role": "user", "content": "What tasks do I have on my list today?"}]
kw = dict(model="claude-haiku-5-5", max_tokens=1024, output_config={"effort": "low"}, tools=tools)

r1 = client.messages.create(messages=messages, **kw)
print("CALL 1:", r1.stop_reason, [b.type for b in r1.content])   # nothing has run yet!

tool_use = next(b for b in r1.content if b.type == "tool_use")
result = list_tasks()                                            # YOU execute it

messages.append({"role": "assistant", "content": r1.content})    # echo model turn unchanged
messages.append({"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": tool_use.id, "content": result}]})

r2 = client.messages.create(messages=messages, **kw)
print("CALL 2:", r2.stop_reason)
print(next(b.text for b in r2.content if b.type == "text"))
print(r1.usage, r2.usage)
