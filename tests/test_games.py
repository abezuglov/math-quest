"""Games against Zerix's creatures (games.py) and how a quest plays them."""
import random
from fractions import Fraction

import pytest

import config
import curriculum as cu
import games
from engine import GAME_XP_FACTOR, Game
from gamebot import answer_for, finish_game, game_step, smart_move
from questions import parse_answer

KINDS = sorted(games.KINDS)


def random_play(m, rng, miss_rate=0.3):
    """Random legal moves, and right or wrong answers. Checks every rule on the way."""
    for _ in range(1000):
        if m.over:
            return
        if m.stage == "check":
            c = m.check
            assert c.prompt and c.hint and c.explanation
            # the answer, shown the way the game shows it, is accepted back
            if c.kind in ("number", "fraction"):
                assert games.same(c, parse_answer(games.show(c, c.answer)))
            assert games.same(c, c.answer)
            good = rng.random() > miss_rate
            value = answer_for(c, good)
            if c.kind in ("number", "fraction"):
                value = parse_answer(value)
            attempt = c.attempt
            right, finished = m.answer(value)
            assert right == good
            assert finished == (good or attempt == 1)
            if not good and attempt == 1:
                assert any((c.shown or games.show(c, c.answer)) in line for line in m.news)
        else:
            moves = m.moves()
            assert moves, "a game waiting for a move must have one"
            assert not m.move(rng.choice(moves))
    raise AssertionError("the game never ended")


# --------------------------------------------------------------------------
# The rules of each game
# --------------------------------------------------------------------------
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_every_game_ends_with_a_result(kind, tier):
    for seed in range(60):
        rng = random.Random(seed)
        m = games.new(kind, tier, random.Random(seed + 1000))
        random_play(m, rng)
        assert m.result in ("win", "lose", "tie") and m.stage == "over"
        assert m.result == ("win" if m.hero > m.foe else "lose" if m.hero < m.foe else "tie")
        assert m.move(m.moves()[0] if m.moves() else 1) and m.answer(1) == (False, False)


@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_tax_collector_takes_exactly_the_factors_and_every_number_is_counted(tier):
    for seed in range(40):
        rng = random.Random(seed)
        m = games.new("taxman", tier, rng)
        n = m.n
        while not m.over:
            if m.stage == "check":
                x = m.picked
                assert m.check.answer == {d for d in range(1, x) if x % d == 0 and d in m.board}
                assert x not in m.check.options
                m.answer(answer_for(m.check, rng.random() < 0.7))
            else:
                for x in m.board:     # a number with no factor left cannot be taken
                    if x not in m.moves():
                        assert m.move(x) and "factor" in m.why_not(x) and m.stage == "move"
                m.move(rng.choice(m.moves()))
        assert m.hero + m.foe == n * (n + 1) // 2
        assert sorted(m.mine + m.taxed) == list(range(1, n + 1))


@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_tax_collector_is_won_by_thinking_and_lost_by_grabbing(tier):
    m = games.new("taxman", tier, random.Random(0))
    while not m.over:
        if m.stage == "check":
            m.answer(answer_for(m.check))
        else:
            m.move(smart_move(m))
    assert m.result == "win"
    m = games.new("taxman", tier, random.Random(0))
    while not m.over:                     # always the biggest number: the tax adds up
        if m.stage == "check":
            m.answer(answer_for(m.check))
        else:
            m.move(max(m.moves()))
    assert m.result == "lose"


@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_leftover_crates_add_up_and_the_remainders_are_right(tier):
    for seed in range(60):
        rng = random.Random(seed)
        m = games.new("leftovers", tier, rng)
        lo, hi = m.PILE[tier]
        assert lo <= m.start <= hi
        while not m.over:
            if m.stage == "check":
                q, r = m.check.answer
                assert q * m.card + r == m.pile and 0 <= r < m.card
                assert str(q) in m.check.explanation and str(r) in m.check.explanation
                m.answer(answer_for(m.check, rng.random() < 0.7))
            else:
                m.move(rng.choice(m.moves()))
        assert m.hero + m.foe + m.pile == m.start
        assert not m.cards or not m.pile


@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_biggest_number_places_every_digit_and_checks_the_math(tier):
    for seed in range(60):
        rng = random.Random(seed)
        m = games.new("digits", tier, rng)
        while not m.over:
            if m.stage == "check":
                a, b = m.value(m.mine), m.value(m.theirs)
                for slots in (m.mine, m.theirs):
                    assert None not in slots and slots[0] != 0     # never starts with 0
                    assert len(str(m.value(slots))) == m.k
                best = max(a, b) if m.goal == "biggest" else min(a, b)
                c = m.check
                if c.kind == "choice":
                    assert c.answer == f"{best:,}" and sorted(c.choices) == sorted([f"{a:,}", f"{b:,}"])
                else:                         # rounding the bigger number
                    unit = 1000 if tier == 4 else 10000
                    assert c.answer == round(Fraction(best, unit) + Fraction(1, 10**9)) * unit
                    assert abs(c.answer - best) <= unit // 2
                m.answer(answer_for(c, rng.random() < 0.7))
            else:
                assert m.moves() and 0 <= m.digit <= 9
                if m.digit == 0:
                    assert 0 not in m.moves()
                before = m.digit
                i = rng.choice(m.moves())
                m.move(i)
                assert m.mine[i] == before or m.round > 1 or m.over
        assert m.round <= m.MAX_ROUNDS and len(m.history) == m.round
        assert m.hero <= m.WINS_NEEDED and m.foe <= m.WINS_NEEDED


@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_closest_to_the_whole_adds_the_cards_it_shows(tier):
    for seed in range(60):
        rng = random.Random(seed)
        m = games.new("whole", tier, rng)
        while not m.over:
            for card, name in zip(m.cards, m.names):    # the card says what it is worth
                assert parse_answer(name) == card and 0 < card <= Fraction(1, 2)
            if m.stage == "check":
                assert m.check.answer == sum(m.cards)
                m.answer(answer_for(m.check, rng.random() < 0.7))
            else:
                m.move(rng.choice(["draw", "draw", "stop"]))
        assert len(m.history) == m.round <= m.MAX_ROUNDS


@pytest.mark.parametrize("tier", [1, 2, 3, 4, 5])
def test_the_sand_sieve_catches_exactly_the_multiples_and_leaves_the_primes(tier):
    for seed in range(60):
        rng = random.Random(seed)
        m = games.new("sieve", tier, rng)
        assert 10 <= m.start[0] and m.start[-1] <= 120 and len(m.start) == m.TABLE[tier][2]
        for pair in ((2, 3), (4, 5), (6, 7), (8, 9)):           # a fair deal
            assert sorted([x for x in m.hand + m.foe_hand if x in pair]) == list(pair)
            assert len(set(pair) & set(m.hand)) == 1
        while not m.over:
            if m.stage == "check":
                d = m.card
                assert m.check.answer == {x for x in m.board if x % d == 0}
                assert m.check.answer and m.check.options == m.board
                m.answer(answer_for(m.check, rng.random() < 0.7))
            else:
                m.move(rng.choice(m.moves()))
        assert all(cu.is_prime(x) for x in m.board)       # only the primes fall through
        assert all(any(x % k == 0 for k in range(2, 10)) for x in m.mine + m.caught)
        assert sorted(m.mine + m.caught + m.board) == m.start
        assert m.hero == len(m.mine) and m.foe == len(m.caught)


def sieve_on(numbers, hand, foe_hand):
    m = games.new("sieve", 5, random.Random(1))
    m.start, m.board = list(numbers), list(numbers)
    m.hand, m.foe_hand = list(hand), list(foe_hand)
    m.GREEDY = {5: 1.0}                        # Bodge always plays his best card
    return m


def test_a_sieve_card_with_no_multiples_left_catches_nothing_and_asks_nothing():
    m = sieve_on(range(10, 34), [2, 4, 7], [5])
    m.move(2)
    m.answer(answer_for(m.check))              # then Bodge's 5 takes 15 and 25
    assert m.stage == "move" and m.hand == [4, 7]
    m.move(4)                                  # every multiple of 4 went with the 2
    assert m.check is None and "catches nothing" in " ".join(m.news)
    assert m.stage == "move" and m.moves() == [7]      # 7 can still catch 21


def test_when_no_card_of_yours_can_catch_bodge_plays_on():
    m = sieve_on(range(10, 34), [9, 8], [3, 2])
    m.move(9)
    m.answer(answer_for(m.check))              # 18 and 27; Bodge's 2 takes every even
    assert m.over and 8 not in m.mine         # the 8 had nothing left: no dud click
    assert "Bodge plays again" in " ".join(m.news)
    assert sorted(m.mine + m.caught + m.board) == m.start   # (only 4 cards dealt here)


def test_the_sand_sieve_is_won_by_timing_more_than_by_big_cards():
    def play(seed, pick):
        m = games.new("sieve", 3, random.Random(seed))
        while not m.over:
            if m.stage == "check":
                m.answer(answer_for(m.check))
            else:
                m.move(pick(m))
        return m.result

    smart = [play(s, smart_move) for s in range(100)].count("win")
    biggest = [play(s, lambda m: max(m.moves())) for s in range(100)].count("win")
    assert smart >= 65 and smart > biggest + 30


def test_the_tenths_and_hundredths_cards_take_decimals_too():
    m = games.new("whole", 5, random.Random(4))
    while m.stage != "check":
        m.move("draw")
    total = m.check.answer
    assert games.same(m.check, parse_answer(str(float(total))))     # 0.65 for 65/100
    assert "/100" in m.check.prompt and "decimal" in m.check.prompt


def test_a_miss_gets_a_hint_and_a_second_miss_shows_the_answer():
    m = games.new("leftovers", 3, random.Random(2))
    m.move(m.moves()[0])
    c = m.check
    assert m.answer((0, 0)) == (False, False) and c.attempt == 1 and m.check is c
    assert m.answer((0, 0)) == (False, True) and m.check is None
    assert games.show(c, c.answer) in m.news[0] and "Polly" in m.news[1]


# --------------------------------------------------------------------------
# Games inside a quest
# --------------------------------------------------------------------------
def test_4th_grade_has_a_game_in_five_regions_in_place_of_a_riddle():
    g = Game("Ana", "4", seed=1)
    want = {"village": "digits", "mines": "taxman", "docks": "leftovers", "forest": "whole",
            "castle": "sieve"}
    for r in g.regions:
        kinds = [e["kind"] for e in r["encounters"]]
        assert len(kinds) == 7
        if r["key"] in want:
            enc = r["encounters"][kinds.index("game")]
            assert kinds.count("game") == 1 and kinds.index("game") == 4
            assert enc["game"] == want[r["key"]]
            assert enc["name"] == games.GAMES[want[r["key"]]]["name"]
            assert r["game_topic"] in g.topics
        else:
            assert "game" not in kinds
    for grade in ("K", "1", "2", "3", "5"):
        assert all(e["kind"] != "game" for r in Game("Bo", grade).regions
                   for e in r["encounters"])


def to_game(g, i):
    """From the map into region i, answering right, up to its game."""
    from test_game import task_right
    g.choose_region(i)
    g.start_region()
    for _ in range(100):
        if g.phase == "game":
            return
        if g.phase == "question":
            q = g.question
            g.submit(q.answer if q.kind == "choice" else cu.show_answer(q))
        elif g.phase == "task":
            g.submit_task(task_right(g.task))
        else:
            g.advance()
    raise AssertionError("no game")


def lose_taxman(g):
    while g.phase == "game":
        m = g.match
        if m.stage == "check":
            g.game_answer(answer_for(m.check))
        else:
            g.game_move(max(m.moves()))


def test_a_won_game_pays_more_a_lost_one_offers_a_rematch_and_nothing_twice():
    g = Game("Cid", "4", seed=5)
    to_game(g, 1)                       # Multiplication Mines: the tax collector
    assert g.match.kind == "taxman" and g.match.topic == "g4_factors"
    tier = g.match.tier
    xp = g.xp
    lose_taxman(g)
    fb = g.feedback
    assert g.phase == "feedback" and fb.game_result == "lose" and not fb.correct
    assert fb.xp == config.XP_BASE * tier and g.xp == xp + fb.xp
    g.rematch()
    assert g.phase == "game" and g.match.step == 0 and g.enc_idx == 4
    tier2 = g.match.tier
    lose_taxman(g)
    assert g.feedback.replay and g.feedback.xp == 0          # a second loss pays nothing
    g.rematch()
    xp = g.xp
    finish_game(g)
    fb = g.feedback
    assert fb.game_result == "win" and fb.correct and not fb.replay
    assert fb.xp == config.XP_BASE * g.match.tier * GAME_XP_FACTOR - config.XP_BASE * g.match.tier
    assert g.xp == xp + fb.xp and tier2 >= 1
    g.rematch()                          # no rematch after a win
    assert g.phase == "feedback"
    g.advance()
    assert g.phase == "question" and g.enc["kind"] == "fight" and g.enc_idx == 5


def test_game_answers_count_toward_the_topic_and_the_stats():
    g = Game("Dot", "4", seed=8)
    ticks = iter(range(0, 100000, 3))
    g._clock = lambda: next(ticks)
    to_game(g, 2)                       # Division Docks: leftover crates
    g.events.clear()
    asked = g.stats["division"][1]
    assert g.game_answer("5") is False                       # no check yet
    assert not g.game_move(99) and g.input_error            # not a card
    assert g.game_move(g.match.moves()[0]) and g.input_error == ""
    assert not g.game_answer(("x", "")) and "both boxes" in g.input_error
    assert g.game_answer((0, 0))                            # a miss: a hint, one more try
    assert g.match.check.attempt == 1 and g.stats["division"][1] == asked + 1
    assert g.game_answer((0, 0))                            # the second miss is not counted
    assert g.stats["division"][1] == asked + 1
    finish_game(g)
    answers = [e for e in g.events if e["event"] == "answer"]
    assert answers[0]["kind"] == "game" and answers[0]["game"] == "leftovers"
    assert answers[0]["attempt"] == 1 and answers[1]["attempt"] == 2
    assert not answers[0]["correct"] and answers[0]["topic"] == "division"
    done = [e for e in g.events if e["event"] == "game_done"]
    assert len(done) == 1 and done[0]["result"] == g.feedback.game_result
    assert done[0]["seconds"] > 0 and "Dot" not in repr(g.events)


def test_the_sage_helps_after_two_misses_in_a_game():
    g = Game("Eli", "4", seed=9)
    to_game(g, 1)
    misses = 0             # first tries count, like riddles; a missed second try does not
    while g.phase == "game" and misses < 2:
        m = g.match
        if m.stage == "check":
            first = m.check.attempt == 0
            g.game_answer(answer_for(m.check, good=not first))
            misses += first
        else:
            g.game_move(smart_move(m))
    assert g.game_tip == g.tip("g4_factors")
    if g.match.stage == "check":
        g.game_answer(answer_for(g.match.check))
    if g.match.stage == "move":
        g.game_move(smart_move(g.match))
        assert g.game_tip == ""                 # the tip goes with the next move


def test_a_reload_in_a_game_starts_the_game_again_at_the_same_encounter():
    g = Game("Fin", "4", seed=3)
    to_game(g, 3)                       # Fraction Forest
    for _ in range(3):
        game_step(g)
    at = g.place()
    assert at and at.split(".")[5:7] == ["4", "0"]
    again = Game.from_code(g.name, g.to_code(), seed=2)
    assert again.resume(at)
    assert again.phase == "game" and again.enc_idx == 4 and again.match.step == 0
    assert again.match.kind == "whole"
    # earlier encounters were paid; the game itself was not
    assert again.region_paid.get(4, 0) == 0 and again.region_paid[3] >= 1


def test_leaving_in_a_game_goes_back_to_the_map():
    g = Game("Gus", "4", seed=4)
    to_game(g, 0)
    g.leave_region()
    assert g.phase == "map" and g.match is None and g.place() is None


def test_practice_in_a_won_region_pays_half_for_a_game():
    g = Game("Hal", "4", seed=6)
    g.done.add("mines")
    to_game(g, 1)
    tier = g.match.tier
    finish_game(g)
    assert g.feedback.game_result == "win"
    assert g.feedback.xp == config.XP_BASE * tier * GAME_XP_FACTOR // 2


def test_a_shortened_quest_keeps_its_game():
    import story
    spec = dict(cu.grade("4").regions[1])
    short = story.build_region(spec, limit=3)
    assert [e["kind"] for e in short["encounters"]] == ["task", "game", "boss"]


def test_a_grade_file_names_a_real_game_outside_the_finale(tmp_path):
    def load(text):
        path = tmp_path / "grade_2.toml"
        path.write_text(text, encoding="utf-8")
        return cu.load_grade(path)

    regions = "".join(
        f'[[region]]\nkey="{k}"\nname="{k}"\ngem="g"\ntopics=["g2_a"]\n'
        + ('mix=true\nfinal=true\n' if k == "peak" else "")
        for k in cu.REGION_KEYS)
    good = (f'grade="2"\n{regions}[[topic]]\nid="g2_a"\nlabel="A"\ntip="t"\n'
            '[[topic.question]]\nvars={a="randint(1,9)"}\ntext="{a}?"\n'
            'answer="a"\nhint="h"\nexplain="{answer}"\n')
    with_game = good.replace('key="mines"', 'key="mines"\ngame="taxman"')
    g = load(with_game)
    assert g.regions[1]["game"] == "taxman" and g.regions[1]["game_topic"] == "g2_a"
    with pytest.raises(cu.CurriculumError, match="game must be one of"):
        load(good.replace('key="mines"', 'key="mines"\ngame="chess"'))
    with pytest.raises(cu.CurriculumError, match="game_topic"):
        load(with_game.replace('game="taxman"', 'game="taxman"\ngame_topic="nope"'))
    with pytest.raises(cu.CurriculumError, match="finale has no game"):
        load(good.replace('key="peak"', 'key="peak"\ngame="whole"'))


def test_a_missed_hundredths_sum_is_shown_in_hundredths():
    for seed in range(40):
        m = games.new("whole", 5, random.Random(seed))
        while m.stage != "check":
            m.move("draw")
        total = m.check.answer
        if (total * 100).denominator == 1 and total.denominator != 100:
            break
    m.answer(Fraction(0)), m.answer(Fraction(0))
    assert f"The answer is {int(total * 100)}/100." in m.news[0]


def test_a_reload_after_a_lost_game_keeps_the_rematch():
    g = Game("Dot", "4", seed=5)
    to_game(g, 1)
    lose_taxman(g)
    at = g.place()
    again = Game.from_code(g.name, g.to_code(), seed=2)
    assert again.resume(at)
    assert again.phase == "game" and again.enc_idx == 4
    assert again.region_paid[4] == 1          # the loss was paid, the win was not
