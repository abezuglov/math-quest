"""A sensible player for the games (games.py), shared by the tests."""
from fractions import Fraction

from questions import fmt


def smart_move(m):
    """A good move: what a child who thinks about the math would play."""
    if m.kind == "taxman":       # keep a lot, pay a little
        return max(m.moves(), key=lambda x: (x - sum(m.owed(x)), x))
    if m.kind == "leftovers":    # the biggest leftover now
        return max(m.moves(), key=lambda c: m.pile % c)
    if m.kind == "digits":       # big digits in big places
        free = [i for i, d in enumerate(m.mine) if d is None]
        share = (9 - m.digit) / 9 if m.goal == "biggest" else m.digit / 9
        i = free[round(share * (len(free) - 1))]
        return i if i in m.moves() else m.moves()[-1]
    if m.kind == "sieve":        # catch the most, the ones Bodge could steal first
        def score(d):
            mine = m.multiples(d)
            risky = sum(1 for x in mine if any(x % c == 0 for c in m.foe_hand))
            return (len(mine) + risky, -d)
        return max(m.moves(), key=score)
    if m.kind == "whole":
        return "stop" if m.total >= Fraction(3, 4) else "draw"
    raise ValueError(m.kind)


def answer_for(check, good=True):
    """What the screen would send for a check: the right answer or a wrong one."""
    a = check.answer
    if check.kind == "set":
        return list(a) if good else list(check.options)
    if check.kind == "pair":
        return a if good else (a[0] + 1, a[1])
    if check.kind == "choice":
        return a if good else next(c for c in check.choices if c != a)
    return fmt(a) if good else fmt(a + 1)


def game_step(g, good=True):
    """One move or one answer in the game on screen."""
    m = g.match
    if m.stage == "check":
        assert g.game_answer(answer_for(m.check, good))
    else:
        assert g.game_move(smart_move(m)), g.input_error


def finish_game(g, good=True):
    """Play the game on screen to the end (the feedback screen)."""
    for _ in range(500):
        if g.phase != "game":
            return
        game_step(g, good)
    raise AssertionError("the game did not end")
