"""The win-probability model as a quiet second opinion, with live injuries from Sleeper."""
from pathlib import Path

import joblib
import pandas as pd

from core.injuries import apply_live, fetch_sleeper_players, is_out

ROOT = Path(__file__).resolve().parents[1]


def load():
    bundle = joblib.load(ROOT / "models" / "fourth_down_model.joblib")
    week = pd.read_csv(ROOT / "data" / "week_predictions.csv", parse_dates=["gameday"])
    starters = pd.read_csv(ROOT / "data" / "week_starters.csv")
    return bundle, week, starters


def with_live_injuries(bundle, week, starters, players):
    """Re-score with live statuses. Returns (week, starter statuses, summary)."""
    return apply_live(week, starters, players, bundle["model"], bundle["features"])


def injury_notes(status, game_id):
    """Short list of starters out/doubtful for a game, QBs first."""
    if status is None:
        return []
    s = status[(status.game_id == game_id)].copy()
    s = s[is_out(s) | (s.status == "Questionable")]
    s["order"] = (~s.is_qb).astype(int) * 10 + s.status.map({"Out": 0, "Doubtful": 1, "Questionable": 2}).fillna(3)
    return [f"{r.team} {r.player_name} ({r.pos}{', starting QB' if r.is_qb else ''}): {r.status}"
            for _, r in s.sort_values("order").iterrows()]
