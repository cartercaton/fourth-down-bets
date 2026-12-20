"""Build SYNTHETIC test data so the app can be tested offline (no API keys, no network to odds/weather APIs).

These files are NOT real odds or forecasts. Prices are the nflverse consensus lines with small random changes
per fake sportsbook; props and weather are invented from season averages. The app only reads them when the
ODDS_FIXTURE_DIR / WEATHER_FIXTURE / SLEEPER_FIXTURE environment variables are set (tests only).

Run from the repo root:  python tests/make_fixtures.py
"""
import json
import random
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from core.nflverse import BASE, RELOC, current_week
from core.teams import ABBR_TO_FULL, RETRACTABLE

random.seed(7)
OUT = Path("tests/fixtures")
OUT.mkdir(parents=True, exist_ok=True)
BOOKS = [("draftkings", "DraftKings"), ("fanduel", "FanDuel"), ("betmgm", "BetMGM"), ("caesars", "Caesars")]

g = pd.read_csv(f"{BASE}/schedules/games.csv")
for c in ("home_team", "away_team"):
    g[c] = g[c].replace(RELOC)
g["gameday"] = pd.to_datetime(g.gameday)
season, wk = current_week(g)
up = g[(g.season == season) & (g.week == wk) & g.result.isna() & g.home_moneyline.notna()]


def jitter(price, spread=12):
    p = int(price + random.choice([-1, 1]) * random.randint(0, spread))
    if -100 < p < 100:
        p = 100 if p >= 0 else -105
    return p


events, lines = [], []
for r in up.itertuples():
    eid = uuid.uuid4().hex
    ko = pd.Timestamp(f"{r.gameday:%Y-%m-%d} {r.gametime}", tz="America/New_York").tz_convert("UTC")
    home, away = ABBR_TO_FULL[r.home_team], ABBR_TO_FULL[r.away_team]
    ev = {"id": eid, "sport_key": "americanfootball_nfl", "commence_time": ko.strftime("%Y-%m-%dT%H:%M:%SZ"),
          "home_team": home, "away_team": away}
    events.append(ev)
    bms = []
    for key, title in BOOKS:
        sp_shift = random.choice([0, 0, 0.5, -0.5])
        tot_shift = random.choice([0, 0, 0.5, -0.5])
        bms.append({"key": key, "title": title, "markets": [
            {"key": "h2h", "last_update": ev["commence_time"], "outcomes": [
                {"name": home, "price": jitter(r.home_moneyline)}, {"name": away, "price": jitter(r.away_moneyline)}]},
            {"key": "spreads", "outcomes": [
                {"name": home, "price": jitter(-110, 6), "point": -r.spread_line + sp_shift},
                {"name": away, "price": jitter(-110, 6), "point": r.spread_line - sp_shift}]},
            {"key": "totals", "outcomes": [
                {"name": "Over", "price": jitter(-110, 6), "point": r.total_line + tot_shift},
                {"name": "Under", "price": jitter(-110, 6), "point": r.total_line + tot_shift}]},
        ]})
    lines.append({**ev, "bookmakers": bms})
(OUT / "events.json").write_text(json.dumps(events))
(OUT / "lines.json").write_text(json.dumps(lines))

# props for the last game of the week
stats = pd.read_parquet(f"{BASE}/stats_player/stats_player_week_{season}.parquet")
stats["team"] = stats.team.replace(RELOC)
last = up.sort_values(["gameday", "gametime"]).iloc[-1]
ev = next(e for e in lines if e["home_team"] == ABBR_TO_FULL[last.home_team])
markets = {"player_pass_yds": ("passing_yards", "QB"), "player_pass_tds": ("passing_tds", "QB"),
           "player_rush_yds": ("rushing_yards", "RB"), "player_receptions": ("receptions", None),
           "player_reception_yds": ("receiving_yards", None)}
bms = []
for key, title in BOOKS:
    mks = []
    for mk, (col, pos) in markets.items():
        outs = []
        for team in (last.home_team, last.away_team):
            s = stats[(stats.team == team)]
            if pos:
                s = s[s.position == pos]
            top = s.groupby("player_display_name")[col].mean().sort_values(ascending=False).head(1 if pos else 2)
            for name, avg in top.items():
                line = round(avg * 2) / 2 + 0.5 if col != "passing_tds" else 1.5
                outs += [{"name": "Over", "description": name, "price": jitter(-112, 10), "point": line},
                         {"name": "Under", "description": name, "price": jitter(-108, 10), "point": line}]
        mks.append({"key": mk, "outcomes": outs})
    td = []
    for team in (last.home_team, last.away_team):
        s = stats[(stats.team == team) & stats.position.isin(["RB", "WR", "TE"])]
        for name in s.groupby("player_display_name").anytime_td.mean().sort_values(ascending=False).head(3).index \
                if "anytime_td" in s else s.groupby("player_display_name").receiving_tds.sum().sort_values(ascending=False).head(3).index:
            td.append({"name": "Yes", "description": name, "price": jitter(+180, 60)})
    mks.append({"key": "player_anytime_td", "outcomes": td})
    bms.append({"key": key, "title": title, "markets": mks})
(OUT / f"props_{ev['id']}.json").write_text(json.dumps({**{k: ev[k] for k in ("id", "commence_time", "home_team", "away_team")},
                                                        "bookmakers": bms}))

# weather for outdoor / retractable stadiums
wx = {}
for r in up.itertuples():
    if r.roof in ("dome", "closed") and r.stadium_id not in RETRACTABLE:
        continue
    ko = pd.Timestamp(f"{r.gameday:%Y-%m-%d} {r.gametime}", tz="America/New_York").tz_convert("UTC").floor("h")
    hours = pd.date_range(ko - pd.Timedelta(hours=6), periods=14, freq="h")
    base_t = random.randint(18, 60)
    wind = random.choice([4, 8, 12, 17, 21])
    wx[r.stadium_id] = {"hourly": {
        "time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
        "temperature_2m": [base_t + random.randint(-2, 2) for _ in hours],
        "apparent_temperature": [base_t - wind // 3 for _ in hours],
        "precipitation_probability": [random.choice([0, 10, 20, 60, 80]) for _ in hours],
        "precipitation": [random.choice([0, 0, 0.02, 0.08]) for _ in hours],
        "snowfall": [random.choice([0, 0, 0, 0.6]) if base_t < 32 else 0 for _ in hours],
        "wind_speed_10m": [wind + random.randint(-2, 2) for _ in hours],
        "wind_gusts_10m": [wind + 8 + random.randint(0, 4) for _ in hours]}}
(OUT / "weather.json").write_text(json.dumps(wx))
print(f"Synthetic fixtures for {season} week {wk}: {len(lines)} games, props for "
      f"{last.away_team} @ {last.home_team}, weather for {len(wx)} stadiums")
