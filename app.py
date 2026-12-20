"""app.py -- the Streamlit interface for field officers: the WRAPPER version.

THE WAY AN ANSWER IS FOUND IS THE ONLY DIFFERENCE from the retrieval
version (Sadman-Rahman25/bengali-faq-assistant). There is no vector index:
wrapper.py has a small model read the manual's table of contents, then a
second call read the chosen sections whole and quote them, and the quotes
are checked in code. See CLAUDE.md. Everything else on this page -- the
reviewed FAQ, the answer cache, the product notes, the post-filter, the
quiz, the design -- is unchanged.

WHAT THIS IS FOR. Everything upstream reports to a terminal: a score, a
meta row, a log line. This is the first surface a field officer sees, and a
surface hides things a log does not. The three the demo must not hide:

  1. WHICH MODEL ANSWERED. One provider, one pinned model, named on screen.
  2. WHY AN ABSTENTION HAPPENED. There are THREE ways this system declines
     to answer and they are not interchangeable: the router finding no
     section refuses before the extraction call (it is still called the
     "floor" in the code, as the score floor was), the post-filter discards an answer the model
     did produce, and the model itself refuses under rule 4 after reading
     the clauses. All three look identical on a page that does not say
     which fired -- "the system knows nothing" instead of "the system
     refused to guess", which is the opposite of what was built. The third
     is the one that arrives as ordinary prose with no marker on it; see
     the measurement at the abstention branch in main().
  3. WHETHER A NAMED PRODUCT IS STILL SOLD. The status registry is present
     and EMPTY: 43 rows, 0 statuses. Silence there is indistinguishable
     from "available" unless the emptiness is on the page.

CONFIGURATION IS SET HERE, NOT INHERITED. The measured configuration below
is pinned in this file: the demo's model choice must be visible and must
not move when an evaluation changes GROQ_PREFERENCE.

Run:
  streamlit run app.py
  BFA_DEV=1 streamlit run app.py     # with the developer diagnostics
  BFA_GEMINI_FALLBACK=1 streamlit run app.py   # Gemini answers when Groq
                                               # refuses (off by default)
"""

import html
import functools
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

import generate
import embed
import deploy_data
import faq
import answer_cache
import faqmatch
import forbidden_store
import faqindex
import chat_engine
import engine
import wrapper
from bnnorm import canon
import ui_strings
import ui_parts                       # Direction B: the page's pieces
import ui_theme                       # Direction B: colours, fonts, style


# ------------------------------------------------------------------- brand
# DIRECTION B (2026-11-24): every colour, font and size the page uses is in
# ui_theme.py, bound per theme into assets/theme.css. The theme names live
# there; this file only reads which one a session has chosen.
THEMES = ui_theme.THEMES
DEFAULT_THEME = ui_theme.DEFAULT_THEME

# ------------------------------------------------------- the configuration
# THE MEASURED CONFIGURATION, pinned. Each line is a decision made upstream;
# none of it is read from the environment.
PROVIDER = "groq"
# PINNED, and deliberately NOT generate.GROQ_PREFERENCE[0]. The preference
# order is the evaluation's -- it puts qwen first for a measured reason. The
# demo answers on gpt-oss-120b, which is what was measured end to end, and
# pinning also disables the fallthrough: if it fails, the demo says so
# rather than quietly answering as a different model.
MODEL = "openai/gpt-oss-120b"
# A FIELD OFFICER DOES NOT WAIT MINUTES. Each request to Groq gets this
# long (the Gemini embedder has its own 15 s, embed.GeminiEmbedder); a
# rate limit is waited out only while it fits in the budget, then the page
# says "limit reached" in the interface language (QA hunt 2026-11-24,
# BUG-12, BUG-13). Before, one 429 could keep the spinner up for 12
# minutes and a stalled connection for ever.
EXTERNAL_TIMEOUT_S = 20
# The longest real question in gold, the FAQ and the tests is 89
# characters; a longer paste is a document, embedded and sent in full.
MAX_QUESTION_CHARS = 500
RATE_LIMIT_WAIT_S = 10
# The chat engine sends ~2,500 tokens a call against Groq's 8,000 a minute,
# so a third question within a minute meets the limit; with 10 s it showed
# "Live answers are paused" for a wait of under a minute (2026-12-15: about
# one answer in three waited 45-59 s). It waits up to this instead.
CHAT_RATE_LIMIT_WAIT_S = 60
# ...but the first model waits only this long when a fallback model
# (chat_engine.FALLBACK_MODELS, its own limits) can take the question.
CHAT_FIRST_MODEL_WAIT_S = 20
# THE WRAPPER'S "INDEX" IS A FILE. There is no vector index: wrapper.py reads
# the table of contents and then whole sections, both built offline by
# build_sections.py. This path is what meta rows and the cache key call the
# index; it names the sections file.
INDEX_DIR = wrapper.SECTIONS
POST_FILTER = True
# THE DEVELOPER SWITCH. Off unless BFA_DEV=1. A field officer reads answers,
# not diagnostics: "k=5", "top fused", "meta row", "post-filter", chunk ids,
# token counts, file paths and raw provider errors are operator information
# (BRAND.md 1 and 10.1: jargon-free). With the switch on, every one of them
# is back exactly as before; with it off, the page says the same things in
# plain words, or -- for pure diagnostics -- not at all. Nothing about how
# an answer is produced changes either way.
DEV = os.environ.get("BFA_DEV", "").strip() == "1"
GLOSSARY = False                      # measured, not adopted; see generate.py
# NO SCORE FLOOR. The retrieval version abstained below a fused score; the
# wrapper has no score. Its equivalent is the router returning no section
# (wrapper.plan), and its guarantee is wrapper.check: a quote that is not in
# its section word for word, or a figure in no quote, is never shown.
FLOOR = None

# THE PANEL A FIELD OFFICER READS. The floor, post-filter and embedder-down
# notes are one sentence each, no score, no threshold. The numbers that used
# to be here -- the fused score, the floor, the matched figure -- are
# operator information and are written to the meta row, which is where
# every other diagnostic already lives. A reader who cannot act on "0.4012
# below a floor of 0.4044" is being shown it only because it was easy to
# print. The sentences themselves live in ui_strings (floor_note,
# filter_note, embedder_down), with the rest of the interface text.

# The gold files the post-filter draws its constraints from. The filter can
# only fire on a question it has a record for; see gold_by_text.
GOLD_FILES = ("gold/bootstrap.yaml", "gold/bootstrap_livestock_grow.yaml")
FORBIDDEN_NUMBERS = Path("out/forbidden.json")
EVAL_REPORT = Path("out/eval_report.json")
# Where dedupe.py persists clause_display and the manual labels.
MANIFEST = Path("data/processed/chunk_manifest.json")

# THE CORPUS GUARD OVERRIDE, STATED IN FULL. generate.check_corpus_guard
# refuses to send real manual chunks to a hosted provider because the free
# tier may train on inputs and the data-protection decision is pending.
# This demo overrides it. The reason is written into every meta row, so a
# demo answer can never be mistaken for one produced under the guard.
# WHICH ENGINE ANSWERS.
#   "chat" (the default since 2026-12-14, the project owner's choice): the
#          question straight to Groq with a BRAC Microfinance instruction
#          prompt, no manual text (chat_engine.py). Answers carry a note that
#          they are general, not from the manual.
#   "gemini": the manual (up to 100,000 tokens) and the question in one
#          Gemini Flash call, free tier (engine.py), then the Groq path.
#   "groq": the Groq section-picking path only (wrapper.py).
ENGINE = os.environ.get("BFA_ENGINE", "chat").strip().lower()
ENGINE_CORPUS_REASON = (
    "whole-manual engine: the full Dabi/Progoti/Livestock Grow manual text "
    "is sent to the gemini free tier with every question; on the free tier "
    "Google may use inputs to improve its products. Free tier only, by the "
    "project owner's decision (2026-12-10); BFA_ENGINE=groq turns it off")
DEMO_CORPUS_REASON = (
    "streamlit demo: real Dabi/Progoti manual chunks are sent to the groq "
    "free tier, which may use inputs for training; the data-protection "
    "decision is still pending and this override does not settle it"
)

# THE FALLBACK (2026-11-29), OFF UNLESS BFA_GEMINI_FALLBACK=1. Switched on,
# when Groq refuses for its rate or its day's quota -- or the token ledger
# says today's budget is spent -- the same question goes to Gemini, if a
# GEMINI_API_KEY is set (the embedder's key). Off by default: it sends the
# manual's text to a second free tier, and its one live check timed out.
# Only these models, in this order: the two measured CLEAN on the rule-4
# trap (generate.py's notes: gemini-3.5-flash 3/3, gemini-flash-latest 1/1),
# never the two that leaked figures (gemini-2.5-flash, -3-flash-preview).
# A model the key cannot list is skipped. Cerebras has no backend: its key
# answered 402 payment_required, no free tier (generate.py's notes).
# With no key, or Gemini refusing too, the page says live answers are
# paused and the checked answers still work (limit_reached).
FALLBACK_PROVIDER = "gemini"
FALLBACK_MODELS = ("gemini-3.5-flash", "gemini-flash-latest")
# ITS OWN REQUEST BOUND. At the page's 20s both models ran out of time on a
# real question (504 DEADLINE_EXCEEDED, 2026-11-29): Gemini thinks before it
# answers. 45s is a guess, not a measurement. A timeout ends the fallback:
# a second model would make the officer wait as long again.
FALLBACK_TIMEOUT_S = 45
FALLBACK_CORPUS_REASON = (
    "streamlit demo fallback: when groq is rate-limited, real Dabi/Progoti "
    "manual chunks are sent to the gemini free tier, which may use inputs "
    "for training; the data-protection decision is still pending and this "
    "override does not settle it"
)

OUT = Path("out")
DEMO_RETRIEVED = OUT / "demo_retrieved.jsonl"   # the context of the last query
DEMO_ANSWERS = OUT / "demo_answers.jsonl"
DEMO_META = OUT / "demo_meta.jsonl"
# The three tabs' string keys, in order.
TABS = ("tab_ask", "tab_faq", "tab_quiz")

ASSETS = Path("assets")


# ------------------------------------------------------------------ assets
# THE OFFICIAL VECTORS, UNCHANGED. Extracted as vectors from the official
# BRAC certificate template (the logo and the "Always a way" stitch) and
# the social-media template (the group-meeting illustration), and copied
# into assets/ byte for byte (BRAND.md 2.1, 5). Every path is
# fill="currentColor", so CSS sets the colour per theme. Never edited, never
# redrawn, scaled only uniformly: the viewBox keeps the aspect ratio.
LOGO_SVG = ASSETS / "brac-logo.svg"
STITCH_SVG = ASSETS / "stitch.svg"
ILLUSTRATION_SVG = ASSETS / "mf-illustration.svg"

# THE FAQ PHOTO -- one line to swap. The textile photo still needs its
# signed-consent check (BRAND.md 7); if that cannot be confirmed before a
# deploy, this becomes "assets/faq-poultry.webp". Both are 1200x800, the
# 3:2 the page shows them at, so nothing is cropped.
FAQ_PHOTO = "assets/faq-textile.webp"
# Each photo the FAQ may show, and the ui_strings key of its alt text.
# NAMED, never built from the file name: a string key derived from a path
# is a key nothing checks until the page asks for it.
FAQ_PHOTOS = {"assets/faq-textile.webp": "faq_photo_alt_textile",
              "assets/faq-poultry.webp": "faq_photo_alt_poultry"}


@st.cache_resource(show_spinner=False)
def svg_markup(path):
    """An official SVG's markup, read from disk once per process. -> str"""
    return Path(path).read_text(encoding="utf-8")


_SVG_ROOT_A11Y = re.compile(r'\s(?:role|aria-label)="[^"]*"')


def svg_html(path, cls, label=None):
    """The SVG inline, so currentColor follows the theme. Only the root
    tag changes: a class, and either the label a screen reader reads or,
    for a decorative drawing, aria-hidden. The drawing is untouched."""
    markup = svg_markup(str(path))
    head, rest = markup.split(">", 1)
    head = _SVG_ROOT_A11Y.sub("", head)
    a11y = (f' role="img" aria-label="{esc(label)}"' if label
            else ' aria-hidden="true"')
    return f'{head} class="{cls}" focusable="false"{a11y}>{rest}'


def faq_photo_html(lang):
    """The FAQ photo at its own 3:2, with its credit and its alt text from
    FAQ_PHOTOS. '' when the file is absent -- never a broken-image icon.
    A photo missing from FAQ_PHOTOS raises: tests/test_design.py renders
    the tab with each one, in both languages."""
    import ui_deco
    return ui_deco.framed_photo(FAQ_PHOTO, t(FAQ_PHOTOS[FAQ_PHOTO], lang),
                                t("photo_credit", lang), "tilt-l",
                                img_cls="bfa-faq-photo")


# --------------------------------------------------------------- the parts
# No spinner text of its own: index() is only called inside ask(), which
# already runs under the translated "Searching the manuals" spinner. (The
# old text also named LaBSE, which is no longer the default index.)
@st.cache_resource(show_spinner=False)
def index():
    """The FAQ matcher's embedder, once per process. It embeds the question
    for faq_match and nothing else: there is no index to search."""
    return faqindex.FaqIndex()


@st.cache_data(show_spinner=False)
def gold_by_text():
    """{canon(question text): gold question} across the gold files.

    THE POST-FILTER NEEDS A GOLD RECORD, and a typed question has no id. Its
    constraints -- must_not_contain_literals, forbidden_numbers_from_clause
    -- are per question and cannot be inferred from the text, so a question
    with no record has NOTHING to filter against. That is reported on screen
    rather than rendered as a clean pass: an unarmed filter and a filter
    that found nothing look identical from the outside.

    Variants are indexed too; a field officer is likelier to type one.
    """
    out = {}
    for path in GOLD_FILES:
        for q in generate.load_questions_by_id(path).values():
            for text in [q.get("question_bn")] + list(
                    q.get("question_variants") or []):
                if text:
                    out[canon(text).strip()] = q
    return out


def forbidden_numbers():
    """The post-filter's forbidden figures, raw (out/forbidden.json, local)
    or hashed (out/forbidden.hashed.json, the deploy bundle) -- or None.

    NONE IS NOT {}. An empty dict made the post-filter pass every answer and
    log "filter_fired: false", the same as a filter that checked: on
    Streamlit Cloud, where out/ is not in git, that was every answer (QA
    hunt 2026-11-24, BUG-03). ask() refuses on None. Cached by the files'
    mtimes, so a file that appears or changes is read without a restart."""
    import forbidden_store
    paths = (Path(FORBIDDEN_NUMBERS), Path(forbidden_store.HASHED))
    return _forbidden_numbers(tuple(
        (str(p), p.stat().st_mtime if p.exists() else None) for p in paths))


# The key is the paths and their mtimes. NOT "_stamp": Streamlit leaves a
# parameter whose name starts with "_" out of the cache key, and the first
# result -- "missing" -- would then be served for ever.
@st.cache_data(show_spinner=False)
def _forbidden_numbers(stamp):
    import forbidden_store
    (raw, _m1), (hashed, _m2) = stamp
    return forbidden_store.load(raw=Path(raw), hashed_path=Path(hashed))


# forbidden_numbers was itself the cached function; callers clear it.
forbidden_numbers.clear = _forbidden_numbers.clear


@st.cache_data(show_spinner=False)
def product_names():
    """{product_key: display name} from productmatch. Convention 2: no
    product literal is typed in this file, in a pattern or anywhere else."""
    import productmatch as pm
    return {key: name for key, name, _alias, _pat in pm.NAMED}


@st.cache_data(show_spinner=False)
def manifest(path=MANIFEST):
    """-> ({chunk_id: row}, {manual_id: display name}).

    THE DISPLAY FORMS ARE READ, NEVER DERIVED HERE. dedupe.clause_pair is
    the one parser and the manifest is where its output is persisted; this
    file holds no clause regex and no manual label, so a rename lands in
    one place and reaches the page without anyone editing the page.
    """
    if not Path(path).exists():
        return {}, {}
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return ({r["chunk_id"]: r for r in doc.get("chunks") or []},
            doc.get("manuals") or {})


def cite_display(cite, chunks, lang="bn"):
    """One model-written citation, rendered as the manual prints it -- in
    English, as faq.cite_text writes it, when `lang` is "en". -> str

    The model writes its own CITATIONS line -- "progoti §1.1.2" -- built
    from the corpus tag and the FOLDED clause it was shown. Both are the
    matching forms, and neither is what an officer can look up: the manual
    is titled in Bengali and prints ১.১.২.

    Resolved through the chunks this query actually retrieved, so a
    citation is only re-rendered when it corresponds to something the model
    was really given. Anything else is returned UNCHANGED and therefore
    shows on the page in its raw form -- which is the useful signal, not a
    cosmetic failure: a citation that matches no retrieved chunk is one the
    model made up, and dressing it in a Bengali title would hide that.
    """
    rows, manuals = manifest()
    c = canon(cite)
    for ch in chunks:
        r = rows.get(ch["chunk_id"])
        if not r or not r.get("clause") or not r.get("clause_display"):
            continue
        if r["manual_id"] not in c:
            continue
        # digit-bounded: 1.1.2 must not match inside 1.1.20
        if not re.search(r"(?<!\d)" + re.escape(r["clause"]) + r"(?!\d)", c):
            continue
        if lang == "en":
            return faq.cite_text(f'{r["manual_id"]} §{r["clause"]}', "en")
        return (f'{manuals.get(r["manual_id"], r["manual_id"])} '
                f'§{r["clause_display"]}')
    return cite


def display_answer(text, chunks, lang="bn"):
    """The answer with every raw citation -- "dabi_2025 §2.1.2", "【progoti
    §1.1.2】" -- shown the way the chips show it. -> str

    The chips render the CITATIONS line; the model also writes citations
    inline, and those reached the page as corpus tags. Each is resolved
    through cite_display(), the chips' own renderer. One that matches no
    retrieved chunk still gets the manual's printed title and Bengali
    numerals (faq.cite_text): an answer must never show a corpus tag. In an
    English answer (`lang` "en") both are English (2026-11-29): one
    language per answer. The
    chip keeps the raw form in that case, because the chip is where the
    "this citation matched nothing" signal belongs, not the prose.
    """
    _rows, manuals = manifest()
    if not manuals or not text:
        return text
    ids = "|".join(re.escape(m) for m in sorted(manuals, key=len,
                                                reverse=True))
    cited = re.compile(r"(%s)\s*§\s*([0-9০-৯]+(?:\.[0-9০-৯]+)*"
                       r"(?:\s*\([^)\s]{1,4}\))?)" % ids)
    # The model also writes the tag alone -- "**dabi_2025**" as a heading
    # over its own list (seen 2026-10-26). A tag is never prose; the
    # manual's title replaces it.
    bare = re.compile(r"(?<![\w])(%s)(?![\w])" % ids)

    def show(m):
        raw = f"{m.group(1)} §{m.group(2)}"
        out = cite_display(raw, chunks, lang)
        return out if out != raw else faq.cite_text(raw, lang, manuals)
    text = cited.sub(show, text)
    names = faq.MANUAL_EN if lang == "en" else manuals
    return bare.sub(lambda m: names.get(m.group(1), m.group(1)), text)


@st.cache_data(show_spinner=False)
def stat_cards():
    """[(value, label, note)] -- every number READ, none typed.

    A card whose number cannot be read is not rendered. A dashboard that
    hardcodes a figure is a screenshot with extra steps: it keeps saying
    867 after the corpus changes, and nobody finds out from the page.

    THE LABEL IS A KEY, NOT TEXT. The figures are cached and the language is
    not, so the card carries a ui_strings key and the render translates it;
    the note is a file path, which is the same in both languages, or a
    (key, numbers) pair when it is a sentence.
    """
    cards = []
    rows, manuals = manifest()
    if rows:
        cards.append((f"{len(rows):,}", "stat_chunks", MANIFEST.as_posix()))
    if manuals:
        cards.append((str(len(manuals)), "stat_manuals",
                      f'{MANIFEST.name} ["manuals"]'))
    if EVAL_REPORT.exists():
        try:
            ev = json.loads(EVAL_REPORT.read_text(encoding="utf-8"))
        except ValueError:
            ev = None
        if ev:
            viol = sum(1 for r in ev if r.get("violations"))
            cards.append((f"{viol}/{len(ev)}", "stat_violations",
                          EVAL_REPORT.as_posix()))
            # THE AGGREGATION IS IMPORTED, NOT RESTATED. This card first
            # computed its own rate by filtering on `citation_achievable`
            # and read 6/10 = 60%, where the metric's own rule gives
            # 7/11 = 63.6% -- because a PASS IS PROOF OF ACHIEVABILITY and
            # the restatement dropped demonstrated successes. One number
            # on a dashboard disagreeing with the same number in the
            # report is worse than either being wrong alone. See 4h.
            from gold_eval import citation_accuracy
            hit, scored, _unach = citation_accuracy(ev)
            if scored:
                cards.append((f"{100 * hit / scored:.1f}%",
                              "stat_citation",
                              ("stat_citation_note",
                               {"hit": hit, "scored": scored})))
    return cards


def _mf_manual(c):
    """The chunk's manual, as a human names it. Falls back to the corpus
    tag, visibly, when the manifest has no label for it."""
    rows, manuals = manifest()
    mid = (rows.get(c["chunk_id"]) or {}).get("manual_id") or c["manual_id"]
    return manuals.get(mid) or mid


def _mf_clause(c):
    """The chunk's clause as printed. Falls back to the folded form rather
    than to nothing -- a number in the wrong script still beats silence."""
    r = manifest()[0].get(c["chunk_id"]) or {}
    return r.get("clause_display") or r.get("clause") or c.get("clause") or ""


def cite_match(citations, chunks):
    """Which retrieved chunks each citation names. -> (by_chunk, orphans)

    by_chunk  {chunk_id: [citation, ...]} for every chunk a citation names
    orphans   [citation, ...] naming NO retrieved chunk

    ONE COMPARISON, SHARED WITH THE METRIC. gold_eval.cite_covers is what
    cite_ok uses to decide whether a citation matched, and it is what this
    uses to decide whether to badge a chunk. A second matcher here would
    drift from the score, and the drift would be invisible in the worst
    way: the page would show CITED on a chunk the metric counted as a miss,
    which is a page confidently disagreeing with the number in the report.

    ORPHANS ARE THE POINT. A citation matching nothing retrieved is either
    fabricated or scoped to a manual the query never searched, and it is
    the one thing this view can surface that no score on its own will --
    metric-side it is just "citation wrong", with no way to see that the
    clause was never in the context. Surfaced above the list, not hidden in
    it, because an absent row is not something a reader notices.

    SEVERAL CHUNKS PER CITATION IS NORMAL HERE, not an ambiguity to resolve.
    516 of 867 chunks are byte-identical across the two manuals and the same
    clause number is often carried by several retrieved chunks -- §1.1.2
    alone can return three. Every chunk a citation legitimately names is
    badged; picking one would assert a precision the citation does not have.
    """
    from gold_eval import cite_covers
    by_chunk, orphans = {}, []
    for cite in citations or []:
        hit = False
        for ch in chunks:
            if not ch.get("clause"):
                continue
            # The chunk's own citation, in the form the model was shown.
            own = f'{ch["manual_id"]} §{ch["clause"]}'
            # cite_ok's test: the same manual, this clause or a sub-clause.
            # A bare manual id badges nothing and is an orphan (BUG-09).
            if cite_covers(own, cite):
                by_chunk.setdefault(ch["chunk_id"], []).append(cite)
                hit = True
        if not hit:
            orphans.append(cite)
    return by_chunk, orphans


# A PROVIDER'S RATE LIMIT, in the words each one uses. Groq's survives in
# generate's "every model failed; tried [... 'status': 429 ...]" (the SDK's
# own text: "Error code: 429 ... rate_limit_exceeded"); Gemini's in the
# EmbeddingUnavailable text ("429 RESOURCE_EXHAUSTED"). Never a bare 429:
# an error's detail can carry token counts, and "1,429" is not a limit.
_RATE_LIMIT = re.compile(r"RESOURCE_EXHAUSTED|rate[ _-]?limit|'status': 429"
                         r"|code: 429|too many requests", re.I)


def rate_limited(exc):
    """-> bool: did the provider refuse for its rate limit or quota?"""
    return bool(_RATE_LIMIT.search(str(exc)))


def _is_memory_exhaustion(exc):
    """Is this the machine running out of room, rather than a real fault?

    TWO DIFFERENT EXCEPTIONS, and catching only the obvious one is not
    enough. Measured on this machine, 19 Sep 2026, loading the same model
    under the same conditions:

      MemoryError                              the allocator gave up
      OSError 1455, "The paging file is too    the COMMIT ceiling was hit,
      small for this operation to complete"    in safetensors' mmap

    The second is the one that actually fired during the live incident, and
    it is an OSError -- so a handler written for MemoryError alone still
    renders a traceback for the failure most likely to happen here. §4f
    records why: the binding limit on this machine is commit charge, not
    physical RAM, and Windows reports a commit failure as 1455.

    NARROW ON PURPOSE. FileNotFoundError is an OSError too, and a missing
    or moved index must NOT be reported as "out of memory" -- that would
    send someone to close applications over a broken path. Anything that is
    not recognisably the commit ceiling is re-raised.
    """
    if isinstance(exc, MemoryError):
        return True
    return (isinstance(exc, OSError)
            and (getattr(exc, "winerror", None) == 1455
                 or "paging file is too small" in str(exc).lower()))


def _is_abstention(text):
    """Did the MODEL refuse, in its own words? -> bool

    gold_eval's detector, not a second one. The page and metric 3 must
    agree about what counts as an abstention: a page that called something
    a refusal while the score counted it as an answer would be worse than
    silent, because it would look authoritative.
    """
    from gold_eval import is_abstention
    return is_abstention(text or "")


def model_refused(answer, meta):
    """Is this answer a refusal the MODEL wrote, from clauses it read? -> bool

    Only then is "the clauses were read, and they do not give an answer"
    true. A fixed sentence is not that, though the detector matches it: the
    registry's NO_SUCH_NAME_BN for an unknown product (rule 6), every
    withheld answer (rule 4, no model call at all), a current-rule sentence
    (rule 2) -- the note sat under each of them (BUG-06 follow-up). So: the
    model was called, its own text survived the registry (answer_kept), the
    floor and the post-filter did not substitute theirs, and no suspended
    product is named -- "open the clauses and judge for yourself" must not
    send an officer to a withdrawn product's terms.
    """
    return (bool(meta.get("model")) and meta.get("answer_kept", True)
            and not meta.get("floor_fired") and not meta.get("filter_fired")
            and not meta.get("suspended")
            and _is_abstention(answer))


def esc(s):
    return html.escape(s or "")


def _ts():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def ask(question):
    """Reviewed FAQ first; else retrieve, guard, budget-check, generate,
    post-filter. -> render dict.

    Calls retrieve and generate as a run does. The only thing added is that
    every branch it can take is reported back, so nothing that changed the
    answer is invisible on the page.

    A question an approved FAQ answer answers (faqmatch.py) gets that answer
    and never reaches the model, so the registry's refusal rules in
    generate.py are not consulted for it. The reviewed text is what a
    person approved against the manuals and the registry's statuses, and
    an edit to it voids that approval (faq.py).
    """
    qid = "D-" + _ts()

    # NEVER UNPROTECTED. Without the forbidden figures the post-filter -- the
    # guarantee that a clause figure the model must not quote never reaches
    # the page -- would pass everything and say nothing. Checked before the
    # embedder or the model is called, so a broken deployment costs no quota
    # and is seen on the first question (QA hunt 2026-11-24, BUG-03).
    import forbidden_store
    fb = forbidden_numbers()
    gold = gold_by_text().get(canon(question).strip())
    # No data, or hashes the key cannot open: the same refusal.
    why = forbidden_store.problem(fb)
    unarmed = forbidden_store.armed_but_missing(gold, fb) if not why else []
    if why or unarmed:
        why = why or "the forbidden-figure data lacks clause(s) %s" % unarmed
        meta = {"id": qid, "run_id": qid, "source": "demo",
                "question_bn": question, "answered": False,
                "infrastructure_failure": "forbidden_figures_missing",
                "failure_detail": why, "provider": None, "model": None,
                "pinned_model": MODEL, "index_dir": str(INDEX_DIR)}
        OUT.mkdir(parents=True, exist_ok=True)
        with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
        return {"id": qid, "chunks": [], "unprotected": True, "error": why,
                "meta": meta}

    # ONE EMBEDDING, FOR THE REVIEWED FAQ ONLY. The answer itself needs no
    # embedding (there is no index); the question is embedded so faq_match can
    # compare it with the approved FAQ questions' vectors. If the embedder is
    # down, or its key is missing, the match is skipped and the question goes
    # on to be answered: a missed match costs a model answer, never the answer.
    ix = index()
    try:
        qv = ix.query_vector(question)
        hit, match_why = faq_match(question, qv, ix)
    except (embed.EmbeddingUnavailable, generate.MissingKey) as exc:
        hit, match_why = None, {"faq_skipped": "embedding the question: "
                                + str(exc).splitlines()[0][:160]}
    if hit:
        return reviewed_answer(qid, question, hit)
    # THE ANSWER CACHE (answer_cache.py), after the reviewed FAQ -- an
    # approved answer always wins -- and before any model call
    cached = answer_cache.get(question, current_lang(), _cache_version())
    if cached is not None:
        return reused_answer(qid, question, cached)

    lang = faqmatch.answer_lang(question, current_lang())
    row = {"question_id": qid, "question_bn": question, "chunks": [],
           "answer_lang": lang}

    # THE CHAT ENGINE (chat_engine.py): the question alone, to Groq, with a
    # BRAC Microfinance prompt. Its own daily bucket is checked first.
    if ENGINE == "chat":
        need = int((len(chat_engine.SYSTEM) + len(question) + 600
                    + chat_engine.EXCERPT_CHARS)
                   / generate.CHARS_PER_TOKEN) + chat_engine.MAX_TOKENS
        # MODEL first, then each fallback with its own Groq limits
        # (chat_engine.FALLBACK_MODELS). A model whose day is used up or
        # that stays rate-limited is passed over; "paused" only when none can
        # answer. The first model waits less, since another can take over.
        models = (chat_engine.MODEL,) + tuple(
            m for m in chat_engine.FALLBACK_MODELS if m != chat_engine.MODEL)
        limits = []
        for i, model in enumerate(models):
            last = i == len(models) - 1
            ok, budget_msg = wrapper.budget(chat_engine.PROVIDER, model, need)
            if not ok:
                limits.append(budget_msg)
                continue
            generate.configure(
                chat_engine.PROVIDER, model, timeout_s=EXTERNAL_TIMEOUT_S,
                wait_budget_s=(CHAT_RATE_LIMIT_WAIT_S if last
                               else CHAT_FIRST_MODEL_WAIT_S))
            try:
                answer, meta = chat_engine.answer(question, lang, qid)
            except generate.MissingKey as exc:
                return {"id": qid, "chunks": [],
                        "error": str(exc).splitlines()[0]}
            except generate.ProviderError as e:
                if not rate_limited(e):
                    return {"id": qid, "chunks": [], "error": str(e)}
                limits.append(f"{model}: {e}")
                continue
            if i:
                meta["fallback_from"] = list(models[:i])
            chunks = meta.pop("quote_chunks", [])
            return _finish(qid, question, answer, meta, chunks,
                           {"result": f"{meta.get('n_chunks', 0)} manual "
                                      f"passages sent (chat engine)"},
                           match_why, gold, fb,
                           f"chat engine ({chat_engine.PROVIDER}:{model})")
        why = "\n".join(limits)
        return {"id": qid, "chunks": [], "error": why, "budget": why,
                "limit": True}

    # THE SIMPLE ENGINE FIRST (engine.py): the whole manual and the question
    # in one Gemini call. Anything it cannot do -- a refusal for its limits,
    # a timeout, no key -- goes on to the Groq path below, unchanged.
    engine_why = ""
    if ENGINE == "gemini":
        try:
            _write_context(row)
            eguard = generate.check_corpus_guard(
                DEMO_RETRIEVED, engine.PROVIDER, ENGINE_CORPUS_REASON)
            answer, meta = engine.answer_with_models(
                question, lang, qid, wait_budget_s=RATE_LIMIT_WAIT_S)
            meta["engine_guard"] = eguard
            chunks = meta.pop("quote_chunks", [])
            return _finish(qid, question, answer, meta, chunks, eguard,
                           match_why, gold, fb,
                           "gemini whole-manual engine (%s)"
                           % meta.get("model"))
        except generate.ProviderError as e:        # MissingKey included
            engine_why = str(e).splitlines()[0][:300]

    generate.configure(PROVIDER, MODEL, timeout_s=EXTERNAL_TIMEOUT_S,
                       wait_budget_s=RATE_LIMIT_WAIT_S)

    # STEP A, THE ROUTER (wrapper.plan): the table of contents and the
    # question go to the small model, which names the sections to read. Its
    # own daily bucket is checked first, as the answer's is below.
    corpus = wrapper.load()
    need_a, _ = wrapper.estimate_tokens(question, [], corpus)
    ok, budget_msg = wrapper.budget(PROVIDER, wrapper.ROUTER_MODEL, need_a)
    plan = None
    if ok:
        try:
            plan = wrapper.plan(question, lang,
                                hints=wrapper.products_named(question),
                                corpus=corpus)
        except generate.MissingKey as exc:
            # A KEY NOT CONFIGURED: a deployment fault, not the reader's. The
            # officer gets the plain error card; with BFA_DEV=1 the reason
            # names the variable (never a value).
            return {"id": qid, "chunks": [], "error": str(exc).splitlines()[0]}
        except generate.ProviderError as e:
            if not rate_limited(e):
                return {"id": qid, "chunks": [], "error": str(e)}
            budget_msg, ok = str(e), False
    guard, answer, meta = None, None, {}
    if plan is not None:
        row.update(chunks=plan.chunks, sections=plan.sections,
                   reserve=plan.reserve)
        # The context of this query, written before anything is sent. It is
        # also what the corpus guard is asked about: the guard decides from
        # the file, so the demo goes through the same door a run does rather
        # than asserting its own answer to the question the guard asks.
        _write_context(row)
        try:
            guard = generate.check_corpus_guard(
                DEMO_RETRIEVED, PROVIDER, DEMO_CORPUS_REASON)
        except generate.ProviderError as e:
            return {"id": qid, "chunks": [], "error": str(e)}

        # THE TPD LEDGER. Groq's free tier is 200,000 tokens per day per
        # model and the response headers do not carry it, so the ceiling
        # otherwise arrives as a refusal part-way through. Checked before
        # the call: a demo that dies on a provider error looks like a broken
        # demo. A question the router found no section for makes no second
        # call, so it is not asked for budget it will not spend.
        if plan.chunks:
            _, need_b = wrapper.estimate_tokens(question, plan.sections,
                                                corpus)
            ok, budget_msg = wrapper.budget(PROVIDER, MODEL, need_b)
        else:
            budget_msg = ("no extraction call: the router found no section, "
                          "so nothing more counts against today's budget")
        if ok:
            try:
                answer, meta = wrapper.answer_one(row, corpus=corpus)
                meta.update(plan.meta)
            except generate.ProviderError as e:
                if not rate_limited(e):
                    return {"id": qid, "chunks": [], "error": str(e)}
                budget_msg = str(e)
    if answer is None:
        # Groq refused for its rate or its quota: the fallback, or the page
        # says live answers are paused (limit_reached)
        answer, meta = fallback_answer(row, budget_msg)
        if answer is None:
            return {"id": qid, "chunks": [], "error": budget_msg,
                    "budget": budget_msg, "limit": True,
                    "fallback_tried": meta}
        guard = meta.pop("fallback_guard")
    # What the page lists under the answer: the passages quoted, each with
    # its manual, clause and heading -- not the whole context.
    chunks = meta.pop("quote_chunks", [])

    if engine_why:
        meta["engine_fallback"] = engine_why
    return _finish(qid, question, answer, meta, chunks, guard, match_why,
                   gold, fb, budget_msg)


def _finish(qid, question, answer, meta, chunks, guard, match_why, gold, fb,
            budget_msg=""):
    """What every model answer goes through, whichever engine gave it: the
    post-filter and forbidden figures, the logs, the answer cache."""
    if POST_FILTER and gold is not None:
        answer, fmeta = generate.post_filter(answer, gold, fb)
        meta.update(fmeta)
    else:
        meta.update({"filter_fired": False, "filter_hits": [],
                     "filter_skipped": ("post-filter off" if not POST_FILTER
                                        else "question not in gold file")})
    meta["corpus_guard"] = guard
    meta["pinned_model"] = meta.get("model") if meta.get("engine") else MODEL
    meta["run_id"] = qid
    meta["glossary"] = GLOSSARY
    # Demo-only additions to the run's meta shape. A demo row must be
    # findable, and must never be mistaken for an evaluation row.
    meta["source"] = "demo"
    meta["question_bn"] = question
    meta["index_dir"] = str(INDEX_DIR)
    meta["tpd_note"] = budget_msg
    # the closest FAQ and why it was not shown: the evidence for moving
    # faqmatch.THRESHOLD, collected from real questions
    meta["faq_match"] = match_why

    for path, rec in ((DEMO_ANSWERS, answer), (DEMO_META, meta)):
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    result = {"id": qid, "answer": answer, "meta": meta, "chunks": chunks,
              "guard": guard, "budget": budget_msg,
              "gold_id": (gold or {}).get("id")}
    answer_cache.put(question, current_lang(), _cache_version(), result)
    return result


_TIMED_OUT = re.compile(r"DEADLINE_EXCEEDED|'status': 504|timed? ?out", re.I)


def _cache_version():
    """What an answer depends on besides the question, as one hash: the
    prompts, the models, the sections and table of contents, the registry's
    tables, the forbidden figures. A change to any voids every cached answer (answer_cache.get),
    so a figure forbidden today is never served from last week. -> str"""
    import hashlib
    import forbidden_store
    h = hashlib.sha256()
    for part in (wrapper.SYSTEM, wrapper.ROUTER_SYSTEM, MODEL,
                 wrapper.ROUTER_MODEL, ENGINE, engine.SYSTEM,
                 chat_engine.SYSTEM, chat_engine.PROVIDER, chat_engine.MODEL,
                 f"{chat_engine.EXCERPT_CHUNKS}:{chat_engine.EXCERPT_CHARS}",
                 ",".join(engine.MODELS), str(engine.ALLOW_LITE)):
        h.update(part.encode("utf-8") + b"\x1f")
    for f in (sorted(Path("data/registry").glob("*.csv"))
              + [wrapper.SECTIONS, wrapper.TOC, Path(FORBIDDEN_NUMBERS),
                 Path(forbidden_store.HASHED)]):
        h.update((f.read_bytes() if f.exists() else b"-") + b"\x1f")
    return h.hexdigest()[:16]


def _write_context(row):
    """The context of this query, for the corpus guard to decide from (it
    reads the file, not the caller's word) and for the operator to find."""
    OUT.mkdir(parents=True, exist_ok=True)
    keep = {k: row.get(k) for k in ("question_id", "question_bn", "chunks",
                                    "answer_lang")}
    DEMO_RETRIEVED.write_text(json.dumps(keep, ensure_ascii=False) + "\n",
                              encoding="utf-8")


def fallback_answer(row, why):
    """The question to FALLBACK_PROVIDER, its models in order, after Groq
    refused for its rate or quota. -> (answer, meta), or (None, [what was
    tried]) when there is no key or every model refused too. Never raises:
    the caller shows the plain "live answers are paused" card. Off unless
    BFA_GEMINI_FALLBACK=1, read here rather than at import, as each call
    finds it.

    If Groq refused the ROUTER, the row has no sections yet: the router runs
    on Gemini first, and the corpus guard is asked about the sections it
    chose before any of them is sent."""
    if os.environ.get("BFA_GEMINI_FALLBACK", "").strip() != "1":
        return None, ["fallback off (BFA_GEMINI_FALLBACK is not 1)"]
    try:
        generate.load_key(FALLBACK_PROVIDER)
    except generate.ProviderError:          # MissingKey: no fallback here
        return None, ["no %s key" % FALLBACK_PROVIDER]
    tried = []
    for model in FALLBACK_MODELS:
        generate.configure(FALLBACK_PROVIDER, model,
                           timeout_s=FALLBACK_TIMEOUT_S,
                           wait_budget_s=RATE_LIMIT_WAIT_S)
        try:
            r = row
            if not r.get("sections"):
                p = wrapper.plan(row["question_bn"], row.get("answer_lang"),
                                 hints=wrapper.products_named(
                                     row["question_bn"]))
                r = dict(row, chunks=p.chunks, sections=p.sections,
                         reserve=p.reserve)
                _write_context(r)
            guard = generate.check_corpus_guard(
                DEMO_RETRIEVED, FALLBACK_PROVIDER, FALLBACK_CORPUS_REASON)
            answer, meta = wrapper.answer_one(r)
        except generate.ProviderError as e:
            tried.append(f"{model}: {str(e)[:160]}")
            if _TIMED_OUT.search(str(e)):
                break
            continue
        meta["fallback"] = {"from": f"{PROVIDER}:{MODEL}",
                            "to": f"{FALLBACK_PROVIDER}:{model}",
                            "why": (why or "")[:200], "tried": tried}
        meta["fallback_guard"] = guard
        return answer, meta
    return None, tried


def crashed(question, exc):
    """The render dict for an exception ask() raised, and its meta row.
    Not an abstention and not an answer: answered=False, with the failure
    named, like the other infrastructure rows."""
    qid = "D-" + _ts()
    detail = "%s: %s" % (type(exc).__name__, str(exc)[:200])
    meta = {"id": qid, "run_id": qid, "source": "demo",
            "question_bn": question, "answered": False,
            "infrastructure_failure": "exception",
            "failure_detail": detail, "pinned_model": MODEL,
            "index_dir": str(INDEX_DIR)}
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
    except OSError:
        pass                    # the card matters more than the log row
    return {"id": qid, "chunks": [], "error": detail, "meta": meta}


def faq_match(question, qv, ix):
    """REVIEWED ANSWERS FIRST. The approved FAQ answer this question asks
    for, or None. -> (hit or None, why)

    faqmatch decides; this only supplies the FAQ as it stands on disk and
    keeps a failure here from costing the officer an answer. The FAQ
    questions' vectors are cached by content (out/faq_match/), so this
    embeds nothing on a warm cache; on a cold one -- a fresh clone, or a
    question just re-worded by a reviewer -- it embeds them once. If that
    fails, the question goes to retrieval as it did before this existed:
    a missed match costs a generated answer, never the answer.

    Only an index built with faqmatch.MODEL can match: a vector from any
    other embedder is not comparable with the FAQ's."""
    if ix.cfg.get("model") != faqmatch.MODEL:
        return None, {"faq_skipped": f"index embedder {ix.cfg.get('model')} "
                                     f"is not {faqmatch.MODEL}"}
    p = faq.PATH
    rows = faq_rows(str(p), p.stat().st_mtime if p.exists() else 0)
    try:
        hit, why = faqmatch.match(question, qv, ix.model, rows)
    except embed.EmbeddingUnavailable as exc:
        return None, {"faq_skipped": "embedding the FAQ questions: "
                                     + str(exc)[:160]}
    except Exception as exc:                             # noqa: BLE001
        # ANY failure here costs a match, never the answer: the docstring's
        # promise, which a corrupt or half-written vector cache used to break
        # with a traceback on every question (BUG-14).
        return None, {"faq_skipped": "%s: %s" % (type(exc).__name__,
                                                 str(exc)[:160])}
    if hit:
        # The officer's language, and the answer as approved in it --
        # faq.view falls back to the reviewed Bengali, and says so, when
        # the English is not approved.
        row = next(r for r in faq.shown(rows) if r["id"] == hit["id"])  # BUG-19
        hit["row"] = row
        hit["view"] = faq.view(row, faqmatch.answer_lang(question,
                                                         current_lang()),
                               manifest()[1])
    return hit, why


def reviewed_answer(qid, question, hit):
    """The render dict for a question the reviewed FAQ answers. No
    retrieval and no provider call, so no tokens; the meta row says which
    FAQ answered it and at what similarity, so a wrong match can be traced
    and the threshold moved on evidence."""
    meta = {"id": qid, "run_id": qid, "source": "demo",
            "question_bn": question, "answered": True,
            "answer_source": "reviewed FAQ", "faq_id": hit["id"],
            "faq_score": hit["score"], "faq_matched_lang": hit["lang"],
            "faq_answer_lang": hit["view"]["lang_used"],
            "faq_threshold": faqmatch.THRESHOLD,
            "provider": None, "model": None, "pinned_model": MODEL,
            "floor_fired": False, "filter_fired": False, "filter_hits": [],
            "top_fused": None, "n_chunks": 0,
            "prompt_tokens": None, "output_tokens": None}
    OUT.mkdir(parents=True, exist_ok=True)
    with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
    return {"id": qid, "faq": hit, "chunks": [], "meta": meta}


def reused_answer(qid, question, cached):
    """A saved model answer given again (answer_cache.py). The page shows it
    exactly as it was first given; only the developer log says it was
    reused, and which answer it reuses -- no tokens, no model call."""
    meta = {"id": qid, "run_id": qid, "source": "demo",
            "question_bn": question, "answered": True,
            "answer_source": "answer cache", "reused_from": cached.get("id"),
            "cached_at": datetime.fromtimestamp(
                cached["cached"], timezone.utc).isoformat(timespec="seconds"),
            "lang": current_lang(), "provider": None, "model": None,
            "pinned_model": MODEL, "prompt_tokens": None,
            "output_tokens": None}
    OUT.mkdir(parents=True, exist_ok=True)
    with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
    return dict(cached, id=qid)


def open_in_faq(fid, lang):
    """The reviewed answer's link: switch to the FAQ tab with that answer
    open. A button callback, so both are set before the rerun draws the
    tabs."""
    st.session_state["tabs"] = t("tab_faq", lang)
    st.session_state["faq_open"] = fid
    st.session_state["faq_q"] = ""      # a search must not hide it


def product_rows(question):
    """(rows, populated, total) for the products THE QUESTION names.

    Read from data/registry/products.csv AT QUERY TIME, never from a chunk --
    a chunk records what the manual said, not whether the product is still
    sold. Each row is (name_bn, status), status "" when unknown.

    THE REGISTRY, NOT THE CATALOGUE. This panel used to read
    products_catalogue.csv, whose status column is empty (0 of 43), so it
    said "unknown" for every product while generate.py -- which applies the
    registry's rules -- was already leading the answer with the registry's
    status sentence. The page and the answer disagreed about the same
    product. Both now read the same file, through registry.py.

    THE REGISTRY IS THE FIELD TEAM'S SHEET, so a status from it is shown as
    a status. The old "unverified" qualifier existed because the catalogue
    recorded no one who had checked; the registry is the check.

    QUESTION-NAMED ONLY. If the question names no product there is no panel:
    a status the officer did not ask for is noise, and noise in the
    disclosure is how a real disclosure stops being read. A product
    productmatch recognises but the registry does not list gets a row saying
    so -- silence there would read as "available".
    """
    import registry
    reg = registry.load()
    # registry.products_named puts suspended first, so the row that changes
    # what an officer may offer is the one read first.
    hits = {p["product_id"]: p for p in reg.products_named(question)}
    # A PRODUCT WITH A STATUS NOTE has no row: its note, in the amber box
    # above the answer, is the one place its status is said.
    noted = {k for k, p in hits.items()
             if (p.get("status_note_bn") or "").strip()}
    keys = [k for k in list(hits) + [k for k in wrapper.products_named(question)
                                     if k not in hits] if k not in noted]
    if not keys:
        return [], 0, 0
    by_id = {p["product_id"]: p for p in reg.products}
    names = product_names()
    rows = []
    for k in keys:
        p = hits.get(k) or by_id.get(k)
        rows.append((p["name_bn"], (p.get("status") or "").strip()) if p
                    else (names.get(k, k), ""))
    populated = sum(1 for p in reg.products if (p.get("status") or "").strip())
    return rows, populated, len(reg.products)


# STATUS BY MEANING (BRAND.md 3.2), keyed by the registry's OWN values --
# data/registry/README.md: active · suspended · pilot. active is the teal
# pair and suspended the risk pair. pilot has no colour in the brief's list
# (its magenta highlight is for an UPDATED RULE, which is a different
# table), so it is neutral; no product is in pilot today. A value outside
# this list is shown as written, neutral, never coloured as if understood.
STATUS_CLASS = {"active": "ok", "suspended": "risk", "pilot": "neutral"}


def status_badge(raw, lang):
    """One registry status, as a badge in the colour of what it means. -> html"""
    if not raw:
        return (f'<span class="bfa-badge neutral">'
                f'{esc(t("status_unknown", lang))}</span>')
    key = raw.lower()
    label = (t(f"status_{key}", lang) if f"status_{key}" in ui_strings.STRINGS
             else raw)
    return (f'<span class="bfa-badge {STATUS_CLASS.get(key, "neutral")}">'
            f'{esc(label)}</span>')


# -------------------------------------------------------------- the render
def current_lang():
    """The interface language for this session. The segmented control owns
    the value (key "lang"); this only reads it."""
    v = st.session_state.get("lang")
    return v if v in ui_strings.LANGS else ui_strings.DEFAULT_LANG


def current_theme():
    v = st.session_state.get("theme")
    return v if v in THEMES else DEFAULT_THEME


def programme_names():
    """{dabi, progoti} for the strings that name them. Read from productmatch,
    never typed here (Convention 2)."""
    import productmatch as pm
    return {k: pm.PROGRAMME_NAMES[k][0] for k in ("dabi", "progoti")}


def t(key, lang, **kw):
    """ui_strings.t, with the programme names always available to fill."""
    return ui_strings.t(key, lang, **{**programme_names(), **kw})


def n(value, lang):
    """A number already formatted as text, in the interface's numerals."""
    return ui_strings.num(value) if lang == "bn" else str(value)


def keep_choice(key, default, options):
    """Before a choice widget with TRANSLATED labels is drawn: hand it its
    stored choice again, in this run's language. -> the widget's key

    STREAMLIT STORES A CHOICE BY ITS LABEL. In 1.64 radio, selectbox and
    segmented_control all serialise the formatted option, not the option:
    "Ask your own", not "own". A language switch changes every label, so
    the stored one matched nothing -- the radio showed no selection and the
    value fell back to its default, putting an officer who had chosen "Ask
    your own" back on the samples. Stable option keys alone cannot fix it.

    So the choice lives under `key`, as the option's own stable key; the
    widget lives under `key + "_w"`, is given that choice on every run (and
    so shows it in the current language), and hands a change back through
    choice_changed. Never pass the widget a default as well: Streamlit
    warns when both are set. A stored choice that is no longer an option
    (the sample list changed) goes back to the default."""
    if st.session_state.get(key, default) not in options:
        st.session_state[key] = default
    st.session_state.setdefault(key, default)
    wkey = key + "_w"
    st.session_state[wkey] = st.session_state[key]
    return wkey


def choice_changed(key):
    """on_change for a keep_choice widget: the new choice is stored."""
    st.session_state[key] = st.session_state[key + "_w"]


def render_prefs(lang):
    """The language and display switches, at the right end of the tab row
    (below 640px, on their own row above it). Not in the header: there the
    stitch's right end ran into them.

    REMEMBERED FOR THE SESSION, in session_state, and NOT in the URL.
    Streamlit's bind="query-params" was tried and rejected on measurement:
    it writes the option's DISPLAYED label to the URL, and the display
    switch's label is translated -- so after a language switch the URL's
    ?theme=Dark no longer names an option, and Streamlit silently drops it.
    A reload starts a new Streamlit session anyway, so session_state is
    exactly "for the session".

    THE LANGUAGE SWITCH reads BN / EN on the English page and বং / ইং on
    the Bangla one (2026-12-09). Those labels change with the language, so
    it is a keep_choice widget: the choice is "lang", the widget "lang_w".
    Bangla first (the mockup). required=True, because a segmented control
    otherwise deselects on a second click and leaves the page with no
    language at all.

    THE THEME is one round button that switches to the other theme. The
    choice is stored as its key ("light", "dark") in st.session_state
    ["theme"], never as a label, so a language switch cannot lose it (the
    stored-label defect keep_choice exists for). The button is keyed by
    what it does (theme_to_dark, theme_to_light): theme.css draws the moon
    or the sun by that key, and its translated name is its only text.

    THE THEME BUTTON IS A FRAGMENT (theme_switch, 2026-12-09); the language
    switch is not, because a language change needs the whole page."""
    st.session_state.setdefault("lang", ui_strings.DEFAULT_LANG)
    with st.container(key="prefs", horizontal=True,
                      horizontal_alignment="right", gap="small"):
        # keep_choice: the labels are translated (BN/EN, বং/ইং), and
        # Streamlit stores a choice by its label, so the choice lives in
        # "lang" as its key and the widget is "lang_w".
        st.segmented_control(
            t("lang_label", lang), ("bn", "en"),
            format_func=lambda v: t(f"lang_{v}", lang),
            required=True,
            key=keep_choice("lang", ui_strings.DEFAULT_LANG, ("bn", "en")),
            on_change=choice_changed, args=("lang",),
            label_visibility="collapsed")
        theme_switch(lang)


@st.fragment
def theme_switch(lang):
    """The theme button and the theme's colour roles: a FRAGMENT, so a
    theme click reruns only this (2026-12-09). Nothing else on the page
    depends on the theme in Python -- every colour is a CSS role -- so the
    whole-page rerun a click used to cost (the tabs, 48 FAQ answers, the
    quiz) bought nothing but lag. Inside the switches' row; theme.css keeps
    the fragment's own block the size of the button."""
    to = "dark" if current_theme() == "light" else "light"
    st.button(t(f"theme_to_{to}", lang), key=f"theme_to_{to}",
              on_click=_set_theme, args=(to,))
    # The roles, drawn here so that the fragment that flips the theme also
    # redraws the colours (ui_theme.theme_style). Their own container,
    # hidden: a <style> applies wherever it sits.
    with st.container(key="theme_roles"):
        st.markdown(ui_theme.theme_style(current_theme(), lang,
                                         ui_parts.view()),
                    unsafe_allow_html=True)


def _set_theme(theme):
    st.session_state["theme"] = theme


# The provider keys, by the names generate.load_key reads, and the key of
# the forbidden-figure hashes (forbidden_store.secret reads it the same way).
SECRET_KEYS = (generate.KEY_ENV["groq"], generate.KEY_ENV["gemini"],
               forbidden_store.KEY_ENV)


def load_secrets():
    """The keys from st.secrets -- Streamlit Cloud's Secrets box, or a local
    .streamlit/secrets.toml -- and from the environment (.env) where a key
    is not there. -> [names taken from st.secrets]

    generate.load_key reads os.environ, so a secret is copied into it; its
    load_dotenv never overrides a variable already set, so a secret wins.
    No secrets file is not an error: load_if_toml_exists says so quietly,
    where reading st.secrets would print a warning on the page."""
    try:
        if not st.secrets.load_if_toml_exists():
            return []
        found = [k for k in SECRET_KEYS if st.secrets.get(k)]
    except Exception:              # noqa: BLE001 -- a malformed secrets.toml:
        return []                  # the environment still works
    for k in found:
        os.environ[k] = str(st.secrets[k])
    return found


def main():
    # DEPLOYMENT, and a no-op on a machine that has built the corpus and
    # keeps its keys in .env. The app's paths are relative to its folder.
    os.chdir(Path(__file__).resolve().parent)
    load_secrets()
    deploy_data.install()
    lang, theme = current_lang(), current_theme()
    st.set_page_config(page_title=t("page_title", lang),
                       layout="wide", initial_sidebar_state="collapsed")
    # DIRECTION B (ui_theme, assets/theme.css): the band or the white bar,
    # by the open tab and whether a question has been asked.
    # Two blocks: this one never changes; the theme's roles are drawn by
    # theme_switch(), inside the fragment, so a theme click reruns only it.
    # See ui_theme.theme_style.
    st.markdown(ui_theme.static_style(), unsafe_allow_html=True)
    st.markdown(ui_parts.top_html(lang), unsafe_allow_html=True)
    # THE LOGO GOES HOME (2026-12-13): a click on the BRAC logo or the
    # app's name opens the Ask page, as a logo does on any site. A button
    # laid over them (theme.css .st-key-go_home), not a link: a link would
    # reload the page and start a new session, losing the language and
    # theme. Its label is what a screen reader announces.
    st.button(f'{t("logo_alt", lang)} {t("title", lang)}', key="go_home",
              on_click=ui_parts.goto, args=("tab_ask", lang),
              type="tertiary")

    # Corpus and evaluation figures: developer information only.
    cards = stat_cards() if DEV else []
    if cards:
        def note(x):
            return t(x[0], lang, **x[1]) if isinstance(x, tuple) else x
        st.markdown(
            '<div class="bfa-stats">'
            + "".join(f'<div class="bfa-stat"><div class="v">{esc(n(v, lang))}'
                      f'</div><div class="l">{esc(t(label, lang))}</div>'
                      f'<div class="n">{esc(note(nt))}</div></div>'
                      for v, label, nt in cards)
            + '</div>', unsafe_allow_html=True)

    # TABS, NOT SEGMENTED BUTTONS, and the reason is state. Streamlit's
    # tabs switch client-side: changing tab does not re-run the script, so
    # the answer on screen survives a look at the quiz and back. A
    # segmented control is a widget -- every click is a re-run, which would
    # put the ask-guard and the quiz's one-draw-per-session through a cycle
    # they do not need. The cost is that every tab's body is rendered on
    # every run; that is affordable only because two of the three make no
    # model call and the third is guarded.
    #
    # KEYED, so a language switch -- which renames all three -- is the same
    # widget with new labels rather than three new tabs.
    #
    # on_change="rerun" SINCE THE REVIEWED-ANSWER LINK. A reviewed answer on
    # the ask tab links to its FAQ entry (open_in_faq), and the server can
    # select a tab only when the tabs track state. The cost is a rerun on
    # every tab click; it is affordable for the reason above -- the ask is
    # guarded by _asked and the quiz by its one draw per session, so a
    # rerun spends nothing.
    #
    # TRACKED STATE IS A LABEL, so a language switch would leave it naming
    # a tab that no longer exists. It is carried across here. (Before this
    # the switch reopened the first tab -- journal 4m -- and now it does
    # not.)
    labels = [t(k, lang) for k in TABS]
    open_tab = st.session_state.get("tabs")
    if open_tab is not None and open_tab not in labels:
        for k in TABS:
            if open_tab in (t(k, other) for other in ui_strings.LANGS):
                st.session_state["tabs"] = t(k, lang)
    # THE SWITCHES, drawn just before the tabs so CSS can set them on the
    # tab row's right end. A click has already reached session_state when
    # this run starts (a widget value, or choice_changed), so the lang and
    # theme read at the top of main() are the new ones.
    render_prefs(lang)
    ask_tab, faq_tab, quiz_tab = st.tabs(labels, key="tabs",
                                         on_change="rerun")
    with ask_tab:
        render_ask(lang)
    with faq_tab:
        render_faq(lang)
    with quiz_tab:
        import quiz_app
        quiz_app.render_quiz(lang)

    # Plain text after the content: the note, then the programme's name.
    st.markdown(ui_parts.footer_html(lang), unsafe_allow_html=True)



def asked():
    """The question asked -- what the Ask page answers and "You asked"
    shows -- or "" when it has no content. KEPT APART FROM THE BOX (key
    "q"), which empties on every submission (2026-11-29): the question
    lives in "asked". Spaces or zero-width characters alone are no
    question: they were sent to the embedder and on to the model (QA hunt
    2026-11-24, BUG-29)."""
    return _ZERO_WIDTH.sub("", st.session_state.get("asked") or "").strip()


def _clean(text):
    return _ZERO_WIDTH.sub("", text or "").strip()


def submitted():
    """Ask or Enter: the box's question becomes the asked one, and the box
    empties -- here, in the callback, before the box is drawn again.

    AN EMPTY BOX SENDS NOTHING. THE SAME QUESTION PRESSED AGAIN BEFORE ITS
    ANSWER HAS BEEN SHOWN is the same press -- a double click while the
    spinner turns -- and not a second question; once its answer is on the
    page, pressing again is a deliberate retry (after an error card,
    render_ask asks again). Counted, so render_ask can tell a submission
    from every other rerun."""
    q = st.session_state.get("q") or ""
    st.session_state["q"] = ""
    if not _clean(q):
        return
    if (_clean(q) == asked() and st.session_state.get("_shown_sub")
            != st.session_state.get("_submits", 0)):
        return
    st.session_state["asked"] = q
    st.session_state["_submits"] = st.session_state.get("_submits", 0) + 1


def edit_question():
    """ "Edit question": the asked question back in the box, to change and
    send again."""
    st.session_state["q"] = st.session_state.get("asked") or ""


def _retryable(result):
    """A result that is a failure to answer, not an answer: submitting the
    same question again should try again."""
    return bool(result.get("error") or result.get("limit")
                or result.get("infra") or result.get("unprotected"))


def ask_controls(lang, followup=False):
    """The question input: the question card before the first question,
    the follow-up box under an answer after it. It empties on every
    submission (submitted); the question asked is kept in "asked".

    In the question card the visible label is the card's own line (the
    locked design: "Your question in Bangla, English or Banglish" and its
    example tag); the widget keeps its label for a screen reader."""
    with st.container(key="ask"):
        # The placeholder is the first typed example (2026-11-29): a
        # question that reaches a reviewed FAQ answer, read from
        # data/faq/typing_examples.csv -- data, so no product name is typed
        # in this file (Convention 2).
        # A FORM, so the question is submitted once -- by Enter or by
        # the button -- rather than on every keystroke's rerun.
        with st.form("ask", border=False, clear_on_submit=False):
            st.text_input(
                t("followup_label" if followup else "input_label", lang),
                key="q", max_chars=MAX_QUESTION_CHARS,
                # the first typed example, whole, until the script types
                placeholder=ui_parts.typing_examples(lang)[0]["text"],
                # no browser autofill: the box starts empty, the typed
                # example only ever its placeholder
                autocomplete="off",
                label_visibility="visible" if followup else "collapsed")
            st.form_submit_button(t("submit", lang), type="primary",
                                  key="ask_submit", on_click=submitted)


def render_ask(lang):
    """SURFACE 1. The answer page.

    Lifted into a function so it can sit in a tab. The mode control above it
    only decides what text reaches the same input. `lang` changes the words
    around the answer, never the answer: that is in the language of the
    question, as generate.py has always produced it.

    THE WELCOME CARD, UNTIL THE FIRST QUESTION: the official group-meeting
    illustration beside the intro and the controls. Once a question is in
    the input the card is gone and the controls sit above the answer.
    """
    question = asked()
    if not question:
        # Before the first question: the band, the question card, the
        # reviewed answers. After it, the input is the follow-up box under
        # the answer (ui_parts.answer_view draws it). A blank question
        # counts as none (BUG-29): the question card stays.
        ui_parts.ask_start(lang)

    # THE BUDGET, BEFORE ANYTHING IS TYPED. Warned, not enforced here: a
    # demo should say the day is nearly spent while there is still time to
    # shorten it, not fail on the question someone came to see.
    used = generate.ledger_used(PROVIDER, MODEL)
    limit = generate.TPD_LIMIT.get(PROVIDER)
    budget_warn = ""
    # Token accounting is the operator's problem, not the officer's: when
    # the budget actually runs out, the officer sees the plain error card.
    if DEV and limit and used / limit >= generate.TPD_WARN_AT:
        budget_warn = (
            '<div class="bfa-budget"><div class="inner">'
            f'<span class="k">{esc(t("budget_head", lang))}</span><br>'
            + esc(t("budget_body", lang, used=n(f"{used:,}", lang),
                    limit=n(f"{limit:,}", lang), model=MODEL))
            + '</div></div>')

    # ONLY ON A NEW QUESTION. Streamlit re-runs the script on every
    # interaction, so opening the chunk list -- or switching language or
    # theme -- would otherwise re-ask the model and spend the budget a
    # second time on the same question.
    #
    # ONCE PER QUESTION, KEPT WHERE A RERUN CANNOT LOSE IT. The result went
    # into st.session_state and the question was marked asked in a second
    # step after it. A click while the spinner showed -- Search, Enter, a
    # tab, the theme -- made Streamlit stop this run at that write, so the
    # paid result was dropped and the rerun paid again (QA hunt 2026-11-24,
    # BUG-04). Now the result goes into a plain dict, in the same statement
    # ask() returns in: filling a dict is not a point where Streamlit stops
    # a run. The dict holds the current question's result and the
    # submission it was asked under.
    #
    # A RESUBMISSION RETRIES ONLY A FAILURE. Pressing Search again with the
    # same text asks again if the last result was an error, a limit or an
    # infrastructure card -- the card says "try again" (BUG-30) -- and
    # shows the same answer, unpaid, if it was an answer. Any other rerun
    # never asks.
    sub = st.session_state.get("_submits", 0)
    answers = st.session_state.setdefault("_answers", {})
    prev = answers.get(question)
    if question and (prev is None
                     or (prev[0] != sub and _retryable(prev[1]))):
        with st.spinner(t("spinner", lang)):
            try:
                got = ask(question)
            except Exception as exc:                     # noqa: BLE001
                # NEVER A TRACEBACK ON THE PAGE. Anything ask() did not turn
                # into a card itself -- a missing index, a broken file, a
                # fault after the provider call -- becomes the plain error
                # card, and is recorded, so a theme or tab click does not run
                # it (and pay for it) again (BUG-14). The reason is logged,
                # and shown with BFA_DEV=1.
                got = crashed(question, exc)
            answers.clear()
            answers[question] = (sub, got)
    result = answers[question][1] if question and question in answers else None
    if result is None:
        # Nothing asked: the welcome card holds the intro, so there is no
        # empty answer card and no empty clause list under it.
        if budget_warn:
            st.markdown(budget_warn, unsafe_allow_html=True)
        return

    body = []
    if result.get("unprotected"):
        # THE ANSWER CHECKS COULD NOT BE LOADED (BUG-03). Nothing was asked of
        # the model: an answer that cannot be checked is not shown. The
        # officer is told who can fix it; with the developer switch on, the
        # reason names the missing file.
        body.append(f'<div class="bfa-answer-en"><b>'
                    f'{esc(t("filter_missing", lang))}</b></div>')
        if DEV:
            body.append(f'<div class="bfa-flag"><span class="k">'
                        f'{esc(t("error_reason", lang))}</span><br>'
                        f'{esc(result["error"])}</div>')
    elif result.get("limit"):
        # A RATE LIMIT -- Groq's, Gemini's, or the day's token budget. One
        # plain sentence, never the provider's text: "429 RESOURCE_EXHAUSTED"
        # is nothing an officer can act on. In BOTH languages, the
        # interface's first, because whoever hits the limit may be reading
        # the other one. Not an abstention: nothing was decided about the
        # question.
        other = "bn" if lang == "en" else "en"
        key = ("limit_embedder" if result.get("infra") == "embedder"
               else "limit_reached")
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t(key, lang))}'
            f'</b></div><div class="bfa-answer-en">'
            f'{esc(t(key, other))}</div>')
    elif result.get("infra") == "embedder":
        # THE HOSTED EMBEDDER IS DOWN OR THE DAY'S QUOTA IS SPENT. One
        # sentence the reader can act on -- "try again in a while" -- and the
        # same note as the memory card: this was not a refusal.
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t("embedder_down", lang))}'
            '</b></div>')
        if DEV:
            body.append(
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("infra_note_head", lang))}</span><br>'
                + t("infra_note_body", lang,
                    id=f'<code>{esc(result["id"])}</code>',
                    flag='<code>answered: false</code>')
                + '</div>')
    elif result.get("infra"):
        # THE FOURTH CARD STATE. Not an abstention and not an answer: the
        # question was never put to anything. Said in the same voice as the
        # other three, and it names the cause, because the traceback this
        # replaces pointed at the index and the index is not at fault.
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t("infra_head", lang))}'
            '</b></div>')
        if not DEV:
            # The officer's version: what to do, and who to tell.
            body.append(f'<div class="bfa-flag">'
                        f'{esc(t("infra_simple", lang))}</div>')
        else:
            body.append(
                f'<div class="bfa-flag"><span class="k">'
                f'{esc(t("infra_flag_head", lang))}</span><br>'
                # infra_flag_body carries its own <br> and <b>; it is a
                # string from the table, not data, so it is not escaped.
                + t("infra_flag_body", lang, one=1, two=2, resident=2.5,
                    ceiling=15.6)
                + '</div>'
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("infra_note_head", lang))}</span><br>'
                + t("infra_note_body", lang,
                    id=f'<code>{esc(result["id"])}</code>',
                    flag='<code>answered: false</code>')
                + '</div>')
    elif result.get("faq"):
        # A REVIEWED ANSWER (faqmatch.py): approved text, in the officer's
        # language, with the line that says so and which FAQ question it
        # answers. The product-status panel is not added: the reviewed
        # answer states the status, as approved.
        v = result["faq"]["view"]
        cls = "bfa-answer" if v["lang_used"] == "bn" else "bfa-faq-en"
        # A PRODUCT'S STATUS NOTE LEADS, in its box; the reviewed answer
        # that starts with it does not say it twice.
        note = ui_parts.status_note(question, v["answer"],
                                    result["faq"]["row"], v["lang_used"])
        body.append(ui_parts.noted_answer_html(v["answer"], note,
                                               f"{cls} bfa-faq-body"))
        # citations in the INTERFACE language, as on the FAQ tab (faq.view)
        cites = [faq.cite_text(c, lang, manifest()[1])
                 for c in faq.cite_list(result["faq"]["row"])]
        if cites:
            chips = "".join(f'<span class="bfa-chip">{esc(c)}</span>'
                            for c in cites)
            body.append(f'<div class="bfa-chips">{chips}</div>')
        if v["fell_back"]:
            body.append(f'<div class="bfa-flag note">'
                        f'{esc(t("faq_en_pending", lang))}</div>')
        # The FAQ question it quotes is content, in the answer's language:
        # marked as such, inside the interface's sentence.
        quote = "\ue000"   # a private-use mark
        body.append(f'<div class="bfa-flag note">'
                    + esc(t("reviewed_note", lang, q=quote)).replace(
                        quote, f'<span class="bfa-quote">'
                               f'{esc(v["question"])}</span>')
                    + '</div>')
        if DEV:
            body.append(
                '<div class="bfa-meta">'
                + t("reviewed_meta", lang, id=esc(v["id"]),
                    score=n(f'{result["faq"]["score"]:.3f}', lang),
                    threshold=n(f'{faqmatch.THRESHOLD:.3f}', lang),
                    rid=f'<code>{esc(result["id"])}</code>',
                    path=esc(DEMO_META.as_posix()))
                + '</div>')
    elif result.get("error") and not DEV:
        # The raw reason ("groq: 429 ...") is a diagnostic; the officer gets
        # what it means for them.
        body.append(f'<div class="bfa-answer-en"><b>'
                    f'{esc(t("error_simple", lang))}</b></div>')
    elif result.get("error"):
        hint = t("error_untranslated", lang)
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t("error_head", lang))}'
            '</b></div>'
            f'<div class="bfa-flag"><span class="k">'
            f'{esc(t("error_reason", lang))}</span>'
            + (f' {esc(hint)}' if hint else '')
            + f'<br>{esc(result["error"])}</div>')
    else:
        answer, meta = result["answer"], result["meta"]
        # The status note the registry put in the answer (rule 1) leads, in
        # its box, and is not repeated in the text.
        note = ui_parts.status_note(question, answer["answer"])
        if note:
            body.append(ui_parts.status_box_html(note))
        shown = display_answer(ui_parts.without_note(answer["answer"], note),
                               result.get("chunks") or [],
                               meta.get("answer_lang") or "bn")
        body.append(ui_parts.answer_html(shown))
        if answer.get("citations"):
            # one chip per clause: the model may cite one clause thrice
            chips = "".join(
                f'<span class="bfa-chip">{esc(c)}</span>'
                for c in dict.fromkeys(cite_display(c, result["chunks"], lang)
                                       for c in answer["citations"]))
            body.append(f'<div class="bfa-chips">{chips}</div>')

        # 1. THE FLOOR. No model call was made. Say which, and say why.
        if meta.get("floor_fired"):
            body.append(
                '<div class="bfa-flag"><span class="bn">'
                + esc(t("floor_note", lang)) + '</span></div>')
        # 2. THE POST-FILTER. The model answered; the answer was discarded.
        if meta.get("filter_fired"):
            body.append(
                '<div class="bfa-flag"><span class="bn">'
                + esc(t("filter_note", lang)) + '</span></div>')
        # 3. THE MODEL'S OWN ABSTENTION, and the reason this branch exists.
        # MEASURED 19 Sep 2026. The obvious test question for the floor --
        # a loan ceiling for a product whose ceiling the manuals do not
        # state -- does NOT reach the floor. It retrieves at 0.5165 against
        # a floor of 0.4044, because the clauses that NAME the product
        # score perfectly well; they simply do not carry the figure. So the
        # model is called, reads the context, and refuses in its own words
        # under rule 4.
        #
        # That refusal is the one that arrives with NO flag on it. The
        # floor and the post-filter substitute a fixed sentence this file
        # can recognise; a model-authored refusal is just prose, and on
        # screen it is indistinguishable from a system that knows nothing.
        #
        # gold_eval.is_abstention is the metric's own detector, reused
        # rather than re-written -- the page and the score must agree about
        # what an abstention is. Gated on the other two, which substitute
        # text that matches it by construction, and on every registry
        # sentence that does the same: see model_refused.
        if model_refused(answer.get("answer"), meta):
            body.append(
                f'<div class="bfa-flag"><span class="k">'
                f'{esc(t("abstain_head", lang))}</span><br>'
                f'{esc(t("abstain_body", lang))}</div>')

        if DEV and meta.get("filter_skipped"):
            # The meta row keeps generate's English reason; the page shows
            # the same reason in the interface language.
            reason = (t("filter_skip_off", lang) if not POST_FILTER
                      else t("filter_skip_nogold", lang))
            body.append(
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("filter_skip_head", lang))}</span><br>'
                f'{esc(t("filter_skip_body", lang, reason=reason))}</div>')

        # 4. PRODUCT STATUS, read from the registry at query time.
        rows, populated, total = product_rows(question)
        if rows:
            lines = "".join(
                f'<div class="bfa-status"><span class="bfa-name">{esc(nm)}'
                f'</span>{status_badge(raw, lang)}</div>'
                for nm, raw in rows)
            body.append(
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("status_head", lang))}</span>' + lines +
                f'<br>{esc(t("status_note", lang, total=total, populated=populated))}'
                '</div>')

        model_used = meta.get("model") or t("meta_no_model", lang)
        if DEV:
            body.append(
                '<div class="bfa-meta">'
                + t("meta_line", lang,
                    model=f'<b>{esc(model_used)}</b>', provider=esc(PROVIDER),
                    k=len(meta.get("sections_sent") or []), top=n(f'{meta.get("top_fused") or 0:.4f}', lang),
                    prompt=n(f'{meta.get("prompt_tokens") or 0:,}', lang),
                    output=n(f'{meta.get("output_tokens") or 0:,}', lang),
                    id=f'<code>{esc(result["id"])}</code>',
                    path=esc(DEMO_META.as_posix()))
                + '</div>')

    reviewed = (result or {}).get("faq")
    # DIRECTION B: two columns. Left, what was asked and the answer, then
    # the follow-up box; right, the cited clauses. Below 640px the right
    # column follows the left, so the answer comes first.
    status = ui_parts.answer_status(result)
    left, right = st.container(key="answer_view").columns([7, 5],
                                                          gap="large")
    with left:
        # "You asked: ..." -- the box has emptied, the question stays here
        # -- and "Edit question", which puts it back in the box
        with st.container(key="asked_row", horizontal=True, gap="small"):
            st.markdown(ui_parts.asked_html(question, status, lang),
                        unsafe_allow_html=True)
            st.button(t("edit_question", lang), key="edit_q",
                      on_click=edit_question, type="tertiary")
        if reviewed:
            # A form the answer refers to, ABOVE the answer, as on the FAQ
            # tab.
            render_attachment(reviewed["view"], lang, "ask")
        st.markdown(ui_parts.answer_card_html(body) + budget_warn,
                    unsafe_allow_html=True)
        if status:
            ui_parts.feedback(result, question, lang)
        ask_controls(lang, followup=True)
        # the typed example in the empty box under the answer too
        ui_parts.typing_example(lang)
    with right:
        ui_parts.manual_panel(result, status, lang)
        if reviewed:
            st.button(t("reviewed_open", lang), key="reviewed_open",
                      on_click=open_in_faq, args=(reviewed["id"], lang))
        elif status:
            ui_parts.related(result, lang)

    # THIS SUBMISSION'S ANSWER IS ON THE PAGE (submitted reads it).
    st.session_state["_shown_sub"] = st.session_state.get("_submits", 0)

    with right.container(key="chunks"):
        with st.expander(t("chunks_title", lang), expanded=False):
            chunks = (result or {}).get("chunks") or []
            cited, orphans = cite_match(
                ((result or {}).get("answer") or {}).get("citations"), chunks)
            # ABOVE THE LIST, NOT IN IT. A citation naming nothing retrieved
            # has no row to sit on, and an absent row is not something a
            # reader notices. It is also the most informative thing here.
            if orphans:
                st.markdown(
                    f'<div class="bfa-orphan"><span class="k">'
                    f'{esc(t("orphan_head", lang))}</span> '
                    + ", ".join(f"<b>{esc(cite_display(o, chunks))}</b>"
                                for o in orphans)
                    + f' – {esc(t("orphan_body", lang))}</div>',
                    unsafe_allow_html=True)
            if not chunks:
                st.markdown(
                    '<div class="bfa-chunk"><span class="cl">'
                    + esc(t("chunks_faq" if reviewed else
                            {"embedder": "chunks_embedder",
                             "memory": "chunks_infra"}.get(
                                 (result or {}).get("infra"), "chunks_none"),
                            lang))
                    + '</span></div>', unsafe_allow_html=True)
            for c in chunks:
                st.markdown(
                    '<div class="bfa-chunk">'
                    # The chunk id and the fused score are developer
                    # information; the manual and clause are what an
                    # officer can look up.
                    + (f'<span class="id">{esc(c["chunk_id"])}</span>'
                       if DEV else '')
                    + f'<span class="cl">{esc(_mf_manual(c))} '
                    + (f'&sect;{esc(_mf_clause(c))}' if _mf_clause(c)
                       else f'<i>{esc(t("no_clause", lang))}</i>') + '</span>'
                    + (f'<span class="cited">{esc(t("cited", lang))}</span>'
                       if c["chunk_id"] in cited else '')
                    + (('<span class="sc">'
                        + esc(t("fused", lang,
                                score=n(f'{c["fused_score"]:.2f}', lang)))
                        + '</span>') if DEV and not c.get("quote_section")
                       else '')
                    + _quote_html(c)
                    + '</div>', unsafe_allow_html=True)



def _quote_html(c):
    """The words the answer rests on, as they are in the manual, under the
    heading they sit in. Only a wrapper chunk has them (quote_section); a
    reviewed FAQ answer lists no chunk at all."""
    if not c.get("quote_section"):
        return ""
    head = " > ".join((c.get("heading_path") or [])[-2:])
    return (f'<div class="bfa-quote"><span class="h">{esc(head)}</span>'
            f'<q>{esc(c["display_text"])}</q></div>')


@st.cache_data(show_spinner=False)
def faq_rows(path, mtime):
    """The FAQ file, re-read when it changes on disk. `mtime` is the cache
    key, so an approval recorded with `python faq.py approve` shows on the
    next rerun without restarting the app -- the quiz bank is keyed the
    same way, for the same reason.

    The path is passed, not defaulted: faq.load's default is bound when
    faq is imported, so the key and the load could name different files
    the moment anything changed faq.PATH. The render test did exactly
    that and was served the real file."""
    return faq.load(path)


def render_faq(lang):
    """SURFACE 2. The reviewed FAQ.

    ONLY WHAT A PERSON APPROVED, AS IT NOW STANDS (faq.shown): an answer
    edited after its approval drops out until it is approved again, the
    same rule as the quiz. Bengali mode shows the Bengali. English mode
    shows the English only where that translation is approved too, and
    otherwise the reviewed Bengali with a line saying why -- never an
    unreviewed translation.

    THE INTRO: the photo at its own 3:2 beside the heading, the intro and
    a search box. One photograph per screen, never inside the list or a
    citation. Below 640px Streamlit stacks the columns, photo first.
    """
    p = faq.PATH
    rows = faq.shown(faq_rows(str(p), p.stat().st_mtime if p.exists() else 0))
    with st.container(key="faq"):
        if not rows:
            st.markdown(f'<div class="bfa-sub">{esc(t("faq_empty", lang))}'
                        '</div>', unsafe_allow_html=True)
            return
        # DIRECTION B: the band (heading, count, photo), then a floating
        # search card with the filter pills, the list, and a way back to Ask.
        # The pill's choice is already stored (choice_changed runs before
        # the rerun), so the band can name what it shows: a programme or a
        # topic, with that pill's count (the same faq_keep as the list).
        pick = st.session_state.get("faq_filter")
        if pick not in ui_parts.faq_filters(rows):
            pick = "all"
        st.markdown(ui_parts.faq_band_html(
            sum(ui_parts.faq_keep(r, pick) for r in rows), lang, pick),
            unsafe_allow_html=True)
        with st.container(key="faq_search"):
            query = st.text_input(
                t("faq_search_label", lang), key="faq_q",
                placeholder=t("faq_search_placeholder", lang),
                label_visibility="collapsed")
            # The VALUES are keys and the labels come from format_func;
            # keep_choice holds the pick across a language switch.
            filters = ui_parts.faq_filters(rows)
            st.pills(t("filter_label", lang), filters,
                     format_func=lambda k: ui_parts.faq_filter_label(k, lang,
                                                                     rows),
                     key=keep_choice("faq_filter", "all", filters),
                     on_change=choice_changed, args=("faq_filter",),
                     label_visibility="collapsed")
        pick = st.session_state.get("faq_filter")
        manuals = manifest()[1]
        views = [(r, faq.view(r, lang, manuals)) for r in rows
                 if ui_parts.faq_keep(r, pick)]
        if (query or "").strip():
            views = faq_search(views, query, rows)
            if not views:
                st.markdown(f'<div class="bfa-sub">'
                            f'{esc(t("faq_no_match", lang, q=query.strip()))}'
                            '</div>', unsafe_allow_html=True)
        with st.container(key="faq_list"):
            shown = (t("faq_showing_all", lang, total=n(len(rows), lang))
                     if len(views) == len(rows) else
                     t("faq_showing", lang, n=n(len(views), lang),
                       total=n(len(rows), lang)))
            st.markdown(f'<p class="bfa-count" aria-live="polite">'
                        f'{esc(shown)}</p>', unsafe_allow_html=True)
            # THE HEADING NAMES THE PILL THAT IS ON (2026-12-10). It used
            # to be the first topic in the list, so Forms showed
            # "Procedures" and All, Dabi and Progoti showed "Loans".
            # All, Dabi and Progoti span several topics: under the pill's
            # heading, each topic gets a small subheading. A topic pill or
            # Forms is one flat list under its own name.
            if views:
                st.markdown(f'<h2 class="bfa-h2 bfa-sec sm faq">'
                            f'{esc(ui_parts.faq_list_heading(pick, lang))}'
                            '</h2>', unsafe_allow_html=True)
            if pick in ("all", None, *ui_parts.PROGRAMMES):
                for cat in faq.CATEGORIES:
                    items = [(r, v) for r, v in views if r["category"] == cat]
                    if not items:
                        continue
                    st.markdown(f'<h3 class="bfa-faq-topic">'
                                f'{esc(t(f"faq_cat_{cat}", lang))}</h3>',
                                unsafe_allow_html=True)
                    for r, v in items:
                        render_faq_item(v, lang, r)
            else:
                for r, v in views:
                    render_faq_item(v, lang, r)
        ui_parts.faq_end(lang)


# Zero-width characters: invisible, and typed or not depending on the
# keyboard -- a ZWNJ or ZWJ between two Bengali letters, a stray BOM.
_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")


def search_form(s):
    """Text as the FAQ search compares it. canon() does NFC -- which puts
    য় (U+09DF) and য + ় in the same form, whichever was typed -- and folds
    Bengali digits to ASCII, so ২০ finds 20; this also drops zero-width
    characters and case."""
    return canon(_ZERO_WIDTH.sub("", s or "")).casefold()


@functools.lru_cache(maxsize=1)
def _search_names():
    """{latin name or word: (its Bengali forms)} for the FAQ search, from
    the data the word match already owns: the registry glossary (programmes,
    products, roles), the registry's products (English names and Latin
    aliases) and the Banglish function-word table. No literal here."""
    import embed
    import registry
    names = {}

    def add(latin, *bn):
        latin = search_form(latin).strip()
        if latin and latin.isascii():
            names.setdefault(latin, set()).update(
                search_form(b).strip() for b in bn if b and b.strip())
    for k, v in embed.registry_glossary().items():
        add(k, v)
    for prod in registry.load().products:
        alts = [prod.get("name_en", "").split("/")[0],
                prod.get("name_en_gloss", "")]
        alts += (prod.get("aliases") or "").split(";")
        for a in alts:
            add(a, prod["name_bn"])
    for k, v in embed.BANGLISH.items():
        add(k, v)
    return {k: tuple(sorted(v)) for k, v in names.items()}


@functools.lru_cache(maxsize=1)
def _name_patterns():
    """{Bengali programme or product name: its productmatch pattern}. A
    search for a programme must not find its name inside another word:
    দাবি is also the "claim" in বিমাদাবি, so a substring search for the Dabi
    programme listed the insurance-claim answers too (productmatch's own
    guard, BUG-37)."""
    import productmatch as pm
    pats = dict(pm.PROGRAMMES)
    out = {search_form(bn): pats[k]
           for k, (bn, _a) in pm.PROGRAMME_NAMES.items() if k in pats}
    for _key, name_bn, _alias, pat in pm.NAMED:
        out.setdefault(search_form(name_bn), pm.compile_pat(pat))
    return out


def _matcher(alt):
    return _name_patterns().get(alt, alt)


def faq_search_groups(query):
    """The search as groups of alternatives, one group per word or name.

    A FIELD OFFICER TYPES SHORT AND IN ANY SCRIPT (2026-12-20). The search
    compared each word literally, so on the Bangla page "dabi" found
    nothing, "sadhin", "kisti" or "jamindar" found nothing on either page,
    and a half-typed name ("prog", "tech") found only answers that happen to
    hold those letters. Now a Latin name or word also stands for its
    Bengali form (_search_names), a multi-word name ("wash loan") is one
    group, and a Latin word of 3 letters or more that only begins a known
    name ("dab", "prog", "sadh") stands for every name it begins. A
    programme or product name is matched by its productmatch pattern, not
    as a substring (_name_patterns).
    -> [tuple of alternatives]"""
    names = _search_names()
    words = search_form(query).split()
    groups, i = [], 0
    while i < len(words):
        for size in (4, 3, 2, 1):
            phrase = " ".join(words[i:i + size])
            if size > 1 and (i + size > len(words) or phrase not in names):
                continue
            alts = {phrase, *names.get(phrase, ())}
            if size == 1 and phrase.isascii() and len(phrase) >= 3 \
                    and phrase not in names:
                for k, bn in names.items():
                    if k.startswith(phrase):
                        alts.update((k, *bn))
            groups.append(tuple(_matcher(a) for a in alts))
            i += size
            break
    return groups


def faq_title_text(row, v):
    """What a person sees of an answer in the list, both languages: its
    id and its question. search_form(). -> str"""
    return search_form(" ".join((row["id"], row["question_bn"],
                                 row.get("question_en") or "",
                                 v["question"])))


def faq_search(views, query, rows):
    """The FAQ search box, like Ctrl+F over the list (the owner, 2026-12-20:
    "when I type a name or part of the section name, the section should
    show, in any case"). Case never matters. In order:

    1. THE SECTIONS. A query found in a section's name -- the pills: Dabi,
       Progoti, Loans ... Forms, in English or Bangla -- shows that
       section: "Fo" shows Forms, "lo" Loans, "pro" Progoti and
       Procedures. From 4 letters on, questions whose own words begin with
       the query are added ("loan" also finds a loan question filed under
       Insurance).
    2. THE QUESTIONS. Otherwise, every question whose id or text -- English
       or Bangla -- holds the query, as typed or as a Latin name's Bengali
       form ("sadhin", "dabi", "kisti"; faq_search_groups).
    3. THE ANSWERS. Only when no question holds it, the answers are
       searched the same way ("jamindar"), so a search is never empty when
       an answer has the word.

    Before 2026-12-20 the answers were searched first and every word
    anywhere counted, so "Fo" showed 43 of 48 (any answer with "for").
    -> [(row, view)]"""
    q = search_form(query).strip()
    if not q:
        return views
    keys = [k for k in ui_parts.faq_filters(rows) if k != "all"]
    hit = [k for k in keys
           if any(q in search_form(lbl) for lbl in (
               k, ui_parts.faq_filter_label(k, "en"),
               ui_parts.faq_filter_label(k, "bn")))]
    if hit:
        word = re.compile(r"(?<!\w)" + re.escape(q)) if len(q) >= 4 else None
        return [(r, v) for r, v in views
                if any(ui_parts.faq_keep(r, k) for k in hit)
                or (word and word.search(faq_title_text(r, v)))]
    groups = faq_search_groups(query)

    def holds(text):
        return q in text or all(
            any(a.search(text) if hasattr(a, "search") else a in text
                for a in alts) for alts in groups)
    titles = [(r, v) for r, v in views if holds(faq_title_text(r, v))]
    if titles:
        return titles
    return [(r, v) for r, v in views if faq_matches(r, v, query)]


def faq_matches(row, v, query):
    """Every word or name of the search is in the question or the answer --
    as shown, or in the reviewed Bengali, so a Bengali search finds an
    answer on the English page too -- in any of its forms
    (faq_search_groups). Both sides in search_form(). -> bool"""
    text = search_form(" ".join((row["question_bn"], row["answer_bn"],
                                 v["question"], v["answer"])))
    return all(any(a.search(text) if hasattr(a, "search") else a in text
                   for a in alts)
               for alts in faq_search_groups(query))


def render_attachment(v, lang, where):
    """The download button for a form an answer refers to, if it has one.
    `where` keeps the key unique: the same answer can be on the ask tab and
    the FAQ tab in one run."""
    import mimetypes
    att = Path(v["attachment"]) if v["attachment"] else None
    if att and att.exists():
        st.download_button(
            t(f"faq_dl_{att.stem}", lang), data=att.read_bytes(),
            file_name=att.name, key=f"{where}_dl_{v['id']}",
            mime=mimetypes.guess_type(att.name)[0]
            or "application/octet-stream", type="primary")


def render_faq_item(v, lang, row):
    """One question. A form the answer refers to is offered ABOVE the
    answer, because the answer's first lines point at it.

    Open when the officer came here from a reviewed answer on the ask tab
    (open_in_faq); that one only."""
    with st.expander(ui_parts.faq_item_label(v, row, lang),
                     expanded=st.session_state.get("faq_open") == v["id"]):
        render_attachment(v, lang, "faq")
        ui_parts.faq_item_body(v, row, lang)

# Convention 1: importing this module must never write a file or call a
# provider. Everything above is a definition; main() does the work.
if __name__ == "__main__":
    main()
