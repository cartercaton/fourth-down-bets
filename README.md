# 🏈 Fourth Down Bets

A Streamlit dashboard for NFL betting research: **line shopping across sportsbooks, player props with stat trends, kickoff weather, live injuries, and a bet tracker**, with a win-probability model as a quiet second opinion.

Built on top of the *Fourth Down* BSAN 750 project (modeling app: [cartercaton/Fourth-Down](https://github.com/cartercaton/Fourth-Down)).

> **Bet responsibly.** 21+ only. This is an information tool, not betting advice. In our own backtest, betting the model's disagreements with the closing line lost money. Problem gambling help: **1-800-GAMBLER**.

## Pages

| Page | What it shows |
|---|---|
| **🏈 Game Board** | Every game this week: best moneyline, spread and total (and which book has it), the market's fair win %, the model's second opinion, kickoff weather, and starters out |
| **🛒 Line Shopping** | One game, every sportsbook side by side, best prices highlighted, each book's cut, and what the price difference means for break-even |
| **🎯 Player Props** | Prop lines from every book (passing/rushing/receiving yards, receptions, passing TDs, anytime TD) next to the player's last-5 average, hit rate over the line, injury status and weather, plus a game-log chart |
| **🌦️ Weather** | Forecast at each stadium for the hours of the game: temperature, wind and gusts, rain or snow, with flags for wind 15+ mph, precipitation and cold |
| **📒 Bet Tracker** | Log bets (moneyline, spread, total, props); they're graded automatically from final scores and player stats, with record, profit, ROI and a running-profit chart. Download or upload your bets as CSV |

## Data sources

| Data | Source | Cost and refresh |
|---|---|---|
| Odds and props | [The Odds API](https://the-odds-api.com) | Free plan, 500 credits a month (see budget below) |
| Schedules, scores, player game logs | [nflverse](https://github.com/nflverse/nflverse-data) | Free; cached 1–6 hours |
| Injuries | [Sleeper API](https://docs.sleeper.com/) | Free, non-commercial; pulled once a day as Sleeper asks |
| Weather | [Open-Meteo](https://open-meteo.com) | Free, no key; cached 3 hours |
| Win-probability model | `models/` + `data/`, built by `pipeline/Fourth_Down_ML_Workflow.ipynb` | Rerun weekly |

### Odds API credit budget (free plan)
- **Game lines:** 3 credits per pull, shared by every visitor, refreshed at most **twice a day** (about 180 credits a month).
- **Props:** loaded **one game at a time, only when you click**, up to 6 credits, then saved for 12 hours for everyone.
- **Reserve:** props stop when fewer than 40 credits remain, so game lines keep working all month. Credits reset on the 1st.
- The app shows the credits remaining under the page title.
- **Without a key** the board still works using the consensus closing lines from nflverse (one price per market); line shopping and props need the key.

## Setup

### Deploy (Streamlit Community Cloud)
1. [share.streamlit.io](https://share.streamlit.io) → **Create app** → repo `cartercaton/fourth-down-bets`, branch `main`, main file **`Home.py`**.
2. **Advanced settings → Secrets**, paste:
   ```toml
   ODDS_API_KEY = "your-key-from-the-odds-api"
   ```
3. Deploy.

### Run locally
```bash
pip install -r requirements.txt
streamlit run Home.py
```
For the key, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` (git-ignored). **Never commit the key.**

### Weekly update (model second opinion)
Run `pipeline/Fourth_Down_ML_Workflow.ipynb` in Google Colab (Runtime → Run all), then copy its `data/week_predictions.csv`, `data/week_starters.csv` and `models/fourth_down_model.joblib` into this repo. Odds, props, weather and injuries update on their own.

## How the numbers work
- **Fair win %** = each book's two prices converted to probabilities with the book's cut removed, averaged across books.
- **Book's cut (hold)** = how far a book's two implied probabilities add up past 100%. Lower is better for you.
- **Best price** for spreads and totals favors the better number first (for example, +3.5 over +3), then the better price.
- **Hit rate** on props = how often the player cleared the line in his last 10 games. The books know the same history; treat it as context, not a signal.
- **Anytime TD** props only have a "Yes" side, so the app shows the **break-even %** instead of a fair chance.
- **Injuries** count starters listed Out or Doubtful (the rule the model was trained on); Questionable and long-term IR players are listed for context.

## Testing
Offline tests use **synthetic** odds, props and weather (clearly fake data built from the real schedule) plus a saved Sleeper sample; they never run in the deployed app.
```bash
export PYTHONPATH=$PWD
python tests/make_fixtures.py        # rebuild the synthetic test data
python tests/run_apptest.py live     # every page with sample odds
python tests/run_apptest.py nokey    # every page without an API key
python tests/run_interactions.py     # load props; grade one bet of each type
```

## Repo layout
```
Home.py                  # Game Board
pages/                   # Line Shopping, Player Props, Weather, Bet Tracker
app_data.py              # cached loaders shared by the pages
core/                    # odds API client, odds math, board logic, weather, injuries, nflverse, tracker, model
models/, data/           # win-probability model and this week's inputs (from the pipeline notebook)
pipeline/                # the modeling notebook (Google Colab)
tests/                   # synthetic fixtures and smoke tests
```
