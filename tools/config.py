"""The ONE place for tool settings (12-factor: config comes from the environment).

Every value reads an environment variable and falls back to the default shown here.
Real values go in .env (never committed); this file holds only non-secret defaults.
Secrets (ANTHROPIC_API_KEY, TRACKER_PASSWORD) are NOT here: they stay in .env only.

Values are read once, at import. A bad value (e.g. WEATHER_TIMEOUT_S=abc) fails right
here, loudly, instead of in the middle of a model run.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Load project-root .env so every script gets the same settings. Existing shell variables win.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# --- Weather (Open-Meteo) ---------------------------------------------------------------
WEATHER_GEOCODE_URL = os.environ.get("WEATHER_GEOCODE_URL", "https://geocoding-api.open-meteo.com/v1/search")
WEATHER_FORECAST_URL = os.environ.get("WEATHER_FORECAST_URL", "https://api.open-meteo.com/v1/forecast")
WEATHER_TIMEOUT_S = float(os.environ.get("WEATHER_TIMEOUT_S", "10"))
WEATHER_MAX_DAYS = int(os.environ.get("WEATHER_MAX_DAYS", "7"))  # Open-Meteo allows up to 16
WEATHER_DEFAULT_DAYS = min(int(os.environ.get("WEATHER_DEFAULT_DAYS", "3")), WEATHER_MAX_DAYS)
WEATHER_GEOCODE_COUNT = int(os.environ.get("WEATHER_GEOCODE_COUNT", "5"))  # matches fetched per city name

# --- Tracker (connection details TRACKER_BASE_URL / _USERNAME / _PASSWORD stay in .env only) ---
TRACKER_TIMEOUT_S = float(os.environ.get("TRACKER_TIMEOUT_S", "10"))
TRACKER_LIST_LIMIT = int(os.environ.get("TRACKER_LIST_LIMIT", "50"))  # default for list_tasks(limit)

# --- Agent -------------------------------------------------------------------------------
AGENT_MODEL = os.environ.get("AGENT_MODEL", "claude-haiku-5-5")
# Length cap of ONE model reply. It covers THINKING + the visible answer, not just
# the answer: at 500 the model spent 391 tokens thinking and was cut off mid-sentence
# with only 109 tokens of text (verified in Phase 4), so 500 is too small.
AGENT_MAX_TOKENS = int(os.environ.get("AGENT_MAX_TOKENS", "1000"))
# Cap on model calls per run (one question). Normal questions need 2, a failing tool 3.
# Hitting it RAISES LlmCallsLimitExceededError (verified), so the caller must catch it.
AGENT_MAX_LLM_CALLS = int(os.environ.get("AGENT_MAX_LLM_CALLS", "4"))
