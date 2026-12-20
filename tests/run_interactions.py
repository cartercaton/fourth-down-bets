import json, os, tempfile
ROOT = os.path.abspath("."); fx = f"{ROOT}/tests/fixtures"
os.environ.update({"FDB_CACHE_DIR": tempfile.mkdtemp(), "SLEEPER_FIXTURE": f"{fx}/sleeper.json",
                   "WEATHER_FIXTURE": f"{fx}/weather.json", "ODDS_FIXTURE_DIR": fx})
from streamlit.testing.v1 import AppTest
import pandas as pd

# --- Props: pick the game that has a props fixture, load, walk through prop types and players
ev = [f for f in os.listdir(fx) if f.startswith("props_")][0][6:-5]
at = AppTest.from_file(f"{ROOT}/pages/2_Player_Props.py", default_timeout=240).run()
sb = at.selectbox[0]; sb.set_value(ev).run()
print("props page, before load:", [i.value[:90] for i in at.info][:1])
[b for b in at.button if b.label.startswith("Load player props")][0].click().run()
print("after load:", "EXC" if at.exception else "ok", [e.value[:200] for e in at.exception][:1])
radio = at.radio[0]
for opt in radio.options:
    radio.set_value(radio.options[radio.options.index(opt)] if False else None) if False else None
for i, opt in enumerate(at.radio[0].options):
    at.radio[0].set_value(at.radio[0].options[i] and list(json.loads('{}')) or None) if False else None
# set by underlying value: radio values are market keys
for key in ["player_pass_yds", "player_pass_tds", "player_rush_yds", "player_receptions", "player_reception_yds", "player_anytime_td"]:
    try:
        at.radio[0].set_value(key).run()
    except Exception as e:
        print("radio", key, "skip", str(e)[:60]); continue
    df = at.dataframe[0].value if at.dataframe else pd.DataFrame()
    print(f"  {key:22} {'EXC ' + at.exception[0].value[:150] if at.exception else 'ok'} rows={len(df)}",
          df.head(2).to_dict("records") if len(df) else "")
    for p in at.selectbox[1].options[:3]:
        at.selectbox[1].set_value(p).run()
        if at.exception: print("   player EXC", p, at.exception[0].value[:150])

# --- Tracker: one bet of each type on a finished Week 14 game, then grade
at = AppTest.from_file(f"{ROOT}/pages/4_Bet_Tracker.py", default_timeout=240).run()
def W(kind, label):
    return next(w for w in getattr(at, kind) if w.label.startswith(label))
def add(game, kind, sel, line=None, odds=-110, stake=10, market=None, player=None):
    W("selectbox", "Game").set_value(game).run(); W("selectbox", "Bet type").set_value(kind).run()
    if kind == "Player prop":
        W("selectbox", "Prop").set_value(market).run(); W("text_input", "Player").set_value(player).run()
        W("selectbox", "Side").set_value(sel).run()
    else:
        W("selectbox", "Team" if kind in ("Moneyline", "Spread") else "Side").set_value(sel).run()
    if line is not None: W("number_input", "Line").set_value(line).run()
    W("number_input", "Odds").set_value(odds).run(); W("number_input", "Stake").set_value(stake).run()
    [b for b in at.button if b.label == "Add bet"][0].click().run()
    if at.exception: print("add EXC", at.exception[0].value[:200])
add("2026_14_KC_CIN", "Moneyline", "CIN", odds=135)            # CIN won 30-20 -> win
add("2026_14_KC_CIN", "Spread", "KC", line=2.5)                  # KC +2.5 lost by 10 -> loss
add("2026_14_KC_CIN", "Total", "Over", line=49.5)                # 50 total -> win
add("2026_14_KC_CIN", "Player prop", "Over", line=230.5, market="Passing yards", player="Patrick Mahomes")  # 243 -> win
add("2026_14_MIN_NE", "Total", "Under", line=19.0)               # 19 -> push
add("2026_15_NE_KC", "Moneyline", "KC", odds=-400)               # not played -> pending
print("metrics:", [(m.label, m.value) for m in at.metric])
print(at.dataframe[0].value[["Game", "Bet", "Odds", "Result", "Profit"]].to_string(index=False))
