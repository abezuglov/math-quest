"""Games against Zerix's creatures: a whole match inside a quest. Pure Python.

A game is played turn by turn on its own screen. The hero makes a MOVE (picks
a number, a card, a place for a digit, draws or stops), and most moves bring a
math CHECK the hero must answer (pay the factors, name the remainder, add the
fractions, compare the numbers). A missed check gets a hint and one more try,
like a riddle; then the right answer is shown and the game goes on.

The rules are classic classroom and pencil-and-paper games, adapted so that
the math the grade is learning is what wins:

  taxman     Tax Collector (the old game "Taxman"): factors          4.OA.B.4
  leftovers  Leftover Crates: division with remainders               4.NBT.B.6
  digits     Biggest Number: place value, comparing, rounding        4.NBT.A.2-3
  whole      Closest to the Whole: adding fractions                  4.NF.B.3, 4.NF.C.5
  sieve      The Sand Sieve (the sieve of Eratosthenes): multiples   4.OA.B.4

The screen (app.py) reads `stage`, `moves()`, `check` and the fields of each
game to draw it, and sends the hero's choices to `move()` and `answer()`.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from fractions import Fraction

from questions import fmt

# The creature who plays each game, and how it talks. The engine puts these on
# the quest encounter that the game takes over (story.build_region).
GAMES = {
    "taxman": {
        "title": "Tax Collector",
        "short": "Grubb", "score": "points",
        "name": "Badger Grubb, the Tax Collector", "emoji": "🦡",
        "intro": "Every number you take, I take its factors: the numbers that divide "
                 "it evenly. That's my tax! Let's see who ends up richer.",
        "win": "Grubb counts his pile twice. 'Hmph. You picked well. The tax was small.'",
        "lose": "Grubb pats his heavy sack. 'All those factors add up, little hero!'",
    },
    "leftovers": {
        "title": "Leftover Crates",
        "short": "Polly", "score": "crates",
        "name": "Pirate Polly", "emoji": "🦜",
        "intro": "Squawk! We take turns sharing the crates on the boats. Whoever "
                 "shares keeps the crates LEFT OVER. Most crates wins!",
        "win": "Polly ruffles her feathers. 'Fair winds. You know your leftovers.'",
        "lose": "Polly hops onto her pile of crates. 'Squawk! Mine, mine, mine!'",
    },
    "digits": {
        "title": "Biggest Number",
        "short": "Rascal", "score": "rounds won",
        "name": "Rascal the Raccoon", "emoji": "🦝",
        "intro": "We each build a number from the same spins of the wheel. "
                 "Let's see who builds the better number!",
        "win": "Rascal drops his digits. 'You put every digit in its place!'",
        "lose": "Rascal juggles his digits. 'Big digits go in big places, friend!'",
    },
    "whole": {
        "title": "Closest to the Whole",
        "short": "Fennel", "score": "rounds won",
        "name": "Fennel the Fox", "emoji": "🦊",
        "intro": "We draw fraction cards and add them up. Get as close to 1 whole as "
                 "you can, but go over and you're out!",
        "win": "Fennel bows. 'You know just how big a whole is.'",
        "lose": "Fennel swishes his tail. 'Sometimes the wise move is to stop!'",
    },
    "sieve": {
        "title": "The Sand Sieve",
        "short": "Bodge", "score": "stones",
        "name": "Bodge the Beaver, the Sand Sifter", "emoji": "🦫",
        "intro": "Builders need clean sand! Play a card, and your sieve catches "
                 "every number in its times table. Each one is a stone for you.",
        "win": "Bodge slaps his tail. 'You knew your multiples, AND when to play them!'",
        "lose": "Bodge stacks his stones. 'Play your card before I catch its multiples!'",
    },
}

PLACES = ["ones", "tens", "hundreds", "thousands", "ten thousands", "hundred thousands"]


@dataclass
class Check:
    """The math the hero must answer before the game goes on."""
    prompt: str
    kind: str                 # number | fraction | choice | pair | set
    answer: object            # Fraction | str | (int, int) | frozenset
    hint: str
    explanation: str
    choices: list = field(default_factory=list)   # choice: the buttons
    options: list = field(default_factory=list)   # set: the numbers to tap
    labels: tuple = ()                            # pair: the two boxes
    attempt: int = 0
    shown: str = ""                               # the answer as the game writes it


def same(check: Check, value) -> bool:
    """Is `value` (already read: Fraction, str, pair or set) the right answer?"""
    try:
        if check.kind == "set":
            return frozenset(int(v) for v in value) == check.answer
        if check.kind == "pair":
            return (int(value[0]), int(value[1])) == check.answer
        if check.kind == "choice":
            return value == check.answer
        return Fraction(value) == check.answer
    except (TypeError, ValueError, IndexError):
        return False


def show(check: Check, value) -> str:
    """What the hero answered, in words."""
    try:
        if check.kind == "set":
            picked = sorted(int(v) for v in value)
            return ", ".join(str(p) for p in picked) if picked else "nothing"
        if check.kind == "pair":
            return f"{int(value[0])} and {int(value[1])}"
        if check.kind == "choice":
            return str(value)
        return fmt(value)
    except (TypeError, ValueError, IndexError):
        return "that"


class Match:
    """One game. `stage` is 'move', 'check' or 'over'."""
    kind = ""

    def __init__(self, tier: int, rng: random.Random, topic: str = ""):
        self.tier = max(1, min(5, int(tier)))
        self.rng = rng
        self.topic = topic
        self.check: Check | None = None
        self.news: list[str] = []      # what happened since the hero's last move
        self.result: str | None = None  # win | lose | tie
        self.step = 0                  # counts every move and answer (widget keys)
        self.hero = 0                  # score: crates, coins or round wins
        self.foe = 0

    @property
    def over(self):
        return self.result is not None

    @property
    def stage(self):
        if self.result:
            return "over"
        return "check" if self.check else "move"

    @property
    def info(self):
        return GAMES[self.kind]

    def moves(self):
        return []

    def move(self, value) -> str:
        """Play a move. Returns "" or why the move is not allowed."""
        if self.stage != "move":
            return "Wait for your turn."
        if value not in self.moves():
            return "That move is not allowed."
        self.step += 1
        self.news = []
        return self._move(value) or ""

    def answer(self, value) -> tuple[bool, bool]:
        """Answer the check. Returns (right, finished): a first miss is not
        finished, it gets a hint and one more try."""
        c = self.check
        if self.stage != "check":
            return False, False
        self.step += 1
        right = same(c, value)
        if not right and c.attempt == 0:
            c.attempt = 1
            return False, False
        self.check = None
        self.news = []
        if not right:
            self.news.append(f"The answer is {c.shown or show(c, c.answer)}. {c.explanation}")
        self._after_check(right, c)
        return right, True

    def _end(self):
        self.result = ("win" if self.hero > self.foe else
                       "lose" if self.hero < self.foe else "tie")

    # game rules ------------------------------------------------------
    def _move(self, value):
        raise NotImplementedError

    def _after_check(self, right, check):
        raise NotImplementedError

    def rules(self) -> str:
        raise NotImplementedError

    def strategy(self) -> str:
        """A strategy tip for the hint box."""
        return ""


# ---------------------------------------------------------------------------
def factors(n: int) -> list[int]:
    return [d for d in range(1, n + 1) if n % d == 0]


class Taxman(Match):
    """Numbers 1..N. Take a number and the collector takes all its factors
    that are still on the board. A number with no factor left on the board
    cannot be taken. When no number can be taken, the collector gets the rest."""
    kind = "taxman"
    SIZE = {1: 10, 2: 12, 3: 15, 4: 18, 5: 20}

    def __init__(self, tier, rng, topic=""):
        super().__init__(tier, rng, topic)
        self.n = self.SIZE[self.tier]
        self.board = list(range(1, self.n + 1))
        self.mine: list[int] = []
        self.taxed: list[int] = []
        self.picked: int | None = None

    def rules(self):
        return (f"The numbers 1 to {self.n} are on the table.\n\n"
                "1. Take a number. It is yours.\n"
                "2. Pay the tax: tap its factors that are still on the table. "
                "Grubb takes them. *Example: you take 6, so Grubb takes 1, 2 and 3.*\n"
                "3. Grey numbers can't be taken, because none of their factors are "
                "left on the table.\n"
                "4. When every number left is grey, the game ends and Grubb gets them "
                "all. The bigger total wins.")

    def strategy(self):
        return ("Look for a big number with small factors left. "
                "You keep a lot and pay a little.")

    def owed(self, x):
        return [d for d in factors(x)[:-1] if d in self.board]

    def moves(self):
        return [x for x in self.board if self.owed(x)]

    def why_not(self, x):
        """Why x cannot be taken (for the screen), or ""."""
        if x not in self.board:
            return f"{x} is not on the table any more."
        if x == 1:
            return "1 has no factor smaller than itself, so there is no tax to pay."
        return (f"Every factor of {x} smaller than {x} is gone "
                f"({', '.join(str(d) for d in factors(x)[:-1])}), so there is no "
                f"tax to pay. You may only take a number that pays a tax.")

    def move(self, value):
        if self.stage == "move" and value in self.board and value not in self.moves():
            return self.why_not(value)
        return super().move(value)

    def _move(self, x):
        self.board.remove(x)
        self.mine.append(x)
        self.hero += x
        self.picked = x
        owed = self.owed(x)
        f = factors(x)
        pairs = " = ".join(f"{a} × {x // a}" for a in f if a <= x // a)
        self.check = Check(
            f"You took **{x}**. Pay the tax: tap every factor of {x} that is still "
            f"on the table.", "set", frozenset(owed),
            f"A factor of {x} divides {x} with nothing left over. Try {pairs}.",
            f"{x} = {pairs}. Its factors are {', '.join(map(str, f))}. "
            f"Still on the table: {', '.join(map(str, owed))}.",
            options=list(self.board))

    def _after_check(self, right, check):
        owed = sorted(check.answer)
        for d in owed:
            self.board.remove(d)
            self.taxed.append(d)
        tax = sum(owed)
        self.foe += tax
        self.news.append(f"Grubb takes {', '.join(map(str, owed))} as tax "
                         f"(+{tax} for Grubb). You keep {self.picked}.")
        if not self.moves():
            rest = list(self.board)
            if rest:
                self.news.append(
                    "No number left on the table has a factor to pay with. Grubb "
                    f"sweeps up the rest: {', '.join(map(str, rest))} "
                    f"(+{sum(rest)} for Grubb).")
                self.taxed += rest
                self.foe += sum(rest)
                self.board = []
            self._end()


# ---------------------------------------------------------------------------
class Leftovers(Match):
    """A pile of crates and the cards 2 to 9. On your turn, play a card: share
    the pile equally on that many boats. You keep the crates left over; the
    rest stays in the pile. Each card is played once. Most crates wins."""
    kind = "leftovers"
    PILE = {1: (25, 45), 2: (40, 80), 3: (60, 99), 4: (100, 250), 5: (250, 999)}
    GREEDY = {1: 0.3, 2: 0.45, 3: 0.6, 4: 0.75, 5: 0.9}   # how often Polly plays her best

    def __init__(self, tier, rng, topic=""):
        super().__init__(tier, rng, topic)
        lo, hi = self.PILE[self.tier]
        self.start = self.pile = rng.randint(lo, hi)
        self.cards = list(range(2, 10))
        self.card: int | None = None

    def rules(self):
        return ("There is one pile of crates. You and Polly take turns.\n\n"
                "1. Play a card from 2 to 9. That is how many boats.\n"
                "2. Share the crates equally on the boats.\n"
                "3. The crates LEFT OVER are yours. The crates on the boats go back "
                "to the pile.\n"
                "4. Each card is played once. When the cards or the crates run out, "
                "the most crates wins.\n\n"
                "Get the math wrong twice, and Polly grabs your leftover crates!")

    def strategy(self):
        return "Try each card in your head. Which one leaves the most crates over?"

    def moves(self):
        return list(self.cards) if self.pile else []

    def _move(self, d):
        self.cards.remove(d)
        self.card = d
        q, r = divmod(self.pile, d)
        if q:
            why = (f"{d} × {q} = {q * d}, so each boat gets {q}, and "
                   f"{self.pile} − {q * d} = {r} left over.")
        else:
            why = (f"{self.pile} is less than {d}, so each boat gets 0 and all "
                   f"{r} are left over.")
        self.check = Check(
            f"Share **{self.pile}** crates equally on **{d}** boats. How many crates "
            f"go on each boat, and how many are left over?", "pair", (q, r),
            f"Find the biggest multiple of {d} that is not more than {self.pile}.",
            why, labels=("Crates on each boat", "Crates left over"))

    def _share(self, d):
        q, r = divmod(self.pile, d)
        self.pile -= r
        return q, r

    def _after_check(self, right, check):
        d = self.card
        q, r = self._share(d)
        if right:
            self.hero += r
            self.news.append(f"{self.pile + r} ÷ {d} = {q} R {r}. You keep {r} "
                             f"crate{'s' * (r != 1)}.")
        else:
            self.foe += r
            self.news.append(f"Polly swoops in and grabs the {r} leftover "
                             f"crate{'s' * (r != 1)}!" if r else
                             "Nothing was left over, so Polly gets nothing.")
        if self.cards and self.pile:
            self._polly()
        if not self.cards or not self.pile:
            self._end()

    def _polly(self):
        if self.rng.random() < self.GREEDY[self.tier]:
            best = max(self.pile % c for c in self.cards)
            d = self.rng.choice([c for c in self.cards if self.pile % c == best])
        else:
            d = self.rng.choice(self.cards)
        self.cards.remove(d)
        before = self.pile
        q, r = self._share(d)
        self.foe += r
        self.news.append(f"Polly plays {d}: {before} ÷ {d} = {q} R {r}. Polly keeps "
                         f"{r} crate{'s' * (r != 1)}.")


# ---------------------------------------------------------------------------
class Digits(Match):
    """Both players build a number from the same spins of a 0-9 wheel. After
    each spin, put the digit in an empty place of your number; it stays there.
    A number cannot start with 0. The goal of the round is the biggest number
    (higher levels: some rounds the smallest). Best of three rounds."""
    kind = "digits"
    SLOTS = {1: 3, 2: 4, 3: 5, 4: 6, 5: 6}
    CAREFUL = {1: 0.5, 2: 0.6, 3: 0.75, 4: 0.85, 5: 0.9}   # how often Rascal plays well
    WINS_NEEDED = 2
    MAX_ROUNDS = 3

    def __init__(self, tier, rng, topic=""):
        super().__init__(tier, rng, topic)
        self.k = self.SLOTS[self.tier]
        self.round = 0
        self.history: list[str] = []
        self._new_round()

    def rules(self):
        return ("You and Rascal each build a number, one digit at a time.\n\n"
                "1. The wheel spins a digit. Pick a place for it in your number "
                "(ones, tens, hundreds…).\n"
                "2. Rascal puts the same digit in his own number.\n"
                "3. A placed digit can't move. A number can't start with 0.\n"
                "4. When the numbers are full, the biggest number wins the round."
                + (" But watch out: in some rounds the smallest number wins!"
                   if self.tier >= 4 else "")
                + "\n\nWin two rounds to win the game.")

    def strategy(self):
        if self.goal == "smallest":
            return "For the smallest number, small digits go in the big places."
        return ("Big digits belong in the big places. A middle digit like 4 or 5? "
                "Save the biggest place for a bigger digit.")

    def _new_round(self):
        self.round += 1
        self.goal = ("smallest" if self.tier >= 4 and self.round % 2 == 0 else "biggest")
        self.mine = [None] * self.k        # index 0 is the biggest place
        self.theirs = [None] * self.k
        self._spin()

    def _spin(self):
        last = self.mine.count(None) == 1
        self.digit = self.rng.randint(1 if last else 0, 9)   # never a 0 for the last place

    def place_name(self, i):
        return PLACES[self.k - 1 - i]

    @staticmethod
    def value(slots):
        return int("".join(str(d) for d in slots))

    def moves(self):
        return [i for i, d in enumerate(self.mine)
                if d is None and not (i == 0 and self.digit == 0)]

    def _rascal_slot(self):
        free = [i for i, d in enumerate(self.theirs) if d is None]
        ok = [i for i in free if not (i == 0 and self.digit == 0)]
        if self.rng.random() >= self.CAREFUL[self.tier]:
            return self.rng.choice(ok)
        share = (9 - self.digit) / 9 if self.goal == "biggest" else self.digit / 9
        i = free[round(share * (len(free) - 1))]
        return i if i in ok else ok[-1] if self.goal == "biggest" else ok[0]

    def _move(self, i):
        d = self.digit
        self.mine[i] = d
        j = self._rascal_slot()
        self.theirs[j] = d
        self.news.append(f"You put {d} in the {self.place_name(i)} place. Rascal puts "
                         f"it in the {self.place_name(j)} place.")
        if None in self.mine:
            self._spin()
            return
        a, b = self.value(self.mine), self.value(self.theirs)
        if a == b:
            self.news.append(f"Both numbers are {a:,}. This round is a draw!")
            self._finish_round(0)
            return
        word = "greater" if self.goal == "biggest" else "smaller"
        best = max(a, b) if self.goal == "biggest" else min(a, b)
        if self.tier >= 4 and self.goal == "biggest":
            unit = 1000 if self.tier == 4 else 10000
            name = f"{unit:,}"
            rounded = (best + unit // 2) // unit * unit
            self.check = Check(
                f"Your number: **{a:,}**. Rascal's: **{b:,}**. The bigger one is "
                f"{best:,}. Round {best:,} to the nearest {name}.", "number",
                Fraction(rounded),
                f"Look at the digit just right of the {PLACES[len(name.replace(',', '')) - 1]} "
                f"place. 5 or more rounds up.",
                f"{best:,} is between {best // unit * unit:,} and "
                f"{best // unit * unit + unit:,}. It is closer to {rounded:,}"
                + (" (halfway rounds up)" if best % unit == unit // 2 else "") + ".")
        else:
            first = next(p for p in range(self.k) if self.mine[p] != self.theirs[p])
            self.check = Check(
                f"Your number: **{a:,}**. Rascal's: **{b:,}**. Which number is {word}?",
                "choice", f"{best:,}",
                "Compare the digits from the left, one place at a time.",
                f"Both numbers have {self.k} digits. The first place where they differ "
                f"is the {self.place_name(first)} place: {self.mine[first]} and "
                f"{self.theirs[first]}. So {best:,} is {word}.",
                choices=[f"{a:,}", f"{b:,}"])
        self._round_numbers = (a, b, best)

    def _after_check(self, right, check):
        a, b, best = self._round_numbers
        self._finish_round(1 if best == a else -1)

    def _finish_round(self, who):
        a, b = self.value(self.mine), self.value(self.theirs)
        if who > 0:
            self.hero += 1
            self.news.append(f"You win round {self.round} with {a:,}!")
        elif who < 0:
            self.foe += 1
            self.news.append(f"Rascal wins round {self.round} with {b:,}.")
        self.history.append(f"Round {self.round} ({self.goal} wins): you {a:,}, "
                            f"Rascal {b:,}")
        if (max(self.hero, self.foe) >= self.WINS_NEEDED
                or self.round >= self.MAX_ROUNDS):
            self._end()
        else:
            self._new_round()
            self.news.append(f"Round {self.round}: the **{self.goal}** number wins.")


# ---------------------------------------------------------------------------
class Whole(Match):
    """Draw fraction cards and add them up. Stop when you like; over 1 whole
    is out. Then the fox draws until it is close to 1. The bigger total that
    is not over 1 wins the round; both over is a draw. Best of three rounds."""
    kind = "whole"
    DEN = {1: 4, 2: 6, 3: 8, 4: 10, 5: 100}
    WINS_NEEDED = 2
    MAX_ROUNDS = 3

    def __init__(self, tier, rng, topic=""):
        super().__init__(tier, rng, topic)
        self.den = self.DEN[self.tier]
        self.round = 0
        self.history: list[str] = []
        self._new_round()

    def rules(self):
        return ("You and Fennel each collect fraction cards.\n\n"
                "1. You get a fraction card. Tap **Draw** to get another, and add "
                "them up.\n"
                "2. Tap **Stop** when you are close to 1 whole. Go over 1 and "
                "you're out!\n"
                "3. Then Fennel draws his cards. Whoever is closer to 1 without "
                "going over wins the round. If you both go over, it's a draw.\n\n"
                "Win two rounds to win the game.")

    def strategy(self):
        return ("How much is still missing to make 1 whole? If it is smaller than "
                "most cards, stop.")

    def card_text(self, c):
        return f"{c.numerator}/{c.denominator}" if c.denominator != 1 else str(c)

    def _card(self):
        if self.den == 100:            # tenths and hundredths (4.NF.C.5)
            if self.rng.random() < 0.5:
                k = self.rng.randint(1, 4)
                return Fraction(k, 10), (lambda c: f"{k}/10")
            n = self.rng.choice([x for x in range(5, 41) if x % 10])
            return Fraction(n, 100), (lambda c: f"{n}/100")
        n = self.rng.randint(1, self.den // 2)
        return Fraction(n, self.den), (lambda c, n=n: f"{n}/{self.den}")

    def _new_round(self):
        self.round += 1
        self.cards, self.names = [], []
        self.fox, self.fox_names = [], []
        self._draw()           # the first card is free: no sum to work out yet

    def _draw(self):
        c, name = self._card()
        self.cards.append(c)
        self.names.append(name(c))
        return c

    @property
    def total(self):
        return sum(self.cards, Fraction(0))

    def moves(self):
        return ["draw", "stop"]

    def _move(self, what):
        if what == "stop":
            self._fox_turn()
            return
        before = self.total
        c = self._draw()
        name = self.names[-1]
        old = self._as_den(before)
        if self.den == 100:
            hint = ("Turn tenths into hundredths first: 1/10 = 10/100. Then add the "
                    "hundredths.")
            expl = (f"{old} + {name} = {self._as_den(before + c)}"
                    + (f" (because {name} = {self._as_den(c)})" if c.denominator == 10 else "")
                    + ".")
        else:
            hint = "Same bottom number: add the top numbers, keep the bottom number."
            expl = f"{old} + {name} = {self._as_den(before + c)}."
        self.check = Check(
            f"You had **{old}**. You drew **{name}**. What is your total now? "
            f"(type a fraction like 5/{self.den}"
            + (" or a decimal like 0.65" if self.den == 100 else "") + ")",
            "fraction", self.total, hint, expl, shown=self._as_den(self.total))

    def _as_den(self, x):
        n = x * self.den
        return f"{int(n)}/{self.den}" if n.denominator == 1 else fmt(x)

    def _after_check(self, right, check):
        t = self.total
        if t > 1:
            self.news.append(f"{self._as_den(t)} is more than 1 whole "
                             f"({self.den}/{self.den}). You are over! Now Fennel "
                             "plays. If he goes over too, the round is a draw.")
            self._fox_turn()
        elif t == 1:
            self.news.append(f"{self._as_den(t)} is exactly 1 whole! You stop there.")
            self._fox_turn()
        else:
            missing = 1 - t
            self.news.append(f"You have {self._as_den(t)}. To make 1 whole you are "
                             f"missing {self._as_den(missing)}.")

    def _fox_turn(self):
        stop_at = Fraction(3, 4)
        while sum(self.fox, Fraction(0)) < stop_at:
            c, name = self._card()
            self.fox.append(c)
            self.fox_names.append(name(c))
        mine, his = self.total, sum(self.fox, Fraction(0))
        shown = " + ".join(self.fox_names)
        self.news.append(f"Fennel draws {shown} = {self._as_den(his)}.")
        if mine > 1 and his > 1:
            self.news.append("Fennel is over 1 whole too. This round is a draw!")
            self._finish_round(0)
        elif mine > 1:
            self.news.append("Fennel is not over, so he wins this round.")
            self._finish_round(-1)
        elif his > 1:
            self.news.append("That is more than 1 whole. Fennel is over!")
            self._finish_round(1)
        elif mine == his:
            self.news.append("You both have the same. This round is a draw!")
            self._finish_round(0)
        else:
            self.news.append(f"Your {self._as_den(mine)} is "
                             f"{'closer to' if mine > his else 'further from'} 1 whole "
                             f"than Fennel's {self._as_den(his)}.")
            self._finish_round(1 if mine > his else -1)

    def _finish_round(self, who):
        if who > 0:
            self.hero += 1
            self.news.append(f"You win round {self.round}!")
        elif who < 0:
            self.foe += 1
        self.history.append(f"Round {self.round}: you {self._as_den(self.total)}, "
                            f"Fennel {self._as_den(sum(self.fox, Fraction(0)))}")
        if (max(self.hero, self.foe) >= self.WINS_NEEDED
                or self.round >= self.MAX_ROUNDS):
            self._end()
        else:
            self._new_round()
            self.news.append(f"Round {self.round}: your first card is "
                             f"{self.names[0]}.")


# ---------------------------------------------------------------------------
class Sieve(Match):
    """A run of numbers from 10 up (at most 120) and the cards 2 to 9, dealt
    four each, face up (one of each pair 2|3, 4|5, 6|7, 8|9). On your turn, play a card: every multiple of it still
    on the table falls into your sieve, one stone each. A number caught once
    is gone, so play a card before the other player's cards catch its
    multiples (a multiple of 6 is also a multiple of 2 and of 3). When no card
    can catch anything more, the numbers left are exactly the primes: no
    number from 2 to 9 divides them. That is the sieve of Eratosthenes."""
    kind = "sieve"
    # (lowest first number, highest first number, how many numbers)
    TABLE = {1: (10, 14, 18), 2: (10, 30, 20), 3: (20, 50, 24), 4: (40, 76, 24),
             5: (60, 91, 30)}
    GREEDY = {1: 0.3, 2: 0.45, 3: 0.6, 4: 0.75, 5: 0.9}   # how often Bodge plays his best

    def __init__(self, tier, rng, topic=""):
        super().__init__(tier, rng, topic)
        lo, hi, size = self.TABLE[self.tier]
        first = rng.randint(lo, hi)
        self.start = list(range(first, first + size))
        self.board = list(self.start)
        # a fair deal: one card of each pair 2|3, 4|5, 6|7, 8|9 for each player
        dealt = [(a, a + 1) if rng.random() < 0.5 else (a + 1, a) for a in (2, 4, 6, 8)]
        self.hand = [mine for mine, _ in dealt]
        self.foe_hand = [his for _, his in dealt]
        self.mine: list[int] = []
        self.caught: list[int] = []     # Bodge's stones
        self.card: int | None = None

    def rules(self):
        return ("You and Bodge each have four cards. You take turns.\n\n"
                "1. Play a card.\n"
                "2. Tap every **multiple** of your card on the table. Each one is a "
                "stone for you. *Example: you play 5, so you tap 10, 15, 20… "
                "whichever are on the table.*\n"
                "3. A number can be caught only once. A card with no multiples left "
                "catches nothing.\n"
                "4. When no card can catch anything more, the most stones wins. "
                "If none of your cards can catch anything, Bodge plays on.\n\n"
                "Get the math wrong twice, and Bodge scoops up your stones!")

    def strategy(self):
        return ("A multiple of 6 is also a multiple of 2 and of 3. Look at Bodge's "
                "cards. If he could catch your multiples first, play your card now.")

    def multiples(self, d):
        return [x for x in self.board if x % d == 0]

    def moves(self):
        return list(self.hand)

    def _catchable(self):
        return any(self.multiples(d) for d in self.hand + self.foe_hand)

    def _move(self, d):
        self.hand.remove(d)
        self.card = d
        got = self.multiples(d)
        if not got:
            self.news.append(f"You play {d}. No multiple of {d} is left on the table, so "
                             "your sieve catches nothing this time.")
            self._next()
            return
        first = self.board[0]
        start = -(-first // d) * d
        self.check = Check(
            f"You play **{d}**. Tap every multiple of {d} that is still on the table.",
            "set", frozenset(got),
            f"Count by {d}s: {start}, {start + d}, {start + 2 * d}… Which of them are "
            f"still on the table?",
            f"The multiples of {d} on the table are {', '.join(map(str, got))}: "
            + "; ".join(f"{d} × {x // d} = {x}" for x in got[:3])
            + ("…" if len(got) > 3 else "") + ".",
            options=list(self.board))

    def _after_check(self, right, check):
        got = sorted(check.answer)
        for x in got:
            self.board.remove(x)
        stones = f"{len(got)} stone{'s' * (len(got) != 1)}"
        if right:
            self.mine += got
            self.hero += len(got)
            self.news.append(f"Your {self.card} catches {', '.join(map(str, got))}: "
                             f"{stones} for you!")
        else:
            self.caught += got
            self.foe += len(got)
            self.news.append(f"Bodge scoops up the stones you missed: {stones} for Bodge.")
        self._next()

    def _bodge(self):
        if self.rng.random() < self.GREEDY[self.tier]:
            best = max(len(self.multiples(c)) for c in self.foe_hand)
            d = self.rng.choice([c for c in self.foe_hand if len(self.multiples(c)) == best])
        else:
            d = self.rng.choice(self.foe_hand)
        self.foe_hand.remove(d)
        got = self.multiples(d)
        for x in got:
            self.board.remove(x)
        self.caught += got
        self.foe += len(got)
        if got:
            self.news.append(f"Bodge plays {d} and catches {', '.join(map(str, got))} "
                             f"(+{len(got)} for Bodge).")
        else:
            self.news.append(f"Bodge plays {d}, but no multiple of {d} is left. "
                             "He catches nothing.")

    def _next(self):
        """Bodge's turn, then the end if no card can catch anything more."""
        if self.foe_hand and self._catchable():
            self._bodge()
        # none of the hero's cards can catch anything: no pointless clicks, Bodge plays on
        while (self.foe_hand and self._catchable()
               and not any(self.multiples(d) for d in self.hand)):
            if self.hand:
                self.news.append("None of your cards can catch anything now, so Bodge "
                                 "plays again.")
            self._bodge()
        if not self._catchable():
            left = ", ".join(map(str, self.board))
            self.news.append(f"No card can catch anything more. Left on the table: {left}. "
                             "Every one is prime: no number from 2 to 9 divides it. "
                             "A Greek thinker, Eratosthenes, found primes this way "
                             "over 2,000 years ago.")
            self.hand, self.foe_hand = [], []
            self._end()


KINDS = {"taxman": Taxman, "leftovers": Leftovers, "digits": Digits, "whole": Whole,
         "sieve": Sieve}
assert set(KINDS) == set(GAMES)


def new(kind: str, tier: int, rng: random.Random | None = None, topic: str = "") -> Match:
    return KINDS[kind](tier, rng or random.Random(), topic)
