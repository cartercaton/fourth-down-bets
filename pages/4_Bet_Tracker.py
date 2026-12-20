import io

import altair as alt
import pandas as pd
import streamlit as st

import fresh
fresh.ensure()
import app_data as D
from core import tracker
from core.nflverse import current_week
from core.odds_math import fmt_american, implied_prob

st.set_page_config(page_title="Bet Tracker · Fourth Down Bets", page_icon="📒", layout="wide")
st.title("📒 Bet tracker")
st.markdown("Log your bets and they're graded automatically from final scores and player stats.")
st.info("Your bets are kept **in this browser session only**. Use **Download** to save them and **Upload** to pick "
        "up where you left off.", icon="💾")

if "bets" not in st.session_state:
    st.session_state.bets = tracker.empty()
sched = D.schedule()
season, wk = current_week(sched)
season_games = sched[sched.season == season].sort_values(["week", "gameday", "gametime"])
labels = {r.game_id: f"Wk {r.week} · {r.away_team} @ {r.home_team} ({r.gameday:%b %d})" for r in season_games.itertuples()}

# ---------- add a bet ----------
pre = st.session_state.pop("prefill", {}) or {}
with st.expander("➕ Add a bet", expanded=bool(pre) or st.session_state.bets.empty):
    ids = list(labels)
    default_game = pre.get("game_id") if pre.get("game_id") in labels else \
        next((g for g in ids if g.startswith(f"{season}_{wk:02d}_")), ids[-1])
    c1, c2 = st.columns([2, 1])
    game_id = c1.selectbox("Game", ids, index=ids.index(default_game), format_func=labels.get)
    kind = c2.selectbox("Bet type", tracker.KINDS, index=tracker.KINDS.index(pre.get("kind", "Moneyline")))
    gr = season_games[season_games.game_id == game_id].iloc[0]
    player, market = "", ""
    c3, c4, c5, c6, c7 = st.columns([1.3, 1, 1, 1, 1.2])
    if kind in ("Moneyline", "Spread"):
        selection = c3.selectbox("Team", [gr.away_team, gr.home_team])
    elif kind == "Total":
        selection = c3.selectbox("Side", ["Over", "Under"])
    else:
        market = st.selectbox("Prop", list(tracker.PROP_STATS),
                              index=list(tracker.PROP_STATS).index(pre["market"]) if pre.get("market") in tracker.PROP_STATS else 0)
        player = st.text_input("Player (as listed, e.g. Patrick Mahomes)", value=pre.get("player", ""))
        selection = c3.selectbox("Side", ["Yes"] if market == "Anytime TD" else ["Over", "Under"])
    line = 0.0
    if kind != "Moneyline" and not (kind == "Player prop" and market == "Anytime TD"):
        line = c4.number_input("Line" + (" (your team's spread)" if kind == "Spread" else ""),
                               value=float(pre.get("line") or 0.0), step=0.5, format="%.1f")
    odds = c5.number_input("Odds (American)", value=-110, step=5)
    stake = c6.number_input("Stake ($)", value=10.0, min_value=0.0, step=5.0)
    book = c7.text_input("Sportsbook", value="")
    if st.button("Add bet", type="primary"):
        if kind == "Player prop" and not player.strip():
            st.error("Enter the player's name.")
        elif abs(odds) < 100:
            st.error("American odds are +100 or higher, or -100 or lower (for example -110 or +150).")
        else:
            new = pd.DataFrame([{"placed": D.today(), "game_id": game_id, "game": labels[game_id], "kind": kind,
                                 "selection": selection, "player": player.strip(), "market": market, "line": line,
                                 "odds": int(odds), "stake": stake, "book": book.strip(), "notes": ""}])
            st.session_state.bets = pd.concat([st.session_state.bets, new], ignore_index=True)
            st.success(f"Added. Break-even win rate at {fmt_american(odds)}: {implied_prob(odds):.1%}.")

bets = st.session_state.bets
if bets.empty:
    st.markdown("No bets yet. Add one above, or upload a file you saved earlier.")
else:
    stats = None
    if (bets.kind == "Player prop").any():
        try:
            stats = D.player_stats(season)
        except Exception:
            st.warning("Couldn't load player stats right now, so prop bets will show as Void until they load.")
    graded = tracker.grade(bets, sched, stats)
    s = tracker.summary(graded)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Record", f"{s['wins']}–{s['losses']}" + (f"–{s['pushes']}" if s["pushes"] else ""),
              f"{s['pending']} pending" if s["pending"] else None, delta_color="off")
    m2.metric("Profit", f"${s['profit']:,.2f}")
    m3.metric("ROI", "—" if pd.isna(s["roi"]) else f"{s['roi']:+.1%}", help="Profit ÷ money risked on settled bets")
    m4.metric("Bets logged", s["bets"])

    def describe(b):
        if b.kind == "Moneyline":
            return f"{b.selection} to win"
        if b.kind == "Spread":
            return f"{b.selection} {float(b.line):+g}"
        if b.kind == "Total":
            return f"{b.selection} {float(b.line):g}"
        return f"{b.player} {b.selection} {'' if b.market == 'Anytime TD' else f'{float(b.line):g} '}{b.market}"

    view = pd.DataFrame({
        "Placed": graded.placed, "Game": graded.game, "Bet": [describe(b) for b in graded.itertuples()],
        "Odds": graded.odds.map(fmt_american), "Stake": graded.stake.astype(float), "Book": graded.book,
        "Result": graded.result.map({"Win": "✅ Win", "Loss": "❌ Loss", "Push": "↔️ Push", "Void": "⚪ Void",
                                     "Pending": "⏳ Pending"}),
        "Profit": graded.profit,
    })
    st.dataframe(view, width="stretch", column_config={
        "Stake": st.column_config.NumberColumn(format="$%.2f"), "Profit": st.column_config.NumberColumn(format="$%.2f")})

    settled = graded[graded.result.isin(["Win", "Loss", "Push"])].reset_index(drop=True)
    if len(settled) >= 2:
        settled["Bet #"] = range(1, len(settled) + 1)
        settled["Running profit"] = settled.profit.cumsum()
        st.altair_chart(alt.Chart(settled).mark_line(point=True, color="#a3e635").encode(
            x=alt.X("Bet #:O"), y=alt.Y("Running profit:Q", title="Running profit ($)"),
            tooltip=["game", "kind", alt.Tooltip("Running profit", format="$.2f")]), width="stretch", height=240)

    c1, c2 = st.columns(2)
    drop = c1.multiselect("Remove bets (by row number)", list(view.index))
    if c1.button("Remove selected") and drop:
        st.session_state.bets = bets.drop(index=drop).reset_index(drop=True)
        st.rerun()
    c2.download_button("💾 Download my bets (CSV)", bets.to_csv(index=False), "my_bets.csv", "text/csv")

up = st.file_uploader("Upload a bets file you saved earlier", type="csv")
if up is not None and st.button("Load this file"):
    loaded = pd.read_csv(io.StringIO(up.getvalue().decode()))
    missing = [c for c in tracker.COLUMNS if c not in loaded.columns]
    if missing:
        st.error(f"That file is missing columns: {', '.join(missing)}")
    else:
        st.session_state.bets = loaded[tracker.COLUMNS].fillna({"player": "", "market": "", "book": "", "notes": ""})
        st.rerun()
D.sidebar_footer()
