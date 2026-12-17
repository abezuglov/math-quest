# The Number Thief of Arithmos

A math text quest for **Kindergarten to 5th grade** (ages 5-11). A trickster
dragon has stolen the numbers from the kingdom of Arithmos, and the player wins
them back region by region by answering riddles and beating monsters with math.

Every grade has its own kingdom map, built from that grade's Common Core
topics. The math lives in plain text files (`curriculum/grade_k.toml` ...
`curriculum/grade_5.toml`), so a teacher can change it without touching Python
(see [How to change the content](#how-to-change-the-content)).

## How this was built

The code was written with [Claude Code](https://claude.com/claude-code), an AI
coding assistant. I set the design, the rules and the checks, and reviewed
every phase. The approach:

- **Spec first, then phases.** The K-5 expansion was driven by a written spec,
  [docs/IMPLEMENTATION_PROMPT.md](docs/IMPLEMENTATION_PROMPT.md): content format,
  six phases, and rules such as "wrong math is the worst bug". Each phase had to
  pass the full test suite before it was committed.
- **Automated checks for AI-written content.** `python curriculum.py` generates
  many samples from each of the 455 question templates (86 topics, 6 grades) and
  reports wrong or ambiguous answers, choice questions with no right answer or
  several, negative numbers, and too many decimal places. It runs inside the
  473 tests in `tests/`.
- **Guardrails in the design.** Content files are data, not code: a small
  whitelisted expression evaluator reads them (no `eval`, imports or attribute
  access). Usage stats are anonymous by design, and a test checks that the hero's
  name never reaches them.
- **Independent review.** Commits were also reviewed by a separate AI review
  pass (roborev) against grade-level guidelines in
  [.roborev.toml](.roborev.toml): math correctness, reading level, Common Core
  fit and kid-appropriate text.

## Run it on your computer

You need Python 3.11 or newer.

```
python -m venv .venv
.venv\Scripts\activate          (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

The game opens in the browser at http://localhost:8501.

## Put it online for a class (free)

1. Create a GitHub repository and push this folder to it.
2. Go to https://share.streamlit.io and sign in with GitHub.
3. Click **Create app**, pick the repository, and set the main file to `app.py`.
   Under **Advanced settings**, pick Python 3.11 or newer.
4. Click **Deploy**. Share the link it gives you with the class.

### One link per grade

The game covers Kindergarten to 5th grade. Add `?grade=` to the app's address
to send a class straight to its grade (no grade buttons):

| Grade | Link to share |
|---|---|
| Kindergarten | `https://<your-app>.streamlit.app/?grade=K` |
| 1st grade | `https://<your-app>.streamlit.app/?grade=1` |
| 2nd grade | `https://<your-app>.streamlit.app/?grade=2` |
| 3rd grade | `https://<your-app>.streamlit.app/?grade=3` |
| 4th grade | `https://<your-app>.streamlit.app/?grade=4` |
| 5th grade | `https://<your-app>.streamlit.app/?grade=5` |

Without `?grade=`, the first screen asks the child to pick a grade. A hero
code remembers its grade, and the side panel has **Change grade** (starts a
new hero in the new grade; the old code stays valid).

Each child's browser is its own separate game. There are no accounts. Progress
is kept in a short **hero code** (like `4000-14J9-4J94-G000-6YB0`) that holds the
grade, the gems won, the level of every skill and the XP:

- The code is shown on the map and in the side panel. The child writes it down
  and types it on the first screen next time (no need to pick the grade again:
  the first character of the code is the grade).
- The code is also kept in the page address, so refreshing the tab does not
  lose the hero. Inside a region the address also keeps the place (`at=`: the
  encounter, the monster's and the hero's health), so a refresh, a tablet
  waking up or a lost connection brings the child back into the same fight.
  A reload is not an undo: the encounter comes back with a new question, and
  if the child had just missed a riddle, the new one is the second try (half
  XP). Leaving, winning or losing the region clears `at=`.
- Share the plain link with the class, without the `?hero=...` part. A link
  that includes a code starts everyone as that hero.

### Hero-code rules for teachers

- The first character is the grade (`K`, `1` ... `5`). Codes differ in length
  between grades because each grade has a different number of skills.
- Old 12-character codes from the first, 4th-grade-only version still work and
  load as 4th grade.
- A code stores one level per topic **in the order of the grade file**. So once
  children have codes, **never reorder or delete topics** in a grade file.
  Switch a topic off with `enabled = false` instead (its level stays in the
  code), and add new topics only at the **end** of the file (old codes start the
  new topic at the starting level).
- Changing a question, a hint, a tip or a region name never breaks a code.

At the end the child sees a certificate (name, grade, rank, XP, accuracy, the
highest level per skill and the Common Core codes practiced) to show the
teacher. Ctrl+P prints it. The right/asked counts
on it cover the current sitting only. The code is not secret-proof: a determined
child could guess a code that unlocks more, so treat the certificate as
encouragement, not as a grade.

## Usage stats (for the teacher)

The game keeps anonymous stats: how many play, in which grade, how far they
get, where they get stuck, and how long things take. See them with:

```
streamlit run stats.py
```

The dashboard shows visits per day and per grade, and for every region how many
went in, won the gem (by quest or speed trial), walked out, or ran out of
health. For every skill it shows first-try accuracy, median seconds per answer,
levels up and down, and accuracy at each level. It also lists where unfinished
visits stopped and the actual wrong answers per skill, and has a CSV download
of all events.

**What is stored:** a random visit id (one per hero per browser tab; a refresh
keeps it), the grade, and events: entering, winning or leaving a region,
defeats, speed-trial results, and each answer (the question, the answer given,
right or wrong, the level, seconds taken, and a resume after a reload).
**Not stored:** the hero's name, the
hero code, the IP address or anything else about the child.

**Where it goes:** by default to `usage.db` (SQLite) next to `app.py`. That
is fine on your own computer, but **Streamlit Cloud wipes local files when the
app restarts**, so for the online game use a free hosted Postgres database
(for example Neon or Supabase):

1. Create the database and copy its connection address
   (`postgresql://user:password@host:5432/dbname`).
2. In Streamlit Cloud, open the app's **Settings → Secrets** and add
   `usage_db = "postgresql://..."`. The game creates its table by itself.
3. To read those stats, put the same line in `.streamlit/secrets.toml` on your
   computer (this file is not committed) and run `streamlit run stats.py`.
   Or deploy `stats.py` as a second Streamlit Cloud app with the same
   `usage_db` secret plus `stats_password = "..."` so only you can open it.

To collect nothing, set `USAGE_TRACKING = False` in `config.py`. A slow or
broken database never slows down or stops the game: the events are written in
the background, and failures only print a warning in the log.

## How the game works

Each grade's map has six regions. The last one, Dragon's Peak, has its own
topic and then mixes everything.

| Grade | Regions (main math) |
|---|---|
| Kindergarten | Counting Meadow (count to 20, number after), Compare Caves (more, fewer, same), Adding Harbor (add within 10, make 10, number partners), Take-Away Woods (subtract within 10), Shape Castle (shapes, longer/heavier), Dragon's Peak (teen numbers); Counting Meadow also counts by tens to 100 |
| 1st grade | Sum Village (add and subtract within 20, word problems, true or false, adding three numbers), Tens Mines (tens and ones, compare, 10 more/less, counting to 120), Measure Docks (length, time to the half hour), Graph Forest (tally and picture graphs), Shape Castle (halves and fourths), Dragon's Peak (add within 100, subtract tens) |
| 2nd grade | Market Village (within 100, money), Place Value Mines (to 1000, compare, skip-count), Array Docks (arrays, within 1000), Measure Forest (length, length word problems, time to 5 minutes), Castle of Charts (graphs, shapes), Dragon's Peak (two-step problems) |
| 3rd grade | Market Village (within 1000, rounding), Multiplication Mines (facts, × multiples of 10, properties of multiplication), Division Docks (division, bar graphs), Fraction Forest (fractions, equivalent fractions), Castle Builders (area, perimeter, shapes, time, mass, volume), Dragon's Peak (two-step problems, number patterns) |
| 4th grade | Market Village (add, subtract, place value to 1,000,000), Multiplication Mines (multiplication, times tables 2–10, factors and primes), Division Docks (division, remainders, dividing with place value, conversions), Fraction Forest (fractions, decimals, whole number × fraction), Castle Builders (area, perimeter, angles, lines), Dragon's Peak (two-step problems, number patterns) |
| 5th grade | Market Village (decimals to thousandths, decimal operations), Multiplication Mines (powers of ten, multi-digit ×), Division Docks (2-digit divisors, conversions), Fraction Forest (add, multiply and divide fractions), Castle Builders (volume, coordinate plane, sorting shapes), Dragon's Peak (expressions) |

The home screen is a **map**. The child picks any region in any order; Dragon's
Peak opens when the other gems are won. Each region can be played two ways:

- **Quest:** the full story. 3 friendly riddles, 2 monster fights, one hands-on
  task and a boss (in 4th grade, a game takes the place of the third riddle in
  five regions). Kindergarten and 1st grade get shorter quests (4 and 5
  encounters, set in `config.py`), and a region whose grade file lists no
  hands-on task has none.
- **Speed trial:** 5 quick riddles, 4 right wins the gem. For a child who already
  knows the topic, and the default way to revisit a region whose gem is won
  ("Quick practice"). A trial used to skip a quest asks level 3 riddles or harder.
  Anything played in a region whose gem is already won pays half XP.
  Dragon's Peak must be played as a full quest once.

**For the youngest:** in K-2 every question has a 🔊 "Read it to me" button
(K and 1st read each new question aloud by themselves; the child can switch
this off in the side panel). K and 1st also get bigger text, picture answer
buttons and no typed fractions. A new K or 1st-grade hero starts at level 3
(`START_TIER_BY_GRADE` in `config.py`; other grades start at level 2).

**Feedback that names the slip:** a question can list the wrong answers
children often give, each with its own message (`wrong = [...]`, see
[curriculum/FORMAT.md](curriculum/FORMAT.md)). Answering the whole quotient
when the question asks for one missing part, 5 × 3 for 5 feet 3 inches, a
borrowing slip in a subtraction ("check by adding back"), 36/100 for 9/25, or
calling 9 prime each get feedback about that step instead of a plain "not
quite". Vocabulary questions (prime, factor, perpendicular, symmetry) show the
meaning of the word with the question.

**Hands-on tasks** (one per region in grades 3-5; younger grades get fewer;
in K-2 the task can be read aloud too):
pick coin bags that make an exact price, catch the multiples, share crates
among boats with a slider, shade an equal fraction, build a garden with a given
area and fence, and find the wrong sum in the Great Ledger (K and 1st get a
gentler ledger with sums within 20, and gentler coin bags: two or three bags
that make a price within 20, with only one right pick). A miss gives a hint and
a second try.

**Games** (4th grade, one in each of five regions): the hero plays a whole
match against one of Zerix's creatures. Most moves bring a math step to answer
(a hint and a second try after a miss), and those steps count toward the skill
level like riddles. Thinking about the math is what wins:

| Region | Game | How it works | Math |
|---|---|---|---|
| Market Village | Biggest Number (vs. Rascal the Raccoon) | Both players place the same spun digits, one by one, in the places of a 3- to 6-digit number; best of three rounds (higher levels: some rounds the smallest wins). Each round ends with comparing the numbers, or rounding the winner at levels 4-5 | Place value, comparing, rounding (4.NBT.A.2-3) |
| Multiplication Mines | Tax Collector (vs. Badger Grubb) | Take a number from 1-N, then tap its factors still on the table: Grubb takes them as tax. A number with no factor left cannot be taken; at the end Grubb gets the rest | Factors and primes (4.OA.B.4) |
| Division Docks | Leftover Crates (vs. Pirate Polly) | Play a card 2-9, share the pile on that many boats, keep the remainder. Each move asks for the quotient and the remainder | Division with remainders (4.NBT.B.6) |
| Fraction Forest | Closest to the Whole (vs. Fennel the Fox) | Draw fraction cards and type the new total each time; stop before going over 1 whole. Level 5 mixes tenths and hundredths | Adding fractions (4.NF.B.3, 4.NF.C.5) |
| Castle Builders | The Sand Sieve (vs. Bodge the Beaver) | A run of numbers (10 up to at most 120) and the cards 2-9, four each, face up. Play a card and tap its multiples still on the table: they are your stones. A number is caught only once, so timing matters (play your 6 before Bodge's 2 takes its multiples). What is left at the end is exactly the primes: the sieve of Eratosthenes | Multiples and primes (4.OA.B.4) |

Winning (or a draw) pays 3 times a riddle's XP (`GAME_XP_FACTOR` in
`config.py`); a loss pays one riddle's XP for playing it through and offers a
rematch. A game never costs health and never blocks the quest. In simulations,
a player who thinks about the math wins most games (Tax Collector: every
time; Sand Sieve: about 3 in 4), clearly more than random play. The games are
classic classroom games, adapted; the idea of adding them came from Ben Orlin's
book *Math Games with Bad Drawings*, and the Sand Sieve from Ya. I. Perelman's
puzzle books.

**Story puzzles after Perelman:** a few templates retell classic puzzles from
Ya. I. Perelman's *Figures for Fun* and *Algebra Can Be Fun* for Arithmos:
Zerix's 1089 trick (3rd and 4th grade), weighing without weights when the
grocer's weights lose their numbers (3rd and 4th), the goblin's magic stump
(work backwards) and the four brothers (4th, two-step), clubs that meet every
few days (4th, common multiples), and the doubling horseshoe nails and knight's
reward (5th, patterns). `tests/test_perelman_puzzles.py` checks every answer by
playing the story forward. A grade file adds a game to a region with `game = ...`
(see [curriculum/FORMAT.md](curriculum/FORMAT.md)).

**Pictures:** dots, fraction bars, pies, rectangles, arrays, clocks, coins,
number lines, shapes, tally charts, bar graphs, cubes and a coordinate grid are
drawn on the questions that need them.

**Worksheet-style questions** in 4th grade (modelled on homework, Lesson 5.6):
estimating a 2-digit × 2-digit product by rounding to tens, 2-digit × 2-digit
word problems (including money), picking the right product from four answers,
finding a digit the Number Thief smudged in a worked multiplication, "twice as
many" comparisons, reading a dot array as a division equation, "is there
enough?" problems, subtracting across zeros (like 296,004 − 99,238) and
4-digit additions past 10,000.

**Story:** besides each region's own scenes, three story pages appear after the
1st gem, the 3rd gem and the last gem before the Peak, in whatever order the
regions are played.

- **Riddles:** a right answer earns XP. A miss gives a hint and one retry for half XP.
- **"💡 I need a hint":** before the first answer of a riddle, fight or task,
  the child can ask for the hint. A right answer then earns half the XP (a fight
  hit still lands) and no streak bonus. It counts as right in the stats, but it
  does not count toward a level-up, does not clear a run of misses (so a child
  who needs a hint every time can still move down a level), and pauses the
  streak. Speed trials have no hint button. The teacher's stats
  show how often each skill needed a hint.
- **Celebrations:** fireworks after a boss, a hands-on task, a level-up and a
  won game; a short cutscene when a gem is recovered (the boss flees, the gem
  lands with the hero) and a longer one at the end. They are CSS-only (no
  sound, no script), never block a button, and stay still for children whose
  device asks for reduced motion.
- **Fights:** a right answer hits the monster. A wrong answer costs health,
  depending on how far off it is: within 10% (or off by 1) costs 5, within 30%
  costs 12, further off costs 20. This rewards estimating over wild guessing.
- **Adaptive difficulty:** every topic has its own level from 1 to 5. Three
  right in a row moves that topic up, two wrong in a row moves it down. XP per
  answer is 10 x level, so harder questions pay more. (Moving up is slower than
  moving down on purpose: a symmetric rule settles children near 50% correct,
  this one settles them nearer 70-80%.)
- **Safety net:** below 30 health a healer offers an easier potion riddle. At 0
  health the region restarts with full health, an easier level, and a shield
  that softens later hits there. Parts of a region already beaten give no XP a
  second time, so replaying cannot be used to farm XP. After two misses in a row
  on a topic, a sage gives a strategy tip.

## Teacher settings

**Numbers and switches** are in `config.py`: which grades the title screen
offers (`GRADES`), one fixed grade for the whole app (`DEFAULT_GRADE`),
read-aloud and big text for the youngest, quest length per grade, the lowest,
highest and starting level, times tables up to 10 or 12, the speed-trial length
and pass mark, and the health, damage and XP numbers. Save the file and restart
the app.

### How to change the content

The questions live in `curriculum/grade_k.toml` ... `curriculum/grade_5.toml`,
one file per grade. Each file lists its six regions and its topics. Each topic
has a few question templates with random numbers, an answer, a hint and an
explanation. Without touching Python a teacher can:

- switch a topic off with `enabled = false`,
- change the wording, the numbers, a hint or the sage's tip,
- add a question template, or a new topic at the end of the file.

**[`curriculum/FORMAT.md`](curriculum/FORMAT.md)** explains the format with
worked examples. After editing, check the files:

```
python curriculum.py
```

It makes many sample questions from every template and lists anything broken
(a typo, a wrong kind of answer, a choice question with no right choice...).
The content files cannot run code: the game reads the small expressions in
them with its own safe calculator. Read the hero-code rules above before
reordering or deleting anything.

## Files

- `app.py` - the screens (Streamlit)
- `engine.py` - rules: XP, health, damage, adaptive levels, map, trials, hero codes
- `curriculum/` - the math content, one TOML file per grade, and `FORMAT.md`
- `curriculum.py` - reads the grade files and turns templates into questions
  (`python curriculum.py` checks them)
- `questions.py` - the original 4th-grade generators and answer checking
- `tasks.py` - the hands-on tasks
- `games.py` - the games against Zerix's creatures
- `pictures.py` - the drawings (map, scenes, math figures)
- `story.py` - regions, characters, dialogue and story pages
- `config.py` - teacher settings
- `usage.py` - anonymous usage stats (writes events to a database)
- `stats.py` - the usage dashboard (`streamlit run stats.py`)
- `tests/` - run with `pytest tests`
