# Task & Habit Tracker API (the system the agent calls)

FastAPI + SQLModel + SQLite, JWT auth (30 min tokens).

    python -m venv venv && venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env      (then set SECRET_KEY)
    uvicorn main:app --port 8000

The agent in `../agent` and `../tools` talks to it over HTTP using a dedicated test user.
The database file is created on first start and is never committed.
