"""Rank one sportsbook's bets by value: compare its price with the fair price from every OTHER book.

For each two-sided line (moneyline, a spread at one number, a total at one number, a player prop at one
number) we remove each book's cut (no-vig), average across the other books to get a fair probability,
then score the chosen book's price:  EV per $1 = fair_prob x decimal_odds - 1.
"""
import numpy as np
import pandas as pd

from core.odds_math import implied_prob, no_vig, to_decimal
from core.teams import FULL_TO_ABBR

PROP_UNITS = {"player_pass_yds": "pass yds", "player_rush_yds": "rush yds", "player_reception_yds": "rec yds",
              "player_receptions": "receptions", "player_pass_tds": "pass TDs", "player_anytime_td": "anytime TD"}


def offers_from_lines(lines, fetched_at=None):
    """One row per offer: event, line_key (what makes two prices comparable), side, label, book, price."""
    rows = []
    for r in lines.itertuples():
        home, away = FULL_TO_ABBR.get(r.home, r.home), FULL_TO_ABBR.get(r.away, r.away)
        game = f"{away} @ {home}"
        is_home = r.name == r.home
        team = home if is_home else away
        if r.market == "h2h":
            key, side, label, kind = ("h2h",), "home" if is_home else "away", f"{team} moneyline", "Moneyline"
        elif r.market == "spreads" and not pd.isna(r.point):
            hp = r.point if is_home else -r.point  # the home team's number identifies the line
            key, side, label, kind = ("spreads", hp), "home" if is_home else "away", f"{team} {r.point:+g}", "Spread"
        elif r.market == "totals" and not pd.isna(r.point):
            key, side, label, kind = ("totals", r.point), r.name, f"{r.name} {r.point:g}", "Total"
        else:
            continue
        rows.append({"event_id": r.event_id, "game": game, "kickoff": r.commence_time, "kind": kind,
                     "player": None, "fetched_at": fetched_at,
                     "line_key": key, "side": side, "bet": label, "book": r.book, "book_title": r.book_title,
                     "price": r.price})
    return pd.DataFrame(rows)


def offers_from_props(pt, event_id, game, kickoff, fetched_at=None):
    rows = []
    for r in pt.itertuples():
        if r.side not in ("Over", "Under") or pd.isna(r.point):
            continue  # Yes-only props (anytime TD) have no other side, so the cut can't be removed
        unit = PROP_UNITS.get(r.market, r.market)
        rows.append({"event_id": event_id, "game": game, "kickoff": kickoff, "kind": "Player prop",
                     "player": r.player, "fetched_at": fetched_at,
                     "line_key": ("prop", r.market, r.player, r.point), "side": r.side,
                     "bet": f"{r.player} {r.side} {r.point:g} {unit}", "book": r.book, "book_title": r.book_title,
                     "price": r.price})
    return pd.DataFrame(rows)


def rank(offers, book, min_books=2):
    """Score every offer at `book` against the no-vig consensus of the other books."""
    if offers.empty:
        return pd.DataFrame()
    # no-vig probability of each side, per book, for lines where that book posts both sides
    fair_rows = []
    for (ev, key, bk), g in offers.groupby(["event_id", "line_key", "book"], sort=False):
        if g.side.nunique() != 2 or len(g) != 2:
            continue
        a, b = g.iloc[0], g.iloc[1]
        pa, pb = no_vig(implied_prob(a.price), implied_prob(b.price))
        fair_rows += [{"event_id": ev, "line_key": key, "book": bk, "side": a.side, "p": pa},
                      {"event_id": ev, "line_key": key, "book": bk, "side": b.side, "p": pb}]
    fair = pd.DataFrame(fair_rows)
    if fair.empty:
        return pd.DataFrame()
    others = fair[fair.book != book].groupby(["event_id", "line_key", "side"]).agg(
        fair_prob=("p", "mean"), n_books=("book", "nunique")).reset_index()
    mine = offers[offers.book == book].merge(others, on=["event_id", "line_key", "side"], how="inner")
    mine = mine[mine.n_books >= min_books].copy()
    if mine.empty:
        return mine
    mine["decimal"] = mine.price.map(to_decimal)
    mine["breakeven"] = mine.price.map(implied_prob)
    mine["ev"] = mine.fair_prob * mine.decimal - 1
    mine["edge_pts"] = (mine.fair_prob - mine.breakeven) * 100
    return mine.sort_values("ev", ascending=False).reset_index(drop=True)
