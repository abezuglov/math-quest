"""Smoke test: drive the real Streamlit screens through a whole game."""
import os

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from engine import Game  # noqa: E402
from gamebot import answer_for, smart_move  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")
SIDE = ("Restart game", "⬅️ Back to the map", "Play again from the beginning 🔁")


def click(at, pred):
    next(b for b in at.button if pred(b)).click().run()


def set_task(at, g, good):
    """Work the controls of a hands-on task, right or wrong."""
    d, key = g.task.data, f"task_{g.qcount}"
    kind = g.task.kind
    if kind in ("coins", "multiples"):
        pool = d["bags"] if kind == "coins" else d["numbers"]
        at.button_group(key=key).set_value(list(d["answer"]) if good else list(pool))
    elif kind == "share":
        at.slider(key=key).set_value(d["each"] if good else d["each"] + 1)
        at.number_input(key=key + "_left").set_value(d["left"])
    elif kind == "shade":
        at.slider(key=key).set_value(d["answer"] if good else d["answer"] - 1)
    elif kind == "garden":
        at.slider(key=key + "_l").set_value(d["length"] if good else d["width"])
        at.slider(key=key + "_w").set_value(d["width"])
    else:
        n = len(d["lines"])
        at.radio(key=key).set_value(d["answer"] if good else (d["answer"] + 1) % n)


def play_game_step(at, g, good=True):
    """One move or answer in a game, through the real widgets."""
    m = g.match
    if m.stage == "move":
        key = f"gm_{g.qcount}_{m.step}_{smart_move(m)}"
        click(at, lambda b: b.key == key)
        return
    c, key = m.check, f"gc_{g.qcount}_{m.step}"
    value = answer_for(c, good)
    if c.kind == "choice":
        click(at, lambda b: b.key == f"{key}_{value}")
        return
    if c.kind == "set":
        at.button_group(key=key).set_value(list(value))
        click(at, lambda b: b.key == f"{key}_go")
        return
    if c.kind == "pair":
        at.text_input(key=f"{key}_a").set_value(str(value[0]))
        at.text_input(key=f"{key}_b").set_value(str(value[1]))
    else:
        at.text_input(key=f"{key}_a").set_value(value)
    click(at, lambda b: b.label == "Answer ✅")


def start(grade="4"):
    """The title screen for a grade (as from a teacher's ?grade= link)."""
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["grade"] = grade
    at.run()
    assert not at.exception, at.exception
    return at


@pytest.mark.parametrize("grade", ["4", "K", "5"])
def test_full_playthrough_through_the_ui(grade):
    import curriculum
    at = start(grade)
    assert not at.exception
    at.text_input[0].set_value("Testy <b>")
    click(at, lambda b: "Begin" in b.label)
    g = at.session_state["game"]
    assert g.phase == "map" and g.grade == grade
    seen, kinds, games_seen = set(), set(), set()
    turn = 0
    for _ in range(900):
        assert not at.exception, at.exception
        seen.add(g.phase)
        if g.phase == "victory":
            break
        if g.phase == "map":
            assert at.query_params["hero"] in (g.to_code(), [g.to_code()])
            i = next(i for i in range(len(g.regions)) if g.status(i) == "open")
            # try (and fail) one speed trial on the way, then play full quests
            trial = i == 1 and "trial_done" not in seen
            click(at, lambda b: b.key == (f"t_{i}" if trial else f"q_{i}"))
        elif g.phase == "question":
            turn += 1
            q = g.question
            miss = turn % 4 == 0 or g.enc["kind"] == "trial"    # every 4th one wrong
            if q.kind == "choice":
                want = next(c for c in q.choices if (c != q.answer) == miss)
                click(at, lambda b: b.key == f"c_{g.qcount}_{g.enc['attempt']}_{want}")
            else:
                right = curriculum.show_answer(q)
                at.text_input[0].set_value(("2" if right == "1" else "1") if miss else right)
                click(at, lambda b: "⚔️" in b.label or "✅" in b.label)
        elif g.phase == "game":
            games_seen.add(g.match.kind)
            play_game_step(at, g, good=g.match.step % 5 != 3)   # now and then a miss
        elif g.phase == "task":
            kinds.add(g.task.kind)
            if g.task.kind == "ledger" and g.enc["attempt"] == 0:
                click(at, lambda b: (b.key or "").startswith("task_go_"))   # nothing picked
                assert at.session_state["game"].phase == "task"
            set_task(at, g, good=g.enc["attempt"] == 1 or g.task.kind in ("coins", "ledger"))
            at.run()
            assert not at.exception, at.exception
            click(at, lambda b: (b.key or "").startswith("task_go_"))
        else:
            click(at, lambda b: b.label not in SIDE and "Rematch" not in b.label)
        g = at.session_state["game"]
    assert g.phase == "victory"
    assert {"map", "region_intro", "question", "task", "feedback", "region_done",
            "trial_done", "story"} <= seen
    assert kinds == {r["task"] for r in curriculum.grade(grade).regions if r.get("task")}
    assert games_seen == {r["game"] for r in curriculum.grade(grade).regions if r.get("game")}
    cert = next(m.value for m in at.markdown if "Certificate of Heroism" in m.value)
    assert "Testy &lt;b&gt;" in cert
    assert curriculum.grade(grade).name in cert

    # after the certificate: back to the map, then quick practice on a won region
    click(at, lambda b: "Back to the map" in b.label and b.label not in SIDE)
    g = at.session_state["game"]
    assert g.phase == "map" and g.all_done
    click(at, lambda b: b.key == "t_0")
    g = at.session_state["game"]
    assert g.phase == "question" and g.enc["kind"] == "trial"
    assert not at.exception


def test_hero_comes_back_from_the_address_or_a_typed_code():
    at = start()
    at.text_input[0].set_value("Zed")
    click(at, lambda b: "Begin" in b.label)
    click(at, lambda b: b.key == "q_0")
    click(at, lambda b: b.key == "intro_leave")
    g = at.session_state["game"]
    g.done.update({"village", "mines"})
    g.xp = 345
    code = g.to_code()

    again = AppTest.from_file(APP, default_timeout=30)
    again.query_params["hero"] = code
    again.query_params["name"] = "Zed"
    again.run()
    assert not again.exception
    h = again.session_state["game"]
    assert h.name == "Zed" and h.xp == 345 and h.done == {"village", "mines"}

    typed = AppTest.from_file(APP, default_timeout=30).run()   # no grade: the code has it
    typed.text_input(key="resume_name").set_value("Zed")
    typed.text_input(key="resume_code").set_value("nonsense")
    click(typed, lambda b: "Continue my quest" in b.label)
    assert "game" not in typed.session_state and typed.warning
    typed.text_input(key="resume_code").set_value(code.lower())
    click(typed, lambda b: "Continue my quest" in b.label)
    assert typed.session_state["game"].done == {"village", "mines"}

    broken = AppTest.from_file(APP, default_timeout=30)
    broken.query_params["hero"] = "XXXX-XXXX-XXXX"
    broken.run()
    assert not broken.exception and "game" not in broken.session_state


def test_grade_is_picked_on_the_title_screen_or_comes_from_the_link():
    import curriculum
    grades = [c for c in curriculum.load_all()]
    keys = {f"grade_{c}" for c in grades}
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    # no grade in the link: big buttons first, no name box yet
    assert {b.key for b in at.button} >= keys
    assert all(t.form_id != "start" for t in at.text_input)
    click(at, lambda b: b.key == f"grade_{grades[-1]}")
    assert not any(b.key in keys for b in at.button)
    at.text_input[0].set_value("Pia")
    click(at, lambda b: "Begin" in b.label)
    g = at.session_state["game"]
    assert g.grade == grades[-1] and g.phase == "map"
    assert at.query_params["grade"] in (g.grade, [g.grade])
    hud = next(m.value for m in at.markdown if "class=\"hud\"" in m.value)
    assert curriculum.grade(g.grade).name in hud

    # a teacher's link with the grade skips the buttons
    linked = AppTest.from_file(APP, default_timeout=30)
    linked.query_params["grade"] = grades[0].lower()
    linked.run()
    assert not linked.exception
    assert not any(b.key in keys for b in linked.button)
    linked.text_input[0].set_value("Quin")
    click(linked, lambda b: "Begin" in b.label)
    assert linked.session_state["game"].grade == grades[0]

    # an unknown grade in the link is ignored
    odd = AppTest.from_file(APP, default_timeout=30)
    odd.query_params["grade"] = "9"
    odd.run()
    assert not odd.exception and {b.key for b in odd.button} >= keys


def test_change_grade_in_the_sidebar_starts_a_new_hero_and_keeps_the_old_code():
    import curriculum
    grades = [c for c in curriculum.load_all()]
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["grade"] = grades[0]
    at.run()
    at.text_input[0].set_value("Rae")
    click(at, lambda b: "Begin" in b.label)
    g = at.session_state["game"]
    g.xp = 250
    old_code = g.to_code()
    target = grades[-1]
    at.selectbox(key="side_grade").set_value(target).run()
    at.checkbox(key="side_grade_sure").check().run()
    click(at, lambda b: b.label == "Change grade")
    assert not at.exception
    h = at.session_state["game"]
    assert h is not g and h.grade == target and h.xp == 0 and h.name == "Rae"
    assert at.query_params["grade"] in (target, [target])
    assert Game.from_code("Rae", old_code).xp == 250


def restart(at):
    at.checkbox(key="side_sure").check().run()
    click(at, lambda b: b.label == "Restart game")


def test_restart_keeps_a_teachers_grade_link_but_not_a_childs_pick():
    import curriculum
    grades = [c for c in curriculum.load_all()]
    keys = {f"grade_{c}" for c in grades}
    # a child picked the grade: the next child gets the grade buttons again
    at = AppTest.from_file(APP, default_timeout=30).run()
    click(at, lambda b: b.key == f"grade_{grades[-1]}")
    at.text_input[0].set_value("Pia")
    click(at, lambda b: "Begin" in b.label)
    restart(at)
    assert not at.exception and "game" not in at.session_state
    assert {b.key for b in at.button} >= keys
    # a teacher's ?grade= link survives the restart
    linked = AppTest.from_file(APP, default_timeout=30)
    linked.query_params["grade"] = grades[0]
    linked.run()
    linked.text_input[0].set_value("Quin")
    click(linked, lambda b: "Begin" in b.label)
    restart(linked)
    assert not linked.exception and "game" not in linked.session_state
    assert not any(b.key in keys for b in linked.button)
    assert linked.query_params["grade"] in (grades[0], [grades[0]])


def _params(at):
    return {k: (v[0] if isinstance(v, list) else v) for k, v in at.query_params.items()}


def test_an_old_link_1_address_still_keeps_the_teachers_grade():
    import curriculum
    grades = [c for c in curriculum.load_all()]
    keys = {f"grade_{c}" for c in grades}
    old = AppTest.from_file(APP, default_timeout=30)
    for k, v in {"hero": Game("Quin", grades[0]).to_code(), "name": "Quin",
                 "grade": grades[0], "link": "1"}.items():
        old.query_params[k] = v
    old.run()
    assert not old.exception and "game" in old.session_state
    p = _params(old)
    assert p.get("teacher") == grades[0] and "link" not in p
    restart(old)
    assert not old.exception and "game" not in old.session_state
    assert not any(b.key in keys for b in old.button)
    assert old.query_params["grade"] in (grades[0], [grades[0]])


def test_a_teachers_grade_link_survives_a_refresh_then_restart():
    import curriculum
    grades = [c for c in curriculum.load_all()]
    keys = {f"grade_{c}" for c in grades}
    linked = AppTest.from_file(APP, default_timeout=30)
    linked.query_params["grade"] = grades[0]
    linked.run()
    linked.text_input[0].set_value("Quin")
    click(linked, lambda b: "Begin" in b.label)
    # refresh: a new session opened with the address the game wrote
    again = AppTest.from_file(APP, default_timeout=30)
    for k, v in _params(linked).items():
        again.query_params[k] = v
    again.run()
    assert not again.exception and "game" in again.session_state
    restart(again)
    assert not again.exception and "game" not in again.session_state
    assert not any(b.key in keys for b in again.button)
    assert again.query_params["grade"] in (grades[0], [grades[0]])
    # a child's own pick is still not kept after a refresh
    at = AppTest.from_file(APP, default_timeout=30).run()
    click(at, lambda b: b.key == f"grade_{grades[-1]}")
    at.text_input[0].set_value("Pia")
    click(at, lambda b: "Begin" in b.label)
    fresh = AppTest.from_file(APP, default_timeout=30)
    for k, v in _params(at).items():
        fresh.query_params[k] = v
    fresh.run()
    restart(fresh)
    assert {b.key for b in fresh.button} >= keys


def test_a_teachers_link_keeps_its_grade_after_a_child_resumes_another_grade():
    from engine import Game
    code = Game("Rex", "5", seed=1).to_code()
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["grade"] = "3"
    at.run()
    at.text_input(key="resume_name").set_value("Rex")
    at.text_input(key="resume_code").set_value(code)
    click(at, lambda b: "Continue my quest" in b.label)
    assert "game" in at.session_state and at.session_state.game.grade == "5"
    # refresh with the address the game wrote, then restart for the next child
    again = AppTest.from_file(APP, default_timeout=30)
    for k, v in _params(at).items():
        again.query_params[k] = v
    again.run()
    assert not again.exception and again.session_state.game.grade == "5"
    restart(again)
    assert again.query_params["grade"] in ("3", ["3"])


def test_a_grade_with_every_topic_switched_off_shows_a_message(monkeypatch):
    import curriculum
    for t in curriculum.grade("4").topics.values():
        monkeypatch.setattr(t, "enabled", False)
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["grade"] = "4"
    at.run()
    at.text_input[0].set_value("Zed")
    click(at, lambda b: "Begin" in b.label)
    assert not at.exception and "game" not in at.session_state
    assert any("cannot be played" in e.value for e in at.error)
