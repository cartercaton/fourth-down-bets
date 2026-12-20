"""Kickoff weather from Open-Meteo (free, no key)."""
import json
import os

import pandas as pd
import requests

from core.teams import RETRACTABLE, STADIUMS

URL = "https://api.open-meteo.com/v1/forecast"
INDOOR = {"dome", "closed"}


def forecast(stadium_id, kickoff_utc):
    """Hourly forecast at the stadium for the kickoff hour (or None if out of range / unknown stadium)."""
    if stadium_id not in STADIUMS:
        return None
    _, lat, lon = STADIUMS[stadium_id]
    k = pd.Timestamp(kickoff_utc).tz_convert("UTC") if pd.Timestamp(kickoff_utc).tzinfo else pd.Timestamp(kickoff_utc, tz="UTC")
    fx = os.environ.get("WEATHER_FIXTURE")  # offline testing only
    if fx:
        data = json.load(open(fx)).get(stadium_id)
        if data is None:
            return None
    else:
        r = requests.get(URL, params={
            "latitude": lat, "longitude": lon, "timezone": "UTC",
            "hourly": "temperature_2m,apparent_temperature,precipitation_probability,precipitation,snowfall,"
                      "wind_speed_10m,wind_gusts_10m",
            "temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "precipitation_unit": "inch",
            "start_date": k.strftime("%Y-%m-%d"), "end_date": (k + pd.Timedelta(hours=4)).strftime("%Y-%m-%d"),
        }, timeout=15)
        if r.status_code != 200:
            return None
        data = r.json()
    h = pd.DataFrame(data["hourly"])
    h["time"] = pd.to_datetime(h.time, utc=True)
    window = h[(h.time >= k.floor("h")) & (h.time <= k.floor("h") + pd.Timedelta(hours=3))]  # roughly the game
    if window.empty:
        return None
    first = window.iloc[0]
    return {
        "temp_f": round(first.temperature_2m), "feels_f": round(first.apparent_temperature),
        "wind_mph": round(window.wind_speed_10m.max()), "gust_mph": round(window.wind_gusts_10m.max()),
        "precip_chance": int(window.precipitation_probability.max()),
        "precip_in": round(window.precipitation.sum(), 2), "snow_in": round(window.snowfall.sum() / 2.54, 1),
    }


def conditions(game_row, kickoff_utc):
    """Plain summary for one game: dict with roof, forecast and flags."""
    sid, roof = game_row.get("stadium_id"), str(game_row.get("roof") or "")
    if roof in INDOOR and sid not in RETRACTABLE:
        return {"setting": "Indoors", "fc": None, "flags": []}
    fc = forecast(sid, kickoff_utc)
    setting = "Retractable roof (may be closed)" if sid in RETRACTABLE else "Outdoors"
    flags = []
    if fc:
        if fc["wind_mph"] >= 15 or fc["gust_mph"] >= 25:
            flags.append("🌬️ Windy: passing and kicking get harder")
        if fc["snow_in"] >= 0.5:
            flags.append("🌨️ Snow expected")
        elif fc["precip_chance"] >= 50 and fc["precip_in"] >= 0.05:
            flags.append("🌧️ Rain likely: ball security and footing")
        if fc["feels_f"] <= 25:
            flags.append("🥶 Very cold")
        if fc["temp_f"] >= 88:
            flags.append("🥵 Hot")
    return {"setting": setting, "fc": fc, "flags": flags}


def short(cond):
    if cond["setting"] == "Indoors":
        return "🏟️ Indoors"
    fc = cond["fc"]
    if not fc:
        return "Forecast not available yet"
    s = f"{fc['temp_f']}°F · wind {fc['wind_mph']} mph"
    if fc["precip_chance"] >= 30:
        s += f" · {fc['precip_chance']}% precip"
    return s
