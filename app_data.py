"""Cached data loaders and shared page pieces for the Streamlit app."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from core import nflverse, odds_api, second_opinion, weather
from core.injuries import fetch_sleeper_players
from core.teams import ABBR_TO_FULL

CT = ZoneInfo("America/Chicago")
CODE_VERSION = 3  # keep in step with fresh.py


@st.cache_data(ttl=3600, show_spinner=False)
def schedule():
    return nflverse.schedule()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def player_stats(season):
    return nflverse.player_weeks(season)


@st.cache_data(show_spinner=False)
def sleeper_players(day):
    """Once per calendar day, as Sleeper asks."""
    return fetch_sleeper_players()


def today():
    return datetime.now(CT).strftime("%Y-%m-%d")


def consensus_lines_from_schedule(g):
    """No API key: one 'book' built from the consensus closing lines nflverse publishes."""
    rows = []
    for r in g.itertuples():
        if pd.isna(r.home_moneyline):
            continue
        ev = f"nfl_{r.game_id}"
        home, away = ABBR_TO_FULL.get(r.home_team, r.home_team), ABBR_TO_FULL.get(r.away_team, r.away_team)
        ko = pd.Timestamp(f"{r.gameday:%Y-%m-%d} {r.gametime}", tz="America/New_York").tz_convert("UTC")
        base = {"event_id": ev, "commence_time": ko, "home": home, "away": away, "book": "consensus",
                "book_title": "Consensus (nflverse)", "last_update": None}
        rows += [
            {**base, "market": "h2h", "name": home, "price": r.home_moneyline, "point": None},
            {**base, "market": "h2h", "name": away, "price": r.away_moneyline, "point": None},
            {**base, "market": "spreads", "name": home, "price": r.home_spread_odds, "point": -r.spread_line},
            {**base, "market": "spreads", "name": away, "price": r.away_spread_odds, "point": r.spread_line},
            {**base, "market": "totals", "name": "Over", "price": r.over_odds, "point": r.total_line},
            {**base, "market": "totals", "name": "Under", "price": r.under_odds, "point": r.total_line},
        ]
    return pd.DataFrame(rows)


def lines():
    """(lines table, events list, source info). Uses The Odds API when a key is set; otherwise consensus lines."""
    g = schedule()
    season, wk = nflverse.current_week(g)
    week_games = g[(g.season == season) & (g.week == wk) & g.result.isna()]
    try:
        data, fetched = odds_api.game_lines()
        lt = odds_api.lines_table(data)
        if lt.empty:
            raise odds_api.OddsAPIError("No games returned")
        events = data
        src = {"live": True, "fetched": fetched, "books": lt.book.nunique()}
    except Exception as e:
        lt = consensus_lines_from_schedule(week_games)
        events = [{"id": e_id, "home_team": grp.home.iloc[0], "away_team": grp.away.iloc[0],
                   "commence_time": grp.commence_time.iloc[0].isoformat()} for e_id, grp in lt.groupby("event_id")] if len(lt) else []
        src = {"live": False, "reason": str(e)[:140]}
    return lt, events, src, season, wk


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def game_weather(stadium_id, roof, kickoff_iso):
    try:
        return weather.conditions({"stadium_id": stadium_id, "roof": roof}, pd.Timestamp(kickoff_iso))
    except Exception:
        return {"setting": "Unknown", "fc": None, "flags": []}


def model_view():
    """Model second opinion (with live Sleeper injuries when available). Returns (week df, statuses, info)."""
    bundle, week, starters = second_opinion.load()
    try:
        week, status, info = second_opinion.with_live_injuries(bundle, week, starters, sleeper_players(today()))
        info["live"] = True
    except Exception as e:
        status, info = None, {"live": False, "error": str(e)[:120]}
    return week, status, info


MY_BOOKS = "my_books"  # survives page switches (widget keys don't)


def book_picker(lines):
    """Sidebar picker for the sportsbooks the user can bet at. Returns a list of book keys, or None for all."""
    if lines.empty or lines.book.nunique() < 2:
        return None
    titles = lines.drop_duplicates("book").set_index("book").book_title.sort_values()
    keys = list(titles.index)
    if MY_BOOKS not in st.session_state:  # first load: take them from the link (?books=draftkings,fanduel)
        qp = st.query_params.get("books", "")
        st.session_state[MY_BOOKS] = [b for b in qp.split(",") if b in keys]
    if "_books_w" not in st.session_state:
        st.session_state["_books_w"] = [b for b in st.session_state[MY_BOOKS] if b in keys]

    def _save():
        st.session_state[MY_BOOKS] = st.session_state["_books_w"]
        if st.session_state["_books_w"]:
            st.query_params["books"] = ",".join(st.session_state["_books_w"])
        elif "books" in st.query_params:
            del st.query_params["books"]

    st.sidebar.header("My sportsbooks")
    st.sidebar.multiselect("Books you bet at", keys, key="_books_w", on_change=_save, format_func=titles.get,
                           placeholder="All books")
    picked = st.session_state["_books_w"]
    st.sidebar.caption("Best prices come only from these books. Leave empty to compare all "
                       f"{len(keys)}. Fair win % always uses every book. Bookmark the page to keep your picks.")
    return picked or None


def source_banner(src):
    if src["live"]:
        c = odds_api.credits()
        left = f" · {c['remaining']} API credits left this month" if c and c.get("remaining") is not None else ""
        st.caption(f"💵 Live odds from {src['books']} sportsbooks via The Odds API · updated "
                   f"{odds_api.ago(src['fetched'])} (refreshes twice a day to stay in the free plan){left}")
    else:
        st.info("Showing **consensus lines** from nflverse (one price per market). Add a free Odds API key to "
                "compare every sportsbook and load player props. See the README for how.", icon="💡")


def sidebar_footer():
    st.sidebar.markdown("---")
    st.sidebar.caption("**Bet responsibly.** 21+ only. Only bet what you can afford to lose. "
                       "Problem gambling help: **1-800-GAMBLER**.\n\n"
                       "Fourth Down Bets is an information tool, not betting advice. In our own testing, "
                       "betting against the closing line lost money over time.")
