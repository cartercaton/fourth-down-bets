"""Schedules, scores and player game logs from nflverse (public, on GitHub)."""
import re
import unicodedata

import numpy as np
import pandas as pd

BASE = "https://github.com/nflverse/nflverse-data/releases/download"
RELOC = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b")


def norm_name(name):
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", "", s.replace("-", " ").replace(".", ""))
    return " ".join(SUFFIX.sub("", s).split())


def schedule():
    g = pd.read_csv(f"{BASE}/schedules/games.csv")
    for c in ("home_team", "away_team"):
        g[c] = g[c].replace(RELOC)
    g["gameday"] = pd.to_datetime(g.gameday)
    return g


def current_week(g):
    """(season, week) of the next unplayed games."""
    up = g[g.result.isna() & (g.gameday >= pd.Timestamp.now().normalize() - pd.Timedelta(days=1))]
    if up.empty:
        last = g[g.result.notna()].iloc[-1]
        return int(last.season), int(last.week)
    first = up.sort_values("gameday").iloc[0]
    return int(first.season), int(first.week)


def player_weeks(season):
    d = pd.read_parquet(f"{BASE}/stats_player/stats_player_week_{season}.parquet")
    d["team"] = d.team.replace(RELOC)
    d["anytime_td"] = ((d.rushing_tds.fillna(0) + d.receiving_tds.fillna(0)) > 0).astype(int)
    d["name_norm"] = d.player_display_name.map(norm_name)
    return d


def player_log(stats, player, teams=None):
    """A player's game log this season, newest first (matched by normalized name, optionally within teams)."""
    n = norm_name(player)
    log = stats[stats.name_norm == n]
    if teams is not None and log.team.nunique() > 1:
        log = log[log.team.isin(teams)]
    return log.sort_values("week", ascending=False)


def prop_trend(log, stat, line, last_n=10):
    """Average and how often the player went over the line in recent games."""
    vals = log[stat].dropna().head(last_n)
    if vals.empty or line is None or np.isnan(line):
        return {"games": len(vals), "avg": vals.mean() if len(vals) else np.nan, "over_rate": np.nan}
    return {"games": len(vals), "avg": vals.mean(), "over_rate": (vals > line).mean(),
            "last5_avg": vals.head(5).mean()}
