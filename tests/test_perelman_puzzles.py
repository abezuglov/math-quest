"""The story puzzles after Ya. I. Perelman: each answer is checked by playing
the story forward, independently of the template's own formula."""
import random
import re

import pytest

import curriculum as cu


def template(grade, topic, key):
    t = cu.grade(grade).topics[topic]
    found = [x for x in t.templates if x.text and key in x.text]
    assert len(found) == 1, f"expected one template with {key!r} in {topic}"
    return found[0]


def questions(grade, topic, key, n=80):
    tpl = template(grade, topic, key)
    for level in tpl.levels:
        for seed in range(n):
            yield level, cu.build(tpl, topic, level, random.Random(seed * 31 + level))


def numbers(text):
    return [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", text)]


def test_the_magic_stump_ends_where_the_story_says():
    for level, q in questions("4", "two_step", "magic stump"):
        fee = numbers(re.search(r"pay me (\d+)", q.text).group(0))[0]
        times = 2 if "2 times" in q.text else 3
        end = 0 if "no coins" in q.text else numbers(re.search(r"has (\d+) coin", q.text).group(0))[0]
        coins = int(q.answer)
        assert coins > 0
        for _ in range(times):
            coins = 2 * coins - fee
            assert coins >= 0
        assert coins == end
        assert times == (2 if level == 3 else 3)


def test_the_four_brothers_end_up_equal():
    for _, q in questions("4", "two_step", "Four brothers"):
        a = numbers(re.search(r"finds (\d+)", q.text).group(0))[0]
        n = numbers(re.search(r"has \*\*(\d+)\*\*", q.text).group(0))[0]
        start = [n - a, n + a, n // 2, 2 * n]
        assert all(x > 0 for x in start) and n % 2 == 0
        assert [start[0] + a, start[1] - a, start[2] * 2, start[3] // 2] == [n] * 4
        assert int(q.answer) == sum(start)


def test_zerix_magic_trick_always_gives_1089():
    answers = set()
    for _, q in questions("4", "two_step", "Turn that answer around"):
        n = numbers(re.search(r"Take \*\*(\d+)\*\*", q.text).group(0))[0]
        r = int(str(n)[::-1])
        d = max(n, r) - min(n, r)
        assert 100 <= d <= 999 and str(n)[-1] != "0"
        assert d + int(str(d)[::-1]) == 1089
        assert int(q.answer) == 1089 - n > 0     # the last step: take away the start
        answers.add(int(q.answer))
    assert len(answers) > 20                     # not the same answer every time


def test_the_first_step_of_the_trick_is_a_3rd_grade_subtraction():
    for _, q in questions("3", "g3_add1000", "turn it around"):
        n = numbers(re.search(r"Take \*\*(\d+)\*\*", q.text).group(0))[0]
        r = int(str(n)[::-1])
        assert n > r >= 100 and int(q.answer) == n - r <= 999
        assert n % 10 < n // 100              # the ones need a regroup


@pytest.mark.parametrize("grade,topic,key", [("3", "g3_mass", "a stone weighs"),
                                             ("4", "two_step", "belt buckle")])
def test_weighing_without_weights_balances(grade, topic, key):
    for _, q in questions(grade, topic, key):
        jar, other = numbers(re.search(r"weighs (\d+) g.*?weighs (\d+) g", q.text).group(0))
        assert 0 < jar < other <= 900
        added = other - jar                  # the flour pan matches the stone
        if grade == "3":
            assert int(q.answer) == added
        else:                                # step 1 + step 2 + one more buckle
            assert int(q.answer) == jar + added + other == 2 * other


def test_the_clubs_meet_again_on_the_first_common_multiple():
    for level, q in questions("4", "g4_factors", "castle calendar"):
        every = numbers(q.text)
        assert len(every) == (3 if level == 5 else 2)
        day = next(d for d in range(1, 1000) if all(d % e == 0 for e in every))
        assert int(q.answer) == day and day not in every


def test_the_horseshoe_nails_double():
    for _, q in questions("5", "g5_expressions", "horseshoes"):
        k = numbers(re.search(r"the (\d+) nails", q.text).group(0))[0]
        price = 1
        for _ in range(k - 1):
            price *= 2
        assert int(q.answer) == price


def test_the_knights_reward_adds_up():
    for _, q in questions("5", "g5_expressions", "The knight fought"):
        k = numbers(re.search(r"fought (\d+)", q.text).group(0))[0]
        assert int(q.answer) == sum(2 ** i for i in range(k))
    for _, q in questions("5", "g5_expressions", "How many battles"):
        total = numbers(re.search(r"got \*\*([\d,]+)\*\*", q.text).group(0))[0]
        battles, got = 0, 0
        while got < total:
            got += 2 ** battles
            battles += 1
        assert got == total and int(q.answer) == battles
