"""The Odds API client, built around the free plan's 500 credits a month.

Credit plan (free tier):
- Events list: free. Refreshed hourly.
- Game lines (moneyline, spread, total; US books): 3 credits per pull, shared by every visitor,
  refreshed at most twice a day (morning / afternoon), so about 180 credits a month.
- Player props: pulled one game at a time, only when someone asks, cached 12 hours.
  Cost = number of prop markets that come back (up to 6 here).
- A reserve of credits is never spent on props, so game lines keep working all month.

Responses are cached on disk as well as in memory, so a restart of the app doesn't re-spend credits.
"""
import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

BASE = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl"
CACHE_DIR = Path(os.environ.get("FDB_CACHE_DIR", "/tmp/fdb_cache"))
CENTRAL = ZoneInfo("America/Chicago")
PROP_RESERVE = 40  # credits kept back for game lines
LINES_TTL_HOURS = 12
PROPS_TTL_HOURS = 12

PROP_MARKETS = {
    "player_pass_yds": ("Passing yards", "passing_yards"),
    "player_pass_tds": ("Passing TDs", "passing_tds"),
    "player_rush_yds": ("Rushing yards", "rushing_yards"),
    "player_receptions": ("Receptions", "receptions"),
    "player_reception_yds": ("Receiving yards", "receiving_yards"),
    "player_anytime_td": ("Anytime TD", "anytime_td"),
}


class OddsAPIError(Exception):
    pass


def api_key():
    key = os.environ.get("ODDS_API_KEY")
    if key:
        return key
    try:
        import streamlit as st
        return st.secrets.get("ODDS_API_KEY")
    except Exception:
        return None


def fixture_dir():
    d = os.environ.get("ODDS_FIXTURE_DIR")  # offline testing only
    return Path(d) if d else None


# ---------------------------------------------------------------- disk cache + credit tracking
def _cache_path(name):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{name}.json"


def _read_cache(name, max_age_hours):
    p = _cache_path(name)
    if p.exists():
        blob = json.loads(p.read_text())
        if time.time() - blob["fetched_at"] < max_age_hours * 3600:
            return blob
    return None


def _write_cache(name, data, meta):
    blob = {"fetched_at": time.time(), "data": data, "meta": meta}
    _cache_path(name).write_text(json.dumps(blob))
    if meta.get("remaining") is not None:
        _cache_path("credits").write_text(json.dumps({"remaining": meta["remaining"], "used": meta.get("used"),
                                                       "at": time.time()}))
    return blob


def credits():
    """Last known credit balance: {'remaining', 'used', 'at'} or None."""
    p = _cache_path("credits")
    return json.loads(p.read_text()) if p.exists() else None


def _get(url, params):
    fx = fixture_dir()
    if fx:  # offline test: serve saved responses
        if "/events/" in url:
            name = "props_" + url.split("/events/")[1].split("/")[0]
        else:
            name = "events" if url.endswith("/events") else "lines"
        f = fx / f"{name}.json"
        if not f.exists():
            raise OddsAPIError(f"No fixture for {name}")
        return json.loads(f.read_text()), {"remaining": 400, "used": 100, "last": 0}
    key = api_key()
    if not key:
        raise OddsAPIError("No Odds API key set")
    r = requests.get(url, params={**params, "apiKey": key}, timeout=20)
    if r.status_code == 401:
        raise OddsAPIError("The Odds API key was rejected (401)")
    if r.status_code == 429:
        raise OddsAPIError("Out of Odds API credits or rate-limited (429)")
    r.raise_for_status()
    h = r.headers
    meta = {k: (int(float(h[f"x-requests-{k}"])) if h.get(f"x-requests-{k}") else None) for k in ("remaining", "used", "last")}
    return r.json(), meta


# ---------------------------------------------------------------- endpoints
def events():
    """Upcoming NFL events (free)."""
    blob = _read_cache("events", 1)
    if blob is None:
        data, meta = _get(f"{BASE}/events", {})
        blob = _write_cache("events", data, {**meta, "remaining": None})  # free call: don't overwrite the balance
    return blob["data"]


def _slot():
    now = datetime.now(CENTRAL)
    return f"{now:%Y%m%d}_{'am' if now.hour < 12 else 'pm'}"


def game_lines():
    """Moneyline, spread and total from US books. Returns (data, fetched_at) - refreshed at most twice a day."""
    name = f"lines_{_slot()}"
    blob = _read_cache(name, LINES_TTL_HOURS)
    if blob is None:
        data, meta = _get(f"{BASE}/odds", {"regions": "us", "markets": "h2h,spreads,totals", "oddsFormat": "american"})
        blob = _write_cache(name, data, meta)
    return blob["data"], blob["fetched_at"]


def cached_props(event_id):
    blob = _read_cache(f"props_{event_id}", PROPS_TTL_HOURS)
    return (blob["data"], blob["fetched_at"]) if blob else (None, None)


def props(event_id, markets=tuple(PROP_MARKETS), force=False):
    """Player props for one game. Cached 12 hours (force=True re-fetches); refuses to dip into the credit reserve."""
    data, at = cached_props(event_id)
    if data is not None and not force:
        return data, at
    c = credits()
    if c and c.get("remaining") is not None and c["remaining"] - len(markets) < PROP_RESERVE:
        raise OddsAPIError(f"Only {c['remaining']} credits left this month; props are paused to keep game lines working.")
    data, meta = _get(f"{BASE}/events/{event_id}/odds",
                      {"regions": "us", "markets": ",".join(markets), "oddsFormat": "american"})
    blob = _write_cache(f"props_{event_id}", data, meta)
    return blob["data"], blob["fetched_at"]


# ---------------------------------------------------------------- tidy tables
def lines_table(data):
    rows = []
    for ev in data:
        for bk in ev.get("bookmakers", []):
            for mk in bk.get("markets", []):
                for oc in mk.get("outcomes", []):
                    rows.append({"event_id": ev["id"], "commence_time": ev["commence_time"],
                                 "home": ev["home_team"], "away": ev["away_team"], "book": bk["key"],
                                 "book_title": bk["title"], "market": mk["key"], "name": oc["name"],
                                 "price": oc["price"], "point": oc.get("point"),
                                 "last_update": mk.get("last_update") or bk.get("last_update")})
    df = pd.DataFrame(rows)
    if len(df):
        df["commence_time"] = pd.to_datetime(df.commence_time, utc=True)
    return df


def props_table(event):
    rows = []
    for bk in (event or {}).get("bookmakers", []):
        for mk in bk.get("markets", []):
            for oc in mk.get("outcomes", []):
                rows.append({"book": bk["key"], "book_title": bk["title"], "market": mk["key"],
                             "player": oc.get("description"), "side": oc["name"], "price": oc["price"],
                             "point": oc.get("point"),
                             "last_update": mk.get("last_update") or bk.get("last_update")})
    return pd.DataFrame(rows)


def ago(ts):
    mins = int((time.time() - ts) / 60)
    if mins < 60:
        return f"{mins} min ago"
    return f"{mins // 60} h {mins % 60} min ago"
