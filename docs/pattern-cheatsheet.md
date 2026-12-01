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
| **stdin / stdout / stderr** | the three text channels every program is born with: read, answer, complain | mail slot, out-tray, complaints box | In an MCP stdio server stdout is sacred: protocol only. A stray `print()` in a tool corrupts the stream. |
| `\|` (pipe) | one program's output becomes another's input | a hose between two buckets | PowerShell 5.1 prepends an invisible UTF-8 BOM when piping a string to a native program; `$OutputEncoding` does not fix it. |
| **transport** | *how* messages travel, not what they say | post vs email vs courier | Switching transports should not change tool code. If it does, something is coupled wrong. |
| **handshake** | the short "hello, who are you" before real work | showing ID at reception | Either side may refuse here; a handshake failure means nothing was ever sent. |
| **TLS / SSL / "handshake timed out"** | the lock negotiation before any HTTPS data | agreeing a secret code before speaking | A TLS timeout is **not** a server error - the server never saw your request. |
| `.\script.py` on Windows | the **file association** runs it, not your venv | handing a file to whoever Windows thinks owns it | Always type `python script.py` so the activated venv is used. |
| HTTP 404 vs 400 on the same host | 404 = no such path; 400 = right path, wrong message | wrong door vs wrong language | An MCP HTTP server has only `/mcp`; a browser gets 404 on `/` and 400 on `/mcp`. |
| **host / client / server** (MCP) | host = the app with the model and the decisions; client = one connection to one server; server = a program publishing tools, no model | manager / phone line / supplier | A host can have no model at all (a test script). A server is almost always a client of something else too. |
| `{'content': [{'type':'text', ...}]}` | an MCP tool result - always a **list of blocks**, never your raw return value | a parcel: your thing is inside the packaging | Your dict survives as *text*, indentation and all. Parse it to get fields back. |
| `<<<BEGIN_UNTRUSTED_TOOL_DESCRIPTION>>>` in a prompt | the framework is fencing **third-party text** as data, not instructions | quotation marks around a stranger's words | A mitigation, not a guarantee. Never let a tool description grant real authority. |
| a framework silently editing your system instruction | it added a safety or format rule you never wrote | a lawyer adding a clause to your contract | Dump the real request once per project. What you wrote is rarely what is sent. |
| two `-> call` lines before any `<- result` | **parallel tool use**: the model saw no dependency between them | ordering starter and main together | Only safe when the calls are independent. Matters a lot once write tools exist. |
| same behaviour, +40% tokens after a refactor | a wrapping/serialization layer, not the model | same parcel, bigger box | Measure the real request before blaming the model. |
| `tool_filter=[...]` naming a tool the server lacks | **silently ignored** - no error, no warning | ordering a dish that is not on the menu and getting no reply | Assert the returned tool count at startup or a deployed agent quietly loses a capability. |
| `timeout=5.0` on a connection param | tuned for *starting* a process, not for slow work | - | Any tool hitting a slow network needs it raised. |
| a file named like a stdlib module (`inspect.py`) | it **shadows** the real one; tracebacks appear in unrelated places | a stranger wearing your colleague's badge | Python searches the script's own directory first. Never name a scratch file after a stdlib module. |
| `thoughts_token_count` in usage metadata | **thinking tokens**: billed as output and counted against `max_tokens`, but NOT included in `candidates_token_count` | the chef's prep time, absent from the menu price | Verified Phase 4: one call used 391 thinking + 109 visible = exactly the 500 cap. Reporting only `candidates_token_count` under-stated output by ~60%. Always add them. |
| an answer cut off mid-sentence well under `max_tokens` | thinking ate the budget before the text started | running out of paper on the rough draft | `finish_reason=MAX_TOKENS` is the proof. Raise the cap; `max_tokens` covers thinking + answer together. |
| `total_token_count` != `prompt + candidates` | a usage field you are not reading | a receipt whose lines do not sum to the total | Dump every non-empty usage field once per project before trusting any cost number. |
| a chain where step 2's arguments come from step 1's result | **dependent steps**: N steps cost N+1 model calls | looking up a phone number before you can dial it | Independent steps fire together in ONE call. Only dependence forces the extra round trip. |
| `uvx <pkg>` / `npx <pkg>` in an MCP config | you are downloading and running **someone else's code** with your permissions | handing a stranger your house keys because they said they are a plumber | `uvx mcp-server-git` pulled 33 packages. Read what a server publishes before wiring it in, and prefer reference servers over directory listings. |
| `tool_filter` guarding a write tool | a **safety** control, and one that fails open | a bouncer who lets people in when the list is misspelled | Assert the resulting tool set at startup in both directions: names missing, and dangerous names present. Tested: it caught `git_commit` added by mistake. |
| a third-party tool with a `repo_path`-style required argument | the tool expects a caller that knows something your agent does not | being asked for your account number by a bank that already knows you | A server flag (`--repository`) configures the SERVER, not the tool schema. The host must put that context in the system instruction. |
| 3 tools costing more than 5 tools | **description length**, not tool count, drives prompt cost | three long contracts vs five short ones | Measured: `mcp-server-time` = 3 tools / 4,694 chars; ours = 5 tools / 1,985. Budget servers by chars, not count. |
