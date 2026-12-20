"""Streamlit Cloud can keep old copies of our modules in memory after a git push, so a page runs new
code against an old app_data.py. Bump CODE_VERSION here and in app_data.py on any push that changes
shared modules; pages call ensure() first and stale modules get reloaded."""
import importlib
import sys

CODE_VERSION = 2
MODULES = ["core.odds_math", "core.teams", "core.odds_api", "core.nflverse", "core.weather", "core.injuries",
           "core.second_opinion", "core.board", "core.value", "core.tracker", "app_data"]


def ensure():
    ad = sys.modules.get("app_data")
    if ad is not None and getattr(ad, "CODE_VERSION", 0) < CODE_VERSION:
        for name in MODULES:  # dependencies first
            if name in sys.modules:
                importlib.reload(sys.modules[name])
