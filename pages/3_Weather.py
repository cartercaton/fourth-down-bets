import pandas as pd
import streamlit as st

import fresh
fresh.ensure()
import app_data as D
from core import board

st.set_page_config(page_title="Weather · Fourth Down Bets", page_icon="🌦️", layout="wide")
st.title("🌦️ Game-day weather")
st.markdown("Forecast at each stadium for the hours of the game (from Open-Meteo). Indoor games are listed but not forecast.")

lines, events, src, season, wk = D.lines()
sched = D.schedule()
games = sched[(sched.season == season) & (sched.week == wk) & sched.result.isna()].sort_values(["gameday", "gametime"])
if games.empty:
    st.warning("No upcoming games found.")
    D.sidebar_footer()
    st.stop()

rows = []
for r in games.itertuples():
    ko = pd.Timestamp(f"{r.gameday:%Y-%m-%d} {r.gametime}", tz="America/New_York").tz_convert("UTC")
    c = D.game_weather(r.stadium_id, r.roof, ko.isoformat())
    fc = c["fc"] or {}
    nan = float("nan")
    rows.append({"Game": f"{r.away_team} @ {r.home_team}", "Kickoff": f"{ko.tz_convert(D.CT):%a %I:%M %p} CT",
                 "Setting": c["setting"], "Temp (°F)": fc.get("temp_f", nan), "Feels like": fc.get("feels_f", nan),
                 "Wind (mph)": fc.get("wind_mph", nan), "Gusts (mph)": fc.get("gust_mph", nan),
                 "Precip chance": fc["precip_chance"] / 100 if fc else nan,
                 "Snow (in)": fc.get("snow_in", nan),
                 "Flags": " · ".join(c["flags"]) or ("None" if fc else ("Not needed" if c["setting"] == "Indoors" else "Forecast not out yet"))})
tbl = pd.DataFrame(rows)

outdoor = tbl[tbl.Setting != "Indoors"]
c1, c2, c3 = st.columns(3)
c1.metric("Outdoor games", len(outdoor))
c2.metric("Windy (15+ mph)", int((outdoor["Wind (mph)"].fillna(0) >= 15).sum()))
c3.metric("Rain or snow likely", int(outdoor.Flags.str.contains("Rain|Snow").sum()))

st.dataframe(tbl, hide_index=True, width="stretch", column_config={
    "Precip chance": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
    "Wind (mph)": st.column_config.NumberColumn(format="%d"), "Gusts (mph)": st.column_config.NumberColumn(format="%d"),
})
st.caption("Forecasts are available about two weeks out and get more accurate closer to kickoff. "
           "Retractable-roof stadiums decide on the roof near game time.")

with st.expander("How weather tends to affect games"):
    st.markdown(
        """
- **Wind is the big one.** Sustained wind around 15 mph or more makes deep passes and long field goals harder. Totals and passing props are the markets most often adjusted for it.
- **Rain and snow** raise the risk of fumbles and slips, and teams tend to run more. Light rain usually matters less than people expect.
- **Cold** on its own matters less than wind, though it can affect kicking and ball handling.
- **The books see the same forecast.** Lines usually move as the forecast firms up, so weather is most useful when you check it early and compare it with the current line.
"""
    )
D.sidebar_footer()
