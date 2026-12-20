"""Turn the raw odds table into per-game summaries: best prices, consensus probability, book hold."""
import numpy as np
import pandas as pd

from core.odds_math import better_price, hold, implied_prob, no_vig
from core.teams import FULL_TO_ABBR


def match_games(lines_or_events, schedule):
    """Map Odds API events to nflverse games (by teams and date). Returns event_id -> schedule row."""
    out = {}
    for ev in lines_or_events:
        h, a = FULL_TO_ABBR.get(ev["home_team"]), FULL_TO_ABBR.get(ev["away_team"])
        t = pd.Timestamp(ev["commence_time"]).tz_convert("America/New_York").tz_localize(None).normalize()
        cand = schedule[(schedule.home_team == h) & (schedule.away_team == a) &
                        ((schedule.gameday - t).abs() <= pd.Timedelta(days=1))]
        if len(cand):
            out[ev["id"]] = cand.iloc[0]
    return out


def best(df, side_name, prefer="high_point"):
    """Best available offer for one side: better number first, then better price."""
    s = df[df.name == side_name]
    if s.empty:
        return None
    if prefer == "price" or s.point.isna().all():
        r = max(s.itertuples(), key=lambda x: (1 + (100 / -x.price if x.price < 0 else x.price / 100)))
    else:
        sign = 1 if prefer == "high_point" else -1
        top = s[s.point * sign == (s.point * sign).max()]
        r = max(top.itertuples(), key=lambda x: (1 + (100 / -x.price if x.price < 0 else x.price / 100)))
    return {"price": r.price, "point": r.point, "book": r.book_title}


def consensus_home_prob(ml):
    """Average no-vig home win probability across books."""
    probs = []
    for _, b in ml.groupby("book"):
        h, a = b[b.name == b.home.iloc[0]], b[b.name == b.away.iloc[0]]
        if len(h) and len(a):
            probs.append(no_vig(implied_prob(h.price.iloc[0]), implied_prob(a.price.iloc[0]))[0])
    return float(np.mean(probs)) if probs else np.nan


def mine(df, books):
    """Keep only the sportsbooks the user picked (None or empty = every book)."""
    return df if not books else df[df.book.isin(books)]


def game_summary(lines, event_id, books=None):
    """Best prices come from the user's books; the fair win % still uses every book (the whole market)."""
    g_all = lines[lines.event_id == event_id]
    home, away = g_all.home.iloc[0], g_all.away.iloc[0]
    g = mine(g_all, books)
    ml, sp, tot = g[g.market == "h2h"], g[g.market == "spreads"], g[g.market == "totals"]
    ml_all = g_all[g_all.market == "h2h"]
    sp_all, tot_all = g_all[g_all.market == "spreads"], g_all[g_all.market == "totals"]
    main_spread = sp_all[sp_all.name == home].point.median() if len(sp_all) else np.nan
    main_total = tot_all.point.median() if len(tot_all) else np.nan
    return {
        "event_id": event_id, "home": home, "away": away, "kickoff": g.commence_time.iloc[0],
        "home_abbr": FULL_TO_ABBR.get(home, home), "away_abbr": FULL_TO_ABBR.get(away, away),
        "books": g.book.nunique(),
        "ml_home": best(ml, home, "price"), "ml_away": best(ml, away, "price"),
        "sp_home": best(sp, home, "high_point"), "sp_away": best(sp, away, "high_point"),
        "over": best(tot, "Over", "low_point"), "under": best(tot, "Under", "high_point"),
        "main_spread": main_spread, "main_total": main_total,
        "fair_home_prob": consensus_home_prob(ml_all),
    }


def book_grid(lines, event_id):
    """One row per sportsbook with every price for the game, plus the book's hold on the moneyline."""
    g = lines[lines.event_id == event_id]
    home, away = g.home.iloc[0], g.away.iloc[0]
    rows = []
    for (book, title), b in g.groupby(["book", "book_title"]):
        def pick(market, name):
            x = b[(b.market == market) & (b.name == name)]
            return (x.price.iloc[0], x.point.iloc[0]) if len(x) else (np.nan, np.nan)
        mh, ma = pick("h2h", home), pick("h2h", away)
        sh, sa = pick("spreads", home), pick("spreads", away)
        ov, un = pick("totals", "Over"), pick("totals", "Under")
        rows.append({"book": title, "ml_away": ma[0], "ml_home": mh[0], "sp_away": sa, "sp_home": sh,
                     "over": ov, "under": un,
                     "hold": hold(mh[0], ma[0]) if not (np.isnan(mh[0]) or np.isnan(ma[0])) else np.nan})
    return pd.DataFrame(rows), home, away


def best_props(pt, books=None):
    """Best Over/Under (or Yes) per player and market from the user's books, with the consensus no-vig
    probability of the Over from every book."""
    out = []
    for (market, player), g in pt.groupby(["market", "player"]):
        line = g.point.median() if g.point.notna().any() else np.nan
        at = g[g.point == line] if g.point.notna().any() else g
        my = mine(at, books)
        o, u = my[my.side.isin(["Over", "Yes"])], my[my.side.isin(["Under", "No"])]
        bo = max(o.itertuples(), key=lambda x: 1 + (100 / -x.price if x.price < 0 else x.price / 100)) if len(o) else None
        bu = max(u.itertuples(), key=lambda x: 1 + (100 / -x.price if x.price < 0 else x.price / 100)) if len(u) else None
        fair = []
        for _, bk in at.groupby("book"):
            oo, uu = bk[bk.side.isin(["Over", "Yes"])], bk[bk.side.isin(["Under", "No"])]
            if len(oo) and len(uu):
                fair.append(no_vig(implied_prob(oo.price.iloc[0]), implied_prob(uu.price.iloc[0]))[0])
        out.append({"market": market, "player": player, "line": line,
                    "over_price": bo.price if bo else np.nan, "over_book": bo.book_title if bo else "",
                    "under_price": bu.price if bu else np.nan, "under_book": bu.book_title if bu else "",
                    "fair_over": np.mean(fair) if fair else np.nan,  # needs both sides to remove the book's cut
                    "breakeven_over": implied_prob(bo.price) if bo else np.nan,
                    "books": my.book.nunique()})
    return pd.DataFrame(out)
