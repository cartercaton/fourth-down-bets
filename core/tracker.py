"""Bet tracker: grade bets against final scores and player stats."""
import numpy as np
import pandas as pd

from core.nflverse import norm_name
from core.odds_math import profit

COLUMNS = ["placed", "game_id", "game", "kind", "selection", "player", "market", "line", "odds", "stake", "book", "notes"]
KINDS = ["Moneyline", "Spread", "Total", "Player prop"]
PROP_STATS = {"Passing yards": "passing_yards", "Passing TDs": "passing_tds", "Rushing yards": "rushing_yards",
              "Receptions": "receptions", "Receiving yards": "receiving_yards", "Anytime TD": "anytime_td"}


def empty():
    return pd.DataFrame(columns=COLUMNS)


def grade_one(b, games, stats):
    """Return (result, profit). result in Win / Loss / Push / Void / Pending."""
    g = games[games.game_id == b.game_id]
    if g.empty or pd.isna(g.iloc[0].result):
        return "Pending", 0.0
    g = g.iloc[0]
    hs, as_ = g.home_score, g.away_score
    stake, odds = float(b.stake), float(b.odds)
    kind = b.kind
    if kind == "Moneyline":
        if hs == as_:
            return "Push", 0.0
        winner = g.home_team if hs > as_ else g.away_team
        won = b.selection == winner
    elif kind == "Spread":
        mine, theirs = (hs, as_) if b.selection == g.home_team else (as_, hs)
        margin = mine + float(b.line) - theirs
        if margin == 0:
            return "Push", 0.0
        won = margin > 0
    elif kind == "Total":
        total = hs + as_
        if total == float(b.line):
            return "Push", 0.0
        won = (total > float(b.line)) == (b.selection == "Over")
    else:  # player prop
        stat = PROP_STATS.get(b.market)
        row = stats[(stats.game_id == b.game_id) & (stats.name_norm == norm_name(b.player))] if stats is not None else pd.DataFrame()
        if row.empty or stat is None:
            return "Void", 0.0  # player didn't play (books usually void these) or stat not available yet
        val = float(row.iloc[0][stat])
        if b.market == "Anytime TD":
            won = (val > 0) == (b.selection in ("Yes", "Over"))
        else:
            if val == float(b.line):
                return "Push", 0.0
            won = (val > float(b.line)) == (b.selection == "Over")
    return ("Win", profit(odds, stake)) if won else ("Loss", -stake)


def grade(bets, games, stats):
    if bets.empty:
        return bets.assign(result=[], profit=[])
    res = [grade_one(b, games, stats) for b in bets.itertuples()]
    return bets.assign(result=[r[0] for r in res], profit=[round(r[1], 2) for r in res])


def summary(graded):
    done = graded[graded.result.isin(["Win", "Loss", "Push"])]
    risked = done[done.result != "Push"].stake.astype(float).sum()  # pushes return the stake
    return {"bets": len(graded), "settled": len(done), "wins": int((done.result == "Win").sum()),
            "losses": int((done.result == "Loss").sum()), "pushes": int((done.result == "Push").sum()),
            "profit": float(done.profit.sum()), "roi": float(done.profit.sum() / risked) if risked else np.nan,
            "pending": int((graded.result == "Pending").sum())}
