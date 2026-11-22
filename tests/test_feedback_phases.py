"""Decimals and comparing, regrouping, and the starting level of the youngest
(phases 4-6 of docs/IMPROVEMENT_PROMPT.md)."""
import os
import random
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: E402
import curriculum  # noqa: E402
import pictures  # noqa: E402
import questions  # noqa: E402
from engine import Game  # noqa: E402


def _many(topic_id, grade="4", n=400, seed=5, levels=(1, 2, 3, 4, 5)):
    rng = random.Random(seed)
    topic = curriculum.grade(grade).topics[topic_id]
    return [curriculum.generate(topic, rng.choice(levels), rng) for _ in range(n)]


# --- Phase 4: decimals and comparing ---------------------------------------
def test_a_number_line_can_mark_two_numbers_to_compare():
    svg = pictures.number_line(0, 1, [0.94, 0.36], 10)
    assert svg.count("<circle") == 2 and ">0.94<" in svg and ">0.36<" in svg
    assert pictures.number_line(0, 1, [0.5, 0.5], 10).count("<circle") == 1
    assert pictures.number_line(0, 1, 0.5, 10).count("<circle") == 1   # one point: as before


def test_comparing_decimals_shows_a_number_line_and_what_the_signs_mean():
    asked = [q for q in _many("g4_decimals", levels=(2, 3, 4, 5))
             if q.text.endswith("Which sign goes in the middle?")]
    assert asked
    for q in asked:
        a, b = (curriculum.Fraction(x) for x in re.findall(r"\d+\.\d+", q.text))
        assert q.picture[0] == "number_line" and set(q.picture[3]) == {a, b}
        assert "greater than" in q.fact and "open side" in q.fact
        if q.answer in "<>":
            swapped = ">" if q.answer == "<" else "<"
            assert dict(q.wrong)[swapped].startswith("The sign is backwards")
        else:
            assert q.wrong == []
        assert pictures.for_question(q.picture)


def test_picking_the_unsimplified_fraction_says_same_value():
    asked = [q for q in _many("g4_decimals", levels=(3, 4, 5))
             if "simplest form" in q.text]
    assert asked
    for q in asked:
        (value, message), = q.wrong
        assert value in q.choices and value != q.answer and message.startswith("Same value!")


def test_fractions_with_different_bottoms_are_shown_as_bars():
    rng = random.Random(2)
    seen = 0
    for _ in range(200):
        d = questions._GENERATORS["fractions"](4, rng)
        if d["text"] == "Which fraction is bigger?":
            kind, fracs = d["picture"]
            assert kind == "bars" and [f"{a}/{b}" for a, b in fracs] == d["choices"]
            assert pictures.for_question(d["picture"])
            seen += 1
    assert seen


# --- Phase 5: regrouping -----------------------------------------------------
def test_the_subtraction_tip_explains_borrowing():
    tip = curriculum.grade("4").topics["subtraction"].tip
    assert "borrow" in tip and "10 more" in tip and "adding back" in tip


@pytest.mark.parametrize("a, b, borrows", [(515, 416, True), (383, 39, True),
                                           (686, 375, False), (4000, 1234, True),
                                           (99, 11, False)])
def test_borrowing_is_found(a, b, borrows):
    assert questions._borrows(a, b) is borrows


def test_a_subtraction_with_borrowing_gets_the_column_hint():
    rng = random.Random(9)
    seen = {True: 0, False: 0}
    for _ in range(300):
        d = questions._GENERATORS["subtraction"](rng.randint(1, 4), rng)
        m = re.search(r"([\d,]+) − ([\d,]+)", d["text"]) or \
            re.search(r"holds ([\d,]+) .* takes ([\d,]+)", d["text"])
        if not m or "Zeros" in d["hint"]:
            continue
        a, b = (int(x.replace(",", "")) for x in m.groups())
        need = questions._borrows(a, b)
        assert ("borrow" in d["hint"] and f"+ {b:,} should make {a:,}" in d["hint"]) == need
        seen[need] += 1
    assert seen[True] and seen[False]


# --- Phase 6: starting level for the youngest -------------------------------
def test_new_kindergarten_and_first_grade_heroes_start_higher():
    by_grade = getattr(config, "START_TIER_BY_GRADE", {})
    assert by_grade.get("K") == 3 and by_grade.get("1") == 3
    for grade in curriculum.load_all():
        g = Game("Ivy", grade, seed=1)
        assert set(g.tiers.values()) == {by_grade.get(grade, config.START_TIER)}


def test_old_kindergarten_codes_keep_their_levels():
    g = Game("Ivy", "K", seed=1)
    for t in g.topics:
        g.tiers[t] = 2
    again = Game.from_code("Ivy", g.to_code())
    assert set(again.tiers.values()) == {2}


def test_the_peak_and_the_speed_trial_still_work_with_the_higher_start():
    from test_game import auto, play, right, run_trial
    g = Game("Ivy", "K", seed=3)
    run_trial(g, 0, 5)                       # 5 right: the gem, with level 3+ riddles
    assert g.trial_result["passed"] and g.status(0) == "done"
    g.leave_trial()
    play(g, right)                           # every other region, then Dragon's Peak
    assert g.phase == "victory" and g.all_done
    assert all(config.MIN_TIER <= t <= config.MAX_TIER for t in g.tiers.values())


def test_borrowing_past_a_zero_is_explained():
    assert "is 0, keep going left" in questions._sub_hint(5000, 456, "plain")
    assert "keep going left" not in questions._sub_hint(515, 416, "plain")


def test_a_number_line_with_several_points_says_where_they_are():
    assert "points at 0.36 and 0.94" in pictures.number_line(0, 1, [0.94, 0.36], 10)
    assert "with a point marked" in pictures.number_line(0, 1, 0.5, 10)
