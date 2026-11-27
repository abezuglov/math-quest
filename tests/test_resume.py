"""A reload inside a region comes back to the same place (the page's `at=`)."""
import os

import pytest

import config
import curriculum
from engine import Game
from gamebot import game_step


def answer(g, right=True):
    """Answer the question, task or game on screen, right or wrong."""
    if g.phase == "game":
        game_step(g, right)
        return
    if g.phase == "task":
        d = g.task.data
        if g.task.kind in ("coins", "multiples"):
            pool = d["bags"] if g.task.kind == "coins" else d["numbers"]
            g.submit_task(list(d["answer"]) if right else list(pool))
        elif g.task.kind == "share":
            g.submit_task((d["each"] + (0 if right else 1), d["left"]))
        elif g.task.kind == "shade":
            g.submit_task(d["answer"] if right else d["answer"] - 1)
        elif g.task.kind == "garden":
            g.submit_task((d["length"], d["width"]) if right else (d["width"], d["width"]))
        else:
            g.submit_task(d["answer"] if right else (d["answer"] + 1) % len(d["lines"]))
        return
    q = g.question
    good = curriculum.show_answer(q)
    if q.kind == "choice":
        g.submit(next(c for c in q.choices if (c == str(q.answer)) == right))
    else:
        g.submit(good if right else ("2" if good == "1" else "1"))


def reload(g, seed=1):
    """What a reload does: a new game from the hero code, then the place."""
    again = Game.from_code(g.name, g.to_code(), seed=seed)
    at = g.place()
    return again, (again.resume(at) if at else False)


def into_region(grade="4", i=0, seed=3):
    g = Game("Ada", grade, seed=seed)
    g.choose_region(i)
    g.start_region()
    return g


def to_first(g, kinds):
    """Play right answers until an encounter of one of these kinds is on screen."""
    for _ in range(200):
        if g.phase in ("question", "task") and g.enc["kind"] in kinds:
            return
        if g.phase == "feedback":
            g.advance()
        else:
            answer(g)
    raise AssertionError(f"no {kinds} encounter")


def test_the_map_and_the_intro_have_no_place():
    g = Game("Ada", "4", seed=1)
    assert g.place() is None
    g.choose_region(0)
    assert g.phase == "region_intro" and g.place() is None


def test_a_reload_comes_back_to_the_same_encounter_and_health():
    g = into_region()
    to_first(g, ("fight", "boss"))
    answer(g, right=False)                      # takes damage
    g.advance()
    answer(g)                                   # one hit on the monster
    idx, hp, monster = g.enc_idx, g.hp, g.enc["monster_hp"]
    assert hp < config.MAX_HP
    again, ok = reload(g)
    assert ok and again.phase in ("question", "task")
    assert (again.region["key"], again.mode, again.enc_idx) == (g.region["key"], "quest", idx)
    assert again.hp == hp and again.enc["monster_hp"] == monster
    assert any(e["event"] == "region_resume" and e["encounter"] == idx
               for e in again.events)
    assert not any(e["event"] == "region_start" for e in again.events)


def test_a_missed_riddle_stays_missed_after_a_reload():
    g = into_region()
    to_first(g, ("riddle",))
    while g.question.kind == "choice":          # a typed riddle gets a second try
        g = into_region(seed=g.rng.randrange(10**6))
        to_first(g, ("riddle",))
    topic, xp = g.question.topic, g.xp
    answer(g, right=False)
    assert g.phase == "question" and g.enc["attempt"] == 1
    again, ok = reload(g)
    assert ok and again.enc["attempt"] == 1     # the new question is the second try
    assert again.streak == 0 and again.wrong_run[topic] == g.wrong_run[topic] == 1
    tier = again.tiers[again.question.topic]
    answer(again)
    assert again.feedback.xp == config.XP_BASE * tier // 2      # half the XP
    assert again.feedback.tier_change == 0 and again.xp == xp + again.feedback.xp


def _healer(seed):
    """A game whose healer (before a fight, on low health) asks a typed question."""
    g = into_region(seed=seed)
    for _ in range(200):
        if g.phase == "feedback" and g.feedback.encounter_over:
            nxt = g.enc_idx + 1
            if nxt < len(g.region["encounters"]) and                     g.region["encounters"][nxt]["kind"] in ("fight", "boss"):
                g.hp = config.LOW_HP - 5
                g.advance()
                return g
        g.advance() if g.phase == "feedback" else answer(g)
    return None


def test_a_missed_healer_question_stays_missed_after_a_reload():
    for seed in range(40):
        g = _healer(seed)
        if g and g.enc["kind"] == "healer" and g.question.kind != "choice":
            break
    else:
        pytest.skip("no typed healer question found")
    answer(g, right=False)
    assert g.phase == "question" and g.enc["attempt"] == 1
    again, ok = reload(g)
    assert ok and again.enc["kind"] == "healer" and again.enc["attempt"] == 1
    xp = again.xp
    answer(again)
    assert again.feedback.tier_change == 0 and again.xp - xp == again.feedback.xp
    assert again.feedback.xp == config.XP_BASE * again.question.tier // 2


def test_a_resumed_region_does_not_make_up_a_time_to_win():
    g = into_region()
    answer(g)
    again, ok = reload(g)
    assert ok and again._region_at is None
    assert again.events[-1]["event"] == "region_resume"


def test_an_answered_encounter_is_not_played_again_after_a_reload():
    g = into_region()
    to_first(g, ("riddle",))
    idx = g.enc_idx
    answer(g)
    assert g.phase == "feedback" and g.feedback.encounter_over
    again, ok = reload(g)
    assert ok and again.enc_idx == idx + 1 and again.xp == g.xp


def test_a_reload_on_the_last_feedback_wins_the_region():
    g = into_region()
    for _ in range(300):
        if g.phase == "feedback" and g.feedback.encounter_over and \
                g.enc_idx == len(g.region["encounters"]) - 1:
            break
        g.advance() if g.phase == "feedback" else answer(g)
    again, ok = reload(g)
    assert ok and again.phase == "region_done" and g.region["key"] in again.done
    assert again.place() is None


def test_a_speed_trial_resumes_with_its_score():
    g = Game("Ada", "4", seed=2)
    g.choose_region(0, "trial")
    answer(g)
    g.advance()
    answer(g, right=False)
    again, ok = reload(g)
    assert ok and again.mode == "trial" and again.phase == "question"
    assert (again.enc["asked"], again.enc["right"]) == (3, 1)


def test_leaving_winning_or_losing_clears_the_place():
    g = into_region()
    answer(g)
    assert g.place()
    g.leave_region()
    assert g.place() is None
    g = into_region()
    to_first(g, ("fight", "boss"))
    while g.phase != "defeat":
        if g.phase == "feedback":
            g.advance()
        else:
            answer(g, right=False)
        if g.phase == "feedback" and g.feedback.defeated:
            assert g.place() is None
    assert g.place() is None


@pytest.mark.parametrize("at", [
    "", "junk", "1.4.nowhere.q.0.0.0.5.0..0.", "1.4.village.q.0.99.0.5.0..0.",
    "1.4.village.q.0.0.0.0.0..0.", "1.4.village.q.0.0.0.999.0..0.", "1.4.village.x.0.0.0.5.0..0.",
    "9.4.village.q.0.0.0.5.0..0.", "1.4.village.q.1.0.0.5.0..0.", "1.4.village.q.0.0.0.5.0.z.0.",
    "1.4.village.t.0.9.3.5.0..0.", "1.4.village.q.0.0.0.5.0..0.999-1", "1.4.village.q.0.0.0.5",
    "1.4.village.q.0.-1.0.5.0..0.", "1.4.peak.q.0.0.0.5.0..0.", "1.1.village.q.0.0.0.5.0..0.",
])
def test_a_bad_place_lands_on_the_map(at):
    g = Game("Ada", "4", seed=1)
    assert g.resume(at) is False
    assert g.phase == "map" and g.enc is None and g.hp == config.MAX_HP


def test_a_place_from_another_grade_lands_on_the_map():
    g = into_region("1")
    answer(g)
    at = g.place()
    other = Game("Ada", "4", seed=1)
    assert at and other.resume(at) is False and other.phase == "map"


def test_a_place_in_a_region_won_since_is_outdated():
    g = into_region()
    answer(g)
    at = g.place()
    g.done.add(g.region["key"])
    again = Game.from_code(g.name, g.to_code())
    again.phase = "map"                         # (a story page would come first)
    assert again.resume(at) is False and again.enc is None


# --- in the real app ---------------------------------------------------------

st_test = pytest.importorskip("streamlit.testing.v1")
APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")


def _params(at):
    return {k: (v[0] if isinstance(v, list) else v) for k, v in at.query_params.items()}


def _open(params):
    at = st_test.AppTest.from_file(APP, default_timeout=30)
    for k, v in params.items():
        at.query_params[k] = v
    return at.run()


def _begin(grade="4"):
    at = _open({"grade": grade})
    at.text_input[0].set_value("Quin")
    next(b for b in at.button if "Begin" in b.label).click().run()
    at.session_state["game"].rng.seed(4)
    next(b for b in at.button if b.key == "q_0").click().run()
    next(b for b in at.button if b.label.startswith("Enter")).click().run()
    return at


def test_reloading_the_page_resumes_the_fight():
    at = _begin()
    g = at.session_state["game"]
    assert g.phase in ("question", "task"), g.phase
    answer(g, right=False)
    at.run()
    if g.phase == "feedback":
        g.advance()
        at.run()
    p = _params(at)
    assert p.get("at") == g.place()
    again = _open(p)
    assert not again.exception
    h = again.session_state["game"]
    assert (h.region["key"], h.enc_idx, h.hp) == (g.region["key"], g.enc_idx, g.hp)
    assert h.phase in ("question", "task")


def test_a_junk_place_in_the_address_lands_on_the_map():
    at = _begin()
    p = _params(at)
    p["at"] = "1.4.village.q.0.0.0.0.0..0.<script>"
    again = _open(p)
    assert not again.exception
    assert again.session_state["game"].phase == "map"
    assert "at" not in _params(again)
