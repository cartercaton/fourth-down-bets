"""Rank one sportsbook's bets by value: compare its price with the fair price from every OTHER book.

For each two-sided line (moneyline, a spread at one number, a total at one number, a player prop at one
number) we remove each book's cut (no-vig), average across the other books to get a fair probability,
then score the chosen book's price:  EV per $1 = fair_prob x decimal_odds - 1.
"""
from statistics import NormalDist

import numpy as np
import pandas as pd

from core.odds_math import implied_prob, no_vig, to_decimal
from core.teams import FULL_TO_ABBR

N = NormalDist()

# Typical game-to-game spread (standard deviation) of each outcome, used to compare nearby numbers
# (e.g. Over 252.5 at one book vs Over 254.5 at another). Rough NFL rules of thumb.
def sigma(group, line):
    kind = group[0]
    if kind == "spreads":
        return 13.5
    if kind == "totals":
        return 13.0
    market = group[1]
    line = abs(line) if line is not None and not pd.isna(line) else 0
    return {"player_pass_yds": 60.0,
            "player_rush_yds": max(12.0, 0.5 * line),
            "player_reception_yds": max(12.0, 0.55 * line),
            "player_receptions": max(1.2, 0.35 * line + 0.6),
            "player_pass_tds": 0.9}.get(market, max(1.0, 0.5 * line))


MAX_GAP = 0.75  # only borrow other books' numbers within 0.75 standard deviations of the chosen book's number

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
            group, line, over = ("h2h",), None, is_home
        elif r.market == "spreads" and not pd.isna(r.point):
            hp = r.point if is_home else -r.point  # the home team's number identifies the line
            key, side, label, kind = ("spreads", hp), "home" if is_home else "away", f"{team} {r.point:+g}", "Spread"
            group, line, over = ("spreads",), -hp, is_home  # home covers when home margin > -hp
        elif r.market == "totals" and not pd.isna(r.point):
            key, side, label, kind = ("totals", r.point), r.name, f"{r.name} {r.point:g}", "Total"
            group, line, over = ("totals",), r.point, r.name == "Over"
        else:
            continue
        rows.append({"event_id": r.event_id, "game": game, "kickoff": r.commence_time, "kind": kind,
                     "player": None, "fetched_at": fetched_at,
                     "line_key": key, "group": group, "line": line, "over": over,
                     "side": side, "bet": label, "book": r.book, "book_title": r.book_title,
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
                     "group": ("prop", r.market, r.player), "line": r.point, "over": r.side == "Over",
                     "bet": f"{r.player} {r.side} {r.point:g} {unit}", "book": r.book, "book_title": r.book_title,
                     "price": r.price})
    return pd.DataFrame(rows)


def rank(offers, book, min_books=2):
    """Score every offer at `book` against the no-vig consensus of the other books.

    Moneylines are compared directly. Spreads, totals and props are compared even when books post different
    numbers: each book's no-vig Over chance at its own number tells us where it centres the outcome
    (mean = line + sd x z), we average those centres across the other books, then price the chosen book's
    number from that average.
    """
    if offers.empty:
        return pd.DataFrame()
    # per book and exact line: no-vig chance of the "over" side (home for moneylines and spreads)
    pairs = []
    for (ev, key, bk), g in offers.groupby(["event_id", "line_key", "book"], sort=False):
        if g.over.nunique() != 2 or len(g) != 2:
            continue
        o, u = g[g.over].iloc[0], g[~g.over].iloc[0]
        p_over, _ = no_vig(implied_prob(o.price), implied_prob(u.price))
        pairs.append({"event_id": ev, "group": o.group, "line": o.line, "book": bk, "p_over": p_over})
    pairs = pd.DataFrame(pairs)
    if pairs.empty:
        return pd.DataFrame()
    pairs["is_ml"] = pairs.group.map(lambda g: g[0] == "h2h")
    pairs["sd"] = [np.nan if ml else sigma(g, l) for g, l, ml in zip(pairs.group, pairs.line, pairs.is_ml)]
    pairs["center"] = [np.nan if ml else l + sd * N.inv_cdf(min(max(p, 1e-4), 1 - 1e-4))
                       for l, sd, p, ml in zip(pairs.line, pairs.sd, pairs.p_over, pairs.is_ml)]
    others = pairs[pairs.book != book]
    by_group = {k: g for k, g in others.groupby(["event_id", "group"], sort=False)}

    rows = []
    for r in offers[offers.book == book].itertuples():
        g = by_group.get((r.event_id, r.group))
        if g is None:
            continue
        if r.group[0] == "h2h":
            n, fair_over, exact = g.book.nunique(), g.p_over.mean(), True
        else:
            sd = sigma(r.group, r.line)
            near = g[(g.line - r.line).abs() <= MAX_GAP * sd]
            if near.empty:
                continue
            n = near.book.nunique()
            fair_over = 1 - N.cdf((r.line - near.center.mean()) / sd)
            exact = bool((near.line == r.line).all())
        if n < min_books:
            continue
        rows.append({**r._asdict(), "fair_prob": fair_over if r.over else 1 - fair_over, "n_books": n,
                     "same_number": exact})
    mine = pd.DataFrame(rows).drop(columns=["Index"], errors="ignore")
    if mine.empty:
        return mine
    mine["decimal"] = mine.price.map(to_decimal)
    mine["breakeven"] = mine.price.map(implied_prob)
    mine["ev"] = mine.fair_prob * mine.decimal - 1
    mine["edge_pts"] = (mine.fair_prob - mine.breakeven) * 100
    return mine.sort_values("ev", ascending=False).reset_index(drop=True)
