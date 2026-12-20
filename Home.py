import pandas as pd
import streamlit as st

import fresh
fresh.ensure()
import app_data as D
from core import board
from core.odds_math import fmt_american, to_american
from core.second_opinion import injury_notes
from core.weather import short

st.set_page_config(page_title="Fourth Down Bets · Game Board", page_icon="🏈", layout="wide")
st.title("🏈 Game Board")

lines, events, src, season, wk = D.lines()
st.markdown(f"**{season} Week {wk}** · best available prices, fair win chances, weather and injuries for every game.")
D.source_banner(src)

if lines.empty:
    st.warning("No upcoming games with odds right now. Check back once next week's lines are posted.")
    D.sidebar_footer()
    st.stop()

my_books = D.book_picker(lines)
sched = D.schedule()
matched = board.match_games(events, sched)
model_week, inj_status, inj_info = D.model_view()
model_by_game = model_week.set_index("game_id") if len(model_week) else pd.DataFrame()

with st.expander("📘 How to read the board"):
    st.markdown(
        """
- **Best price:** the best odds any sportsbook is offering on that side, and which book has it. Shopping for the best price is the simplest edge a bettor has.
- **Fair win %:** the betting market's win chance with the sportsbooks' built-in cut removed (averaged across books).
- **🤖 Model:** our win-probability model, shown as a second opinion. When it disagrees with the market by 10+ points, check the news: the market usually knows something.
- **Weather** is the forecast at kickoff for outdoor games. **Injuries** are live from Sleeper: starters listed Out or Doubtful.
"""
    )

st.sidebar.header("Filters")
only_flags = st.sidebar.checkbox("Only games with weather or injury flags")
sort = st.sidebar.radio("Sort by", ["Kickoff", "Closest games", "Biggest favorite"])

cards = []
for ev_id in lines.event_id.unique():
    s = board.game_summary(lines, ev_id, my_books)
    row = matched.get(ev_id)
    if row is None and ev_id.startswith("nfl_"):
        m = sched[sched.game_id == ev_id[4:]]
        row = m.iloc[0] if len(m) else None
    s["game_id"] = row.game_id if row is not None else None
    s["cond"] = D.game_weather(row.stadium_id, row.roof, s["kickoff"].isoformat()) if row is not None else \
        {"setting": "Unknown", "fc": None, "flags": []}
    s["inj"] = injury_notes(inj_status, s["game_id"]) if s["game_id"] else []
    s["model"] = model_by_game.loc[s["game_id"], "model_prob"] if s["game_id"] in model_by_game.index else None
    cards.append(s)

if only_flags:
    cards = [c for c in cards if c["cond"]["flags"] or any(("Out" in x or "Doubtful" in x) for x in c["inj"])]
key = {"Kickoff": lambda c: c["kickoff"], "Closest games": lambda c: abs(c["fair_home_prob"] - 0.5),
       "Biggest favorite": lambda c: -abs(c["fair_home_prob"] - 0.5)}[sort]
cards.sort(key=key)


def offer(o, kind):
    if not o:
        return "—"
    if kind == "ml":
        return f"**{fmt_american(o['price'])}** · {o['book']}"
    pt = o["point"]
    pts = f"{pt:+g}" if kind == "spread" else f"{pt:g}"
    return f"**{pts}** ({fmt_american(o['price'])}) · {o['book']}"


cols = st.columns(2)
for i, c in enumerate(cards):
    ko = c["kickoff"].tz_convert(D.CT)
    with cols[i % 2]:
        with st.container(border=True):
            st.markdown(f"#### {c['away_abbr']} @ {c['home_abbr']}")
            nb = f"{c['books']} of your books" if my_books else f"{c['books']} book{'s' if c['books'] != 1 else ''}"
            st.caption(f"{ko:%a %b %d · %I:%M %p} CT · {nb}")
            st.markdown(
                f"| | {c['away_abbr']} | {c['home_abbr']} |\n|---|---|---|\n"
                f"| Moneyline | {offer(c['ml_away'], 'ml')} | {offer(c['ml_home'], 'ml')} |\n"
                f"| Spread | {offer(c['sp_away'], 'spread')} | {offer(c['sp_home'], 'spread')} |\n"
                f"| Total | Over {offer(c['over'], 'total')} | Under {offer(c['under'], 'total')} |")
            fh = c["fair_home_prob"]
            fav, fp = (c["home_abbr"], fh) if fh >= 0.5 else (c["away_abbr"], 1 - fh)
            line = f"**Fair win %:** {fav} {fp:.0%} (fair odds {fmt_american(to_american(fp))})"
            if c["model"] is not None and not pd.isna(c["model"]):
                mp = c["model"] if fav == c["home_abbr"] else 1 - c["model"]
                gap = abs(mp - fp) * 100
                flag = " · 🔎 big gap, check the news" if gap >= 10 else (" · ✅ agrees" if gap < 5 else "")
                line += f"  \n**🤖 Model:** {fav} {mp:.0%}{flag}"
            st.markdown(line)
            cond = c["cond"]
            wline = f"**Weather:** {short(cond)}" + (f" · {cond['setting']}" if cond["setting"].startswith("Retractable") else "")
            st.markdown(wline + ("  \n" + " · ".join(cond["flags"]) if cond["flags"] else ""))
            if c["inj"]:
                with st.expander(f"🩺 Injuries: {len(c['inj'])} starter{'s' if len(c['inj']) != 1 else ''} out or questionable"):
                    st.markdown("\n".join(f"- {x}" for x in c["inj"]))
            if st.button("➕ Track a bet on this game", key=f"track_{c['event_id']}"):
                st.session_state["prefill"] = {"game_id": c["game_id"]}
                st.switch_page("pages/4_Bet_Tracker.py")

if inj_info.get("live"):
    st.caption(f"🩺 Injuries live from Sleeper as of {inj_info['as_of']}.")
D.sidebar_footer()
