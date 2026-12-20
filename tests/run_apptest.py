"""Smoke-test every page with AppTest. Usage: python tests/run_apptest.py [live|nokey]"""
import glob, os, shutil, sys, tempfile
mode = sys.argv[1] if len(sys.argv) > 1 else "live"
fx = os.path.abspath("tests/fixtures")
os.environ["FDB_CACHE_DIR"] = tempfile.mkdtemp()
os.environ["SLEEPER_FIXTURE"] = f"{fx}/sleeper.json"
os.environ["WEATHER_FIXTURE"] = f"{fx}/weather.json"
if mode == "live":
    os.environ["ODDS_FIXTURE_DIR"] = fx
from streamlit.testing.v1 import AppTest
ROOT = os.path.abspath(".")
for f in [f"{ROOT}/Home.py"] + sorted(glob.glob(f"{ROOT}/pages/*.py")):
    at = AppTest.from_file(f, default_timeout=240).run()
    errs = [e.value[:300] for e in at.exception]
    print(f"{mode:6} {os.path.relpath(f):32} title={[t.value for t in at.title][:1]} {'EXC ' + errs[0] if errs else 'ok'} | md={len(at.markdown)} df={len(at.dataframe)} warn={[w.value[:80] for w in at.warning][:1]}")
