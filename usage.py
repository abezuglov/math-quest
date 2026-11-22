"""Anonymous usage stats: how many play, how far they get, where they get stuck.

The game (engine.py) notes events such as "answer", "region_won" or "defeat".
The app hands them here with a random visit id and the grade, and a background
thread writes them to a database, so a slow or broken database never slows
down or stops the game. Nothing stored names the child: no hero name, no hero
code, no IP address.

Where the events go (the first one set wins):
  1. the environment variable MATHQUEST_USAGE_DB,
  2. `usage_db = "..."` in .streamlit/secrets.toml (or the Streamlit Cloud
     Secrets box),
  3. USAGE_DB in config.py (a local SQLite file by default).
Any SQLAlchemy address works, e.g. a free hosted Postgres:
  postgresql://user:password@host:5432/dbname
Set it to "off" (or USAGE_TRACKING = False in config.py) to collect nothing.

See the numbers with:  streamlit run stats.py
"""
from __future__ import annotations

import datetime
import fractions
import itertools
import json
import logging
import os
import queue
import re
import threading
import time

import config

log = logging.getLogger(__name__)
HERE = os.path.dirname(os.path.abspath(__file__))

# Events get these as real columns (easy to query); everything else goes in `data`.
COLUMNS = ("region", "mode", "kind", "topic", "tier", "correct", "attempt", "seconds")


def db_url():
    """The database address, or None when usage stats are switched off."""
    if not getattr(config, "USAGE_TRACKING", True):
        return None
    url = os.environ.get("MATHQUEST_USAGE_DB")
    if url is None:
        try:
            import streamlit as st
            url = st.secrets.get("usage_db")
        except Exception:      # no secrets file: that is fine
            url = None
    if url is None:
        url = getattr(config, "USAGE_DB", None)
    url = str(url or "").strip()
    if url.lower() in ("", "off", "none", "false"):
        return None
    return normalize(url)


def normalize(url):
    """Hosted Postgres services hand out postgres:// addresses; use psycopg 3.
    A relative SQLite path is taken from the game's folder, not the shell's."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        path = url[len("sqlite:///"):]
        if path and path != ":memory:" and not os.path.isabs(path):
            return "sqlite:///" + os.path.join(HERE, path).replace("\\", "/")
    return url


def events_table(meta):
    from sqlalchemy import (Boolean, Column, DateTime, Float, Integer, String,
                            Table, Text)
    return Table(
        "events", meta,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("ts", DateTime(timezone=True), index=True),
        Column("visit", String(32), index=True),
        Column("grade", String(2)),
        Column("event", String(20), index=True),
        Column("region", String(40)),
        Column("mode", String(10)),
        Column("kind", String(10)),
        Column("topic", String(60)),
        Column("tier", Integer),
        Column("correct", Boolean),
        Column("attempt", Integer),
        Column("seconds", Float),
        Column("data", Text),
    )


def make_engine(url):
    from sqlalchemy import MetaData, create_engine
    engine = create_engine(url, pool_pre_ping=True)
    meta = MetaData()
    table = events_table(meta)
    meta.create_all(engine)
    return engine, table


def to_row(visit, grade, event, now=None):
    """One event dict from the game -> one database row."""
    event = dict(event)
    row = {"ts": now or datetime.datetime.now(datetime.timezone.utc),
           "visit": str(visit)[:32], "grade": str(grade)[:2],
           "event": str(event.pop("event", "?"))[:20]}
    for col in COLUMNS:
        row[col] = event.pop(col, None)
    for col, size in (("region", 40), ("mode", 10), ("kind", 10), ("topic", 60)):
        if row[col] is not None:
            row[col] = str(row[col])[:size]
    row["data"] = json.dumps(event, default=str) if event else None
    return row


class Recorder:
    """Writes rows to the database on a background thread."""

    def __init__(self, url):
        self.url = url
        self.queue = queue.Queue(maxsize=20000)
        self.thread = threading.Thread(target=self._run, name="usage-stats", daemon=True)
        self.thread.start()

    def put(self, rows):
        for row in rows:
            try:
                self.queue.put_nowait(row)
            except queue.Full:     # the database is down for long: drop, don't block
                return

    def _run(self):
        engine = table = None
        while True:
            batch = [self.queue.get()]
            while len(batch) < 500:
                try:
                    batch.append(self.queue.get_nowait())
                except queue.Empty:
                    break
            for attempt in range(3):
                try:
                    if engine is None:
                        engine, table = make_engine(self.url)
                    with engine.begin() as conn:
                        conn.execute(table.insert(), batch)
                    break
                except Exception as e:   # never let stats break anything
                    log.warning("usage stats: could not write %d events (%s)",
                                len(batch), e)
                    engine = None
                    time.sleep(2 * (attempt + 1))
            for _ in batch:
                self.queue.task_done()

    def flush(self, timeout=10.0):
        """Wait until everything queued is written (for tests and scripts)."""
        end = time.monotonic() + timeout
        while self.queue.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.02)


_recorder = None
_recorder_url = None
_lock = threading.Lock()


def recorder():
    """The shared Recorder for the current address (None when switched off)."""
    global _recorder, _recorder_url
    url = db_url()
    if url is None:
        return None
    with _lock:
        if _recorder is None or _recorder_url != url:
            _recorder, _recorder_url = Recorder(url), url
        return _recorder


def record(visit, grade, events):
    """Queue the game's events. Never raises."""
    if not events:
        return
    try:
        rec = recorder()
        if rec is not None:
            now = datetime.datetime.now(datetime.timezone.utc)
            rec.put([to_row(visit, grade, e, now) for e in events])
    except Exception as e:
        log.warning("usage stats: %s", e)


def split_sittings(df, gap_minutes=30):
    """A visit id lives in the page address, so a bookmark opened days later
    carries the old one. Split a visit where the page was opened again (a
    `start` event) after more than `gap_minutes` of quiet: each part is one
    sitting (a, a~2, a~3 ...). A tab merely left open (no `start`) stays one."""
    import pandas as pd
    df = df.sort_values(["visit", "ts"])
    gap = ((df.groupby("visit")["ts"].diff() > pd.Timedelta(minutes=gap_minutes))
           & (df["event"] == "start"))
    part = gap.astype(int).groupby(df["visit"]).cumsum()
    df["visit"] = df["visit"].where(part == 0, df["visit"] + "~" + (part + 1).astype(str))
    return df.sort_index()


def load(url=None):
    """All events as a pandas DataFrame (for stats.py)."""
    import pandas as pd
    from sqlalchemy import select
    engine, table = make_engine(url or db_url())
    with engine.connect() as conn:
        df = pd.read_sql(select(table), conn)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df


# --- reading the events (for stats.py) -----------------------------------

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _number(text):
    try:
        return float(str(text).replace(",", "").strip())
    except ValueError:
        return None


def _fraction(text):
    m = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", str(text))
    if m and int(m[2]):
        return fractions.Fraction(int(m[1]), int(m[2]))
    return None


def _show(x):
    return f"{int(x):,}" if float(x).is_integer() else f"{x:g}"


def mistake(question, given, expected):
    """A short guess at the kind of slip behind a wrong answer, or None.

    It only names patterns it can see in the numbers (a different operation,
    off by 10 from a regrouping slip, < and > swapped, a fraction not
    simplified ...); anything else is None."""
    q, g, e = str(question or ""), str(given or "").strip(), str(expected or "").strip()
    if g.lower() in ("", "none", "nan"):
        return "no answer"
    if {g, e} == {"<", ">"}:
        return "swapped < and >"
    fg, fe = _fraction(g), _fraction(e)
    if fg is not None and fg == fe:
        return "right value, not in simplest form"
    ng, ne = _number(g), _number(e)
    vg, ve = (fg, fe) if fg is not None and fe is not None else (ng, ne)
    if vg is not None and ve is not None:
        which = re.search(r"\bwhich\b", q, re.I)   # not "How many more?": a difference
        if which and re.search(r"bigger|greater|larger|more\?", q, re.I) and vg < ve:
            return "picked the smaller one"
        if which and re.search(r"smaller|less\?|fewer", q, re.I) and vg > ve:
            return "picked the bigger one"
    if ng is None or ne is None:
        if not re.search(r"\d", g + e) and len(g) < 30 and len(e) < 30:
            return "mixed up two ideas"
        return None
    nums = list(dict.fromkeys(_number(n) for n in _NUMBER.findall(q)))[:6]
    pairs = list(itertools.permutations(nums, 2))
    for sym, op in (("+", lambda a, b: a + b), ("×", lambda a, b: a * b),
                    ("−", lambda a, b: a - b), ("÷", lambda a, b: a / b if b else None)):
        for a, b in pairs:
            value = op(a, b)
            if value is not None and abs(value - ng) < 1e-9 and abs(value - ne) > 1e-9:
                return f"did {_show(a)} {sym} {_show(b)} instead"
    if ng in nums:
        return "repeated a number from the question"
    if re.search(r"digit|place", q, re.I) and len(g) == 1 and any(
            g in _show(n).replace(",", "") for n in nums):
        return "picked the wrong digit"
    off = abs(ng - ne)
    if off == 1:
        return "off by 1"
    if off in (10, 100, 1000, 10000):
        if re.search(r"[+−-]|more|left|takes|gives", q):
            return f"off by {_show(off)} (carrying or borrowing slip)"
        return f"off by {_show(off)}"
    if off <= max(2, 0.05 * abs(ne)):
        return "close (a small slip)"
    return None


def mid_region_refreshes(df):
    """Every refresh of the page that came while the hero was inside a region
    and started it again.

    The game keeps the hero (gems, levels, XP) in the page address, and since
    the `region_resume` event the place inside a region too: a refresh that
    is followed by `region_resume` came back to the same encounter and is not
    counted. Older visits (and a place that could not be restored) restarted.
    `df` needs visit, grade, ts, event, region, correct and how (from data)."""
    import pandas as pd
    rows = []
    for visit, g in df.sort_values("ts", kind="stable").groupby("visit", sort=False):
        region = entered = last_ok = pending = None
        for r in g.itertuples(index=False):
            if r.event == "region_resume" and pending is not None:
                rows.pop()                          # not a restart after all
                region, entered = pending
            elif r.event == "region_start":
                region, entered, last_ok = r.region, r.ts, None
            elif r.event in ("region_won", "region_left", "trial_done", "victory"):
                region = None
            elif r.event == "answer":
                last_ok = bool(r.correct)
            pending = None
            if r.event == "start":
                if region is not None and getattr(r, "how", None) == "refresh":
                    rows.append({"visit": visit, "grade": r.grade, "region": region,
                                 "ts": r.ts, "after_a_miss": last_ok is False,
                                 "minutes_in": (r.ts - entered).total_seconds() / 60})
                    pending = (region, entered)
                region = None
    return pd.DataFrame(rows, columns=["visit", "grade", "region", "ts",
                                       "after_a_miss", "minutes_in"])
