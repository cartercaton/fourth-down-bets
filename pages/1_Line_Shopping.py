import numpy as np
import pandas as pd
import streamlit as st

import fresh
fresh.ensure()
import app_data as D
from core import board
from core.odds_math import fmt_american, implied_prob

st.set_page_config(page_title="Line Shopping · Fourth Down Bets", page_icon="🛒", layout="wide")
st.title("🛒 Line shopping")
st.markdown("Every sportsbook's prices for one game, side by side. **Green = the best price** "
            "(among your books, if you picked any in the sidebar).")

lines, events, src, season, wk = D.lines()
D.source_banner(src)
if lines.empty:
    st.warning("No games with odds right now.")
    D.sidebar_footer()
    st.stop()

my_books = D.book_picker(lines)
games = lines.drop_duplicates("event_id").sort_values("commence_time")
labels = {r.event_id: f"{r.away} @ {r.home} · {r.commence_time.tz_convert(D.CT):%a %I:%M %p} CT" for r in games.itertuples()}
ev = st.selectbox("Game", list(labels), format_func=labels.get)
grid, home, away = board.book_grid(board.mine(lines, my_books), ev) if len(board.mine(lines[lines.event_id == ev], my_books)) \
    else board.book_grid(lines, ev)
if my_books and not len(board.mine(lines[lines.event_id == ev], my_books)):
    st.warning("None of your books have odds for this game yet, so every book is shown.")
from core.teams import FULL_TO_ABBR
home, away = FULL_TO_ABBR.get(home, home), FULL_TO_ABBR.get(away, away)


def fmt_pp(pp, spread=False, total_side=None):
    price, point = pp
    if pd.isna(price):
        return "—"
    pt = f"{point:+g}" if spread else (f"{total_side} {point:g}" if total_side else "")
    return f"{pt} ({fmt_american(price)})".strip()


def dec(a):
    return np.nan if pd.isna(a) else 1 + (100 / -a if a < 0 else a / 100)


show = pd.DataFrame({
    "Sportsbook": grid.book,
    f"{away} ML": grid.ml_away.map(fmt_american),
    f"{home} ML": grid.ml_home.map(fmt_american),
    f"{away} spread": grid.sp_away.map(lambda x: fmt_pp(x, spread=True)),
    f"{home} spread": grid.sp_home.map(lambda x: fmt_pp(x, spread=True)),
    "Over": grid.over.map(lambda x: fmt_pp(x, total_side="O")),
    "Under": grid.under.map(lambda x: fmt_pp(x, total_side="U")),
    "Book's cut (ML)": grid.hold.map(lambda h: f"{h:.1%}" if not pd.isna(h) else "—"),
})


def best_mask(col_values, key):
    vals = [key(v) for v in col_values]
    m = np.nanmax([v for v in vals if not pd.isna(v)]) if any(not pd.isna(v) for v in vals) else None
    return [m is not None and not pd.isna(v) and v == m for v in vals]


masks = {
    f"{away} ML": best_mask(grid.ml_away, dec), f"{home} ML": best_mask(grid.ml_home, dec),
    f"{away} spread": best_mask(grid.sp_away, lambda x: np.nan if pd.isna(x[1]) else x[1] * 100 + dec(x[0])),
    f"{home} spread": best_mask(grid.sp_home, lambda x: np.nan if pd.isna(x[1]) else x[1] * 100 + dec(x[0])),
    "Over": best_mask(grid.over, lambda x: np.nan if pd.isna(x[1]) else -x[1] * 100 + dec(x[0])),
    "Under": best_mask(grid.under, lambda x: np.nan if pd.isna(x[1]) else x[1] * 100 + dec(x[0])),
    "Book's cut (ML)": best_mask(grid.hold, lambda h: np.nan if pd.isna(h) else -h),
}


def style(df):
    out = pd.DataFrame("", index=df.index, columns=df.columns)
    for col, m in masks.items():
        out.loc[[i for i, f in zip(df.index, m) if f], col] = "background-color: rgba(163,230,53,0.25); font-weight: 600"
    return out


st.dataframe(show.style.apply(style, axis=None), hide_index=True, width="stretch")
st.caption("Spreads and totals: a better number beats a better price (for example, +3.5 beats +3). "
           "Book's cut = how much extra the book builds into its moneyline; lower is better for you.")

s = board.game_summary(lines, ev, my_books)
st.markdown("### Why shopping matters")
if s["ml_home"] and len(grid) > 1:
    worst = grid.ml_home.dropna().map(dec).idxmin()
    w_price, b_price = grid.ml_home[worst], s["ml_home"]["price"]
    st.markdown(
        f"For **{home}** on the moneyline, the best price is **{fmt_american(b_price)}** at {s['ml_home']['book']} and "
        f"the worst is **{fmt_american(w_price)}** at {grid.book[worst]}. To break even you'd need {home} to win "
        f"**{implied_prob(b_price):.1%}** of the time at the best price, versus **{implied_prob(w_price):.1%}** at the worst. "
        "Over a season, that difference adds up more than almost anything else a bettor controls.")
else:
    st.markdown("Add an Odds API key to compare sportsbooks. With one price per market, there's nothing to shop.")
D.sidebar_footer()
