"""Read-only Task & Habit Tracker tools.

Framework-free on purpose: this file imports only httpx and the standard library, so the
raw loop, the ADK agent and (later) the MCP server can all use the same code.
Only GET requests exist here. The agent cannot create, change or delete anything.

Configuration comes from environment variables (the script that runs this loads .env):
    TRACKER_BASE_URL, TRACKER_USERNAME, TRACKER_PASSWORD

Every tool returns a dict with a "status" key and NEVER raises for expected failures
(401, 404, server down), so the model can read the error and react.
"""
import os

import httpx

from tools.config import TRACKER_LIST_LIMIT, TRACKER_TIMEOUT_S

_token = None  # cached JWT; lives as long as the program runs


def _base() -> str:
    return os.environ["TRACKER_BASE_URL"]  # read at call time, so importing never fails


def _login() -> str:
    r = httpx.post(
        f"{_base()}/token",
        data={"username": os.environ["TRACKER_USERNAME"], "password": os.environ["TRACKER_PASSWORD"]},
        timeout=TRACKER_TIMEOUT_S,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _request(path: str, params: dict | None) -> httpx.Response:
    global _token
    if _token is None:
        _token = _login()
    return httpx.get(
        f"{_base()}{path}", params=params, headers={"Authorization": f"Bearer {_token}"},
        timeout=TRACKER_TIMEOUT_S,
    )


def _error(http_status: int, detail: str = "") -> dict:
    meaning = {
        401: "not authorized: the login or token was rejected",
        404: "not found: no item with that id or path",
    }.get(http_status, "the Tracker returned an error")
    return {
        "status": "not_found" if http_status == 404 else "error",
        "http_status": http_status,
        "message": f"{meaning} {detail}".strip(),
    }


def _get(path: str, params: dict | None = None) -> dict:
    """GET with the cached token. On a 401, drop the token, log in again and retry ONCE."""
    global _token
    try:
        r = _request(path, params)
        if r.status_code == 401:
            _token = None                 # the cached token is stale: forget it
            r = _request(path, params)    # one retry, with a fresh login
        r.raise_for_status()
        return {"status": "success", "data": r.json()}
    except httpx.HTTPStatusError as e:    # includes a failed login (401 from /token)
        return _error(e.response.status_code)
    except httpx.RequestError:            # server down, wrong port, timeout
        return {"status": "error", "message": "The Tracker could not be reached (is it running?)."}


def list_tasks(limit: int = TRACKER_LIST_LIMIT) -> dict:
    """List the user's tasks from the Task & Habit Tracker.

    Each task has an id, title, done (true/false) and due_date (YYYY-MM-DD or null).
    """
    res = _get("/tasks", {"limit": limit})
    if res["status"] != "success":
        return res
    keys = ("id", "title", "done", "due_date")  # owner_id is internal; the model does not need it
    return {"status": "success", "tasks": [{k: t[k] for k in keys} for t in res["data"]]}


def get_task(task_id: int) -> dict:
    """Get one task by its id. Returns not_found if no task has that id."""
    res = _get(f"/tasks/{task_id}")
    if res["status"] != "success":
        return res
    t = res["data"]
    return {"status": "success", "task": {k: t[k] for k in ("id", "title", "done", "due_date")}}


def list_habits() -> dict:
    """List the user's habits. Each has an id, a name and target_per_week (goal count per week)."""
    res = _get("/habits")
    if res["status"] != "success":
        return res
    keys = ("id", "name", "target_per_week")
    return {"status": "success", "habits": [{k: h[k] for k in keys} for h in res["data"]]}


def list_habit_entries(habit_id: int) -> dict:
    """List the dates (YYYY-MM-DD) on which a habit was completed. Use list_habits to find the id."""
    res = _get(f"/habits/{habit_id}/entries")
    if res["status"] != "success":
        return res
    return {"status": "success", "habit_id": habit_id, "completed_on": [e["completed_on"] for e in res["data"]]}
