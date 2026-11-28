"""Set up the Tracker TEST account and seed it, using only the Tracker's public HTTP API.

Usage (from the project root, with .venv active and the Tracker running):
    python scripts\\setup_test_data.py                      # reuse the user in .env
    python scripts\\setup_test_data.py --new-user agent_test2   # register a fresh test user

Safe to re-run: existing habits/tasks (matched by name/title) are skipped.
Never prints passwords. Never touches the database file directly.
"""
import datetime
import os
import secrets
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv


def find_env() -> Path:
    here = Path(__file__).resolve().parent
    for p in [here, *here.parents]:
        if (p / ".env").exists():
            return p / ".env"
    sys.exit("No .env found in this folder or any parent folder.")


ENV = find_env()
load_dotenv(ENV)
BASE = os.environ["TRACKER_BASE_URL"]
TODAY = datetime.date.today()


def day(offset: int) -> str:
    return (TODAY + datetime.timedelta(days=offset)).isoformat()


# What to seed. Outdoor tasks make the weather questions meaningful.
HABITS = {"Run": (3, [-1, -3]), "Read": (5, [0])}          # name: (target_per_week, entry day offsets)
TASKS = [                                                   # (title, done, due offset in days)
    ("Buy groceries", False, 5),
    ("Finish report", False, 3),
    ("Go for a run", False, 3),
    ("Bike to the office", False, 2),
    ("Pay rent", True, -2),
]


def login(c: httpx.Client, user: str, pw: str):
    r = c.post("/token", data={"username": user, "password": pw})
    return r.json()["access_token"] if r.status_code == 200 else None


def set_env_keys(updates: dict) -> None:
    """Rewrite only the given KEY=value lines of .env; keep every other line as is."""
    lines = ENV.read_text(encoding="utf-8").splitlines()
    seen, out = set(), []
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if "=" in line and not line.lstrip().startswith("#") and key in updates:
            out.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in updates.items() if k not in seen]
    tmp = ENV.with_name(ENV.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    tmp.replace(ENV)


def main() -> None:
    new_user = sys.argv[sys.argv.index("--new-user") + 1] if "--new-user" in sys.argv else None
    try:
        with httpx.Client(base_url=BASE, timeout=10) as c:
            c.get("/")
            print(f"[0] Tracker reachable at {BASE}")

            user = os.environ.get("TRACKER_USERNAME", "")
            token = None if new_user else login(c, user, os.environ.get("TRACKER_PASSWORD", ""))
            if token:
                print(f"[1] login ok as {user} (from .env)")
            elif not new_user:
                sys.exit("[1] Login with the .env credentials failed. Re-run with --new-user NAME.")
            else:
                pw = secrets.token_urlsafe(18)
                r = c.post("/register", json={"username": new_user, "password": pw})
                if r.status_code != 200:
                    sys.exit(f"[1] Register failed: HTTP {r.status_code} {r.text[:120]}")
                token = login(c, new_user, pw)
                if not token:
                    sys.exit("[1] Registered, but the login check failed. Nothing was written to .env.")
                set_env_keys({"TRACKER_USERNAME": new_user, "TRACKER_PASSWORD": pw})
                user = new_user
                print(f"[1] registered {user}; wrote TRACKER_USERNAME and TRACKER_PASSWORD to .env")

            c.headers["Authorization"] = "Bearer " + token

            # habits + entries
            habits = {h["name"]: h["id"] for h in c.get("/habits").json()}
            for name, (target, offsets) in HABITS.items():
                if name in habits:
                    print(f"[2] habit exists: {name}")
                else:
                    r = c.post("/habits", json={"name": name, "target_per_week": target})
                    r.raise_for_status()
                    habits[name] = r.json()["id"]
                    print(f"[2] + habit {name} (target {target}/wk)")
                have = c.get(f"/habits/{habits[name]}/entries").json()
                if not have:
                    for off in offsets:
                        c.post(f"/habits/{habits[name]}/entries", json={"completed_on": day(off)}).raise_for_status()
                    print(f"    + {len(offsets)} entries for {name}")

            # tasks
            titles = {t["title"] for t in c.get("/tasks").json()}
            for title, done, off in TASKS:
                if title in titles:
                    print(f"[3] task exists: {title}")
                    continue
                c.post("/tasks", json={"title": title, "done": done, "due_date": day(off)}).raise_for_status()
                print(f"[3] + task {title} (due {day(off)}, done={done})")

            # summary
            tasks = c.get("/tasks").json()
            print(f"\n--- summary for {user} ---")
            print(f"tasks : {len(tasks)} total, {sum(not t['done'] for t in tasks)} open, {sum(t['done'] for t in tasks)} done")
            parts = []
            for name, hid in habits.items():
                parts.append(f"{name}: {len(c.get(f'/habits/{hid}/entries').json())} entries")
            print(f"habits: {len(habits)}  ({', '.join(parts)})")
    except httpx.ConnectError:
        sys.exit(f"Tracker not reachable at {BASE}. Start it first (uvicorn main:app --port 8000).")
    except httpx.HTTPStatusError as e:
        sys.exit(f"HTTP {e.response.status_code} on {e.request.method} {e.request.url.path}: {e.response.text[:150]}")


if __name__ == "__main__":
    main()
