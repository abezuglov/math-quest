"""Teacher settings for The Number Thief of Arithmos.

Change the values here, save, and restart the app.
"""

# --- Grades -----------------------------------------------------------------
# The math content lives in curriculum/grade_*.toml (see curriculum/FORMAT.md).
# To switch a topic off, set `enabled = false` on it in the grade file.
GRADES = ["K", "1", "2", "3", "4", "5"]   # grades offered on the title screen
DEFAULT_GRADE = None   # e.g. "3" to skip the grade buttons; None = ask (or ?grade= in the link)

# --- The youngest players ---------------------------------------------------
READ_ALOUD_GRADES = ["K", "1", "2"]   # a 🔊 "Read it to me" button on every question
AUTO_READ_GRADES = ["K", "1"]         # read each new question aloud by itself (the
                                      # child can switch this off in the sidebar)
BIG_TEXT_GRADES = ["K", "1"]          # bigger question text and answer buttons
# Encounters per region (friends, monsters, task and boss). Grades not listed
# get the full story (7 per region). The boss and the hands-on task are always kept.
ENCOUNTERS_BY_GRADE = {"K": 4, "1": 5}

# --- Difficulty tiers (1 = easiest, 5 = hardest) ----------------------------
# Every topic has its own tier per child. Clamp the range for the whole class here.
MIN_TIER = 1
MAX_TIER = 5
START_TIER = 2
# A NEW hero of these grades starts at this level instead (in the first week,
# K and 1st grade got 98-100% right at levels 1-3). Hero codes keep their own
# levels, so this never changes a hero that already has a code.
START_TIER_BY_GRADE = {"K": 3, "1": 3}
UP_AFTER = 3          # right answers in a row (same topic) to move up a tier
DOWN_AFTER = 2        # wrong answers in a row (same topic) to move down a tier

# Largest times-table fact used in multiplication/division (10 or 12).
TIMES_TABLE_MAX = 12

# --- Health and damage ------------------------------------------------------
MAX_HP = 100
# Damage taken in a fight depends on how far off the answer is.
DAMAGE = {"light": 5, "medium": 12, "heavy": 20}
LIGHT_WITHIN = 0.10   # within 10% of the right answer (or off by 1)
MEDIUM_WITHIN = 0.30  # within 30%
LOW_HP = 30           # below this, a healer offers an easier potion riddle
POTION_HEAL = 40
# After each defeat in a region, later hits there are multiplied by this.
SHIELD_FACTOR = 0.6

# --- Rewards ----------------------------------------------------------------
XP_BASE = 10          # XP per right answer = XP_BASE x tier
STREAK_BONUS = 5      # extra XP per answer once a streak reaches 3
MONSTER_BONUS = 20
BOSS_BONUS = 50

# --- Speed trials (the quick way to win or polish a gem) --------------------
TRIAL_QUESTIONS = 5   # riddles in a speed trial
TRIAL_PASS = 4        # right answers needed to pass
TRIAL_MIN_TIER = 3    # lowest riddle level when a trial is used to SKIP a quest
TASK_XP_FACTOR = 2    # hands-on tasks pay this many times a riddle's XP
GAME_XP_FACTOR = 3    # winning (or drawing) a game pays this many times a riddle's
                      # XP; losing one pays a riddle's XP and offers a rematch

# --- Fight length (right answers needed to win) -----------------------------
MONSTER_HITS = 2
BOSS_HITS = 3
FINAL_BOSS_HITS = 5

# --- Usage stats (see usage.py; view them with: streamlit run stats.py) ------
# Anonymous: a random visit id, the grade and what happened (answers, times,
# regions won, defeats). Never the hero's name or code.
USAGE_TRACKING = True
# Where to keep them. A secret `usage_db` (Streamlit Cloud: app settings ->
# Secrets) or the MATHQUEST_USAGE_DB environment variable wins over this.
# On Streamlit Cloud a local file is wiped when the app restarts, so use a
# hosted database there, e.g. "postgresql://user:password@host:5432/dbname".
USAGE_DB = "sqlite:///usage.db"
