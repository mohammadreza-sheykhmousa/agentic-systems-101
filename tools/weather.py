"""Read-only weather tool backed by Open-Meteo (https://open-meteo.com).

Framework-free: imports only httpx. No API key is needed. Terms: free for non-commercial
use, data is CC-BY 4.0 (so results carry a "source" field). Only a city name and
coordinates are ever sent out, never any task text.
"""
import httpx

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
DAILY_FIELDS = "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum"

_geo_cache: dict = {}  # (city, country_code) -> list of matches. The server says answers stay valid 24h.


def _geocode(city: str, country_code: str | None) -> list:
    """City name -> list of matching places (best first). Empty list = no match."""
    key = (city.strip().lower(), (country_code or "").upper())
    if key in _geo_cache:
        return _geo_cache[key]
    params = {"name": city.strip(), "count": 5}
    if country_code:
        params["countryCode"] = country_code.upper()
    r = httpx.get(GEOCODE_URL, params=params, timeout=10)
    r.raise_for_status()
    places = r.json().get("results", [])  # no match = HTTP 200 WITHOUT a "results" key
    _geo_cache[key] = places
    return places


def _label(p: dict) -> str:
    return ", ".join(x for x in (p.get("name"), p.get("admin1"), p.get("country")) if x)


def get_weather(city: str, days: int = 3, country_code: str | None = None) -> dict:
    """Get the daily weather forecast for a city.

    Args:
        city: City name, for example "Stockholm".
        days: Number of days to forecast, 1 to 7 (default 3).
        country_code: Optional two-letter country code such as "DE" or "US",
            to pick the right place when several cities share a name.

    Returns daily max/min temperature (Celsius), rain chance (percent) and rain (mm).
    The result names the place it used and lists other possible matches.
    """
    days = max(1, min(int(days), 7))
    try:
        places = _geocode(city, country_code)
        if not places:
            return {"status": "not_found",
                    "message": f"No place found matching '{city}'. Check the spelling or add a country_code."}
        best = places[0]  # observed order: largest population first
        r = httpx.get(
            FORECAST_URL,
            params={"latitude": best["latitude"], "longitude": best["longitude"],
                    "daily": DAILY_FIELDS, "timezone": "auto", "forecast_days": days},
            timeout=10,
        )
        r.raise_for_status()
        d = r.json()["daily"]
    except httpx.HTTPStatusError as e:
        return {"status": "error", "http_status": e.response.status_code,
                "message": f"The weather service rejected the request: {e.response.text[:150]}"}
    except httpx.RequestError:
        return {"status": "error", "message": "The weather service could not be reached."}

    return {
        "status": "success",
        "place": _label(best),
        "other_matches": [_label(p) for p in places[1:3]],
        "days": [
            {"date": d["time"][i],
             "temp_max_c": d["temperature_2m_max"][i],
             "temp_min_c": d["temperature_2m_min"][i],
             "rain_chance_pct": d["precipitation_probability_max"][i],
             "rain_mm": d["precipitation_sum"][i]}
            for i in range(len(d["time"]))
        ],
        "source": "Open-Meteo.com",
    }
