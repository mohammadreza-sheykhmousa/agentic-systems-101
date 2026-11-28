# Pattern cheat-sheet ("if you see X, it usually means Y")

Rules of thumb, not laws: the caveat column says when each one fails. Appended to every phase.

## Seeds (from the FastAPI course)

| If you see... | Usually means | Analogy | Caveat |
|---|---|---|---|
| `client` (`httpx.Client`, `TestClient`, `requests.Session`) | the thing that *calls* something else | a customer at a restaurant | Not always HTTP: `TestClient` calls the app in-process; DB, Redis, S3 and LLM SDK clients have their own protocols. Check the import. |
| `server` / `app` | the thing that *answers* requests | the kitchen | A FastAPI `app` is an object, not a running process until uvicorn serves it. |
| `Session` (DB) | one unit of work with the database | a shopping cart before checkout (`commit`) | Different from HTTP/cookie sessions. See also the ADK `session` below. |
| `Depends(...)` | "FastAPI, fetch this and pass it in" | ordering a prerequisite | |
| `router` | a group of endpoints | a store department | |
| `schema` / Pydantic model | shape + validation of data crossing a boundary | a form with rules | vs ORM `model` = table shape. |

## Phase 1 (agentic)

| If you see... | Usually means | Analogy | Caveat |
|---|---|---|---|
| `anthropic.Anthropic()` -> `client` | caller object that holds your API key and sends requests to Claude | same "customer" as the seeds above | Another LLM SDK = another client. In ADK it is hidden inside the model object. |
| `load_dotenv()` | copy values from `.env` into environment variables | reading the sticky note on your desk | Does not overwrite variables already set in the shell (default). |
| `os.environ["X"]` | read config from the environment (12-factor) | asking the room for a setting | Raises `KeyError` if missing, which is good: it fails loudly. |
| `messages=[{"role":..., "content":...}]` | the whole conversation transcript, resent every call | a chat log you paste again each time | The model remembers nothing. In ADK a *session* keeps this list. |
| `tools=[{name, description, input_schema}]` | a menu entry: what the model may ask for | a restaurant menu (no kitchen on it) | Contains no code. In ADK it is generated from a function's docstring + type hints. |
| `**kw` | Python: unpack a dict into keyword arguments | reusing one order form | Pure Python, nothing to do with AI. |
| `resp.stop_reason` | why the model stopped talking | a traffic light | `end_turn` = done, `tool_use` = waiting for YOU, `max_tokens` = cut off. Other values exist (e.g. `refusal`); always check before reading content. |
| a `tool_use` block (`id`, `name`, `input`) | the model's *request* to run a tool | a note with a ticket number | Nothing has run yet. Your code decides whether to run it. |
| a `tool_result` with `tool_use_id` | your answer to that exact request | handing back the ticket with the result | Sent inside a `role: "user"` message even though it is not typed by the user. |
| `usage.input_tokens` / `output_tokens` | the billing meter | a taxi meter | Input grows each loop step (history is resent). Thinking tokens bill as output. |
| `Agent(model=..., tools=[...], instruction=...)` (ADK) | model + tools + instructions bundled | the person + helpers + job description | `adk run` looks for a variable named `root_agent`. |
| `r1 = client.messages.create(...)` | send a request, wait, store the reply in `r1` | order, wait, receive the dish | `=` means "store", not "equals". The left side is the reply, not the action. |
| `r1.something` (no parentheses) | read a stored value from the reply object | a line on a receipt | With `(...)` it is a method, an action (e.g. `client.messages.create(...)`). |
| `stop_reason == "tool_use"` | the model's turn ended on purpose: it needs your code to act | a waiter waiting for the kitchen | The model cannot resume; you start a new call with the result added. |
| `BadRequestError` / HTTP 400 from the API | your request was malformed; rejected before the model saw it | a kitchen refusing an order slip with an unknown ticket number | Retrying will not help. The message names the position (`messages.2.content.0` = 3rd message, 1st block). |
| `for step in range(MAX_STEPS)` around `create(...)` | the agent loop with a safety cap | a clerk allowed at most N trips to the kitchen | A cap limits cost; it does not make answers correct. |
| `TOOL_FUNCS = {name: function}` | dispatch table: the only things the model can trigger | a switchboard with labelled sockets | This dict is your security boundary: anything not in it cannot run. |
| `for b in resp.content: if b.type == "tool_use"` | one model turn can hold several tool requests; answer every one | a waiter who writes three orders on one slip | All results go back in ONE `user` message. Answering only some gives HTTP 400, verified live in Phase 2c ("`tool_use` ids were found without `tool_result` blocks immediately after"). |
| a step cap that ends the loop after a tool ran | the tool's side effects already happened, but the model never saw the result | cooking the dish and never serving it | Matters for write tools. A step cap is a cost guard, not a safety guard. |
| `tool_use` (Anthropic) / `tool_calls` (OpenAI) / `function_call` (Gemini, ADK events) | the same idea: the model asks your code to run a tool | one order slip in three languages | Format is vendor-specific, no shared standard. ADK translates; MCP standardizes tool *connections*, not this. |
| `adk run AGENT [QUERY]` | run the agent found in folder `AGENT`; `QUERY` makes it one-shot | opening a shop by its street address | `AGENT` is a folder (`__init__.py` + `agent.py` exposing `root_agent`), not a `.py` file. Prints only the final answer. |
| `Runner(agent=..., app_name=..., session_service=...)` (ADK) | ADK's built-in loop: calls the model, runs your tools, appends results | the raw `for` loop from `03_loop.py`, done for you | Verified live in ADK 2.15.0. You still need a session (below). |
| `InMemorySessionService` + `create_session(...)` (ADK) | the transcript (`messages` list) kept for you, per user and session id | the raw `messages` list | In memory = lost when the program ends. `create_session` is `async`, so it needs `await`. |
| `async def` / `await` / `asyncio.run(main())` | "start the slow call and wait for it without freezing the program" | waiting at the counter while the kitchen works | ADK's API is built on it, so even a tiny script needs `asyncio.run`. |
| `async for ev in runner.run_async(...)` (ADK) | receive events one by one as they happen | tickets arriving at the pass | Each `ev` is one thing: a tool request, a tool result, or the final text. `ev.is_final_response()` marks the last. |
| `AnthropicLlm(model="claude-haiku-5-5")` (ADK) | the model object that wraps the Anthropic library | the hidden `client` from `02`, now inside ADK | Verified live: Haiku 5.5 works. Docs only show Sonnet 4.6. |
| `return {"status": "error", ...}` from a tool | the tool failed but the model is told, so it can react | a waiter reporting "kitchen is out of fish" | The model may retry (costs tokens) and may misdiagnose (a 404 is not "server down"). Add hints like `http_status`. |
| a tool that `raise`s inside ADK | the whole run crashes; last event has `content=None` | the kitchen catching fire | Expected failures (404, timeout, 401) should be returned, not raised. |
| `ev.content.parts` (list) | one event can hold several parts (text, call, result) | one tray with several plates | Do not assume the answer is in `parts[0]`; it was an empty string once. |
| two errors in one traceback | fix the FIRST; the last is often fallout | a domino chain | The first error's cause is the real one. |
| `RunConfig(max_llm_calls=...)` (ADK) | the step cap, the ADK version of `MAX_STEPS` | the clerk's trip limit | Default 500 (verified in 2.15.0), far looser than the 5 we used raw. |
| `curl -i "URL"` in **cmd** | send a GET and show the status line + headers | asking and also reading the envelope | Use DOUBLE quotes in cmd (single quotes become part of the URL). `-i` needs the dash, or curl treats `i` as a host. In PowerShell type `curl.exe`. |
| `openapi.json` / `openapi/*.yml` / `/docs` | machine-readable API spec: paths, methods, parameters | the API's own blueprint | Check `paths:` -> method -> `parameters:` (`in: query/path/header`, `required`). Specs can omit response shapes (the Tracker's do) or disagree with the docs page. |
| HTTP 200 with the expected key missing (e.g. no `results`) | "no match" signalled as success | an empty shelf, not an error | Code must test for the key, or `data["results"]` raises `KeyError`. |
| `cache-control: public, max-age=86400` | the server says the answer stays valid for 24h | a label saying "good for a day" | Lets a tool cache results; does not apply to private or fast-changing data. |
| JWT with `exp` claim | token that stops working at a set time (Tracker: 30 min) | a day pass | Cache it, refresh before expiry, and on a 401 retry once. |
