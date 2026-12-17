"""Usage stats for The Number Thief of Arithmos (for the teacher, not the class).

Run:  streamlit run stats.py

It reads the same database as the game (see usage.py). To read the stats of
the online game, give it the same address: put `usage_db = "..."` in
.streamlit/secrets.toml, or set the environment variable MATHQUEST_USAGE_DB.
It can also be deployed as a second Streamlit Cloud app (main file stats.py);
then add `stats_password = "..."` to its secrets so only you can open it.
"""
import datetime
import hmac
import json
import re

import pandas as pd
import streamlit as st

import curriculum
import usage

st.set_page_config(page_title="Math Quest usage", page_icon="📊", layout="wide")

PCT = st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100)
WHEN = st.column_config.DatetimeColumn(format="MMM D, HH:mm")

# What to try when a skill's misses mostly look like this (see usage.mistake).
ADVICE = [
    ("did ", "Children solve a different step than the one asked. Make the asked-for "
             "number stand out (a box in the equation, the question last and in bold), "
             "and let the feedback name the step they did: \"297 is the whole answer, "
             "the question asks for the missing part\"."),
    ("off by 100", "Regrouping slips in the hundreds or more. A column layout with the "
                   "borrowed ten written above helps."),
    ("off by 10", "Regrouping slips (carrying or borrowing). Show the column layout or a "
                  "place-value picture for these questions, and give the sage a "
                  "\"check by adding back\" tip."),
    ("swapped < and >", "The signs are mixed up, not the numbers. Show both numbers on a "
                        "number line, and offer the answer as words too (\"is greater "
                        "than\")."),
    ("right value", "The child found the right value but did not simplify. Treat it as "
                    "half right: \"Correct value! Now simplify it\", and give a second try "
                    "instead of a plain miss."),
    ("mixed up two ideas", "Two words are mixed up (prime/composite, intersecting/"
                           "perpendicular). Put a one-line definition with a picture in "
                           "the hint, and ask the idea both ways round."),
    ("picked the smaller", "The child picked the smaller one. Show the two amounts side by "
                           "side (fraction bars, a number line) in the question."),
    ("picked the bigger", "The child picked the bigger one. Show the two amounts side by "
                          "side in the question."),
    ("picked the wrong digit", "Place value: show a place-value chart (tens | ones) with "
                               "the number in it."),
    ("close", "Small slips. Ask for an estimate first, or add a \"check your answer\" "
              "step in the hint."),
    ("off by 1", "Counting slips: a number line or counters in the picture help."),
    ("repeated a number", "The child copied a number from the question: they may not "
                          "know where to start. A worked first step in the hint helps."),
]


def password_ok():
    try:
        secret = st.secrets.get("stats_password")
    except Exception:
        secret = None
    if not secret:
        return True
    typed = st.text_input("Password", type="password")
    if typed and hmac.compare_digest(typed.encode(), str(secret).encode()):
        return True
    if typed:
        st.error("Wrong password.")
    return False


@st.cache_data(ttl=60, show_spinner="Loading the events...")
def load(url):
    df = usage.split_sittings(usage.load(url))
    extra = pd.json_normalize([json.loads(d) if d else {} for d in df["data"]])
    extra.index = df.index
    return df.drop(columns=["data"]).join(extra.drop(columns=[c for c in extra
                                                             if c in df], errors="ignore"))


def names():
    """grade -> ({region key: name}, {topic key: label})"""
    out = {}
    for code, g in curriculum.load_all().items():
        out[code] = ({r["key"]: r["name"] for r in g.regions},
                     {k: t.label for k, t in g.topics.items()})
    return out


LABEL = {}


def rname(grade, region):
    return LABEL.get(grade, ({}, {}))[0].get(region, region)


def tname(grade, topic):
    return f"{grade} · {LABEL.get(grade, ({}, {}))[1].get(topic, topic)}"


def gname(code):
    return curriculum.grade(code).name if code in LABEL else code


def col(df, name, default=None):
    return df[name] if name in df else pd.Series(default, index=df.index)


def gorder(code):
    """K, 1, 2 ... 5, then anything else."""
    return "K12345".find(code) if code in "K12345" else 9


def by_grade(index):
    """Sort (grade, ...) index tuples in grade order, keeping file order inside."""
    return sorted(index, key=lambda ix: (gorder(ix[0]), ix[1:]))


def minutes(s):
    return round(float(s) / 60, 1)    # s is one median (a plain float when empty)


def local_time(df):
    """Show times in the viewer's time zone (the browser's), UTC if unknown."""
    try:
        tz = st.context.timezone or "UTC"
        return df.assign(ts=df["ts"].dt.tz_convert(tz)), tz
    except Exception:
        return df, "UTC"


def slip_kind(mistake):
    """Group the slips: every "did 891 ÷ 3 instead" is one kind."""
    return "did another step" if mistake.startswith("did ") else mistake


def top_slip(mistakes):
    """The most common kind of slip ("" if none has a pattern). On a tie, a
    telling one (another step, regrouping...) beats a vague one."""
    kinds = mistakes[mistakes != "other"].map(slip_kind)
    if kinds.empty:
        return ""
    vague = ("close (a small slip)", "off by 1")
    n = kinds.value_counts()
    return max(n.index, key=lambda k: (n[k], k not in vague))


def advice_for(kind):
    m = re.match(r"off by ([\d,]+)", kind or "")
    if m:            # by size: "off by 1,000" is not "off by 1", "off by 100" not "10"
        n = int(m[1].replace(",", ""))
        return dict(ADVICE)["off by 1" if n == 1 else "off by 10" if n == 10 else "off by 100"]
    for prefix, text in ADVICE:
        if kind and kind.startswith(prefix):
            return text
    return None


# --- the numbers -------------------------------------------------------------

def visits_table(df, refresh):
    visits = df.groupby("visit").agg(grade=("grade", "first"), start=("ts", "min"),
                                     end=("ts", "max"), gems=("gems", "max"),
                                     answers=("event", lambda e: (e == "answer").sum()))
    visits["minutes"] = (visits["end"] - visits["start"]).dt.total_seconds() / 60
    first = df[(df["event"] == "answer") & (df["attempt"] == 1)]
    visits["accuracy"] = 100 * first.groupby("visit")["correct"].mean()
    visits["finished"] = visits.index.isin(df.loc[df["event"] == "victory", "visit"])
    visits["restarts"] = refresh.groupby("visit").size().reindex(visits.index).fillna(0)
    return visits


def skills_table(df, first, misses):
    grp = first.groupby(["grade", "topic"])
    change = col(first, "change")
    skills = pd.DataFrame({
        "Answers": grp.size(),
        "First-try accuracy": 100 * grp["correct"].mean(),
        "Median seconds": grp["seconds"].median().round(0),
        "Highest level": grp["tier"].max(),
        "Levels up": (change == 1).groupby([first["grade"], first["topic"]]).sum(),
        "Levels down": (change == -1).groupby([first["grade"], first["topic"]]).sum(),
    })
    retry = misses[misses["fixed"].notna()].groupby(["grade", "topic"])["fixed"]
    skills["Fixed after the hint"] = 100 * retry.mean()
    top = misses.groupby(["grade", "topic"])["mistake"].agg(top_slip)
    skills["Most common slip"] = top.reindex(skills.index).astype(object).fillna("")
    for event, name in (("hint", "Hints asked"), ("defeat", "Defeats on it"),
                        ("region_left", "Walked out on it")):
        n = df[df["event"] == event].groupby(["grade", "topic"]).size()
        skills[name] = n.reindex(skills.index).fillna(0).astype(int)
    return skills


def with_mistakes(ans):
    """The wrong answers, each with a guess at the slip and whether the hinted
    second try got it."""
    misses = ans[ans["correct"] == False].copy()   # noqa: E712
    misses["mistake"] = [usage.mistake(q, g, e) or "other" for q, g, e in
                         zip(col(misses, "question"), col(misses, "given"),
                             col(misses, "expected"))]
    retry = (ans[ans["attempt"] == 2].drop_duplicates(["visit", "question"])
             .set_index(["visit", "question"])["correct"])
    keys = pd.MultiIndex.from_arrays([misses["visit"], col(misses, "question")])
    fixed = retry.reindex(keys).to_numpy()
    misses["fixed"] = [f if a == 1 else None for f, a in zip(fixed, misses["attempt"])]
    return misses


def ideas(df, visits, skills, misses, refresh, regions):
    """Ideas to make the game better, each with the numbers behind it.
    -> list of (priority 1-3, area, title, evidence, suggestion)"""
    out = []
    played = visits[visits["answers"] > 0]
    if len(refresh):
        after = int(refresh["after_a_miss"].sum())
        out.append((1, "Experience", "Reloading the page restarts the region",
                    f"{len(refresh)} reloads came in the middle of a region "
                    f"({refresh['visit'].nunique()} of {len(played)} visits), on average "
                    f"{refresh['minutes_in'].mean():.0f} min into it. {after} came right "
                    f"after a wrong answer. Every one sent the child back to the start "
                    f"of the region.",
                    "The game keeps the place inside the region in the page address "
                    "(at=) and a reload resumes the fight, so these are visits from "
                    "before that, or reloads whose address had lost at= (an old "
                    "bookmark, a link copied from the map). If new visits still show "
                    "up here, check that the address keeps at= on those devices."))
    solid = skills[skills["Answers"] >= 5]
    for (grade, topic), r in solid[solid["First-try accuracy"] < 70].sort_values(
            "First-try accuracy").iterrows():
        slip = r["Most common slip"]
        tip = advice_for(slip) or ("Look at its wrong answers (Wrong answers tab): a picture, a worked "
                                   "first step in the hint, or a lower starting level.")
        out.append((1 if r["First-try accuracy"] < 55 else 2, "Teaching",
                    f"{tname(grade, topic)} is hard",
                    f"{r['First-try accuracy']:.0f}% right at the first try over "
                    f"{int(r['Answers'])} answers"
                    + (f"; the most common slip: \"{slip}\"" if slip else "") + ".",
                    tip))
    for (grade, topic), r in solid.iterrows():
        f = r["Fixed after the hint"]
        if pd.notna(f) and f < 50:
            out.append((2, "Teaching", f"The hint for {tname(grade, topic)} rarely helps",
                        f"Only {f:.0f}% of second tries after the hint were right.",
                        "Rewrite the hint as the first step of the solution, not a "
                        "restatement of the question."))
    slow = solid[(solid["Median seconds"] > 60) & (solid["First-try accuracy"] >= 70)]
    for (grade, topic), r in slow.iterrows():
        out.append((3, "Experience", f"{tname(grade, topic)} takes long",
                    f"Median {r['Median seconds']:.0f} s per answer, though "
                    f"{r['First-try accuracy']:.0f}% get it right.",
                    "Children can do it but it is slow: break the question into two "
                    "smaller steps, or add a picture so less has to be held in mind."))
    stuck = solid[(solid["Levels up"] == 0) & (solid["Highest level"] <= 2)]
    for (grade, topic), r in stuck.iterrows():
        out.append((3, "Teaching", f"Nobody gets past level {int(r['Highest level'])} "
                    f"in {tname(grade, topic)}",
                    f"{int(r['Answers'])} answers, no level up.",
                    "Check that level 2 is not a big jump from level 1, and that the "
                    "sage's tip covers the idea children miss."))
    first = df[(df["event"] == "answer") & (df["attempt"] == 1)]
    for grade, g in first.groupby("grade"):
        if len(g) >= 20 and g["correct"].mean() >= 0.95:
            out.append((2, "Content", f"{gname(grade)} may be too easy",
                        f"{g['correct'].mean():.0%} right at the first try over "
                        f"{len(g)} answers, highest level reached "
                        f"{int(g['tier'].max())}.",
                        "Start this grade a level higher, or offer the speed trial "
                        "first so children who know a topic move on quickly."))
    early = played[(played["answers"] < 5) & ~played["finished"]]
    if len(played) >= 3 and len(early) / len(played) >= 0.25:
        out.append((2, "Experience", "Some children leave right away",
                    f"{len(early)} of {len(played)} visits stopped within the first "
                    f"5 answers.",
                    "Check the first minute: is the first region obvious, is the "
                    "first riddle easy enough, does a speed trial look like the main "
                    "game?"))
    for name, r in regions.iterrows():
        if r["Visits that entered"] >= 2 and r["Won the gem"] == 0:
            out.append((1, "Experience", f"Nobody wins {name}",
                        f"{int(r['Visits that entered'])} visits went in, none won the gem.",
                        "Look at where they stop in this region (Visits tab) and at its "
                        "skills' wrong answers."))
    return sorted(out, key=lambda i: i[0])


def regions_table(df, label):
    ev = df[df["region"].notna()]

    def per_region(e):
        won_q = e[e["event"] == "region_won"]
        trials = e[e["event"] == "trial_done"]
        passed = trials[col(trials, "passed", False).fillna(False).astype(bool)]
        tried = e[e["event"] == "region_start"]["visit"].nunique()
        winners = set(won_q["visit"]) | set(passed["visit"])
        left = set(e[e["event"] == "region_left"]["visit"]) - winners
        return pd.Series({
            "Visits that entered": tried,
            "Won the gem": len(winners),
            "Win rate": 100 * len(winners) / tried if tried else None,
            "Won by quest": won_q["visit"].nunique(),
            "Won by speed trial": passed["visit"].nunique(),
            "Trials failed": len(trials) - len(passed),
            "Left without winning": len(left),
            "Defeats": (e["event"] == "defeat").sum(),
            "Restarted by a reload": 0,
            "Median minutes to win (quest)": minutes(won_q["seconds"].median()),
        })

    if ev.empty:
        return pd.DataFrame()
    table = ev.groupby(["grade", "region"]).apply(per_region, include_groups=False)
    order = {(gr, r["key"]): i for gr in label for i, r
             in enumerate(curriculum.grade(gr).regions)}
    return table.loc[sorted(table.index, key=lambda ix: (gorder(ix[0]),
                                                        order.get(ix, 99)))]


# --- the page ----------------------------------------------------------------

def main():
    st.title("📊 Math Quest: who plays, how far they get, where they get stuck")
    if not password_ok():
        return
    url = usage.db_url()
    if url is None:
        st.warning("Usage stats are switched off (USAGE_TRACKING / USAGE_DB in "
                   "config.py, or MATHQUEST_USAGE_DB).")
        return
    try:
        df = load(url)
    except Exception as e:
        st.error(f"Could not read the usage database: {e}")
        return
    if df.empty:
        st.info("No games played yet. Play a few riddles in the game and come back.")
        return
    LABEL.update(names())

    # --- filters ----------------------------------------------------------
    c1, c2, c3 = st.columns([1, 2, 1])
    days = c1.selectbox("Period", [7, 30, 90, 365, None], index=1,
                        format_func=lambda d: f"Last {d} days" if d else "All time")
    grades = sorted(df["grade"].dropna().unique(), key=gorder)
    pick = c2.multiselect("Grades", grades, default=grades, format_func=gname)
    if c3.button("🔄 Reload"):
        load.clear()
        st.rerun()
    if days:
        since = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)
        df = df[df["ts"] >= since]
    df = df[df["grade"].isin(pick)]
    if df.empty:
        st.info("Nothing in this period for these grades.")
        return
    df, tz = local_time(df)
    for c in ("gems", "how", "question", "given", "expected", "change"):
        df[c] = col(df, c)

    ans = df[df["event"] == "answer"]
    first = ans[ans["attempt"] == 1]
    misses = with_mistakes(ans)
    refresh = usage.mid_region_refreshes(df)
    visits = visits_table(df, refresh)
    regions = regions_table(df, LABEL)
    if len(regions):
        n = refresh.groupby(["grade", "region"]).size()
        regions["Restarted by a reload"] = n.reindex(regions.index).fillna(0).astype(int)
        regions.index = [f"{gr} · {rname(gr, r)}" for gr, r in regions.index]
    skills = skills_table(df, first, misses) if len(first) else pd.DataFrame()

    played = visits[visits["answers"] > 0]
    k = st.columns(6)
    k[0].metric("Visits", f"{len(visits):,}",
                help="One hero in one browser tab. A refresh is the same visit; a "
                     "bookmark opened after 30 minutes or more is a new one.")
    k[1].metric("Played at least one riddle", f"{len(played):,}")
    k[2].metric("First-try accuracy", f"{first['correct'].mean():.0%}" if len(first) else "–")
    k[3].metric("Median visit", f"{played['minutes'].median():.0f} min" if len(played)
                else "–", help="Visits that played at least one riddle.")
    k[4].metric("Gems won", f"{int((df['event'] == 'region_won').sum()):,}")
    k[5].metric("Finished the game", f"{int(visits['finished'].sum()):,}")

    tabs = st.tabs(["💡 Ideas to improve the game", "❌ Wrong answers", "🧠 Skills",
                    "🗺️ Regions", "👥 Visits"])

    # --- ideas ------------------------------------------------------------
    with tabs[0]:
        st.caption("Suggestions worked out from the numbers on this page. Each one "
                   "shows the evidence; with few visits, treat them as hints to look "
                   "at, not as proof.")
        found = ideas(df, visits, skills, misses, refresh, regions) if len(skills) else []
        if not found:
            st.info("Nothing stands out yet. More play will give clearer ideas.")
        icon = {1: "🔴 High", 2: "🟠 Medium", 3: "🟡 Low"}
        for prio, area, title, evidence, suggestion in found:
            with st.container(border=True):
                st.markdown(f"**{title}**  \n{icon[prio]} · {area}")
                st.markdown(f"📈 {evidence}")
                st.markdown(f"👉 {suggestion}")

    # --- wrong answers ------------------------------------------------------
    with tabs[1]:
        if misses.empty:
            st.caption("No wrong answers yet.")
        else:
            left, right = st.columns(2)
            left.subheader("Kinds of slips")
            left.caption("A guess from the numbers: \"did 891 ÷ 3 instead\" means the "
                         "answer equals that calculation. \"other\": no pattern found.")
            kinds = misses["mistake"].map(slip_kind)
            left.dataframe(kinds.value_counts().rename("Wrong answers"),
                           width="stretch")
            right.subheader("Most-missed skills")
            per = pd.DataFrame({
                "Wrong": misses.groupby(["grade", "topic"]).size(),
                "Answers": ans.groupby(["grade", "topic"]).size()}).dropna()
            per["Share wrong"] = 100 * per["Wrong"] / per["Answers"]
            per = per.sort_values(["Wrong", "Share wrong"], ascending=False)
            per.index = [tname(g, t) for g, t in per.index]
            right.dataframe(per, width="stretch",
                            column_config={"Share wrong": PCT})

            st.subheader("Every wrong answer")
            f1, f2 = st.columns(2)
            opts = [None] + by_grade(set(zip(misses["grade"], misses["topic"])))
            sel = f1.selectbox("Skill", opts, format_func=lambda o: "All skills"
                               if o is None else tname(*o))
            kinds_all = sorted(misses["mistake"].unique())
            pick_k = f2.multiselect("Kind of slip", kinds_all, placeholder="All kinds")
            m = misses
            if sel is not None:
                m = m[(m["grade"] == sel[0]) & (m["topic"] == sel[1])]
            if pick_k:
                m = m[m["mistake"].isin(pick_k)]
            shown = pd.DataFrame({
                "When": m["ts"], "Skill": [tname(g, t) for g, t in zip(m["grade"], m["topic"])],
                "Where": [f"{rname(g, r)} ({k})" for g, r, k in
                          zip(m["grade"], m["region"], m["kind"])],
                "Level": m["tier"], "Try": m["attempt"], "Question": m["question"],
                "Answered": m["given"], "Right answer": m["expected"],
                "Slip": m["mistake"],
                "Fixed after the hint": m["fixed"].map(
                    {True: "✅ yes", False: "❌ no"}).fillna("–"),
                "Seconds": m["seconds"]}).sort_values("When", ascending=False)
            if sel is not None:
                shown = shown.drop(columns=["Skill"])
            st.caption(f"{len(shown)} wrong answers. Times in {tz}. \"Fixed after the "
                       "hint\": riddles give a hint and a second try; fights do not (–).")
            st.dataframe(shown, width="stretch", hide_index=True,
                         height=min(36 * len(shown) + 40, 800),
                         column_config={"When": WHEN, "Question": st.column_config.TextColumn(
                             width="large")})
            if sel is not None and (advice := advice_for(top_slip(m["mistake"]))):
                st.info(f"💡 {advice}")
            st.download_button("⬇️ These wrong answers (CSV)", shown.to_csv(index=False),
                               file_name=f"math-quest-wrong-{datetime.date.today()}.csv",
                               mime="text/csv")

    # --- skills -------------------------------------------------------------
    with tabs[2]:
        if skills.empty:
            st.caption("No answers yet.")
        else:
            st.caption("Per skill, first tries only (the hinted second try is not "
                       "counted). Lowest accuracy first. A **level down** happens after "
                       "two misses in a row; the sage then gives a tip.")
            table = skills.sort_values("First-try accuracy")
            table.index = [tname(g, t) for g, t in table.index]
            st.dataframe(table, width="stretch", column_config={
                "First-try accuracy": PCT, "Fixed after the hint": PCT})

            st.subheader("Accuracy by skill and level")
            st.caption("First tries. Blank: never asked at that level.")
            pivot = first.pivot_table(index=["grade", "topic"], columns="tier",
                                      values="correct", aggfunc="mean")
            counts = first.pivot_table(index=["grade", "topic"], columns="tier",
                                       values="correct", aggfunc="size")
            cells = pivot.map(lambda v: "" if pd.isna(v) else f"{v:.0%}")
            cells = cells.where(counts.isna(), cells + counts.map(
                lambda c: "" if pd.isna(c) else f"  (n={int(c)})"))
            cells.columns = [f"Level {int(c)}" for c in cells.columns]
            cells = cells.loc[by_grade(cells.index)]
            cells.index = [tname(g, t) for g, t in cells.index]
            st.dataframe(cells, width="stretch")

            st.subheader("Slowest answers")
            st.caption("The 20 longest waits for one answer. Very long ones may be a "
                       "break, not thinking.")
            slow = ans.nlargest(20, "seconds")
            st.dataframe(pd.DataFrame({
                "Seconds": slow["seconds"].round(0),
                "Skill": [tname(g, t) for g, t in zip(slow["grade"], slow["topic"])],
                "Level": slow["tier"], "Right": slow["correct"].map(
                    {True: "✅", False: "❌"}),
                "Question": slow["question"]}), width="stretch", hide_index=True)

    # --- regions ------------------------------------------------------------
    with tabs[3]:
        st.caption("Per region: how many visits went in, how many won the gem, how many "
                   "walked out without it, how many times the hero ran out of health, "
                   "and how often a page reload sent the child back to the start.")
        if len(regions):
            st.dataframe(regions, width="stretch",
                         height=min(36 * len(regions) + 40, 1300),
                         column_config={"Win rate": PCT})
        left, right = st.columns(2)
        left.subheader("Gems won by the end of the visit")
        gem_dist = played.groupby(played["gems"].fillna(0)).size().rename("Visits")
        gem_dist.index = gem_dist.index.astype(int).astype(str)
        left.bar_chart(gem_dist, y_label="Visits", x_label="Gems")
        right.subheader("Where visits end")
        right.caption("The last thing in each visit that played and did not finish.")
        last = df.sort_values("ts").groupby("visit").tail(1)
        last = last[last["visit"].isin(played.index[~played["finished"]])]
        if len(last):
            what = {"answer": "answering a riddle", "region_left": "left a region",
                    "region_won": "just won a gem", "trial_done": "finished a speed trial",
                    "defeat": "ran out of health", "region_retry": "retrying after a defeat",
                    "region_start": "just entered a region", "start": "reloaded the page"}
            where = [f"{g} · {rname(g, r)}" if isinstance(r, str) else f"{g} · map"
                     for g, r in zip(last["grade"], last["region"])]
            ends = (pd.DataFrame({"Where": where, "Doing": last["event"].map(what)
                                  .fillna(last["event"])})
                    .value_counts().rename("Visits").reset_index())
            right.dataframe(ends, width="stretch", hide_index=True)

    # --- visits -------------------------------------------------------------
    with tabs[4]:
        left, right = st.columns(2)
        left.subheader("Visits per day")
        left.bar_chart(visits.groupby(visits["start"].dt.date).size().rename("Visits"),
                       y_label="Visits", x_label="")
        right.subheader("By grade")
        how = df[df["event"] == "start"].groupby("visit")["how"].first()
        g = visits.groupby("grade").agg(
            Visits=("gems", "size"),
            **{"Median minutes": ("minutes", "median"),
               "Median gems at the end": ("gems", "median"),
               "Median answers": ("answers", "median"),
               "Finished": ("finished", "sum")})
        g["New heroes"] = how[how == "new"].groupby(visits["grade"]).size()
        g["Came back with a code"] = how[how == "code"].groupby(visits["grade"]).size()
        g = g.fillna(0).loc[sorted(g.index, key=gorder)]
        g.index = [gname(x) for x in g.index]
        right.dataframe(g.round(1), width="stretch")

        st.subheader("Every visit")
        st.caption(f"Times in {tz}. Visits with no answers are usually someone opening "
                   "the page and leaving (or a reload of a finished one).")
        vt = visits.sort_values("start", ascending=False)
        st.dataframe(pd.DataFrame({
            "Visit": vt.index.str[:8], "Grade": [gname(x) for x in vt["grade"]],
            "Started": vt["start"], "Minutes": vt["minutes"].round(0),
            "Answers": vt["answers"], "First-try accuracy": vt["accuracy"],
            "Gems": vt["gems"].fillna(0).astype(int),
            "Region restarts by reload": vt["restarts"].astype(int),
            "Finished": vt["finished"].map({True: "🏆", False: ""})}),
            width="stretch", hide_index=True,
            column_config={"Started": WHEN, "First-try accuracy": PCT})
        pick_v = st.selectbox("Show one visit step by step", list(vt.index),
                              format_func=lambda v: (
                                  f"{v[:8]} · {gname(vt.at[v, 'grade'])} · "
                                  f"{vt.at[v, 'start']:%b %d %H:%M} · "
                                  f"{int(vt.at[v, 'answers'])} answers"))
        steps = df[df["visit"] == pick_v].sort_values("ts")
        st.dataframe(pd.DataFrame({
            "When": steps["ts"], "Event": steps["event"],
            "Region": [rname(g, r) if isinstance(r, str) else "" for g, r
                       in zip(steps["grade"], steps["region"])],
            "What": [("✅ " if c else "❌ ") + str(q)[:90] if e == "answer"
                     else (h if isinstance(h, str) else "")
                     for e, c, q, h in zip(steps["event"], steps["correct"],
                                           steps["question"], steps["how"])],
            "Answered": steps["given"].where(steps["event"] == "answer", ""),
            "Seconds": steps["seconds"]}),
            width="stretch", hide_index=True, column_config={"When": WHEN})

    st.download_button("⬇️ Download all events (CSV)", df.to_csv(index=False),
                       file_name=f"math-quest-usage-{datetime.date.today()}.csv",
                       mime="text/csv")


main()
