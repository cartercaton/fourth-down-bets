import time

import pandas as pd
import streamlit as st

import fresh
fresh.ensure()
import app_data as D
from core import board, odds_api, value
from core.odds_math import fmt_american, to_american
from core.teams import FULL_TO_ABBR

st.set_page_config(page_title="Best Bets · Fourth Down Bets", page_icon="⭐", layout="wide")
st.title("⭐ Best bets on your sportsbook")
st.markdown("Pick the book you bet at. Every bet it offers is compared with the **fair price from all the other "
            "books** (their cut removed), and the best values are listed first.")

lines, events, src, season, wk = D.lines()
D.source_banner(src)
if not src["live"] or lines.empty or lines.book.nunique() < 3:
    st.warning("This needs live odds from several sportsbooks. Add `ODDS_API_KEY` to the app's Secrets, then reload.",
               icon="🔑")
    D.sidebar_footer()
    st.stop()

# only games that haven't kicked off: cached pregame prices aren't bettable once a game starts
started = lines.commence_time <= pd.Timestamp.now(tz="UTC")
if started.any():
    n_started = lines.loc[started, "event_id"].nunique()
    lines = lines[~started]
    st.caption(f"{n_started} game{'s' if n_started != 1 else ''} already under way {'are' if n_started != 1 else 'is'} hidden.")
if lines.empty:
    st.info("Every game this week has kicked off. Check back when next week's lines are posted.")
    D.sidebar_footer()
    st.stop()

# ---------- choose the book ----------
titles = lines.drop_duplicates("book").set_index("book").book_title.sort_values()
saved = [b for b in st.session_state.get(D.MY_BOOKS, []) if b in titles.index]
qp = st.query_params.get("book", "")
default = qp if qp in titles.index else (saved[0] if saved else titles.index[0])
c1, c3 = st.columns([3, 2])
book = c1.selectbox("Your sportsbook", list(titles.index), index=list(titles.index).index(default),
                    format_func=titles.get)
st.query_params["book"] = book
GAME_TYPES = ["Moneyline", "Spread", "Total"]
PROP_TYPES = {v[0]: k for k, v in odds_api.PROP_MARKETS.items() if k != "player_anytime_td"}  # name -> market key
ALL_TYPES = GAME_TYPES + list(PROP_TYPES)
kinds = st.multiselect("Bet types", ALL_TYPES, default=ALL_TYPES, key="bb_types",
                       help="Anytime TD isn't listed: books only post 'Yes', so there's no fair price to compare.")
want_props = any(k in PROP_TYPES for k in kinds)
min_books = c3.slider("Compare against at least … other books", 2, max(2, lines.book.nunique() - 1), 3)

# ---------- refresh props that have gone stale (books move and pull props all the time) ----------
games = lines.drop_duplicates("event_id").sort_values("commence_time")
now = time.time()


def stale_after(kickoff):
    """Props move fastest in the last few hours (inactives, late scratches), so refresh sooner then."""
    return 10 if (kickoff.timestamp() - now) < 3 * 3600 else 60


stale = [g.event_id for g in games.itertuples()
         if (at := odds_api.cached_props(g.event_id)[1]) is not None and now - at > stale_after(g.commence_time) * 60]
STALE_MIN = min((stale_after(g.commence_time) for g in games.itertuples() if g.event_id in stale), default=10)
if stale and want_props:
    per_game = len(odds_api.PROP_MARKETS)
    oldest = max(now - odds_api.cached_props(e)[1] for e in stale) / 60
    r1, r2 = st.columns([3, 1])
    r1.caption(f"🕒 Prop prices for **{len(stale)}** game{'s' if len(stale) != 1 else ''} are over {STALE_MIN} minutes "
               f"old (oldest {oldest:.0f} min). Books change or pull props often, especially near kickoff and after "
               f"inactives. Refreshing costs up to {per_game * len(stale)} credits.")
    if r2.button("🔄 Refresh props", width="stretch"):
        bar = st.progress(0.0, text="Refreshing props…")
        for i, e in enumerate(stale):
            try:
                odds_api.props(e, force=True)
            except odds_api.OddsAPIError as err:
                if any(w in str(err) for w in ("credits left", "No Odds API key", "rejected (401)", "(429)")):
                    st.session_state["bb_msg"] = f"Stopped refreshing: {err}"
                    break
            except Exception:
                pass
            bar.progress((i + 1) / len(stale))
        st.rerun()
if st.session_state.get("bb_msg"):
    st.warning(st.session_state.pop("bb_msg"))

# ---------- build offers: game lines + any props already loaded ----------
offers = [value.offers_from_lines(lines, src.get("fetched"))]
props_loaded = 0
for g in games.itertuples():
    cached, at = odds_api.cached_props(g.event_id)
    if cached is None:
        continue
    props_loaded += 1
    game = f"{FULL_TO_ABBR.get(g.away, g.away)} @ {FULL_TO_ABBR.get(g.home, g.home)}"
    offers.append(value.offers_from_props(odds_api.props_table(cached), g.event_id, game, g.commence_time, at))
offers = pd.concat([o for o in offers if len(o)], ignore_index=True)

# ---------- players who aren't expected to play (Sleeper) ----------
hidden_players = []
try:
    from core.injuries import sleeper_table
    from core.nflverse import norm_name
    sl = sleeper_table(D.sleeper_players(D.today()))
    out_names = set(sl[sl.status.isin(["Out", "Doubtful", "IR", "PUP", "Sus"])].name_norm)
    q_names = set(sl[sl.status == "Questionable"].name_norm)
    pn = offers.player.map(lambda x: norm_name(x) if isinstance(x, str) else "")
    hidden_players = sorted(offers.loc[pn.isin(out_names), "player"].unique())
    offers = offers[~pn.isin(out_names)].copy()
    offers.loc[pn[offers.index].isin(q_names), "bet"] += " ⚠️ Q"
except Exception:
    pass

ranked = value.rank(offers, book, min_books)
if len(ranked):
    MARKET_NAME = {v: k for k, v in PROP_TYPES.items()}
    ranked["type"] = [MARKET_NAME.get(k[1], "Other prop") if kd == "Player prop" else kd
                      for kd, k in zip(ranked.kind, ranked.line_key)]
    ranked = ranked[ranked.type.isin(kinds)]
    first_ko = ranked.kickoff.min()
    slot_label = f"Next kickoff slot ({first_ko.tz_convert(D.CT):%a %I:%M %p} CT)"
    game_opts = ["All upcoming games", slot_label] + list(dict.fromkeys(
        ranked.sort_values("kickoff").game + " · " + ranked.sort_values("kickoff").kickoff.dt.tz_convert(D.CT).dt.strftime("%a %I:%M %p")))
    which = st.selectbox("Games", game_opts, key="bb_games")
    if which == slot_label:
        ranked = ranked[ranked.kickoff == first_ko]
    elif which != "All upcoming games":
        ranked = ranked[ranked.game == which.split(" · ")[0]]

if want_props and props_loaded < len(games):
    st.caption(f"🎯 Props are included for **{props_loaded} of {len(games)}** games. Load the rest on the "
               "**Player Props** page (\"Load props for all games\") to rank them here too.")

if hidden_players:
    st.caption("🩺 Hidden because Sleeper lists them Out, Doubtful or on IR: " + ", ".join(hidden_players[:12])
               + ("…" if len(hidden_players) > 12 else "") + ". ⚠️ Q = questionable.")

if ranked.empty:
    st.info(f"No bets at {titles[book]} could be compared with at least {min_books} other books. "
            "Try lowering the slider.")
    D.sidebar_footer()
    st.stop()

# model second opinion on moneylines
model_week, _, _ = D.model_view()
mw = model_week.set_index("game_id") if len(model_week) else pd.DataFrame()
matched = board.match_games(events, D.schedule())


def model_pct(r):
    if r.kind != "Moneyline" or r.event_id not in matched:
        return None
    gid = matched[r.event_id].game_id
    if gid not in mw.index or pd.isna(mw.loc[gid, "model_prob"]):
        return None
    p = float(mw.loc[gid, "model_prob"])
    return p if r.side == "home" else 1 - p


ranked["model"] = [model_pct(r) for r in ranked.itertuples()]

# Balanced score (0-100): half value, half chance of hitting, each as a percentile among the bets shown.
# Works whether bets are above or below fair (unlike Kelly, which punishes favorites when everything costs a bit).
ranked["balanced"] = 50 * ranked.ev.rank(pct=True) + 50 * ranked.fair_prob.rank(pct=True)


def _hit_rates(df):
    """Player props: how often this side hit in the player's last 10 games."""
    out = pd.Series(float("nan"), index=df.index)
    pr = df[df.kind == "Player prop"]
    if pr.empty:
        return out
    try:
        from core.nflverse import player_log, prop_trend
        stats = D.player_stats(season)
    except Exception:
        return out
    for r in pr.itertuples():
        stat = odds_api.PROP_MARKETS.get(r.line_key[1], (None, None))[1]
        if stat is None or stat not in stats.columns:
            continue
        tr = prop_trend(player_log(stats, r.player, r.game.split(" @ ")), stat, r.line_key[3])
        if tr["games"] >= 3 and not pd.isna(tr["over_rate"]):
            out[r.Index] = tr["over_rate"] if r.side == "Over" else 1 - tr["over_rate"]
    return out


ranked["hit_l10"] = _hit_rates(ranked)

SORTS = {"⚖️ Balanced (value + chance)": "balanced", "💰 Best value": "ev", "🎯 Most likely to hit": "fair_prob"}
sort_by = st.radio("Rank by", list(SORTS), horizontal=True, key="bb_sort",
                   help="Balanced = half how good the price is, half how likely it is to hit (each ranked 0-100 "
                        "against the other bets shown).")
ranked = ranked.sort_values([SORTS[sort_by], "ev"], ascending=False)

# ---------- summary ----------
pos = ranked[ranked.ev > 0]
m1, m2, m3 = st.columns(3)
m1.metric(f"Bets compared at {titles[book]}", len(ranked))
m2.metric("Priced better than fair", len(pos))
m3.metric("Average value", f"{ranked.ev.mean():+.1%}", help="Typical bet value at this book. Usually negative: that's the book's cut.")

# ---------- top 10 across every game and line ----------
def card(r):
    extra = []
    if not pd.isna(r.hit_l10):
        extra.append(f"L10 {r.hit_l10:.0%}")
    if r.model is not None and not pd.isna(r.model):
        extra.append(f"🤖 model {r.model:.0%}")
    return (f"**{r.bet}** {fmt_american(r.price)}  \n"
            f"Hits {r.fair_prob:.0%} (fair {fmt_american(to_american(r.fair_prob))}) · "
            f"{'+' if r.ev >= 0 else '−'}${abs(r.ev) * 100:.2f} per $100" + ("".join(" · " + e for e in extra)) + "  \n"
            f"<span style='opacity:.7'>{r.type} · {r.game} · {r.kickoff.tz_convert(D.CT):%a %I:%M %p}</span>")


st.markdown(f"### 🏆 Top 10 picks at {titles[book]} · {sort_by.split(' ', 1)[1]}")
top10 = ranked[ranked.ev > 0].head(10)
if top10.empty:
    st.caption("Nothing here is priced better than fair right now. The table below shows the closest bets.")
else:
    st.caption("Every game and line ranked together, priced better than fair only. "
               "Confirm each price in your sportsbook before betting.")
    tcols = st.columns(2)
    for i, r in enumerate(top10.itertuples()):
        with tcols[i % 2].container(border=True):
            st.markdown(f"**#{i + 1}** · " + card(r), unsafe_allow_html=True)

st.markdown("### Every bet")
show_all = st.toggle("Show every bet (not just the top 25)")
view = ranked if show_all else ranked.head(25)


def tag(ev):
    return "🟢 Better than fair" if ev > 0.01 else ("🟡 About fair" if ev > -0.01 else "⚪ Below fair")


tbl = pd.DataFrame({
    "Game": view.game,
    "Kickoff": view.kickoff.dt.tz_convert(D.CT).dt.strftime("%a %I:%M %p"),
    "Type": view.type,
    "Bet": view.bet,
    "Price": view.price.map(fmt_american),
    "Fair odds": view.fair_prob.map(lambda p: fmt_american(to_american(p))),
    "Fair chance": view.fair_prob,
    "Hit rate (last 10)": view.hit_l10,
    "Balanced score": view.balanced.round(0),
    "Needs to hit": view.breakeven,
    "Value per $100": (view.ev * 100).round(2),
    "Verdict": view.ev.map(tag),
    "🤖 Model": view.model,
    "Books compared": [f"{n}" + ("" if same else " · nearby numbers") for n, same in zip(view.n_books, view.same_number)],
    "Price as of": view.fetched_at.map(lambda t: odds_api.ago(t) if pd.notna(t) else "—"),
})
st.dataframe(tbl, hide_index=True, width="stretch", column_config={
    "Fair chance": st.column_config.NumberColumn(format="percent"),
    "Hit rate (last 10)": st.column_config.NumberColumn(format="percent",
                                                        help="Player props: how often this side hit in his last 10 games"),
    "Balanced score": st.column_config.ProgressColumn(
        min_value=0, max_value=100, format="%d",
        help="Half value, half chance of hitting, each ranked against the other bets shown. Higher is better."),
    "Needs to hit": st.column_config.NumberColumn(format="percent"),
    "🤖 Model": st.column_config.NumberColumn(format="percent", help="Our model's win chance (moneylines only)"),
    "Value per $100": st.column_config.NumberColumn(format="$%+.2f",
                                                    help="Expected profit per $100 if the other books' fair price is right"),
})

# ---------- top picks per prop type ----------
props_ranked = ranked[ranked.kind == "Player prop"]
if len(props_ranked):
    st.markdown(f"### Top 3 per prop type at {titles[book]} · {sort_by.split(' ', 1)[1]}")
    ICONS = {"Passing yards": "🎯", "Passing TDs": "🏈", "Rushing yards": "🏃", "Receptions": "🧤",
             "Receiving yards": "🙌"}
    shown = [t for t in PROP_TYPES if t in kinds]
    cols = st.columns(min(3, len(shown)))
    for i, ptype in enumerate(shown):
        col, title = cols[i % len(cols)], f"{ICONS.get(ptype, '•')} {ptype}"
        unit = value.PROP_UNITS[PROP_TYPES[ptype]]
        top = props_ranked[props_ranked.type == ptype].head(3)
        with col.container(border=True):
            st.markdown(f"**{title}**")
            if top.empty:
                st.caption("No props to compare yet.")
            for r in top.itertuples():
                st.markdown(f"**{r.bet.replace(' ' + unit, '')}** {fmt_american(r.price)}  \n"
                            f"Hits {r.fair_prob:.0%} (fair {fmt_american(to_american(r.fair_prob))}) · "
                            f"{'+' if r.ev >= 0 else '−'}${abs(r.ev) * 100:.2f} per $100"
                            + (f" · L10 {r.hit_l10:.0%}" if not pd.isna(r.hit_l10) else "") + "  \n"
                            f"<span style='opacity:.7'>{r.game} · {r.kickoff.tz_convert(D.CT):%a %I:%M %p}</span>",
                            unsafe_allow_html=True)

with st.expander("📘 How to read this"):
    st.markdown(f"""
- **Fair chance:** what the other books, averaged with their cut removed, think the chance is.
- **Needs to hit:** how often the bet must win to break even at {titles[book]}'s price.
- **Balanced score (0-100):** half how good the price is, half how likely the bet is to hit, each ranked
  against the other bets shown. It favors near-fair bets that hit often over long shots.
- **Hit rate (last 10):** for player props, how often this side hit in the player's last 10 games.
- **Value per $100:** expected profit per $100 if the fair chance is right. Positive means {titles[book]} is
  paying more than the rest of the market thinks it should.
- Most bets come out slightly negative; that's the book's built-in cut. A positive number usually means
  {titles[book]} is slow to move its line or is shading it on purpose, so check injuries and news first.
- **Nearby numbers:** books often post slightly different lines (Over 252.5 here, 254.5 there). Each book's
  line and price show where it expects the player or game to land; those are averaged and used to price
  {titles[book]}'s exact number. Rows marked "nearby numbers" used that adjustment. The chosen book is
  always left out of its own fair price.
""")
st.caption("Prices are snapshots, not live: always confirm the line in your sportsbook's app before betting. "
           "This is a price comparison, not a prediction, and small edges take hundreds of bets to show up.")
D.sidebar_footer()
