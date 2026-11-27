"""Usage stats: the game's events, and writing them to a database."""
import pytest

import usage
from engine import Game
from gamebot import game_step


def answer_right(g):
    q = g.question
    g.submit(q.choices[q.choices.index(str(q.answer))] if q.kind == "choice"
             else str(q.answer))


def test_events_name_no_child_and_cover_a_quest():
    g = Game("Secret Name", "3", seed=1)
    ticks = iter(range(0, 10000, 7))
    g._clock = lambda: next(ticks)
    g.choose_region(0)
    g.start_region()
    while g.phase in ("question", "task", "game", "feedback"):
        if g.phase == "question":
            answer_right(g)
        elif g.phase == "game":
            game_step(g)
        elif g.phase == "task":
            g.submit_task(g.task.data.get("answer"))
            if g.phase == "task":            # no simple answer key: give up the task
                g.submit_task(None)
        else:
            g.advance()
    names = [e["event"] for e in g.events]
    assert names[0] == "region_start" and "answer" in names
    assert names[-1] == "region_won"
    won = g.events[-1]
    assert won["region"] == g.regions[0]["key"] and won["mode"] == "quest"
    assert won["seconds"] > 0 and won["gems"] == 1
    ans = next(e for e in g.events if e["event"] == "answer" and not e["task"])
    assert ans["correct"] and ans["attempt"] == 1 and ans["seconds"] == 7
    assert ans["topic"] in g.topics and 1 <= ans["tier"] <= 5
    assert "Secret Name" not in repr(g.events)


def test_leaving_and_trials_are_logged():
    g = Game("x", "4", seed=2)
    g.choose_region(1)
    g.start_region()
    g.leave_region()
    left = g.events[-1]
    assert left["event"] == "region_left" and left["stage"] == "question"
    assert left["topic"]
    g.choose_region(0, mode="trial")
    assert g.events[-1]["event"] == "region_start" and g.events[-1]["mode"] == "trial"
    while g.phase != "trial_done":
        if g.phase == "question":
            answer_right(g)
        else:
            g.advance()
    done = g.events[-1]
    assert done["event"] == "trial_done" and done["passed"] and done["right"] == 5


def test_rows_are_written_to_the_database(tmp_path, monkeypatch):
    pytest.importorskip("sqlalchemy")
    pytest.importorskip("pandas")
    monkeypatch.setenv("MATHQUEST_USAGE_DB", f"sqlite:///{tmp_path / 'u.db'}")
    g = Game("x", "K", seed=3)
    g.choose_region(0)
    g.start_region()
    answer_right(g)
    usage.record("a" * 32, g.grade, [{"event": "start", "how": "new"}] + g.events)
    usage.recorder().flush()
    df = usage.load()
    assert list(df["event"][:3]) == ["start", "region_start", "answer"]
    row = df.iloc[2]
    assert row["grade"] == "K" and row["visit"] == "a" * 32 and bool(row["correct"])
    assert '"question"' in row["data"]


def test_switched_off_and_broken_databases_never_raise(monkeypatch):
    monkeypatch.setenv("MATHQUEST_USAGE_DB", "off")
    assert usage.db_url() is None
    usage.record("v", "4", [{"event": "start"}])
    monkeypatch.setenv("MATHQUEST_USAGE_DB", "nonsense://nowhere")
    usage.record("v", "4", [{"event": "start"}])     # logged, not raised


def test_postgres_addresses_use_psycopg3():
    assert usage.normalize("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert usage.normalize("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert usage.normalize("sqlite:///usage.db").endswith("/usage.db")
    assert usage.normalize("sqlite:///usage.db") != "sqlite:///usage.db"


def test_peeking_at_a_region_intro_is_not_walking_out():
    g = Game("x", "4", seed=4)
    g.choose_region(0)
    g.leave_region()                  # back from the intro: never went in
    assert [e["event"] for e in g.events] == []


def test_a_visit_resumed_much_later_is_a_new_sitting():
    pd = pytest.importorskip("pandas")
    t = pd.Timestamp("2026-11-01 10:00", tz="UTC")
    df = pd.DataFrame({"visit": ["a", "a", "a", "b"],
                       "event": ["start", "answer", "start", "start"],
                       "ts": [t, t + pd.Timedelta(minutes=20),
                              t + pd.Timedelta(days=3), t]})
    out = usage.split_sittings(df)
    assert out["visit"].tolist()[:2] == ["a", "a"]
    assert out["visit"].nunique() == 3


def test_a_tab_left_open_over_recess_stays_one_sitting():
    pd = pytest.importorskip("pandas")
    t = pd.Timestamp("2026-11-01 10:00", tz="UTC")
    df = pd.DataFrame({"visit": ["a"] * 4,
                       "event": ["start", "region_start", "answer", "region_won"],
                       "ts": [t, t, t + pd.Timedelta(minutes=40),
                              t + pd.Timedelta(minutes=41)]})
    assert usage.split_sittings(df)["visit"].nunique() == 1


def test_a_non_ascii_dashboard_password_does_not_crash():
    pytest.importorskip("pandas")
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("../stats.py", default_timeout=30)
    at.secrets["stats_password"] = "Grüße"
    at.run()
    at.text_input[0].input("née").run()
    assert not at.exception
    assert any("Wrong password" in e.value for e in at.error)


def test_dashboard_works_before_anyone_wins_a_region(tmp_path, monkeypatch):
    pytest.importorskip("pandas")
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("MATHQUEST_USAGE_DB", f"sqlite:///{tmp_path / 'u.db'}")
    g = Game("x", "4", seed=5)
    g.choose_region(0)
    g.start_region()
    answer_right(g)
    usage.record("b" * 32, g.grade, [{"event": "start", "how": "new"}] + g.events)
    usage.recorder().flush()
    at = AppTest.from_file("../stats.py", default_timeout=60).run()
    assert not at.exception
    assert any(m.label == "Visits" and m.value == "1" for m in at.metric)


def miss_then_fix(g):
    """A wrong first try, then the right answer on the hinted second try."""
    q = g.question
    right = str(q.answer)
    g.submit(next(c for c in q.choices if c != right) if q.kind == "choice"
             else str(int(float(right.replace(",", ""))) + 10))
    g.submit(right)


def test_dashboard_shows_a_fixed_wrong_answer(tmp_path, monkeypatch):
    pytest.importorskip("pandas")
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("MATHQUEST_USAGE_DB", f"sqlite:///{tmp_path / 'u.db'}")
    g = Game("x", "4", seed=5)
    g.choose_region(0)
    g.start_region()
    miss_then_fix(g)
    for _ in range(3):                 # a few more answers after it
        g.advance()
        if g.phase == "question":
            answer_right(g)
    assert sum(e["event"] == "answer" for e in g.events) >= 4
    usage.record("c" * 32, g.grade, [{"event": "start", "how": "new"}] + g.events)
    usage.recorder().flush()
    at = AppTest.from_file("../stats.py", default_timeout=60).run()
    assert not at.exception
    shown = [d.value for d in at.dataframe]
    assert any("Fixed after the hint" in d.columns and (d["Fixed after the hint"] == "✅ yes").any()
               for d in shown)


@pytest.mark.parametrize("question, given, expected, kind", [
    ("Mira divides 891 by 3 with expanded notation: 891 = 600 + 270 + ?. "
     "What is the missing part?", "297", "21", "did 891 ÷ 3 instead"),
    ("855 = 500 + 350 + ?. What is the missing part?", "850", "5", "did 500 + 350 instead"),
    ("A trader has 857 seashells and gets 514 more. How many now?", "343", "1,371",
     "did 857 − 514 instead"),
    ("What is 515 − 416?", "109", "99", "off by 10 (carrying or borrowing slip)"),
    ("5 pounds = ? ounces", "90", "80", "off by 10"),
    ("0.94 ? 0.36   Which sign goes in the middle?", "<", ">", "swapped < and >"),
    ("Write 0.36 as a fraction in simplest form.", "36/100", "9/25",
     "right value, not in simplest form"),
    ("Which fraction is bigger?", "1/2", "7/10", "picked the smaller one"),
    ("Is 9 prime or composite?", "prime", "composite", "mixed up two ideas"),
    ("What digit is in the ones place of 96?", "9", "6", "picked the wrong digit"),
    ("11 − 4 = ?", "8", "7", "off by 1"),
    ("How many factors does 18 have?", "2", "6", None),
    ("Mia has 9. Leo has 4. How many fewer does Leo have?", "13", "5",
     "did 9 + 4 instead"),
    ("Mia has 9 shells. Leo has 4. How many more?", "13", "5", "did 9 + 4 instead"),
])
def test_wrong_answers_get_a_kind_of_slip(question, given, expected, kind):
    assert usage.mistake(question, given, expected) == kind


def test_a_reload_inside_a_region_is_found():
    pd = pytest.importorskip("pandas")
    t = pd.Timestamp("2026-11-01 10:00", tz="UTC")
    m = pd.Timedelta(minutes=1)
    df = pd.DataFrame({
        "visit": ["a"] * 7, "grade": ["1"] * 7,
        "event": ["start", "region_start", "answer", "start", "region_start",
                  "region_won", "start"],
        "region": [None, "mines", "mines", None, "mines", "mines", None],
        "correct": [None, None, False, None, None, None, None],
        "how": ["new", None, None, "refresh", None, None, "refresh"],
        "ts": [t + i * m for i in range(7)]})
    out = usage.mid_region_refreshes(df)
    assert len(out) == 1                       # the reload on the map is harmless
    row = out.iloc[0]
    assert row["region"] == "mines" and row["after_a_miss"] and row["minutes_in"] == 2


def test_a_reload_that_resumes_the_region_is_not_a_restart():
    pd = pytest.importorskip("pandas")
    t = pd.Timestamp("2026-11-01 10:00", tz="UTC")
    m = pd.Timedelta(minutes=1)
    df = pd.DataFrame({
        "visit": ["a"] * 6, "grade": ["4"] * 6,
        "event": ["start", "region_start", "answer", "start", "region_resume", "start"],
        "region": [None, "mines", "mines", None, "mines", None],
        "correct": [None, None, False, None, None, None],
        "how": ["new", None, None, "refresh", None, "refresh"],
        "ts": [t + i * m for i in range(6)]})
    out = usage.mid_region_refreshes(df)
    # the first reload came back into the mines; the second one did not
    assert len(out) == 1 and out.iloc[0]["ts"] == t + 5 * m
    assert out.iloc[0]["region"] == "mines" and out.iloc[0]["minutes_in"] == 4


def test_a_resume_is_logged_without_naming_the_child():
    g = Game("Zed Secretname", "4", seed=5)
    g.choose_region(0)
    g.start_region()
    answer_right(g)
    again = Game.from_code(g.name, g.to_code())
    assert again.resume(g.place())
    e = next(e for e in again.events if e["event"] == "region_resume")
    assert e["region"] == g.region["key"] and e["mode"] == "quest" and "encounter" in e
    assert "Secretname" not in repr(again.events) and g.to_code() not in repr(again.events)
