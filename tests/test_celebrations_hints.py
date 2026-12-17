"""December 2026: grammar of generated text, new topics for missing Common
Core standards, a gentle coin task for K-1, hints on demand, and cutscenes
and fireworks after wins."""
import os
import random
import re
from itertools import combinations
from xml.etree import ElementTree

import pytest

import config
import curriculum
import pictures
import tasks
from engine import Game

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")


# --- tidy English ------------------------------------------------------------
@pytest.mark.parametrize("raw, tidy", [
    ("There are 1 dots.", "There is 1 dot."),
    ("5 − 4 = 1 cubes longer.", "5 − 4 = 1 cube longer."),
    ("19 cartons are full and 1 eggs are left over.", "19 cartons are full and 1 egg is left over."),
    ("Lena has 1 gold coins. Gets 3 more.", "Lena has 1 gold coin. Gets 3 more."),
    ("2 − 1 = 1 butterflies left.", "2 − 1 = 1 butterfly left."),
    ("1 feet = ? inches", "1 foot = ? inches"),
    ("1 tens and 1 ones. What number?", "1 ten and 1 one. What number?"),
    ("Ava gave away 4 apples. 1 are left.", "Ava gave away 4 apples. 1 is left."),
    ("4 bees. 1 fly away.", "4 bees. 1 flies away."),
    ("A apple costs 17 cents. A eraser costs 5 cents.", "An apple costs 17 cents. An eraser costs 5 cents."),
    ("How many sides does a octagon have?", "How many sides does an octagon have?"),
    ("A 85° angle is split into two angles.", "An 85° angle is split into two angles."),
    ("a 8, a 11, a 18 and a 18,500", "an 8, an 11, an 18 and an 18,500"),
    ("4 chairs and 1 more chairs are added.", "4 chairs and 1 more chair is added."),
    ("8 dots and 1 more dots.", "8 dots and 1 more dot."),
    ("1 kids have 3 buses.", "1 kid has 3 buses."),
    ("1 buses and 1 heroes", "1 bus and 1 hero"),
    # left alone: numbers that are not a lone 1, labels, verbs, the math
    ("When pattern A is at 24, what is B?", "When pattern A is at 24, what is B?"),
    ("Nail 1 costs 1, nail 2 costs 2.", "Nail 1 costs 1, nail 2 costs 2."),
    ("1 ends in 1, so it is odd.", "1 ends in 1, so it is odd."),
    ("21 cubes and 0.1 liters and 3/1 parts", "21 cubes and 0.1 liters and 3/1 parts"),
    ("The point is 1 across and 5 up.", "The point is 1 across and 5 up."),
    ("a unit, an hour, a one-step problem", "a unit, an hour, a one-step problem"),
    ("A is 5. 1 times 3 is 3. 1 more than 4.", "A is 5. 1 times 3 is 3. 1 more than 4."),
    ("a 1,100 crowd, a 110 box, a 5", "a 1,100 crowd, a 110 box, a 5"),
])
def test_tidy(raw, tidy):
    assert curriculum.tidy(raw) == tidy


_BAD = re.compile(r"(?<![\w.,/$])1 (cubes|dots|marks|stars|slices|pieces|parts|minutes|units"
                  r"|eggs|liters|feet|inches|hours|pounds|cents|tens|ones|wholes|fingers"
                  r"|stickers|crayons|travelers|apples|birds|bees|fruits)\b"
                  r"|There are 1 |\b[Aa] (apple|eraser|octagon|oval)\b")


def test_generated_text_has_no_one_plural_or_a_vowel_slips():
    found = []
    for g in curriculum.load_all().values():
        for topic in g.topics.values():
            for i, tpl in enumerate(topic.templates):
                rng = random.Random(i)
                for level in tpl.levels:
                    for _ in range(25):
                        q = curriculum.build(tpl, topic.id, level, rng)
                        for text in (q.text, q.hint, q.explanation, q.fact):
                            if _BAD.search(text or ""):
                                found.append(f"{topic.id} L{level}: {text}")
    assert not found, found[:10]


# --- new topics ----------------------------------------------------------------
NEW = {"K": ["k_tens", "k_partners"],
       "1": ["g1_add3", "g1_count120", "g1_sub_tens"],
       "2": ["g2_length_story"],
       "3": ["g3_properties", "g3_patterns"],
       "4": ["g4_frac_times", "g4_patterns"],
       "5": ["g5_shapes"]}


@pytest.mark.parametrize("grade", sorted(NEW))
def test_new_topics_are_at_the_end_and_each_in_one_region(grade):
    g = curriculum.grade(grade)
    ids = list(g.topics)
    assert ids[-len(NEW[grade]):] == NEW[grade]          # hero codes: only added at the end
    for t in NEW[grade]:
        topic = g.topics[t]
        assert topic.standard and topic.tip
        assert all(topic.for_level(lv) for lv in range(1, 6))
        assert sum(t in r["topics"] for r in g.regions) == 1


def test_new_topics_pass_the_checker():
    problems = []
    for grade, ids in NEW.items():
        g = curriculum.grade(grade)
        for t in ids:
            for i, tpl in enumerate(g.topics[t].templates):
                problems += curriculum.check_template(tpl, t, 120, seed=i,
                                                      max_places=g.decimal_places)
    assert not problems, problems[:5]


def test_old_codes_start_new_topics_at_the_grades_level():
    for grade in NEW:
        g = Game("Old", grade, seed=1)
        for t in NEW[grade]:
            g.tiers[t] = 5
        old = curriculum.grade(grade)
        n_old = len(old.topics) - len(NEW[grade])
        levels = [g.tiers[t] for t in list(old.topics)[:n_old]]
        from engine import encode_code
        code = encode_code(grade, [False] * 6, levels, 120, 0)
        h = Game.from_code("Old", code)
        assert [h.tiers[t] for t in NEW[grade]] == [h.start_tier] * len(NEW[grade])


@pytest.mark.parametrize("seed", range(40))
def test_length_story_and_tens_answers_follow_the_story(seed):
    rng = random.Random(seed)
    for level in range(1, 6):
        q = curriculum.generate(curriculum.grade("1").topics["g1_sub_tens"], level, rng)
        nums = [int(n) for n in re.findall(r"\d+", q.text)]
        if "=" in q.text and q.text.index("?") < q.text.index("="):
            assert nums[0] - q.answer == nums[1]           # 70 − ? = 40
        else:
            assert q.answer == nums[0] - nums[1] and q.answer % 10 == 0
        q = curriculum.generate(curriculum.grade("4").topics["g4_patterns"], level, rng)
        if q.kind == "choice":
            d, s = [int(n) for n in re.findall(r"\d+", q.text)][:2]
            seq = [s + k * d for k in range(4)]
            odd = [x % 2 for x in seq]
            if len(set(odd)) == 1:
                assert q.answer == ("They are all odd." if odd[0] else "They are all even.")
            else:
                assert q.answer.startswith("They take turns")


# --- gentle coin task (K and 1st grade) ----------------------------------------
@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_gentle_coins_are_small_and_have_one_answer(tier):
    rng = random.Random(tier)
    for _ in range(200):
        t = tasks.generate("coins", tier, rng, topic="k_make10", gentle=True)
        d = t.data
        assert d["target"] <= (10 if tier == 1 else 20) and max(d["bags"]) <= 11
        assert len(d["answer"]) == (2 if tier <= 3 else 3)
        ways = [c for k in range(1, len(d["bags"]) + 1) for c in combinations(d["bags"], k)
                if sum(c) == d["target"]]
        assert len(ways) == 1 and tasks.check(t, d["answer"])
        assert len(re.findall(r"[A-Za-z]+", t.prompt)) <= 10


def test_kindergarten_harbor_has_the_coin_task():
    g = Game("Kit", "K", seed=2)
    harbor = next(r for r in g.regions if r["key"] == "docks")
    task = next(e for e in harbor["encounters"] if e["kind"] == "task")
    assert task["task"] == "coins" and task["name"] == "Fishmonger Flo"
    assert harbor["task_topic"] == "k_make10"


# --- hints on demand -----------------------------------------------------------
def riddle(grade="3", seed=1):
    g = Game("Kit", grade, seed=seed)
    g.choose_region(0, "quest")
    g.start_region()
    assert g.phase == "question" and g.enc["kind"] == "riddle"
    return g


def right(q):
    return q.answer if q.kind == "choice" else curriculum.show_answer(q)


def wrong(q):
    if q.kind == "choice":
        return next(c for c in q.choices if c != q.answer)
    return "1" if curriculum.show_answer(q) != "1" else "2"


def test_a_hint_halves_the_xp_and_does_not_level_up():
    g = riddle()
    q, t = g.question, g.question.topic
    g.right_run[t] = config.UP_AFTER - 1                   # one more right would level up
    tier = g.tiers[t]
    assert g.can_hint() and g.use_hint()
    assert not g.use_hint()                                # once per question
    assert [e for e in g.events if e["event"] == "hint"][0]["topic"] == t
    assert all("Kit" not in str(e) for e in g.events)       # stats stay anonymous
    g.submit(right(q))
    fb = g.feedback
    assert fb.correct and fb.hinted
    assert fb.xp == config.XP_BASE * q.tier // 2
    assert g.tiers[t] == tier and g.right_run[t] == config.UP_AFTER - 1
    assert g.stats[t] == [1, 1] and g.streak == 0


def test_a_hint_pauses_the_streak_without_its_bonus():
    g = riddle()
    q = g.question
    g.streak = 3
    g.use_hint()
    g.submit(right(q))
    assert g.feedback.xp == config.XP_BASE * q.tier // 2    # no streak bonus
    assert g.streak == 3                                    # paused, not grown or lost


def test_a_hint_does_not_hide_a_run_of_misses():
    g = riddle()
    t = g.question.topic
    g.wrong_run[t] = config.DOWN_AFTER - 1
    g.use_hint()
    g.submit(right(g.question))
    assert g.wrong_run[t] == config.DOWN_AFTER - 1          # one more miss moves it down


def test_without_a_hint_the_same_answer_pays_in_full():
    g = riddle()
    q = g.question
    g.submit(right(q))
    assert not g.feedback.hinted and g.feedback.xp == config.XP_BASE * q.tier


def test_a_miss_after_a_hint_still_gets_the_second_try():
    for seed in range(30):
        g = riddle(seed=seed)
        if g.question.kind != "choice":
            break
    g.use_hint()
    g.submit(wrong(g.question))
    assert g.phase == "question" and g.enc["attempt"] == 1 and not g.can_hint()
    g.submit(right(g.question))
    assert g.feedback.xp == config.XP_BASE * g.question.tier // 2      # halved once only


def test_no_hints_in_a_speed_trial():
    g = Game("Kit", "3", seed=1)
    g.choose_region(0, "trial")
    assert g.enc["kind"] == "trial" and not g.can_hint() and not g.use_hint()


def test_a_hint_in_a_fight_still_hits():
    g = riddle()
    fight = next(i for i, e in enumerate(g.region["encounters"]) if e["kind"] == "fight")
    g.enc_idx = fight
    g._begin_encounter()
    hp = g.enc["monster_hp"]
    g.use_hint()
    g.submit(right(g.question))
    assert g.enc["monster_hp"] == hp - 1 and g.feedback.xp == config.XP_BASE * g.question.tier // 2


def test_a_hint_on_a_task_pays_like_a_second_try():
    g = riddle()
    g.enc_idx = next(i for i, e in enumerate(g.region["encounters"]) if e["kind"] == "task")
    g._begin_encounter()
    assert g.phase == "task" and g.can_hint() and g.use_hint()
    g.submit_task(g.task.data["answer"])
    assert g.feedback.correct and g.feedback.hinted
    assert g.feedback.xp == config.XP_BASE * g.task.tier         # no task bonus


# --- cutscenes and fireworks ---------------------------------------------------
@pytest.mark.parametrize("key", list(pictures.GEM_COLORS))
def test_gem_cutscene_is_valid_svg_that_plays_once(key):
    svg = pictures.gem_cutscene(key, "Gem of <Sums> & Co", "👹")
    root = ElementTree.fromstring(svg)
    assert root.tag.endswith("svg")
    assert "Gem of &lt;Sums&gt; &amp; Co recovered!" in svg
    assert "@keyframes" in svg and "prefers-reduced-motion" in svg
    assert "<script" not in svg
    # transform-origin is set only on animated parts, never on every element
    assert ".mq *{transform" not in svg


def test_finale_cutscene_is_valid_svg():
    svg = pictures.finale_cutscene()
    ElementTree.fromstring(svg)
    assert "Arithmos is safe!" in svg and "prefers-reduced-motion" in svg


def test_fireworks_are_css_only_and_new_each_show():
    a, b = pictures.fireworks(5, seed=1), pictures.fireworks(5, seed=2)
    assert a.count("class='mq-fw-b'") == 5 and a.count("class='mq-fw-s'") == 60
    assert a != b and a == pictures.fireworks(5, seed=1)
    assert "<script" not in a and "pointer-events:none" in a
    assert "prefers-reduced-motion" in a and "aria-hidden='true'" in a
    assert "var(--" not in a                   # Streamlit's markdown may drop CSS variables


# --- the real screens ------------------------------------------------------------
def to_question(grade="3"):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["grade"] = grade
    at.run()
    at.text_input[0].set_value("Kit")
    next(b for b in at.button if "Begin" in b.label).click().run()
    next(b for b in at.button if b.key == "q_0").click().run()
    next(b for b in at.button if b.label.startswith("Enter")).click().run()
    assert not at.exception and at.session_state["game"].phase == "question"
    return at


def test_hint_button_shows_the_hint_on_screen():
    pytest.importorskip("streamlit")
    at = to_question("3")
    g = at.session_state["game"]
    key = f"hint_{g.qcount}"
    next(b for b in at.button if b.key == key).click().run()
    assert not at.exception
    assert g.enc["hinted"]
    assert any("class='hint'" in m.value and "Hint:" in m.value for m in at.markdown)
    assert not any(b.key == key for b in at.button)


def test_region_won_shows_the_cutscene_and_fireworks():
    pytest.importorskip("streamlit")
    at = to_question("K")
    g = at.session_state["game"]
    g._finish_quest()
    at.run()
    assert not at.exception and g.phase == "region_done"
    assert any("class='mq-fw'" in m.value for m in at.markdown)
    assert at.get("image")
    g.phase = "victory"
    at.run()
    assert not at.exception
    assert any("Certificate of Heroism" in m.value for m in at.markdown)
