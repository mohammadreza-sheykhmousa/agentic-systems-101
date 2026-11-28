"""Phase 2c: raw SDK, no framework. The model asks for TWO tools in one turn.

Run from the project root with .venv active (the raw-SDK environment):
    python agent\\06_two_tools_raw.py ok          # answer BOTH tool requests
    python agent\\06_two_tools_raw.py drop-one    # answer only the first one (expected: HTTP 400)
"""
import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import anthropic
from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from tools.tracker import list_tasks
from tools.weather import get_weather

client = anthropic.Anthropic()
mode = sys.argv[1] if len(sys.argv) > 1 else "ok"

# In the raw SDK WE write the tool menu by hand. (ADK built this from the function's docstring.)
TOOLS = [
    {"name": "list_tasks",
     "description": "List the user's tasks with id, title, done status and due_date (YYYY-MM-DD).",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_weather",
     "description": "Get the daily weather forecast (temperature, rain chance, rain mm) for a city.",
     "input_schema": {"type": "object",
                      "properties": {"city": {"type": "string"},
                                     "days": {"type": "integer", "description": "1 to 7"},
                                     "country_code": {"type": "string", "description": "optional, e.g. DE"}},
                      "required": ["city"]}},
]
FUNCS = {"list_tasks": list_tasks, "get_weather": get_weather}

kw = dict(model="claude-haiku-5-5", max_tokens=1024, output_config={"effort": "low"}, tools=TOOLS,
          system=f"You are a task assistant. Read-only. Today is {datetime.date.today().isoformat()}.")
messages = [{"role": "user", "content": "Will the weather in Berlin affect my open tasks in the next 3 days?"}]

r1 = client.messages.create(messages=messages, **kw)
uses = [b for b in r1.content if b.type == "tool_use"]
print("call 1 stop_reason:", r1.stop_reason)
print("tool requests in ONE turn:", [(b.name, "..." + b.id[-6:]) for b in uses])

results = [{"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(FUNCS[b.name](**b.input))}
           for b in uses]
if mode == "drop-one":
    if len(uses) < 2:
        sys.exit("The model asked for only one tool this time, so nothing can be dropped. Run it again.")
    results = results[:1]
    print(f"mode=drop-one: sending only {len(results)} of {len(uses)} results")

messages.append({"role": "assistant", "content": r1.content})
messages.append({"role": "user", "content": results})

try:
    r2 = client.messages.create(messages=messages, **kw)
    print("call 2 stop_reason:", r2.stop_reason)
    print(next((b.text for b in r2.content if b.type == "text"), "")[:400])
except anthropic.BadRequestError as e:
    print("call 2 -> HTTP 400 BadRequestError")
    print(str(e)[:400])
