# Improvement prompt: what the usage stats say to fix in the quest

Paste the line below into a new Claude Code session in this repo:

> Read `docs/IMPROVEMENT_PROMPT.md` and carry it out phase by phase. Run
> `pytest tests` after every phase and commit when it is green.

---

## Why

The game now records anonymous usage (`usage.py`) and has a teacher dashboard
(`streamlit run stats.py`, tab **💡 Ideas to improve the game**). The first
week of real play, 8 visits that played (one Kindergarten, three 1st grade,
four 4th grade) and 240 answers, showed the problems below. The sample is
small, so each phase fixes something that is clearly wrong or clearly
confusing. None of the phases tunes the game finely to these numbers.

| # | Finding | Evidence |
|---|---|---|
| 1 | **Reloading the page restarts the region** the child is in. | 8 reloads in the middle of a region, in 3 of 8 visits. 3 came right after a wrong answer. A 1st grader restarted Sum Village 4 times in 13 minutes, never won it, and left. |
| 2 | **4th grade, "Dividing with place value" (`g4_div_place`)**: children answer a different step than the one asked. | 46% right at the first try. Nobody got past level 2. For `891 = 600 + 270 + ?` children answered 297 (the whole quotient). For `855 = 500 + 350 + ?` they answered 850, and for `138 = 120 + ?` they answered 46. One question took 9 minutes. |
| 3 | **Vocabulary mix-ups** in `g4_factors` and `g4_lines`. | 62% and 60%. "9 is prime", "6 is prime", "18 has 2 factors", "intersecting" for perpendicular, 3 lines of symmetry for a hexagon. |
| 4 | **Decimals and fractions** (`g4_decimals`, `fractions`). | 71%. They answered 36/100 for 9/25 (right value, not simplified), swapped < and > twice, and picked 1/2 as bigger than 7/10. |
| 5 | **Regrouping and the operation in word problems** (`subtraction`, `addition`). | Off by 10 several times (515 − 416 got 109, then 89, and 383 − 39 got 334). One child answered 857 − 514 when the story said "gets 514 more". Subtraction has a median of 88 s per answer. |
| 6 | **Kindergarten and 1st grade look too easy.** | 100% and 98% right at the first try. Nobody went above level 3–4. A K hero finished the whole game in 12 minutes. |

The "Kind of slip" names above come from `usage.mistake()`. You can see every
wrong answer in the dashboard's **❌ Wrong answers** tab.

## Rules (from the README and the K-5 spec, still binding)

- **Wrong math is the worst bug.** Every new or changed template must pass
  `python curriculum.py`. Its answers must be whole or exact, there must be
  exactly one right choice, and nothing may be negative unless intended.
- **Hero codes:** never reorder or delete topics in a grade file. Add new
  topics only at the end. Old codes must keep loading. The tests in
  `tests/test_game.py`, `tests/test_grades.py` and `tests/test_app.py` cover this, so keep them green.
- Content stays **data, not code**. A new template field goes through
  `curriculum.py`'s safe evaluator and validator, and it is documented in
  `curriculum/FORMAT.md` with a worked example.
- **Usage stats stay anonymous.** No hero name, no hero code, no IP in any
  event. If you add or change an event, keep `stats.py` working (it has
  tests in `tests/test_usage.py`).
- **Line endings:** `engine.py`, `config.py`, `app.py` and `stats.py` are CRLF;
  `usage.py` and `tests/test_usage.py` are LF. Keep each file's endings.
- Tests come first for behavior changes: write the failing test, then the fix.
- Child-facing text is short, kind, and at the grade's reading level. K–2
  text is read aloud (`curriculum.spoken()`, called from `app.py`), so check how new text sounds.

## Phase 1: a reload resumes the fight, not the region

**Goal:** After a reload (or a tablet waking up, or a lost connection that
reloads the page), the child is back **in the same region, at the same
encounter, with the same health**. Before this change, only the hero (gems,
levels, XP) came back, and the child landed on the map.

- Keep the place inside the region in the page address next to `hero`. For
  example, add a short `at=` parameter with the region, mode (quest or trial),
  encounter number, health and shield. Look at how `sync_url()` and `main()` in
  `app.py` restore the hero, and at the region state in `engine.py`.
- **A reload must not be an undo.** If the child answered the current question
  wrong, that miss stays: the damage taken, the streak toward a level down,
  and no full XP. Say in a comment how a re-rolled question after a reload is
  handled, so reloading cannot fish for an easier question. The simplest
  honest rule is "the encounter restarts with a new question, but the health
  and the streak are kept".
- Leaving the region, winning it, or a defeat clears `at=`.
- A bad or outdated `at=` (wrong grade, unknown region, a region already won,
  impossible health) is ignored, and the child lands on the map. It must never
  crash.
- **Usage:** log a `region_resume` event (region, mode, encounter) after a
  restore. Then update `usage.mid_region_refreshes()` so that a resumed region
  no longer counts as restarted. The Regions tab column "Restarted by a reload"
  should then show 0 for resumed ones. Add a test.
- **Tests:** an AppTest that starts a region, answers one question, takes the
  address, restarts the app with that address, and checks that the encounter
  and health are the same. Add a test that a wrong answer before the reload
  still counts, and a test that a junk `at=` lands on the map.

## Phase 2: answer the step that is asked (dividing with place value)

**Goal:** Children see clearly which number the question wants, and when they
answer a different step, the feedback names that step.

1. **Wording of `g4_div_place`** in `curriculum/grade_4.toml`. In the
   "missing part" templates the question comes after a long sentence about
   expanded notation. Put the equation with a box first and the question last,
   short and in bold. For example: `855 = 500 + 350 + ☐`, then "**What number
   goes in the box?**". Keep the story line shorter, and check the read-aloud
   text for "☐" (it should be spoken as "box" or "what number").
2. **A general "known wrong answer" field** for templates, documented in
   FORMAT.md. It is an optional list of `[expression, message]` pairs. When the
   child's answer equals the expression, the feedback shows that message
   instead of the plain "not quite". For example:
   ```toml
   wrong = [["n / d", "{n} ÷ {d} = {n / d} is the whole answer. The box is just the part that is missing from {n} = {shown} + ☐."]]
   ```
   The expressions are checked by the same validator. A "wrong" expression
   that equals the right answer is a validation error. Add the entries where
   the data shows the slip:
   - `g4_div_place`: the whole quotient, and the sum of the parts shown.
   - `addition` word problems with "gets ... more": the difference ("The
     trader **gets more**, so the number grows: add.").
   - The feet-and-inches template: `a * b` ("5 feet 3 inches is not 5 × 3.
     Each foot is 12 inches.").
   - `subtraction`: the answer ± 10 and ± 100 ("Check by adding back:
     99 + 416 = 515?"). Only add these where they cannot collide with the right
     answer or a choice.
3. **Why nobody levels up** in `g4_div_place`: read its level 1–3 templates.
   If level 2 is a big jump from level 1, add a level-2 template that is a
   smaller step (one part given, find the other part). Use the existing
   `place_chart` picture where it helps.

**Tests:** curriculum validation covers the new field (good and bad
examples), an engine test shows the custom message for a matching wrong
answer, and `python curriculum.py` stays clean.

## Phase 3: words that mean something (factors, primes, lines)

**Goal:** Every vocabulary question shows the meaning, not just the word.

- The topic's sage `tip` already defines a prime, but children only see it
  after two misses. Add a `fact` line (shown before answering; see FORMAT.md) to the
  `g4_factors` and `g4_lines` templates that ask a definition. For example:
  "A **prime** number has exactly 2 factors: 1 and itself."; "**Perpendicular**
  lines meet in a square corner."; "A regular hexagon has 6 equal sides, and
  each line of symmetry folds it onto itself."
- Use `wrong = [...]` from Phase 2 for "prime" on a composite number, with a
  message that names a factor pair (for 9: "9 = 3 × 3, so 9 has the factor 3.
  It is composite.").
- For "how many factors" questions, let the explanation list the factor pairs
  (1 × 18, 2 × 9, 3 × 6, so 6 factors).
- Where `pictures.py` already draws the shape or lines, add the picture to the
  question. Do not draw new figures in this phase unless one is very small.

## Phase 4: decimals and comparing

- **"Simplest form" choice** (`g4_decimals`, the `Write 0.36 as a fraction in
  simplest form` template). Picking the unsimplified choice (36/100) is a
  different kind of miss: the value is right. Give it its own feedback ("Same
  value! Now divide top and bottom by 4.") through `wrong = [...]`. In a riddle,
  the hint and retry then do the teaching.
- **< and >**: show the two numbers on a number line (`pictures.number_line`) in the comparing templates, and put the meaning of the
  signs in the `fact` line ("> means *is greater than*: the open side faces
  the bigger number.").
- **Which fraction is bigger**: show both as fraction bars side by side
  (`pictures.bars`) when the denominators differ.

## Phase 5: regrouping

- The subtraction templates with regrouping get a `fact` or hint that shows
  the column layout as text (monospace lines in the question, the way the
  worked-multiplication questions do), or a short "check by adding back" step.
- Check that the `subtraction` sage tip (`tip` in the topic) explains
  borrowing in one sentence. Rewrite it if it does not.

## Phase 6 (optional, small): starting level for the youngest

The evidence is thin (four K and 1st-grade visits), so this is a setting, not a
redesign:

- Add a per-grade starting level to `config.py`, for example
  `START_TIER_BY_GRADE = {"K": 3, "1": 3}`, with `START_TIER` as the default for
  the other grades. It only affects **new** heroes. Existing codes keep their
  levels, and the code format does not change.
- Make sure Dragon's Peak and the speed-trial rules still work with the higher
  start, and add a test.

## Last: documentation

- `README.md`: describe the resume-after-reload behavior and the new
  `wrong = [...]` field. Then update the counts in "How this was built"
  (templates, topics and tests; `python curriculum.py` prints the template
  and topic counts).
- `curriculum/FORMAT.md`: the `wrong` field, with a worked example.

## How to check it worked

After deploying, play a few minutes in grades 1 and 4 (reload in the middle
of a region, answer one place-value question wrong on purpose). Then open
`streamlit run stats.py`:

- **🗺️ Regions:** "Restarted by a reload" stays at 0 for the new visits.
- **❌ Wrong answers:** the new messages show up in the game for the slips
  listed above.
- **💡 Ideas:** after a week of class play, "Dividing with place value is hard"
  should fade or drop below the threshold. If it does not, the wording is
  still the problem: look at the new wrong answers.
