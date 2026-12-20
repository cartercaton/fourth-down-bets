import time

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import fresh
fresh.ensure()
import app_data as D
from core import board, odds_api
from core.nflverse import norm_name, player_log, prop_trend
from core.odds_math import fmt_american, to_american
from core.teams import FULL_TO_ABBR
from core.weather import short

st.set_page_config(page_title="Player Props · Fourth Down Bets", page_icon="🎯", layout="wide")
st.title("🎯 Player props")
st.markdown("Prop lines from every sportsbook next to how the player has actually done this season, "
            "plus his injury status and the game-day weather.")

lines, events, src, season, wk = D.lines()
D.source_banner(src)
if not src["live"]:
    st.warning("Player props need an Odds API key (free). Add `ODDS_API_KEY` to the app's Secrets, then reload.",
               icon="🔑")
    D.sidebar_footer()
    st.stop()

my_books = D.book_picker(lines)
games = lines.drop_duplicates("event_id").sort_values("commence_time")

# ---------- load every game's props at once ----------
missing = [e for e in games.event_id if odds_api.cached_props(e)[0] is None]
per_game = len(odds_api.PROP_MARKETS)
if missing:
    c = odds_api.credits()
    left = c.get("remaining") if c else None
    cost = per_game * len(missing)
    with st.container(border=True):
        st.markdown(f"**{len(games) - len(missing)} of {len(games)} games have props loaded.** Loading the other "
                    f"{len(missing)} uses up to **{cost} credits** ({per_game} per game; games with no props posted "
                    f"yet are free). Loaded props are saved for everyone for 12 hours."
                    + (f" You have **{left}** credits left this month." if left is not None else ""))
        if left is not None and left - cost < odds_api.PROP_RESERVE:
            st.caption(f"⚠️ Not enough credits for every game. It will load games in kickoff order and stop with "
                       f"{odds_api.PROP_RESERVE} credits left so game lines keep working.")
        if st.button(f"Load props for all {len(missing)} games", type="primary"):
            bar = st.progress(0.0, text="Fetching props…")
            done, skipped, stopped = 0, 0, None
            for i, e in enumerate(missing):
                try:
                    odds_api.props(e)
                    done += 1
                except odds_api.OddsAPIError as err:
                    msg = str(err)
                    if any(w in msg for w in ("credits left", "No Odds API key", "rejected (401)", "(429)")):
                        stopped = msg  # out of budget or bad key: stop
                        break
                    skipped += 1  # one game failed: keep going
                except Exception:
                    skipped += 1
                bar.progress((i + 1) / len(missing), text=f"Fetched {i + 1} of {len(missing)} games…")
            if stopped or skipped:
                st.session_state["props_msg"] = (f"Loaded props for {done} game{'s' if done != 1 else ''}."
                                                 + (f" Skipped {skipped} the sportsbooks didn't return." if skipped else "")
                                                 + (f" Stopped early: {stopped}" if stopped else ""))
            st.rerun()
if st.session_state.get("props_msg"):
    st.warning(st.session_state.pop("props_msg"))

labels = {r.event_id: f"{r.away} @ {r.home} · {r.commence_time.tz_convert(D.CT):%a %I:%M %p} CT" for r in games.itertuples()}
ev = st.selectbox("Game", list(labels), format_func=labels.get)
g = games[games.event_id == ev].iloc[0]
teams = [FULL_TO_ABBR.get(g.home), FULL_TO_ABBR.get(g.away)]

cached, at = odds_api.cached_props(ev)
if cached is None:
    c = odds_api.credits()
    left = f" You have about **{c['remaining']}** credits left this month." if c and c.get("remaining") is not None else ""
    st.info(f"Props for this game aren't loaded yet. Loading uses up to **{len(odds_api.PROP_MARKETS)} credits** "
            f"(one per prop type) and is then saved for everyone for 12 hours.{left}", icon="🎯")
    if not st.button("Load player props for this game", type="primary"):
        D.sidebar_footer()
        st.stop()
    try:
        with st.spinner("Fetching props from the sportsbooks…"):
            odds_api.props(ev)
    except odds_api.OddsAPIError as e:
        st.error(str(e))
        D.sidebar_footer()
        st.stop()
    st.rerun()

pt = odds_api.props_table(cached)
if pt.empty:
    st.warning("No sportsbook has posted props for this game yet. They usually appear a few days before kickoff.")
    D.sidebar_footer()
    st.stop()
pc1, pc2 = st.columns([4, 1])
pc1.caption(f"Props updated {odds_api.ago(at)} · {pt.book.nunique()} sportsbooks"
            + (f" · best prices from your {len(my_books)} book{'s' if len(my_books) != 1 else ''}" if my_books else "")
            + " · books change and pull props often, so confirm in your sportsbook before betting")
if time.time() - at > (10 if g.commence_time.timestamp() - time.time() < 3 * 3600 else 60) * 60 and pc2.button(f"🔄 Refresh ({len(odds_api.PROP_MARKETS)} credits)", width="stretch"):
    try:
        odds_api.props(ev, force=True)
    except odds_api.OddsAPIError as e:
        st.session_state["props_msg"] = str(e)
    st.rerun()

best = board.best_props(pt, my_books)
if my_books:
    best = best[best.books > 0]
    if best.empty:
        st.warning("None of your books have posted props for this game yet. Clear your book picks in the sidebar "
                   "to see every book.")
        D.sidebar_footer()
        st.stop()
market_names = {k: v[0] for k, v in odds_api.PROP_MARKETS.items() if k in set(best.market)}
mk = st.radio("Prop type", list(market_names), format_func=market_names.get, horizontal=True)
stat_col = odds_api.PROP_MARKETS[mk][1]
is_td = mk == "player_anytime_td"

stats = D.player_stats(season)
_, status, _ = D.model_view()
sl = None
try:
    from core.injuries import sleeper_table
    sl = sleeper_table(D.sleeper_players(D.today()))
except Exception:
    pass

sched = D.schedule()
row = board.match_games([{"id": ev, "home_team": g.home, "away_team": g.away, "commence_time": g.commence_time.isoformat()}], sched).get(ev)
cond = D.game_weather(row.stadium_id, row.roof, g.commence_time.isoformat()) if row is not None else None

rows = []
for r in best[best.market == mk].itertuples():
    log = player_log(stats, r.player, teams)
    line = 0.5 if is_td else r.line
    tr = prop_trend(log, stat_col, line)
    inj = ""
    if sl is not None:
        hit = sl[(sl.name_norm == norm_name(r.player)) & sl.team.isin(teams)]
        if len(hit) and hit.status.iloc[0]:
            inj = hit.status.iloc[0]
    rows.append({
        "Player": r.player, "Team": log.team.iloc[0] if len(log) else "",
        "Line": "Yes/No" if is_td else f"{r.line:g}",
        "Best Over" if not is_td else "Best Yes": f"{fmt_american(r.over_price)} · {r.over_book}" if not pd.isna(r.over_price) else "—",
        "Best Under" if not is_td else "Best No": f"{fmt_american(r.under_price)} · {r.under_book}" if not pd.isna(r.under_price) else "—",
        "Fair chance (Over/Yes)": r.fair_over, "Break-even (Yes)": r.breakeven_over,
        "Last 5 avg": tr.get("last5_avg", np.nan) if not is_td else np.nan,
        "Hit rate (last 10)": tr["over_rate"],
        "Games": tr["games"], "Injury": inj,
        "_player": r.player,
    })
tbl = pd.DataFrame(rows)
one_sided = tbl["Fair chance (Over/Yes)"].isna().all()
if one_sided:  # e.g. Anytime TD: books only post "Yes", so the cut can't be removed
    tbl = tbl.drop(columns=["Fair chance (Over/Yes)"]).sort_values("Break-even (Yes)", ascending=False)
else:
    tbl = tbl.drop(columns=["Break-even (Yes)"]).sort_values("Fair chance (Over/Yes)", ascending=False)
if is_td:
    tbl = tbl.drop(columns=["Last 5 avg"] + [c for c in ["Best No"] if (tbl.get("Best No", pd.Series(["—"])) == "—").all()])

st.markdown(f"### {market_names[mk]}")
hurt = tbl[tbl.Injury.isin(["Out", "Doubtful", "IR"])]
if len(hurt):
    st.warning("**Injury alert:** " + ", ".join(f"{p} is listed **{s}**" for p, s in zip(hurt.Player, hurt.Injury)) +
               ". Books usually pull or void props for players who don't play, so double-check before betting.",
               icon="🩺")
st.dataframe(tbl.drop(columns=["_player"]), hide_index=True, width="stretch", column_config={
    "Fair chance (Over/Yes)": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
    "Break-even (Yes)": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
    "Hit rate (last 10)": st.column_config.ProgressColumn(
        "Went over (last 10)" if not is_td else "Scored a TD (last 10)", format="percent", min_value=0, max_value=1),
    "Last 5 avg": st.column_config.NumberColumn(format="%.1f"),
})
if one_sided:
    st.caption("Books only offer **Yes** on this prop, so their cut can't be removed. **Break-even** = how often the "
               "player must score for the best price to pay off; the true chance is usually a few points lower. "
               "**Hit rate** = share of his last 10 games with a touchdown.")
else:
    st.caption("**Fair chance** = the books' consensus probability with their cut removed. **Hit rate** = how often "
               "the player cleared this line in his last 10 games. A big gap between the two is worth a closer look, "
               "but small samples swing a lot, and the books know the same history.")
if cond:
    st.markdown(f"**Weather:** {short(cond)}" + (" · " + " · ".join(cond["flags"]) if cond["flags"] else ""))

# ---------- player detail ----------
st.markdown("### Player game log")
pick = st.selectbox("Player", tbl._player.tolist())
log = player_log(stats, pick, teams).sort_values("week")
if log.empty:
    st.info("No games found for this player this season (he may be a backup or new to the roster).")
else:
    line_val = 0.5 if is_td else float(best[(best.market == mk) & (best.player == pick)].line.iloc[0])
    chart_df = log[["week", "opponent_team", stat_col]].rename(columns={stat_col: "value"})
    chart_df["Result"] = np.where(chart_df.value > line_val, "Over", "Under")
    bars = alt.Chart(chart_df).mark_bar().encode(
        x=alt.X("week:O", title="Week", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("value:Q", title=market_names[mk]),
        color=alt.Color("Result:N", scale=alt.Scale(domain=["Over", "Under"], range=["#a3e635", "#64748b"]),
                        legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["week", "opponent_team", "value"])
    rule = alt.Chart(pd.DataFrame({"y": [line_val]})).mark_rule(strokeDash=[5, 4], color="#f87171").encode(y="y")
    st.altair_chart(bars + rule, width="stretch", height=280)
    st.caption(f"Dashed line = today's line ({'scored a TD' if is_td else f'{line_val:g}'}). "
               f"Season average: {log[stat_col].mean():.1f}.")
    if st.button(f"➕ Track a bet on {pick}"):
        st.session_state["prefill"] = {"game_id": row.game_id if row is not None else None, "kind": "Player prop",
                                       "player": pick, "market": market_names[mk],
                                       "line": None if is_td else line_val}
        st.switch_page("pages/4_Bet_Tracker.py")
D.sidebar_footer()
