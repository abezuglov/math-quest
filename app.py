"""The Number Thief of Arithmos - a math text quest for grades K-5.

Run locally:  streamlit run app.py
"""
import datetime
import html
import json
import re
import uuid

import streamlit as st

import config
import curriculum
import pictures
import story
import usage
from engine import TRIAL_PASS, TRIAL_QUESTIONS, Game

st.set_page_config(page_title=story.TITLE, page_icon="🐉", layout="centered")

CSS = """
<style>
.block-container {max-width: 760px; padding-top: 2.2rem;}
.hud {display:flex; gap:14px; align-items:center; flex-wrap:wrap;
      padding:10px 14px; border-radius:12px; margin-bottom:10px;
      background:rgba(128,128,128,.12); font-size:1rem;}
.hud .who {font-weight:700;}
.hud .bar {flex:1; min-width:140px; height:16px; border-radius:8px;
           background:rgba(128,128,128,.3); overflow:hidden;}
.hud .fill {height:100%; border-radius:8px;}
.npc {display:flex; gap:14px; align-items:flex-start; padding:14px 16px;
      border-radius:14px; background:rgba(120,100,220,.13); margin:8px 0;}
.npc.foe {background:rgba(220,90,70,.14);}
.npc .face {font-size:3rem; line-height:1;}
.npc .name {font-weight:700; font-size:1.05rem;}
.npc .hearts {letter-spacing:2px;}
.question {font-size:1.45rem; font-weight:600; line-height:1.4; padding:16px 18px;
           border-radius:14px; border:2px solid rgba(128,128,128,.45); margin:10px 0;}
.note {padding:10px 14px; border-radius:10px; margin:8px 0;
       background:rgba(128,128,128,.12);}
.code {font-family:ui-monospace,Consolas,monospace; font-size:1.25rem; font-weight:700;
       letter-spacing:.08em;}
.ledger {font-family:ui-monospace,Consolas,monospace; font-size:1.2rem;}
.cert {text-align:center; padding:26px 20px; border-radius:16px;
       border:4px double rgba(200,160,40,.9); background:rgba(230,190,60,.10);}
.cert h2 {margin:.2rem 0;}
.cert .big {font-size:2rem; font-weight:800;}
.cert .std {font-size:.85rem; opacity:.8; margin-top:6px;}
.question.big {font-size:2.1rem; line-height:1.35;}
.question .fact {font-size:1rem; font-weight:400; opacity:.85; margin-top:8px;}
.question.big .fact {font-size:1.3rem;}
.st-key-big_choices button {min-height:3.6rem;}
.st-key-big_choices button p {font-size:1.6rem !important; font-weight:700;}
.st-key-big_answer input {font-size:1.7rem !important;}
.chip {display:inline-block; min-width:2.1em; text-align:center; padding:2px 6px;
        margin:2px 1px; border-radius:999px; border:1px solid rgba(128,128,128,.5);
        font-weight:600;}
.chip.mine {background:rgba(230,190,60,.35);}
.chip.foe {background:rgba(128,128,128,.25); opacity:.75;}
table.digits {margin-top:8px; border-collapse:collapse;}
table.digits th {font-size:.75rem; font-weight:600; padding:2px 6px; text-align:center;}
table.digits td.slot {width:2.4em; height:2.2em; text-align:center; font-size:1.4rem;
        font-weight:700; border:2px solid rgba(128,128,128,.5); border-radius:6px;}
.spin {display:inline-block; font-size:2.2rem; padding:0 14px; border-radius:10px;
       background:rgba(230,190,60,.3);}
.mq-say {font-size:1.05rem; padding:6px 14px; border-radius:10px; cursor:pointer;
         border:2px solid rgba(128,128,128,.45); background:rgba(120,100,220,.13);
         color:inherit;}
.lvlup {display:flex; gap:12px; align-items:center; padding:12px 16px; margin:10px 0;
        border-radius:14px; border:2px solid rgba(230,180,40,.9);
        background:rgba(255,215,80,.18); font-size:1.1rem;
        animation:mq-pop .6s cubic-bezier(.2,1.6,.4,1) both;}
.lvlup .star {font-size:2.2rem; animation:mq-turn 1.2s ease-in-out .3s 2 both;}
@keyframes mq-pop {0% {transform:scale(.6); opacity:0} 100% {transform:none; opacity:1}}
@keyframes mq-turn {0%,100% {transform:none} 50% {transform:rotate(25deg) scale(1.25)}}
.hint {padding:10px 14px; border-radius:10px; margin:8px 0;
       background:rgba(255,215,80,.18); border-left:5px solid rgba(230,180,40,.9);}
@media (prefers-reduced-motion: reduce) {.lvlup, .lvlup .star {animation:none;}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def focus(selector, back=0):
    """Put the keyboard cursor on the answer box / Continue button: the last
    one on the page, or `back` before it (the first of two answer boxes)."""
    st.session_state["_focus_n"] = st.session_state.get("_focus_n", 0) + 1
    st.html(
        f"""<script>
        // run {st.session_state["_focus_n"]}
        setTimeout(function() {{
          try {{
            // On touch screens, don't pop the keyboard up on every question.
            if (window.matchMedia('(pointer: coarse)').matches) return;
            const els = document.querySelectorAll('{selector}');
            const el = els[els.length - 1 - {int(back)}];
            if (el) el.focus();
          }} catch (e) {{}}
        }}, 200);
        </script>""",
        unsafe_allow_javascript=True,
    )


def esc(text):
    return html.escape(str(text))


def rich(text):
    """Question text as HTML: escaped, with **bold** and line breaks (FORMAT.md)."""
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(text))
    return out.replace("\n", "<br>")


def read_aloud(text, key, auto):
    """A 🔊 button that reads `text` with the browser's own voice
    (speechSynthesis). With auto=True it also reads it once by itself when the
    question first appears (`key` tells a new question from a rerun)."""
    st.session_state["_say_n"] = st.session_state.get("_say_n", 0) + 1
    bid = f"mq-say-{st.session_state['_say_n']}"
    data = json.dumps({"text": text, "key": key, "auto": bool(auto), "id": bid})
    st.html(
        f"""<button type="button" class="mq-say" id="{bid}">🔊 Read it to me</button>
        <script>
        (function() {{
          const d = {data.replace("</", "<\\/")};
          function say() {{
            try {{
              const s = window.speechSynthesis;
              s.cancel();
              const u = new SpeechSynthesisUtterance(d.text);
              u.lang = 'en-US';
              u.rate = 0.85;
              s.speak(u);
            }} catch (e) {{}}
          }}
          setTimeout(function() {{
            const all = document.querySelectorAll('.mq-say');
            const b = document.getElementById(d.id) || all[all.length - 1];
            if (!('speechSynthesis' in window)) {{ if (b) b.style.display = 'none'; return; }}
            if (b) b.addEventListener('click', say);
            if (d.auto && window.__mqSpoken !== d.key) {{
              window.__mqSpoken = d.key;
              say();
            }}
          }}, 250);
        }})();
        </script>""",
        unsafe_allow_javascript=True,
    )


def young(g):
    """Kindergarten and 1st grade: big text and picture buttons."""
    return g.grade in getattr(config, "BIG_TEXT_GRADES", [])


def auto_read_default(grade):
    return grade in getattr(config, "AUTO_READ_GRADES", [])


def note(inner_html):
    st.markdown(f"<div class='note'>{inner_html}</div>", unsafe_allow_html=True)


def picture(svg, wide=False):
    if svg:
        st.image(svg, width="stretch" if wide else "content")


def fireworks(bursts, g):
    """Fireworks over the page (pictures.fireworks). Each show gets its own
    seed from the question count, so a new screen always plays a new show,
    while a rerun of the same screen does not start it again."""
    st.markdown(pictures.fireworks(bursts, seed=g.qcount * 10 + bursts),
                unsafe_allow_html=True)


def boss_of(region):
    """The emoji of the region's boss, for its cutscene."""
    return next((e["emoji"] for e in region["encounters"] if e["kind"] == "boss"), "👹")


def level_up(topic_label, level):
    """A small celebration when a skill moves up a level."""
    st.markdown(
        f"<div class='lvlup'><span class='star'>⭐</span><div><b>Level up!</b> "
        f"{esc(topic_label)} is now level {level}. The riddles get tougher, and "
        f"they are worth more XP.</div></div>", unsafe_allow_html=True)


def visit_id():
    """A random id for this hero's visit (no name, no code): one per hero in one
    browser tab. It is kept in the page address so a refresh is the same visit."""
    if "visit" not in st.session_state:
        st.session_state.visit = uuid.uuid4().hex
    return st.session_state.visit


def track(g, event=None, **data):
    """Send the game's new usage events (and optionally one more) to usage.py."""
    events = list(getattr(g, "events", []))
    if events:
        g.events.clear()
    if event:
        events.append(dict(data, event=event, gems=len(g.done), xp=g.xp))
    usage.record(visit_id(), g.grade, events)


def new_game(game, how):
    """how: 'new', 'code' (typed a hero code), 'refresh' or 'grade' (changed grade)."""
    v = str(st.query_params.get("v") or "")
    if how == "refresh" and re.fullmatch(r"[0-9a-f]{32}", v):
        st.session_state.visit = v              # same tab, same visit
    else:
        st.session_state.visit = uuid.uuid4().hex   # a new hero is a new visit
    st.session_state.game = game
    st.session_state.pop("celebrated", None)
    entry = "link" if st.session_state.get("link_grade") else "title"
    track(game, "start", how=how, entry=entry, regions=len(game.regions))


def end_game():
    """Back to the title screen. A teacher's ?grade= link (the grade that was in
    the address when the page was first opened, before any hero) is kept, so the
    next child does not have to pick it again. A grade a child picked is not."""
    st.session_state.pop("celebrated", None)
    st.session_state.pop("game", None)
    st.session_state.pop("grade_pick", None)
    st.session_state.pop("visit", None)
    grade = st.session_state.get("link_grade")
    st.query_params.clear()
    if grade:
        st.query_params["grade"] = grade


def start_game(make):
    """Start a hero with make(), or show the teacher why it cannot start
    (every topic of that grade switched off). Returns what make() returns, or
    False when the grade cannot be played."""
    try:
        return make()
    except ValueError as e:
        st.error(f"This grade cannot be played: {e}. A teacher can switch a topic "
                 "back on with `enabled = true` in that file.")
        return False


def sync_url(g):
    """Keep the hero code in the page address, so a refresh does not lose the
    hero, and the place inside a region (at=), so it does not restart it."""
    code = g.to_code()
    teacher = st.session_state.get("link_grade") or None   # may differ from g.grade
    visit = visit_id() if usage.db_url() else None
    at = g.place()
    if (st.query_params.get("hero") != code or st.query_params.get("name") != g.name
            or st.query_params.get("grade") != g.grade
            or st.query_params.get("teacher") != teacher
            or st.query_params.get("v") != visit
            or st.query_params.get("at") != at):
        st.query_params["hero"] = code
        st.query_params["name"] = g.name
        st.query_params["grade"] = g.grade
        st.query_params.pop("link", None)                    # old marker, see main()
        if teacher:
            st.query_params["teacher"] = teacher
        if visit:
            st.query_params["v"] = visit
        if at:
            st.query_params["at"] = at
        else:
            st.query_params.pop("at", None)


def grades_offered():
    """The grades a child may pick: listed in config.py AND having a content file."""
    return [c for c in config.GRADES if c in curriculum.load_all()]


def grade_from_link():
    """The grade in the page address or in config.py, if valid."""
    for code in (st.query_params.get("grade"), config.DEFAULT_GRADE):
        code = str(code).strip().upper() if code else ""
        if code in grades_offered():
            return code
    return None


def grade_name(code):
    return curriculum.grade(code).name


# ---------------------------------------------------------------------------
def title_screen():
    st.title("🐉 " + story.TITLE)
    picture(pictures.scene("peak"), wide=True)
    st.markdown(story.PROLOGUE)
    fixed = grade_from_link()
    grade = fixed or st.session_state.get("grade_pick")
    if grade is None:
        st.markdown("### 🎓 Which grade are you in?")
        cols = st.columns(3)
        for i, code in enumerate(grades_offered()):
            if cols[i % 3].button(grade_name(code), key=f"grade_{code}", type="primary",
                                  width="stretch"):
                st.session_state.grade_pick = code
                st.rerun()
    else:
        st.markdown(f"🎓 **{grade_name(grade)}**")
        with st.form("start"):
            name = st.text_input("What is your hero's name?", max_chars=20)
            go = st.form_submit_button("Begin the quest ⚔️", type="primary")
        game = start_game(lambda: Game(name.strip() or "Hero", grade)) if go else None
        if game:
            new_game(game, "new")
            st.rerun()
        if not fixed and st.button("Pick another grade", key="grade_again"):
            st.session_state.pop("grade_pick", None)
            st.rerun()
    with st.expander("🔑 I played before and have a hero code"):
        with st.form("resume"):
            old_name = st.text_input("Hero's name", max_chars=20, key="resume_name")
            code = st.text_input("Hero code (like 4ABC-DEFG-HJKM-NPQR)", max_chars=40,
                                 key="resume_code")
            back = st.form_submit_button("Continue my quest 🗺️")
        if back:
            game = start_game(lambda: Game.from_code(old_name.strip() or "Hero", code))
            if game is None:
                st.warning("That code does not look right. Check each letter and "
                           "number and try again.")
            elif game:
                new_game(game, "code")
                st.rerun()
    typing = ("" if grade in curriculum.NO_TYPED_FRACTIONS
              else "- Type fractions like `3/4` and decimals like `0.75`.\n")
    with st.expander("How to play"):
        st.markdown(
            "- **The map:** pick any place to visit. Dragon's Peak opens when you "
            "have won the other gems.\n"
            "- **Quest:** the full story of a place, with friends, monsters and a boss.\n"
            f"- **Speed trial:** {TRIAL_QUESTIONS} quick riddles. Get {TRIAL_PASS} "
            "right and the gem is yours. Good for math you already know.\n"
            "- **Friends** ask riddles. A right answer earns XP. If you miss, you get "
            "a hint and one more try.\n"
            "- **Stuck?** Tap **💡 I need a hint** before you answer. A right answer "
            "after a hint earns half the XP.\n"
            "- **Monsters** fight! A right answer hits the monster. A wrong answer "
            "costs you HP: a close answer is only a scratch, one that is far off "
            "hurts more.\n"
            "- Coming back to a place whose gem you already have is practice: it "
            "pays half XP.\n"
            "- Get three in a row and the riddles get harder and are worth **more XP**.\n"
            + typing +
            "- Write down your **hero code** to carry on another day. Reloading "
            "the page takes you back to the map.")


def sidebar(g):
    with st.sidebar:
        st.markdown("### 🗺️ Quest map")
        here = g.phase not in ("map", "story", "victory")
        for i, r in enumerate(g.regions):
            status = g.status(i)
            mark = {"done": "💎", "open": "▫️", "locked": "🔒"}[status]
            if here and i == g.region_idx:
                mark = "📍"
            st.markdown(f"{mark} {r['emoji']} {r['name']}")
        if g.phase in ("region_intro", "question", "task", "game", "feedback", "defeat"):
            st.button("⬅️ Back to the map", on_click=g.leave_region, key="side_leave",
                      help="Leave this place. You keep your XP.")
        st.markdown("### ⭐ Skill levels")
        for t in g.topics:
            st.markdown(f"{g.label(t)}  \n{'⭐' * g.tiers[t]}{'☆' * (5 - g.tiers[t])}")
        if g.streak >= 3:
            st.markdown(f"🔥 Streak: **{g.streak}** in a row!")
        if g.grade in getattr(config, "READ_ALOUD_GRADES", []):
            st.toggle("🔊 Read each question to me", value=auto_read_default(g.grade),
                      key=f"auto_read_{g.grade}")
        st.markdown("### 🔑 Hero code")
        st.markdown(f"<span class='code'>{g.to_code()}</span>", unsafe_allow_html=True)
        st.caption("Write it down to carry on another day.")
        with st.expander("🎓 Change grade"):
            st.caption(f"Now playing **{grade_name(g.grade)}**. Changing the grade starts "
                       "a NEW hero in that grade. This hero's code above stays valid: "
                       "write it down to come back to it.")
            pick = st.selectbox("New grade", grades_offered(), index=None,
                                format_func=grade_name, key="side_grade",
                                placeholder="Pick a grade")
            sure = st.checkbox("Yes, start a new hero in that grade", key="side_grade_sure")
            if st.button("Change grade", disabled=not (sure and pick)):
                name = g.name
                st.session_state.pop("side_grade", None)
                st.session_state.pop("side_grade_sure", None)
                game = start_game(lambda: Game(name, pick))
                if game:
                    new_game(game, "grade")
                    st.rerun()
        with st.expander("Teacher"):
            st.caption("Starts a brand new game for a new player. "
                       "This hero's gems and XP are erased.")
            sure = st.checkbox("Yes, erase this hero", key="side_sure")
            if st.button("Restart game", disabled=not sure):
                st.session_state.pop("side_sure", None)
                end_game()
                st.rerun()


def hud(g):
    pct = max(0, g.hp) / config.MAX_HP * 100
    color = "#2e9e5b" if pct >= 60 else "#e0a020" if pct >= config.LOW_HP else "#d64545"
    st.markdown(
        f"""<div class="hud">
        <span class="who">🧒 {esc(g.name)}</span>
        <span>🎓 {esc(grade_name(g.grade))}</span>
        <span>🎖️ {esc(g.rank)}</span>
        <span>✨ {g.xp} XP</span>
        <span>💎 {len(g.done)}/{len(g.regions)}</span>
        <span>❤️ {g.hp}/{config.MAX_HP}</span>
        <div class="bar"><div class="fill" style="width:{pct}%;background:{color}"></div></div>
        </div>""",
        unsafe_allow_html=True,
    )


def npc_box(spec, line, enc=None):
    foe = spec["kind"] in ("fight", "boss")
    hearts = ""
    if foe and enc:
        hearts = ("<div class='hearts'>" + "💜" * enc["monster_hp"]
                  + "🖤" * (enc["monster_max"] - enc["monster_hp"]) + "</div>")
    label = {"fight": "Monster", "boss": "BOSS", "healer": "Healer",
             "task": "Hands-on task", "trial": "Speed trial",
             "game": "Game"}.get(spec["kind"], "Friend")
    st.markdown(
        f"""<div class="npc {'foe' if foe else ''}">
        <div class="face">{spec['emoji']}</div>
        <div><div class="name">{esc(spec['name'])} <small>({label})</small></div>
        {hearts}<div>“{esc(line)}”</div></div></div>""",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
def map_screen(g):
    places = [(r["key"], r["name"], g.status(i)) for i, r in enumerate(g.regions)]
    picture(pictures.kingdom_map(places), wide=True)
    if g.all_done:
        st.success("💎 Every gem is home! Arithmos is safe. You can still visit any "
                   "place for quick practice.")
        st.button("See your certificate 📜", type="primary", on_click=g.show_certificate)
    elif not g.done:
        st.markdown("**Where will you go first?** Want to practice as you go? Start "
                    f"a **quest**. Feeling sure? Try the **speed trial**: {TRIAL_PASS} "
                    f"right out of {TRIAL_QUESTIONS} wins the gem straight away. "
                    "There is no clock.")
    else:
        st.markdown("**Where to next, hero?**")
    for i, r in enumerate(g.regions):
        status = g.status(i)
        skills = ", ".join(g.label(t) for t in r["topics"] if t in g.topics)
        if r.get("mix"):
            skills = f"{skills}, then everything mixed" if skills else "Everything mixed"
        with st.container(border=True):
            left, right = st.columns([3, 2], vertical_alignment="center")
            gem = {"done": f"💎 {r['gem']} won", "open": "Gem not won yet",
                   "locked": "🔒 Win the other gems first"}[status]
            left.markdown(f"**{r['emoji']} {r['name']}**  \n{skills}  \n{gem}")
            if status == "done":
                right.button("Quick practice ⚡", key=f"t_{i}", type="primary",
                             help="5 riddles. Practice pays half XP.",
                             width="stretch", on_click=g.choose_region, args=(i, "trial"))
                right.button("Replay the story 📖", key=f"q_{i}", width="stretch",
                             on_click=g.choose_region, args=(i, "quest"))
            elif status == "open":
                right.button("Start quest ⚔️", key=f"q_{i}", type="primary",
                             width="stretch", on_click=g.choose_region, args=(i, "quest"))
                if g.can_trial(i):
                    right.button("Speed trial ⚡", key=f"t_{i}", width="stretch",
                                 on_click=g.choose_region, args=(i, "trial"))
    note(f"🔑 Your hero code: <span class='code'>{g.to_code()}</span><br>"
         "Write it down. Next time, type it on the first screen to get your gems, "
         "levels and XP back. (Reloading the page brings you back here, to the map.)")


def region_intro(g):
    r = g.region
    picture(pictures.scene(r["key"]), wide=True)
    st.header(f"{r['emoji']} {r['name']}")
    st.markdown(r["intro"])
    note(f"💎 Win back the <b>{esc(r['gem'])}</b>. Your health is restored to full.")
    st.button(f"Enter {r['name']} ➡️", type="primary", on_click=g.start_region)
    st.button("⬅️ Back to the map", on_click=g.leave_region, key="intro_leave")
    focus('button[kind="primary"]')


def question_screen(g):
    enc, q = g.enc, g.question
    spec = enc["spec"]
    r = g.region
    trial = enc["kind"] == "trial"
    if trial:
        st.caption(f"{r['emoji']} {r['name']}  ·  ⚡ Speed trial: riddle {enc['asked']} "
                   f"of {enc['total']}  ·  ✅ {enc['right']} right so far  ·  "
                   f"{g.label(q.topic)}, level {q.tier}")
    else:
        st.caption(f"{r['emoji']} {r['name']}  ·  {g.label(q.topic)}  ·  "
                   f"Level {q.tier} riddle")
    foe = enc["kind"] in ("fight", "boss")
    if trial:
        if enc["asked"] == 1:
            npc_box(spec, f"{enc['total']} riddles. Get {TRIAL_PASS} right"
                          + (" and the gem is yours. " if enc["prove"]
                             else " to keep your gem shining. ")
                          + "There is no clock, so take your time.")
    else:
        if enc["asked"] == 1:
            line = spec["intro"]
        else:
            line = "You won't get the next one!" if foe else spec["intro"]
        npc_box(spec, line, enc)
    if enc["potion"]:
        note("🧪 <b>Potion riddle!</b> Answer right to win back some health.")

    fb = g.feedback
    if enc["attempt"] == 1 and fb is not None:
        miss = esc(fb.slip) if fb.slip else \
            f"<b>{esc(fb.your_answer)}</b> is not quite right."
        note(f"🤔 {miss}<br>💡 <b>Hint:</b> {esc(q.hint)}<br>Try once more for half the XP.")
        if fb.sage_tip:
            note(f"🦉 <b>{story.SAGE_NAME} whispers:</b> {esc(fb.sage_tip)}")
    elif enc["attempt"] == 1:              # after a reload: the second try goes on
        note(f"👋 Welcome back! This is your second try, for half the XP."
             f"<br>💡 <b>Hint:</b> {esc(q.hint)}")
    elif enc.get("hinted"):                # asked for before the first try
        hit = " It still hits the monster." if foe else ""
        st.markdown(f"<div class='hint'>💡 <b>Hint:</b> {esc(q.hint)}<br><small>A right "
                    f"answer now earns half the XP.{hit}</small></div>",
                    unsafe_allow_html=True)

    big = young(g)
    fact = f"<div class='fact'>📏 Remember: {rich(q.fact)}</div>" if q.fact else ""
    st.markdown(f"<div class='question{' big' if big else ''}'>{rich(q.text)}{fact}</div>",
                unsafe_allow_html=True)
    if g.grade in getattr(config, "READ_ALOUD_GRADES", []):
        words = curriculum.spoken(q.text, q.choices if q.kind == "choice" else None)
        if q.fact:
            words = f"{words} Remember: {curriculum.spoken(q.fact)}"
        if enc["attempt"] == 1 and fb is not None:
            miss = curriculum.spoken(fb.slip) if fb.slip else "Not quite."
            words = f"{miss} Hint: {curriculum.spoken(q.hint)} Try again. {words}"
        elif enc["attempt"] == 1:
            words = f"Welcome back! Hint: {curriculum.spoken(q.hint)} {words}"
        elif enc.get("hinted"):
            words = f"Hint: {curriculum.spoken(q.hint)} {words}"
        auto = st.session_state.get(f"auto_read_{g.grade}", auto_read_default(g.grade))
        read_aloud(words, f"{g.qcount}_{enc['attempt']}_{int(bool(enc.get('hinted')))}", auto)
    picture(pictures.for_question(q.picture))

    if q.kind == "choice":
        with st.container(key="big_choices" if big else None):
            cols = st.columns(len(q.choices))
            for col, choice in zip(cols, q.choices):
                art = pictures.for_choice(choice, q.picture) if big else None
                if art:
                    col.image(art, width="stretch")
                col.button(pictures.choice_label(choice) if big else choice,
                           key=f"c_{g.qcount}_{enc['attempt']}_{choice}",
                           width="stretch", on_click=g.submit, args=(choice,))
    else:
        label = {"fraction": "Your answer (type a fraction like 3/4)",
                 "decimal": "Your answer (type a decimal like 0.75)"}.get(q.kind, "Your answer")
        with st.container(key="big_answer" if big else None), \
                st.form(f"f_{g.qcount}_{enc['attempt']}", clear_on_submit=True):
            raw = st.text_input(label, key=f"a_{g.qcount}_{enc['attempt']}",
                                max_chars=20)
            sent = st.form_submit_button("Attack! ⚔️" if foe else "Answer ✅",
                                         type="primary")
        if sent:
            g.submit(raw)
            st.rerun()
        focus('input[type="text"]')
    if g.input_error:
        st.warning(g.input_error)
    hint_button(g)
    if foe:
        st.caption("Tip: not sure? Estimate and give your best try. A closer "
                   "answer costs less health.")


def hint_button(g):
    """'I need a hint' before the first try (not in a speed trial)."""
    if g.can_hint():
        st.button("💡 I need a hint", key=f"hint_{g.qcount}", on_click=g.use_hint,
                  help="See a hint before you answer. A right answer then earns half the XP.")


def task_controls(g):
    """Draw the controls for a hands-on task. Returns (value, button label)."""
    task, d = g.task, g.task.data
    key = f"task_{g.qcount}"
    if task.kind == "coins":
        chosen = st.pills("Coin bags (tap to pick, tap again to put back)", d["bags"],
                          selection_mode="multi", format_func=lambda v: f"💰 {v:,}",
                          key=key)
        return list(chosen or []), "Pay ✅"
    if task.kind == "multiples":
        chosen = st.pills("Bats (tap to catch, tap again to let go)", d["numbers"],
                          selection_mode="multi", format_func=lambda v: f"🦇 {v}",
                          key=key)
        return list(chosen or []), "Catch them ✅"
    if task.kind == "share":
        each = st.slider("Crates on EACH boat", 0, d["max_each"], 0, key=key)
        picture(pictures.share_fig(d["n"], d["boats"], each))
        left = st.number_input("How many crates are left over on the dock?",
                               min_value=0, max_value=d["n"], value=0, step=1,
                               key=key + "_left")
        return (each, left), "Cast off ✅"
    if task.kind == "shade":
        shaded = st.slider("Pieces to shade", 0, d["parts"], 0, key=key)
        picture(pictures.shade_bars(d["a"], d["b"], d["parts"], shaded))
        return shaded, "Cut the loaf ✅"
    if task.kind == "garden":
        c1, c2 = st.columns(2)
        length = c1.slider("Length (meters)", 1, d["max"], 1, key=key + "_l")
        width = c2.slider("Width (meters)", 1, d["max"], 1, key=key + "_w")
        picture(pictures.garden_fig(length, width, d["max"]))
        st.caption("Each small square is 1 square meter.")
        return (length, width), "Build it ✅"
    lines = [f"Line {i + 1}:   {text} = {total:,}" for i, (text, total) in enumerate(d["lines"])]
    pick = st.radio("Which line has the mistake?", range(len(lines)),
                    format_func=lambda i: lines[i], index=None, key=key)
    return pick, "This line is wrong ✅"


def task_screen(g):
    enc, task = g.enc, g.task
    spec, r = enc["spec"], g.region
    st.caption(f"{r['emoji']} {r['name']}  ·  {g.label(task.topic)}  ·  "
               f"🖐️ Hands-on task, level {task.tier}")
    npc_box(spec, spec["intro"])
    fb = g.feedback
    if enc["attempt"] == 1 and fb is not None:
        note(f"🤔 You tried <b>{esc(fb.your_answer)}</b>. Not quite. "
             f"<br>💡 <b>Hint:</b> {esc(task.hint)}<br>Change it and try once more.")
    elif enc["attempt"] == 1:              # after a reload: the second try goes on
        note(f"👋 Welcome back! This is your second try.<br>💡 <b>Hint:</b> {esc(task.hint)}")
    elif enc.get("hinted"):
        st.markdown(f"<div class='hint'>💡 <b>Hint:</b> {esc(task.hint)}<br><small>Get it "
                    f"right now for half the XP.</small></div>", unsafe_allow_html=True)
    big = young(g)
    st.markdown(f"<div class='question{' big' if big else ''}'>{esc(task.prompt)}</div>",
                unsafe_allow_html=True)
    if g.grade in getattr(config, "READ_ALOUD_GRADES", []):
        words = curriculum.spoken(task.prompt)
        if enc["attempt"] == 1 or enc.get("hinted"):
            words = f"Hint: {curriculum.spoken(task.hint)} {words}"
        auto = st.session_state.get(f"auto_read_{g.grade}", auto_read_default(g.grade))
        read_aloud(words, f"t{g.qcount}_{enc['attempt']}_{int(bool(enc.get('hinted')))}", auto)
    value, label = task_controls(g)
    if st.button(label, type="primary", key=f"task_go_{g.qcount}_{enc['attempt']}"):
        # Pressing the button before touching anything is not an answer.
        untouched = {"coins": value == [], "multiples": value == [],
                     "share": value == (0, 0), "shade": value == 0,
                     "garden": value == (1, 1), "ledger": value is None}[task.kind]
        if untouched:
            st.warning("Pick a line first." if task.kind == "ledger" else
                       "Tap or slide to make your answer first.")
        else:
            g.submit_task(value)
            st.rerun()
    hint_button(g)


def chips(numbers, style=""):
    """Numbers as little round tiles (HTML)."""
    return " ".join(f"<span class='chip {style}'>{esc(n)}</span>" for n in numbers) or "–"


def game_board(g):
    """Draw the state of the game: what is on the table, the scores so far."""
    m = g.match
    who = m.info["short"]
    if m.kind == "taxman":
        note(f"🪙 On the table: {chips(m.board)}<br>"
             f"🧒 Yours: {chips(m.mine, 'mine')}<br>"
             f"{esc(m.info['emoji'])} {esc(who)}'s tax: {chips(m.taxed, 'foe')}")
    elif m.kind == "leftovers":
        note(f"📦 Crates in the pile: <b>{m.pile:,}</b><br>"
             f"🃏 Cards left: {chips(m.cards)}")
    elif m.kind == "digits":
        def row(slots):
            return "".join(f"<td class='slot'>{'' if d is None else d}</td>" for d in slots)
        head = "".join(f"<th>{esc(m.place_name(i))}</th>" for i in range(m.k))
        st.markdown(
            f"<div class='note'>Round {m.round} of {m.MAX_ROUNDS} · the "
            f"<b>{m.goal}</b> number wins<table class='digits'>"
            f"<tr><th></th>{head}</tr><tr><th>🧒 You</th>{row(m.mine)}</tr>"
            f"<tr><th>{esc(m.info['emoji'])} {esc(who)}</th>{row(m.theirs)}</tr>"
            f"</table></div>", unsafe_allow_html=True)
        if m.stage == "move":
            st.markdown(f"<div class='question'>🎡 The wheel spins… "
                        f"<span class='spin'>{m.digit}</span></div>",
                        unsafe_allow_html=True)
    elif m.kind == "sieve":
        note(f"⏳ On the table: {chips(m.board)}<br>"
             f"🧒 Your cards: {chips(m.hand)} · stones: {chips(m.mine, 'mine')}<br>"
             f"{esc(m.info['emoji'])} {esc(who)}'s cards: {chips(m.foe_hand)} · "
             f"stones: {chips(m.caught, 'foe')}")
    elif m.kind == "whole":
        cards = " + ".join(m.names)
        total = f" = <b>{esc(m._as_den(m.total))}</b>" if m.stage == "move" else ""
        note(f"Round {m.round} of {m.MAX_ROUNDS}<br>🃏 Your cards: "
             f"<span class='ledger'>{esc(cards)}</span>{total}")
    if m.kind in ("digits", "whole") and m.history:
        st.caption(" · ".join(m.history))


def game_move_controls(g):
    m = g.match
    key = f"gm_{g.qcount}_{m.step}"

    def tip():
        # Not on the very first move: the intro and the rules are enough to read.
        if m.step:
            st.caption("💡 " + m.strategy())
    if m.kind == "taxman":
        st.markdown("**Take a number:**")
        allowed = m.moves()
        cols = st.columns(6)
        for i, x in enumerate(m.board):
            cols[i % 6].button(str(x), key=f"{key}_{x}", width="stretch",
                               disabled=x not in allowed,
                               help=None if x in allowed else m.why_not(x),
                               on_click=g.game_move, args=(x,))
        tip()
    elif m.kind in ("leftovers", "sieve"):
        cards = m.cards if m.kind == "leftovers" else m.hand
        st.markdown("**Play a card:** share the pile on that many boats."
                    if m.kind == "leftovers" else
                    "**Play a card:** catch its multiples on the table.")
        cols = st.columns(len(cards) or 1)
        for col, c in zip(cols, cards):
            col.button(f"🃏 {c}", key=f"{key}_{c}", width="stretch",
                       on_click=g.game_move, args=(c,))
        tip()
    elif m.kind == "digits":
        st.markdown(f"**Where does the {m.digit} go?**")
        allowed = m.moves()
        cols = st.columns(m.k)
        for i, col in enumerate(cols):
            if m.mine[i] is None:
                col.button(m.place_name(i), key=f"{key}_{i}", width="stretch",
                           disabled=i not in allowed, on_click=g.game_move, args=(i,))
        if m.digit == 0:
            st.caption("A number cannot start with 0.")
        tip()
    elif m.kind == "whole":
        a, b = st.columns(2)
        a.button("Draw a card 🃏", key=f"{key}_draw", type="primary", width="stretch",
                 on_click=g.game_move, args=("draw",))
        b.button("Stop here ✋", key=f"{key}_stop", width="stretch",
                 on_click=g.game_move, args=("stop",))
        tip()


def game_check_controls(g):
    m = g.match
    c = m.check
    key = f"gc_{g.qcount}_{m.step}"
    st.markdown(f"<div class='question'>{rich(c.prompt)}</div>", unsafe_allow_html=True)
    if c.attempt == 1:
        note(f"🤔 Not quite.<br>💡 <b>Hint:</b> {esc(c.hint)}<br>Try once more.")
    if g.game_tip:
        note(f"🦉 <b>{story.SAGE_NAME} whispers:</b> {esc(g.game_tip)}")
    if c.kind == "choice":
        cols = st.columns(len(c.choices))
        for col, choice in zip(cols, c.choices):
            col.button(choice, key=f"{key}_{choice}", width="stretch",
                       on_click=g.game_answer, args=(choice,))
    elif c.kind == "set":
        picked = st.pills("Tap to pick, tap again to put back", c.options,
                          selection_mode="multi", key=key)
        tax = m.kind == "taxman"
        if st.button("Pay the tax ✅" if tax else "Catch them ✅", type="primary",
                     key=f"{key}_go"):
            if not picked:
                st.warning("Tap the factors you pay first." if tax else
                           "Tap the multiples you catch first.")
            else:
                g.game_answer(list(picked))
                st.rerun()
    else:
        with st.form(key, clear_on_submit=True):
            if c.kind == "pair":
                left, right = st.columns(2)
                one = left.text_input(c.labels[0], key=f"{key}_a", max_chars=8)
                two = right.text_input(c.labels[1], key=f"{key}_b", max_chars=8)
            else:
                one = st.text_input("Your answer", key=f"{key}_a", max_chars=20)
            sent = st.form_submit_button("Answer ✅", type="primary")
        if sent:
            g.game_answer((one, two) if c.kind == "pair" else one)
            st.rerun()
        focus('input[type="text"]', back=1 if c.kind == "pair" else 0)


def game_screen(g):
    m, enc = g.match, g.enc
    spec, r = enc["spec"], g.region
    st.caption(f"{r['emoji']} {r['name']}  ·  {g.label(m.topic)}  ·  "
               f"🎲 {m.info['title']}, level {m.tier}")
    npc_box(spec, spec["intro"] if m.step == 0 else "Your turn, hero!")
    with st.expander(f"📜 How to play {m.info['title']}", expanded=m.step == 0):
        st.markdown(m.rules())
    st.markdown(f"**Score:** 🧒 You **{m.hero}** · {m.info['emoji']} {m.info['short']} "
                f"**{m.foe}** ({m.info['score']})")
    for line in m.news:
        note(rich(line))
    game_board(g)
    if m.stage == "check":
        game_check_controls(g)
    else:
        game_move_controls(g)
    if g.input_error:
        st.warning(g.input_error)


def game_over(g):
    """The feedback screen after a game."""
    fb, m, spec = g.feedback, g.match, g.enc["spec"]
    for line in m.news:
        note(rich(line))
    score = (f"You **{m.hero}**, {m.info['short']} **{m.foe}** ({m.info['score']})")
    gain = "(XP already earned here)" if fb.replay else f"+{fb.xp} XP"
    if fb.game_result == "win":
        st.success(f"🏆 You win the game! {score}.  {gain}")
        fireworks(5, g)
    elif fb.game_result == "tie":
        st.success(f"🤝 A draw! {score}. A draw counts as a win.  {gain}")
        fireworks(3, g)
    else:
        st.error(f"Not this time. {score}.  {gain} for playing it through.")
    if m.kind in ("digits", "whole") and m.history:
        st.caption(" · ".join(m.history))
    npc_box(spec, spec["win"] if fb.correct else spec["lose"])
    if fb.rank_up:
        st.success(f"🎖️ New rank: **{fb.rank_up}**!")
        st.balloons()
    if fb.game_result == "lose":
        st.button("Rematch! 🎲", type="primary", on_click=g.rematch,
                  help="Win it and you get the rest of the XP.")
        st.button("Continue ➡️", on_click=g.advance)
    else:
        st.button("Continue ➡️", type="primary", on_click=g.advance)
    focus('button[kind="primary"]')


def feedback_screen(g):
    fb, enc = g.feedback, g.enc
    if fb.game_result:
        game_over(g)
        return
    spec = enc["spec"]
    foe = enc["kind"] in ("fight", "boss")
    trial = enc["kind"] == "trial"
    if fb.correct:
        gain = "(XP already earned here)" if fb.replay else f"+{fb.xp} XP"
        if foe:
            st.success(f"⚔️ Direct hit! **{fb.answer_text}** is right.  {gain}")
        elif fb.is_task:
            st.success(f"✅ You did it! {gain}")
            note(f"📖 {esc(fb.explanation)}")
        else:
            st.success(f"✅ Correct! **{fb.answer_text}** is right.  {gain}")
        if fb.hinted:
            st.caption("💡 You used a hint, so this one paid half the XP. Next time, "
                       "try it on your own first!")
        if fb.heal:
            st.info(f"🧪 The potion restores {fb.heal} health.")
        if trial:
            pass
        elif fb.encounter_over:
            npc_box(spec, spec["win"], enc)
            if fb.bonus:
                st.info(f"🏆 {spec['name']} is defeated! Bonus +{fb.bonus} XP")
            if enc["kind"] == "boss":
                fireworks(5, g)
            elif fb.is_task:
                fireworks(3, g)
        else:
            npc_box(spec, "Ouch! That one stung.", enc)
        if g.streak >= 3 and not fb.hinted:
            st.caption(f"🔥 {g.streak} in a row! Streak bonus included.")
    else:
        if foe:
            words = {"light": "So close! Only a scratch.",
                     "medium": "Not quite. That hit hurt a bit.",
                     "heavy": "That one was a long way off, and the hit was hard."}[fb.severity]
            st.error(f"💥 {words}  −{fb.damage} health")
        else:
            st.error("❌ Not this time.")
        if fb.slip:
            note(f"🤔 {esc(fb.slip)}")
        tried = "You tried" if fb.is_task else "You answered"
        note(f"{tried} <b>{esc(fb.your_answer)}</b>. "
             f"The right answer is <b>{esc(fb.answer_text)}</b>.<br>"
             f"📖 {esc(fb.explanation)}")
        if fb.sage_tip:
            note(f"🦉 <b>{story.SAGE_NAME} appears:</b> {esc(fb.sage_tip)}")
    if trial:
        st.caption(f"⚡ Speed trial: {enc['right']} right out of {enc['asked']} so far "
                   f"({enc['total']} riddles in all).")

    topic = g.label(fb.topic)
    if fb.tier_change > 0:
        level_up(topic, g.tiers[fb.topic])
        if not (fb.encounter_over and (enc["kind"] == "boss" or fb.is_task)):
            fireworks(2, g)                # (a boss or task already has its show)
    elif fb.tier_change < 0:
        st.info(f"🌱 Let's practice with slightly easier {topic} riddles for a bit.")
    if fb.rank_up:
        st.success(f"🎖️ New rank: **{fb.rank_up}**!")
        st.balloons()

    st.button("Continue ➡️", type="primary", on_click=g.advance)
    focus('button[kind="primary"]')


def region_done(g):
    r = g.region
    picture(pictures.gem_cutscene(r["key"], r["gem"], boss_of(r)), wide=True)
    fireworks(8 if g.just_won else 4, g)
    st.header(f"💎 {r['gem']} recovered!" if g.just_won else f"💎 {r['name']}: done again!")
    st.markdown(r["outro"])
    if r.get("memory"):
        note(f"🕯️ <b>A memory of the old days</b><br>{esc(r['memory'])}")
    label = "See your certificate 📜" if g.is_last_region else "Back to the map 🗺️"
    st.button(label, type="primary", on_click=g.next_region)
    focus('button[kind="primary"]')


def trial_done(g):
    r, res = g.region, g.trial_result
    score = f"**{res['right']} out of {res['total']}**"
    if res["passed"]:
        fireworks(8 if res["new_gem"] else 3, g)
        if res["new_gem"]:
            picture(pictures.gem_cutscene(r["key"], r["gem"], boss_of(r)), wide=True)
            st.header(f"💎 {r['gem']} recovered!")
            st.markdown(f"⚡ {score} in the speed trial. You already know your way "
                        f"around {r['name']}, so the gem flies straight into your "
                        f"hand.  \n🏆 Bonus +{res['bonus']} XP")
        else:
            st.header("⚡ Speed trial passed!")
            st.markdown(f"{score}. The {r['gem']} shines a little brighter.")
        st.button("Back to the map 🗺️", type="primary", on_click=g.leave_trial)
        st.button("Another round ⚡", on_click=g.retry_trial)
    else:
        st.header("⚡ Not this time")
        st.markdown(f"{score}. You need {TRIAL_PASS} to pass. "
                    + ("So close! Try again, or take the **quest** to practice first."
                       if res["right"] == TRIAL_PASS - 1
                       else "No harm done: the full **quest** teaches this step by "
                            "step, with hints along the way."))
        st.button("Back to the map 🗺️", type="primary", on_click=g.leave_trial)
        st.button("Try the trial again ⚡", on_click=g.retry_trial)
    focus('button[kind="primary"]')


def story_screen(g):
    beat = g.beat
    picture(pictures.story_art(beat["art"]), wide=True)
    st.header(f"📜 {beat['title']}")
    st.markdown(beat["text"])
    st.button("Continue ➡️", type="primary", on_click=g.continue_story,
              key=f"story_{g.beats_seen}")
    focus('button[kind="primary"]')


def defeat_screen(g):
    r = g.region
    st.header("😵 Out of energy!")
    st.markdown(
        f"Pip the Firefly carries you safely back to the start of **{r['name']}**. "
        f"Every hero needs more than one try. Your XP is safe, the riddles will be a "
        f"little gentler, and Pip's **glow-shield** will soften the monsters' hits. "
        f"(Parts you already beat here won't give XP a second time.)")
    st.button("Try again 💪", type="primary", on_click=g.retry_region)
    st.button("⬅️ Back to the map", on_click=g.leave_region, key="defeat_leave")
    focus('button[kind="primary"]')


def victory_screen(g):
    picture(pictures.finale_cutscene(), wide=True)
    if not st.session_state.get("celebrated"):
        fireworks(12, g)
        st.session_state.celebrated = True
    rows = ""
    for row in g.summary():
        acc = f"{row['accuracy']}%" if row["accuracy"] is not None else "–"
        rows += (f"<tr><td style='text-align:left'>{esc(g.label(row['topic']))}</td>"
                 f"<td><small>{esc(row['standard'])}</small></td>"
                 f"<td>{row['right']} / {row['asked']}</td><td>{acc}</td>"
                 f"<td>{'⭐' * row['tier']}</td></tr>")
    right = sum(s[0] for s in g.stats.values())
    asked = sum(s[1] for s in g.stats.values())
    codes = g.practiced_standards()
    standards = (f"<div class='std'>Common Core standards practiced today: "
                 f"{esc(', '.join(codes))}</div>" if codes else "")
    st.markdown(
        f"""<div class="cert">
        <div>📜 Kingdom of Arithmos · Certificate of Heroism</div>
        <h2>{esc(g.name)}</h2>
        <div>🎓 {esc(grade_name(g.grade))}</div>
        <div>returned the stolen numbers and earned the rank of</div>
        <div class="big">🎖️ {esc(g.rank)}</div>
        <div>✨ {g.xp} XP · 💎 {len(g.done)} gems · today: {right} of {asked} first
             tries right · best streak {g.best_streak} · {datetime.date.today():%B %d, %Y}</div>
        {standards}
        <table style="margin:14px auto 0; border-collapse:collapse;">
        <tr><th style='text-align:left'>Skill</th><th>Standard</th><th>Right today</th>
            <th>Accuracy</th><th>Highest level</th></tr>
        {rows}
        </table></div>""",
        unsafe_allow_html=True,
    )
    st.caption("Show this screen to your teacher! (Teachers: Ctrl+P prints it.)")
    st.button("Back to the map 🗺️", type="primary", on_click=g.back_to_map)
    with st.expander("Start over with a brand new hero"):
        st.caption("This hero's gems and XP are erased.")
        sure = st.checkbox("Yes, erase this hero", key="end_sure")
        if st.button("Play again from the beginning 🔁", disabled=not sure):
            st.session_state.pop("end_sure", None)
            end_game()
            st.rerun()


SCREENS = {
    "map": map_screen,
    "region_intro": region_intro,
    "question": question_screen,
    "task": task_screen,
    "game": game_screen,
    "feedback": feedback_screen,
    "region_done": region_done,
    "trial_done": trial_done,
    "story": story_screen,
    "defeat": defeat_screen,
    "victory": victory_screen,
}


def main():
    if "link_grade" not in st.session_state:
        # First run of this visit. A ?grade= with no hero is a teacher's link.
        # Next to a hero, ?grade= is the hero's grade (written by sync_url), and
        # the teacher's grade, if any, is in ?teacher= so it survives a refresh
        # even after a child resumed a hero from another grade. Older addresses
        # marked the teacher's grade with link=1 instead.
        qp = st.query_params
        if not qp.get("hero") or (qp.get("link") and not qp.get("teacher")):
            st.session_state.link_grade = qp.get("grade")
        else:
            st.session_state.link_grade = qp.get("teacher")
    if "game" not in st.session_state and st.query_params.get("hero"):
        # The page was refreshed or bookmarked: bring the hero back from the address.
        name = (st.query_params.get("name") or "Hero").strip()[:20] or "Hero"
        game = start_game(lambda: Game.from_code(name, st.query_params.get("hero")))
        if game is None:
            st.query_params.clear()
        elif game:
            new_game(game, "refresh")
            # Back inside the region, at the same encounter (see Game.resume).
            # A bad or outdated place is dropped: the hero lands on the map.
            if st.query_params.get("at") and not game.resume(st.query_params.get("at")):
                st.query_params.pop("at", None)
    if "game" not in st.session_state:
        title_screen()
        return
    g = st.session_state.game
    track(g)          # what happened on the last click
    sync_url(g)
    sidebar(g)
    hud(g)
    SCREENS[g.phase](g)


main()
