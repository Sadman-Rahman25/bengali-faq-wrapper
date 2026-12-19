"""quiz_app.py -- STEP 11b. The quiz surface. No model, no index.

A SEPARATE APP, NOT A PAGE OR A TAB, and the reason is containment. A
Streamlit `pages/` entry would put a navigation sidebar on the answer page,
and a tab would change main()'s layout -- either way the answer surface
changes to accommodate the quiz. Run this one on its own port instead:

    streamlit run quiz_app.py --server.port 8502

app.py is imported for the stylesheet (ui_theme), the page's pieces
(ui_parts) and the manifest, so the two surfaces cannot drift apart
visually; since Direction B the quiz's own look is in assets/theme.css and
its one-question-at-a-time round in ui_parts.quiz_round. Importing runs
nothing, per
Convention 1. Nothing here calls a provider and nothing loads the index:
the bank is a YAML file, scoring is string comparison, and the citation is
read from the manifest. A run of this costs zero tokens by construction,
not by discipline.
"""

import collections
import json
import random
from pathlib import Path

import streamlit as st

# bnnorm imports nothing local, so -- unlike `app` -- it cannot make a cycle
# and is safe at module scope. answer_key needs canon here; see MAX_SAME_ANSWER.
from bnnorm import canon

# NO MODULE-LEVEL `import app`. app.py imports THIS module to put the quiz
# in a tab, so importing app here at module level would be a cycle. The
# helpers are fetched at CALL time instead, by which point app is already
# in sys.modules whichever way round the two were started.
def _app():
    import app
    return app

# The REVIEWED bank. quiz/bank.yaml is the raw build output; this is what
# survived validation. Only its questions a person has reviewed as they now
# stand are ever shown -- see shippable().
BANK = Path("quiz/bank_validated.yaml")
N_PER_SESSION = 10

# NO MORE THAN TWO QUESTIONS WITH THE SAME CORRECT ANSWER IN ONE SESSION.
#
# A DRAW CONSTRAINT, NOT A BANK CONSTRAINT. The bank is allowed to be
# lopsided -- it is a transcript of the manuals, and the manuals really do
# give the Branch Accountant ten separate duties. What may not happen is one
# SESSION reading as though the quiz were broken, and unconstrained sampling
# does that often: measured over 20,000 draws of ten from the 74-question
# bank, 3.69% held four or more questions with the identical correct answer
# and the worst draw held six. হিসাব কর্মকর্তা answers 10 of the 74 and
# সিডিও 7, so those two alone carry most of it.
MAX_SAME_ANSWER = 2

def answer_key(q):
    """The identity one session may not repeat more than MAX_SAME_ANSWER times.

    canon()'d, not raw. The bank's `correct` values are verbatim corpus
    spans, so a percentage written in Bengali digits and the same percentage
    in ASCII are two spellings of one answer; canon folds digits and strips
    separators, which makes them one key. It also decomposes the nukta
    letters, so two spans differing only in nukta form cannot pass as two
    different answers.

    IT IS THE ANSWER STRING, NOT THE ROLE, AND THAT IS A KNOWN GAP.
    roles.py gives most roles two names -- the Branch Manager is both
    শাখা ব্যবস্থাপক and বিএম, and the same holds for the Area, Regional and
    Divisional Managers and for the field officer (সিডিও in Dabi, পিও in
    Progoti). Keyed on the string, a ten may therefore hold two
    শাখা ব্যবস্থাপক plus two বিএম: four questions a reader sees as four
    Branch Managers. Measured over 20,000 constrained draws, the worst
    same-role count is 4 where the worst same-string count is 2.

    Collapsing the aliases here is one lookup -- resolve the key through a
    map built from roles.ROLES before returning it. It is NOT done by
    default because the two halves of that map are not equally safe. The
    Branch Manager pair is plainly one answer under two spellings, but
    roles.py records সিডিও/পিও as a term that identifies WHICH MANUAL the
    asker works under, so two Dabi questions beside two Progoti questions
    are arguably four distinguishable correct answers rather than one
    repeated four times. Capacity permits either choice: 44 under string
    keying, 37 under role keying, against the 10 a session needs.
    """
    return canon(q["correct"])


def answer_capacity(qs, cap=MAX_SAME_ANSWER):
    """Largest session `cap` can fill from `qs`. -> int

    Exactly sum(min(count, cap)) over the distinct answers: each answer may
    contribute at most `cap` questions and no other constraint couples them,
    so the sum is both an upper bound and, by draw()'s single pass, reachable.
    Below N_PER_SESSION the bank cannot deal a full session. That is a fact
    about the BANK and has to be said out loud rather than absorbed by
    handing back a shorter quiz -- see draw() and render_quiz().
    """
    counts = collections.Counter(answer_key(q) for q in qs)
    return sum(min(n, cap) for n in counts.values())


def draw(qs, n=N_PER_SESSION, cap=MAX_SAME_ANSWER, rng=random):
    """`n` questions, no correct answer used more than `cap` times. -> list

    GREEDY OVER A FULL SHUFFLE, NOT REJECTION SAMPLING, and the difference is
    termination. Re-sampling ten until the ten happen to satisfy the cap has
    no bound on how long it runs, and the bound degrades exactly as the bank
    gets more lopsided -- which is the case this exists for. Walking one
    shuffled pass and taking every question that still fits is O(len(qs)) and
    always returns min(n, answer_capacity(qs)): a pass that runs to the end
    leaves every answer either at `cap` or exhausted, which is
    answer_capacity by definition, and stopping early at `n` can only be
    reached sooner.

    So a short return means the bank cannot do better, never that the draw
    gave up. The caller must SAY so; it is not an internal detail.

    The cost is that sampling is no longer uniform over questions -- a
    question whose answer is over-represented is likelier to arrive after the
    cap is spent and be skipped. That is the constraint working, and it is
    why a figure question, nearly all of which have unique answers, is drawn
    more often than any one role question.
    """
    pool = list(qs)
    rng.shuffle(pool)
    used, out = collections.Counter(), []
    for q in pool:
        if len(out) >= n:
            break
        k = answer_key(q)
        if used[k] < cap:
            used[k] += 1
            out.append(q)
    return out


def shippable(qs, meta, hashes):
    """Only the questions a PERSON has reviewed as they now stand.

    A Claude or automated check does not count, and neither does a review
    of an earlier wording or of an earlier manual text: the bank's
    review_state holds each review with a fingerprint of the question AND
    of the chunk it cites (`hashes`, from the manifest), and a change to
    either voids it. A voided question leaves the quiz until someone
    reviews it again -- it does not stay visible on the strength of a
    review of different text. The rule is quiz_recheck.review_status,
    imported rather than restated, so the quiz and the unread sheet cannot
    disagree about what is reviewed.

    A HELD QUESTION NEVER SHIPS, reviewed or not: `hold` says why (Q-017,
    a misprinted figure in the manual) and stays until someone removes it.
    It is not a review field, so holding and releasing touch no review."""
    from quiz_recheck import review_status
    state = meta.get("review_state") or {}
    return [q for q in qs if not q.get("hold")
            and review_status(q, state, hashes) == "reviewed"]


@st.cache_data(show_spinner=False)
def _load_bank(path, mtime_ns):
    """The parsed file, cached per path and modification time.
    -> (questions, meta), or None when the file does not parse.

    A HAND-EDITED FILE CAN BREAK. A YAML slip in bank_validated.yaml raised
    out of render_quiz and the quiz tab showed a traceback (QA hunt
    2026-11-24, BUG-60); now the tab says the quiz is unavailable."""
    import yaml
    try:
        doc = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return (doc.get("questions") or []), (doc.get("meta") or {})
    except (yaml.YAMLError, UnicodeDecodeError, AttributeError):
        return None


@st.cache_data(show_spinner=False)
def _load_hashes(path, mtime_ns):
    """{chunk_id: content hash} from the manifest, cached per mtime."""
    from quiz_recheck import chunk_hashes
    return chunk_hashes(path)


def bank():
    """-> (reviewed questions, meta). A YAML file; no model, no index.

    KEYED ON THE FILES' MTIMES. The cache once had no key, so an edit to the
    bank -- which voids that question's review -- was not seen until the
    app restarted, and the question stayed in the quiz meanwhile. The
    manifest is keyed the same way: a re-rendered chunk voids its
    question's review too. A missing manifest voids every review -- the
    quiz fails closed rather than trusting reviews it cannot check."""
    from quiz_recheck import MANIFEST
    loaded = _load_bank(str(BANK), BANK.stat().st_mtime_ns) \
        if BANK.exists() else None
    if loaded is None:
        return [], {}
    qs, meta = loaded
    hashes =(_load_hashes(str(MANIFEST), MANIFEST.stat().st_mtime_ns)
              if MANIFEST.exists() else {})
    return shippable(qs, meta, hashes), meta


def bank_size():
    """Questions in the bank file, reviewed or not. -> int"""
    if bank_broken() or not BANK.exists():
        return 0
    return len(_load_bank(str(BANK), BANK.stat().st_mtime_ns)[0])


def bank_broken():
    """True when the bank file is there but does not parse."""
    return BANK.exists() and _load_bank(str(BANK),
                                        BANK.stat().st_mtime_ns) is None


def empty_state(qs):
    """Which empty message the tab needs, given bank()'s reviewed questions.
    -> None (there is a quiz), "quiz_bank_broken", "quiz_awaiting_review"
    or "quiz_no_bank".

    WAITING, NOT MISSING. When the file holds questions and none is
    reviewed as it now stands, "run quiz_build.py" is the wrong advice:
    nothing is missing, the questions are waiting for a person."""
    if qs:
        return None
    if bank_broken():
        return "quiz_bank_broken"
    return "quiz_awaiting_review" if bank_size() else "quiz_no_bank"


def citation(q, lang="bn"):
    """দাবি অপারেশন ম্যানুয়াল ২০২৫ §১.১.২ -- manual label from the manifest,
    clause in the form the manual prints. Neither is typed here. In English
    the FAQ's English title and Western digits: citations follow the
    interface language, as the FAQ's do (faq.view)."""
    if lang == "en":
        from faq import MANUAL_EN
        name, disp = MANUAL_EN.get(q["manual_id"], q["manual_id"]), q.get("clause")
    else:
        _rows, manuals = _app().manifest()
        name = manuals.get(q["manual_id"], q["manual_id"])
        disp = q.get("clause_display") or q.get("clause") or ""
    return f"{name} §{disp}" if disp else name


def english_reviewed(qs, meta):
    """Ids whose English a person has reviewed as it now stands -- the
    Bangla and the cited chunk included (quiz_recheck.review_status). -> set"""
    from quiz_recheck import MANIFEST, review_status
    hashes = (_load_hashes(str(MANIFEST), MANIFEST.stat().st_mtime_ns)
              if MANIFEST.exists() else {})
    state = (meta or {}).get("review_state") or {}
    return {q["id"] for q in qs
            if review_status(q, state, hashes, "en") == "reviewed"}


def view(q, lang, en_ok):
    """What one question shows in interface language `lang`. -> dict

    THE ENGLISH ONLY ONCE A PERSON HAS REVIEWED IT, as in the FAQ: until
    then the reviewed Bangla, and `fell_back` so the page says why. The
    options' VALUES stay the Bangla options -- the picks and the score are
    the same in either language; only the labels change."""
    use_en = lang == "en" and q["id"] in en_ok
    labels = dict(zip(q["options"], q["options_en"])) if use_en else {}
    return {"question": q["question_en"] if use_en else q["question_bn"],
            "explanation": q["explanation_en"] if use_en else q["explanation"],
            "labels": labels, "cls": "en" if use_en else "",
            "fell_back": lang == "en" and not use_en}


def render_quiz(lang=None):
    """SURFACE 3. The quiz, with no page chrome of its own.

    Everything that made this a separate app -- set_page_config, the
    stylesheet, the header, the footer -- belonged to the PAGE, not to the
    quiz. Removing it is the whole merge. The two properties that matter
    are untouched: nothing here calls a provider and nothing loads the
    index, so this still renders with the model unreachable.

    `lang` is the interface language; questions, options, explanations and
    citations are bank data and stay as the bank holds them.
    """
    app = _app()
    esc, t = app.esc, app.t
    lang = lang or app.current_lang()
    # THE HERO, above every state of the quiz (the locked design).
    st.markdown(app.ui_parts.quiz_hero_html(lang), unsafe_allow_html=True)
    qs, meta = bank()
    empty = empty_state(qs)
    if empty == "quiz_awaiting_review":
        st.markdown('<div class="qz-band"><div class="qz-card">'
                    '<div class="qz-num">'
                    f'{esc(t("quiz_awaiting_review", lang))}</div>'
                    '<div class="qz-note">'
                    + esc(t("quiz_awaiting_review_body_dev" if app.DEV
                            else "quiz_awaiting_review_body", lang,
                            total=bank_size()))
                    + '</div></div></div>', unsafe_allow_html=True)
        return
    if empty == "quiz_bank_broken":
        st.markdown('<div class="qz-band"><div class="qz-card">'
                    '<div class="qz-num">'
                    f'{esc(t("quiz_bank_broken", lang))}</div>'
                    '<div class="qz-note">'
                    + (t("quiz_bank_broken_body_dev", lang,
                         path=f"<code>{esc(str(BANK))}</code>",
                         cmd="<code>python quiz_recheck.py</code>")
                       if app.DEV else esc(t("quiz_bank_broken_body", lang)))
                    + '</div></div></div>', unsafe_allow_html=True)
        return
    if empty == "quiz_no_bank":
        st.markdown('<div class="qz-band"><div class="qz-card">'
                    f'<div class="qz-num">{esc(t("quiz_no_bank", lang))}</div>'
                    '<div class="qz-note">'
                    + (t("quiz_no_bank_body", lang,
                         path=f"<code>{esc(str(BANK))}</code>",
                         cmd="<code>python quiz_build.py</code>")
                       if app.DEV else esc(t("quiz_not_ready", lang)))
                    + '</div></div></div>', unsafe_allow_html=True)
        return

    # ONE DRAW PER SESSION. Streamlit re-runs the whole script on every radio
    # click, so sampling at render time would deal a new ten each time an
    # answer is picked. The draw is stored, not the randomness.
    if "quiz_ids" not in st.session_state:
        st.session_state["quiz_ids"] = [q["id"] for q in draw(qs)]
    chosen = [q for qid in st.session_state["quiz_ids"]
              for q in qs if q["id"] == qid]

    # DIRECTION B: ONE QUESTION AT A TIME, an answer shown as soon as it is
    # picked (ui_parts.quiz_round). The draw above, what ships and the score
    # are unchanged; so is the short-draw notice, which the round's side
    # panel carries -- a quiz that quietly serves eight looks like a quiz
    # with two questions missing. NO PHOTO HERE (BRAND.md 6).
    with st.container(key="quiz"):
        # THE ENGLISH ONLY ONCE REVIEWED (quiz-en): the round shows it
        # for these ids and the reviewed Bangla, marked, for the rest.
        en_ok = english_reviewed(chosen, meta) if lang == "en" else set()
        app.ui_parts.quiz_round(chosen, qs, lang, en_ok)

def main():
    """Standalone entry point, kept working: `streamlit run quiz_app.py`.

    The quiz is a TAB in app.py now, but it is still the only surface that
    needs neither provider nor index, which makes it the one to run when
    either is unavailable. Page chrome lives here, not in render_quiz.
    """
    app = _app()
    lang, theme = app.current_lang(), app.current_theme()
    st.set_page_config(page_title=app.t("quiz_page_title", lang),
                       layout="wide", initial_sidebar_state="collapsed")
    app.render_prefs(lang)
    lang, theme = app.current_lang(), app.current_theme()
    # the theme's roles are drawn by render_prefs (app.theme_switch)
    st.markdown(app.ui_theme.static_style(), unsafe_allow_html=True)
    st.markdown(app.ui_parts.top_html(lang), unsafe_allow_html=True)
    render_quiz(lang)


# Convention 1: importing must never write a file or call a provider.
if __name__ == "__main__":
    main()
