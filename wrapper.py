"""The wrapper: answer a question by reading the manual's table of contents,
then the chosen sections whole -- no embeddings, no vector index.

    plan(question, lang)        Step A. The router reads toc.json and returns
                                the sections to read.
    answer_one(row)             Step B. The extractor reads those sections and
                                returns an answer with exact quotes, which
                                this module CHECKS in code.
    answer(question, lang)      Both, for a caller that is not the page
                                (evaluation).

The page (app.ask) calls plan() and answer_one() separately, because between
them it runs the corpus guard and the token preflight, exactly as it did
between retrieval and generation. Everything before this module (the reviewed
FAQ, the answer cache, the product notes) and after it (post_filter, the
forbidden figures, clean-up, the cache) is the app's and is unchanged.

WHAT "WRAPPER" MEANS HERE. The model does the reading. Python only chooses
which manual text to send and then refuses an answer the text does not
support: a quote that is not in its section word for word, or a number in the
answer that no quote contains. The checks are code, not a request to the model.

THE WHOLE MANUAL IN ONE PROMPT IS NOT AN OPTION. Each manual is about
330,000-360,000 characters, roughly 130,000 tokens; Groq's free tier allows
8,000 tokens a minute per model (generate.py, x-ratelimit-limit-tokens).
Do not try it again. The table of contents is what makes two small calls
possible, and its size is the first thing to check when a call is refused.
"""
import json
import os
import re
import time
from pathlib import Path

import generate
from bnnorm import canon

SECTIONS = Path("deploy/sections.json")
TOC = Path("deploy/toc.json")

# Step A may run on a smaller model: every Groq model has its own daily
# bucket (generate.TPD_LIMIT note), so the router does not spend the
# extractor's tokens. generate.GROQ_PREFERENCE names models that exist on
# this key; the default is the small one. BFA_ROUTER_MODEL overrides it.
ROUTER_MODEL = os.environ.get("BFA_ROUTER_MODEL", "openai/gpt-oss-20b")
MAX_SECTIONS = 3                # the router may name this many
# THE CAPS COUNT REASONING. gpt-oss thinks before it writes, and those tokens
# count against max_tokens: at 400 the router spent all of them thinking and
# returned nothing (2026-12-09, G-209 and G-210, "truncated during
# reasoning"). So the router asks for low reasoning effort -- picking ids
# from a list needs little -- and has room to spare; a reply still cut off
# is retried once at ROUTER_RETRY_TOKENS. Every cap is also reserved against
# the 8,000-a-minute limit, so it is not made larger than it needs to be.
#
# MEASURED 2026-12-09 (G-211): the router's prompt alone is ~6,000 billed
# tokens, more than the character estimate said (Bengali headings cost more
# per character than running text). Prompt + cap must stay under 8,000, so
# the retry cap is 1,800, not more.
ROUTER_MAX_TOKENS = 1000
ROUTER_RETRY_TOKENS = 1800
ROUTER_REASONING = "low"
# 2,500, not 1,500 (2026-12-10): at 1,500 gpt-oss-120b's reasoning on a long
# section often ran out, and the length retry re-sent the whole prompt --
# ~6,000 tokens each time (G-216: 19,882 tokens for one section). The larger
# cap costs ~2,500 characters of section budget per call, and saves the
# retry.
EXTRACT_MAX_TOKENS = 2500       # reserved against the minute limit per call

# THE STEP B CEILING, derived and not measured: Groq counts the prompt plus
# the reserved completion against 8,000 tokens a minute. Bengali costs
# generate.CHARS_PER_TOKEN characters per token (measured there), so the
# characters of the whole prompt must stay under
#   (8000 - EXTRACT_MAX_TOKENS) * CHARS_PER_TOKEN
# and the sections get what the system prompt and question leave. Sections
# are added in the router's order until the next would not fit.
TPM_LIMIT = 8000
PROMPT_CHARS = int((TPM_LIMIT - EXTRACT_MAX_TOKENS) * generate.CHARS_PER_TOKEN)

UNVERIFIED = "unverified"
SEP = "\n\n"

# ------------------------------------------------------------ the sections
_CACHE = {}


class Corpus:
    def __init__(self, sections, toc_lines):
        self.sections = sections
        self.by_id = {s["id"]: s for s in sections}
        self.toc = "\n".join(toc_lines)
        for s in sections:
            s["_canon"] = _squash(s["display_text"])

    def twin(self, s):
        return self.by_id.get(s.get("twin")) if s.get("twin") else None


def load(sections=SECTIONS, toc=TOC):
    key = (str(sections), str(toc))
    if key not in _CACHE:
        data = json.loads(Path(sections).read_text(encoding="utf-8"))
        lines = json.loads(Path(toc).read_text(encoding="utf-8"))["lines"]
        _CACHE[key] = Corpus(data["sections"], lines)
    return _CACHE[key]


def _squash(s):
    """canon() with whitespace collapsed: a quote may break a line where the
    section does not."""
    return re.sub(r"\s+", " ", canon(s or "")).strip()


def span_text(sec, span):
    return sec["display_text"][span["start"]:span["end"]]


def chunk_records(sec, fused=1.0):
    """The section's chunks in the shape retrieval returned them, so the
    registry rules, clean-up and programme label read them unchanged."""
    out = []
    for sp in sec["chunks"]:
        out.append({"chunk_id": sp["chunk_id"], "manual_id": sec["manual_id"],
                    "clause": sp["clause"], "clause_display": sp["clause_display"],
                    "heading_path": sp["heading_path"],
                    "display_text": span_text(sec, sp),
                    "fused_score": fused, "score": fused,
                    "section": sec["id"], "dup_group": sp.get("dup_group"),
                    "products": [], "product_status": {}})
    return out


def products_named(text):
    """Product keys named in text, by productmatch's own patterns, on the
    canon()'d text (Convention 4). The retrieval version had this in
    retrieve.py; the page and the router's hints both use it."""
    import productmatch as pm
    text = canon(text or "")
    return [key for key, _n, _a, pat in pm.NAMED
            if pm.compile_pat(pat).search(text)]


# ------------------------------------------------------------ Step A: route
ROUTER_SYSTEM = """You route questions to sections of BRAC microfinance operation manuals.

You are given a TABLE OF CONTENTS and a QUESTION. Choose the sections most likely to contain the answer. Do not answer the question.

Rules:
- Reply with one JSON object and nothing else: {"sections": ["<id>", ...], "reason": "<one short sentence>"}
- Each id is copied exactly from the start of a line, before " | ". A line like "dabi:1.2 = progoti:1.2" is the same text in two manuals: either id works.
- Name at most 3 ids, most likely first. Name fewer when fewer are needed.
- A heading marked [1/2], [2/2] is one heading split in parts; name the part that is likely to hold the answer, or both if you cannot tell.
- If no section can contain the answer, reply {"sections": [], "reason": "..."}.
- The question may be Bengali, English, or Bengali written in Latin letters.
- Lines starting with # are chapter titles, not sections. Never return them."""


def router_user(question, hints, toc):
    more = ("Products named in the question: " + ", ".join(hints) + "\n\n"
            if hints else "")
    return f"--- TABLE OF CONTENTS\n{toc}\n\n{more}--- QUESTION\n{question}\n"


def parse_json(text):
    """The first JSON object in a model's reply, or None. Models wrap JSON in
    prose or fences; take the outermost braces."""
    t = text or ""
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        v = json.loads(t[i:j + 1])
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def pick_ids(reply, corpus):
    """-> (ids, rejected). Only ids that exist; duplicates and a twin of an
    id already taken are dropped; at most MAX_SECTIONS."""
    raw = (reply or {}).get("sections")
    raw = raw if isinstance(raw, list) else []
    ids, rejected = [], []
    for x in raw:
        x = str(x).strip()
        if x not in corpus.by_id:
            rejected.append(x)
            continue
        tw = corpus.by_id[x].get("twin")
        if x in ids or (tw and tw in ids):
            continue
        ids.append(x)
    return ids[:MAX_SECTIONS], rejected


def programmes_named(question):
    """The programmes a question names, by productmatch's own tables
    (Convention 2: no product or programme literal outside productmatch):
    its Bengali patterns, and the Latin names it lists for each programme
    ("Progoti", "Dabi"), matched as whole words. -> set of keys"""
    import productmatch as pm
    found = set(pm.programmes_in(question or ""))
    low = (question or "").lower()
    for key, (_bn, aliases) in pm.PROGRAMME_NAMES.items():
        for a in (x.strip() for x in aliases.split(";")):
            if a and a.isascii() and re.search(
                    r"\b" + re.escape(a.lower()) + r"\b", low):
                found.add(key)
    return found


def preferred(sec, question, corpus):
    """Where a section has a twin, show the manual the question names. A
    question naming only Progoti reads the Progoti copy; otherwise the one
    the router named, with the twin noted in the context."""
    tw = corpus.twin(sec)
    if not tw:
        return sec
    named = programmes_named(question)
    p, d = "progoti" in named, "dabi" in named
    if p and not d and sec["manual"] != "progoti":
        return tw
    if d and not p and sec["manual"] != "dabi":
        return tw
    return sec


class Plan:
    """What Step A decided. `chunks` is the context, in retrieval's shape.
    `reserve` is the shortlist's sections that were not chosen, best first:
    the answer step reads them if the chosen ones do not hold the answer."""

    def __init__(self, ids, sections, chunks, meta, reserve=()):
        self.ids, self.sections, self.chunks, self.meta = (
            ids, sections, chunks, meta)
        self.reserve = list(reserve)


# ------------------------------------------------- the word-match shortlist
# WHY (2026-12-10, the first full gold run). With only the table of contents,
# the router put the right section first for 3 of 24 gold questions, and 20
# of 30 answerable questions came back "not found": the answer is often under
# a heading that does not name it (who approves case bills sits under
# "withdrawing cases"). A plain word-match over the sections' WHOLE TEXT --
# BM25, counting shared words, no embeddings, no vector index -- had the
# right section in its top 8 for 24 of 24 (26 of 26 with the Banglish
# variants). So Python shortlists 8 sections by word match and the router
# chooses among them, seeing each one's heading and opening text. It is also
# about a third of the tokens of the whole table of contents.
#
# A question in Latin letters that the Banglish table does not turn into
# Bengali (an English question) shares no words with the Bengali manual: it
# keeps the table-of-contents router.
SHORTLIST = 8
CAND_CHARS = 700         # best-matching text shown per candidate
RESERVE = 2              # sections read on the second look
_BENGALI = re.compile(r"[\u0980-\u09FF]")
_BM = {}


def _bm25(corpus):
    import embed
    if id(corpus) not in _BM:
        _BM[id(corpus)] = embed.BM25([
            embed.index_text({"heading_path": [],
                              "display_text": " > ".join(s["heading_path"])
                              + "\n" + s["display_text"]})
            for s in corpus.sections])
    return _BM[id(corpus)]


def match_text(question):
    """The question as the word match reads it: Banglish expanded,
    normalised as the sections were. -> str"""
    import embed
    return embed.query_text(embed.expand_banglish(question or ""))


_BMC = {}


def _chunk_bm25(corpus):
    """Word match over every chunk of every section, for the excerpt the
    router is shown: -> (BM25, [(section id, span)])"""
    import embed
    if id(corpus) not in _BMC:
        spans = [(s["id"], sp) for s in corpus.sections for sp in s["chunks"]]
        texts = [embed.index_text({"heading_path": sp["heading_path"],
                                   "display_text": span_text(
                                       corpus.by_id[sid], sp)})
                 for sid, sp in spans]
        _BMC[id(corpus)] = (embed.BM25(texts), spans)
    return _BMC[id(corpus)]


def best_excerpt(question, sec, corpus, n=CAND_CHARS):
    """The part of `sec` the question's words match best: its best chunk,
    cut to n characters. -> str

    WHY NOT THE OPENING TEXT (2026-12-10). The shortlist held the right
    section for 14 of 14 gold questions, but the router chose it for only 7:
    it saw each section's first 500 characters, and the answer is usually
    further in. Shown the passage that matched, it can judge."""
    bm, spans = _chunk_bm25(corpus)
    scores = bm.scores(match_text(question))
    best, top = None, 0.0
    for i, (sid, sp) in enumerate(spans):
        if sid == sec["id"] and scores[i] > top:
            best, top = sp, scores[i]
    text = span_text(sec, best) if best else sec["display_text"]
    return re.sub(r"\s+", " ", text)[:n]


def word_match_ok(question):
    """Can the word match read this question? Only if, after the Banglish
    table, it has Bengali words to match."""
    return bool(_BENGALI.search(match_text(question)))


def shortlist(question, corpus, k=SHORTLIST):
    """-> [section id], best word match first, at most k, twins collapsed
    (the copy the question's programme prefers is used later)."""
    scores = _bm25(corpus).scores(match_text(question))
    out = []
    for i in sorted(range(len(scores)), key=lambda i: -scores[i]):
        if scores[i] <= 0 or len(out) == k:
            break
        sid = corpus.sections[i]["id"]
        tw = corpus.sections[i].get("twin")
        if sid in out or (tw and tw in out):
            continue
        out.append(sid)
    return out


ROUTER_PICK_SYSTEM = """You choose passages of BRAC microfinance operation manuals that answer a question.

You are given a QUESTION and CANDIDATE passages found by word match, each with its id, its heading and the part of it that best matches the question. Choose the ones most likely to contain the answer. Do not answer the question.

Rules:
- Reply with one JSON object and nothing else: {"sections": ["<id>", ...], "reason": "<one short sentence>"}
- Copy each id exactly from a "### " line.
- Name at most 3 ids, most likely first. Name only as many as are needed: usually 1 or 2.
- Choose a passage because what it says answers the question, not because it shares words with it. A figure for a different role, level, period or programme is not the answer.
- A question naming one programme (for example Progoti or Dabi) should get that programme's passages first.
- Reply {"sections": [], "reason": "..."} only if no candidate could possibly contain the answer.
- The question may be Bengali, English, or Bengali written in Latin letters."""


def candidates_user(question, hints, ids, corpus):
    more = ("Products named in the question: " + ", ".join(hints) + "\n\n"
            if hints else "")
    parts = []
    for sid in ids:
        sec = corpus.by_id[sid]
        tw = f" (same text in {sec['twin']})" if sec.get("twin") else ""
        parts.append(f"### {sid} | {sec['manual']}{tw} | "
                     f"{' > '.join(sec['heading_path'])}\n"
                     f"{best_excerpt(question, sec, corpus)}")
    return (f"--- CANDIDATES\n" + "\n\n".join(parts)
            + f"\n\n{more}--- QUESTION\n{question}\n")


def route_prompt(question, hints, corpus):
    """-> (mode, system, user, shortlisted ids). mode is "shortlist" or
    "toc"."""
    if word_match_ok(question):
        ids = shortlist(question, corpus)
        if ids:
            return ("shortlist", ROUTER_PICK_SYSTEM,
                    candidates_user(question, hints, ids, corpus), ids)
    return "toc", ROUTER_SYSTEM, router_user(question, hints, corpus.toc), []


def plan(question, lang=None, hints=None, corpus=None, complete=None):
    """Step A. -> Plan. Raises generate.ProviderError as a call does; the
    page treats that like a failed generation."""
    corpus = corpus or load()
    complete = complete or generate.complete
    hints = list(hints or [])
    t0 = time.time()
    mode, system, user, short = route_prompt(question, hints, corpus)
    # The router's model and token cap are Groq's. On another provider (the
    # Gemini fallback) the pinned model stays and the cap is not passed.
    groq = generate._STATE.get("provider") == "groq"
    pin = generate._STATE.get("pin")
    if groq:
        generate._STATE["pin"] = ROUTER_MODEL
    tries = []
    try:
        for cap in (ROUTER_MAX_TOKENS, ROUTER_RETRY_TOKENS):
            opts = ({"max_tokens": cap, "reasoning_effort": ROUTER_REASONING}
                    if groq else {})
            try:
                text, m = complete(system, user, **opts)
                tries.append(m)
                break
            except generate.ReplyTruncated as e:
                tries.append(dict(getattr(e, "meta", None) or {}))
                if not groq or cap == ROUTER_RETRY_TOKENS:
                    raise
    finally:
        generate._STATE["pin"] = pin
    # tokens summed over both tries: the cut-off one was billed too
    m = dict(m, prompt_tokens=sum(t.get("prompt_tokens") or 0 for t in tries),
             output_tokens=sum(t.get("output_tokens") or 0 for t in tries))
    reply = parse_json(text)
    ids, rejected = pick_ids(reply, corpus)
    fallback = False
    if mode == "shortlist":
        # ANSWER MORE, NOT LESS (2026-12-10): a router that names nothing
        # still gets the two best word matches read; the extractor says
        # "not found" if they do not hold the answer.
        if not ids:
            ids, fallback = short[:2], True
        reserve_ids = [i for i in short if i not in ids
                       and corpus.by_id[i].get("twin") not in ids][:RESERVE]
    else:
        reserve_ids = []
    secs = [preferred(corpus.by_id[i], question, corpus) for i in ids]
    reserve = [preferred(corpus.by_id[i], question, corpus)
               for i in reserve_ids]
    chunks = [c for s in secs for c in chunk_records(s)]
    meta = {"route_mode": mode, "route_shortlist": short,
            "route_ids": ids, "route_rejected": rejected,
            "route_fallback": fallback,
            "route_reason": str((reply or {}).get("reason") or "")[:200],
            "route_parsed": reply is not None,
            "route_model": m.get("model"),
            "route_prompt_tokens": m.get("prompt_tokens"),
            "route_output_tokens": m.get("output_tokens"),
            "route_seconds": round(time.time() - t0, 2),
            "route_attempts": len(tries)}
    return Plan(ids, secs, chunks, meta, reserve)


# ----------------------------------------------------------- Step B: extract
# THE EXTRACTOR PROMPT IS TODAY'S SYSTEM_PROMPT, rules 1-14, WITH ITS LAST
# PARAGRAPH (the CITATIONS line) REPLACED. Built from generate.SYSTEM_PROMPT
# rather than copied, so a rule changed there is changed here, and a test
# checks that every rule is still present.
_TAIL = "End your reply with a line:"
EXTRACT_RULES = """
15. The CONTEXT is given section by section. A section is one passage of the
   manual, read whole. Use only the sections given.
16. Reply with ONE JSON object and nothing else:
   {"found": true, "answer": "<the answer>", "quotes": [{"section": "<section id>", "text": "<words copied exactly from that section>"}]}
   - "section" is the id on the SECTION line the words come from.
   - "text" is copied character for character from the "text:" of that
     section: same words, same digits, same punctuation. Do not join two
     places into one quote, and do not shorten with "...". Each quote is one
     sentence, table row or short passage; give as many quotes as the answer
     needs, no more.
   - Every figure, limit, rate, date and condition in the answer must appear
     in a quote. A figure that is in no quote is a figure you may not state.
   - If the context does not answer the question, reply
     {"found": false, "answer": "<the one sentence rule 4 asks for>", "quotes": []}
   - "answer" follows rules 1-14: the manual and clause are named in its own
     words (rule 2). Do not write a CITATIONS line.
17. A figure answers the question only if the sentence it comes from is
   about what the question asks: the same role or level of approval, the
   same product or programme, the same unit (per loan, per member, per
   branch, per year). A figure for a neighbouring role, level, unit or
   period is NOT the answer, however close: reply found=false (rule 4)
   rather than offer it.
"""
SYSTEM = generate.SYSTEM_PROMPT.split(_TAIL)[0].rstrip() + "\n" + EXTRACT_RULES


def context_block(secs, corpus, budget):
    """The sections' text for the prompt, in order, while they fit in
    `budget` characters. -> (text, [sections used], [sections left out])"""
    used, left, parts, total = [], [], [], 0
    for s in secs:
        chunks = chunk_records(s)
        head = f"=== SECTION {s['id']} ({s['manual_id']}"
        tw = corpus.twin(s)
        if tw:
            head += f"; the same text is printed in {tw['manual_id']} {tw['id']}"
        head += ")"
        if s.get("extraction_confidence") == UNVERIFIED:
            head += " [extraction unverified: figures may be mis-read]"
        body = generate.format_context(chunks)
        piece = head + "\n" + body
        if used and total + len(piece) > budget:
            left.append(s)
            continue
        used.append(s)
        parts.append(piece)
        total += len(piece)
    return SEP.join(parts), used, left


def extract_user(question, ctx, extra="", problem=""):
    more = f"{extra}\n\n" if extra else ""
    fix = (f"--- YOUR PREVIOUS REPLY WAS REJECTED\n{problem}\nReply again, "
           f"copying quotes exactly and stating only figures that are in a "
           f"quote.\n\n" if problem else "")
    return f"{ctx}\n\n{more}{fix}--- QUESTION\n{question}\n"


# ------------------------------------------------------------- the checks
_NUM = re.compile(r"\d+(?:\.\d+)?")
_CITE_NUM = re.compile(r"(?:§|clause|ধারা)\s*[\d.]+|\b(?:dabi_2025|progoti|"
                       r"livestock_grow_2026)\b", re.I)
_LIST_MARK = re.compile(r"(?m)^\s*\d+[.)]\s")


def numbers_in(text):
    """The numbers a text states, digits folded and groups stripped (canon).
    Clause references, manual names and list markers are not figures."""
    t = canon(text or "")
    t = _CITE_NUM.sub(" ", t)
    t = _LIST_MARK.sub("", t)
    return _NUM.findall(t)


def check(answer, quotes, chosen, corpus):
    """-> [problem]. A quote must be in its section word for word; every
    number in the answer must be in a quote. Whitespace and digit systems
    are folded on both sides (canon); nothing else is."""
    problems = []
    ids = {s["id"] for s in chosen}
    ids |= {s.get("twin") for s in chosen if s.get("twin")}
    if not quotes:
        problems.append("there are no quotes")
    qtext = []
    for q in quotes:
        sid = str((q or {}).get("section") or "").strip()
        text = str((q or {}).get("text") or "")
        if sid not in ids or sid not in corpus.by_id:
            problems.append(f"quote names section {sid!r}, which was not given")
            continue
        flat = _squash(text)
        if len(flat) < 6:
            problems.append(f"a quote is too short to check: {text[:40]!r}")
        elif flat not in corpus.by_id[sid]["_canon"]:
            problems.append(f"this quote is not in section {sid} word for "
                            f"word: {text[:90]!r}")
        qtext.append(text)
    have = set()
    for t in qtext:
        have.update(numbers_in(t))
    missing = sorted({n for n in numbers_in(answer) if n not in have})
    if missing:
        problems.append("these numbers in the answer are in no quote: "
                        + ", ".join(missing))
    return problems


def cites_of(quotes, chosen, corpus):
    """["manual_id §clause", ...] for the chunks the verified quotes sit in,
    and the chunks themselves with the quote as their text. A quote may span
    chunks: it is credited to every chunk it overlaps. A twin's manual is
    cited too, with its own clause number."""
    cites, shown = [], []
    seen = set()
    by_id = {s["id"]: s for s in chosen}
    for q in quotes:
        sec = by_id.get(q["section"]) or corpus.by_id.get(q["section"])
        if not sec:
            continue
        flat = _squash(q["text"])
        hit = [sp for sp in sec["chunks"]
               if flat and flat in _squash(span_text(sec, sp))]
        if not hit:                     # spans chunks: first and last words
            words = flat.split()
            head, tail = " ".join(words[:5]), " ".join(words[-5:])
            hit = [sp for sp in sec["chunks"]
                   if head in _squash(span_text(sec, sp))
                   or tail in _squash(span_text(sec, sp))]
        for sp in hit:
            for sec2, sp2 in _with_twin(sec, sp, corpus):
                c = (f"{sec2['manual_id']} §{sp2['clause']}"
                     if sp2["clause"] else None)
                if c and c not in cites:
                    cites.append(c)
                key = (sp2["chunk_id"], q["text"])
                if key in seen:
                    continue
                seen.add(key)
                rec = chunk_records(sec2)[sec2["chunks"].index(sp2)]
                rec["display_text"] = q["text"]
                rec["quote_section"] = sec2["id"]
                shown.append(rec)
    return cites, shown


def _with_twin(sec, sp, corpus):
    yield sec, sp
    tw = corpus.twin(sec)
    if tw and sp.get("dup_group"):
        for sp2 in tw["chunks"]:
            if sp2.get("dup_group") == sp["dup_group"]:
                yield tw, sp2
                break


# ------------------------------------------------------------- the answer
def context_budget(question, extra=""):
    """Characters left for the sections once the extractor's system prompt,
    the question and the status/language blocks are counted (plus 400 for
    the prompt's own labels and a retry's error note)."""
    return max(PROMPT_CHARS - (len(SYSTEM) + len(question) + len(extra)
                               + 400), 0)


def estimate_tokens(question, secs, corpus):
    """Billed tokens one answer will cost: (step_a, step_b). An estimate from
    generate.CHARS_PER_TOKEN, the reserved completions included, used by the
    preflight; the measured figures are in meta."""
    _mode, system, user, _ids = route_prompt(question, [], corpus)
    a = (len(system) + len(user)) / generate.CHARS_PER_TOKEN \
        + ROUTER_MAX_TOKENS
    ctx, _u, _l = context_block(secs, corpus, context_budget(question))
    b = (len(SYSTEM) + len(ctx) + len(question)
         ) / generate.CHARS_PER_TOKEN + EXTRACT_MAX_TOKENS
    return int(a), int(b)


def budget(provider, model, need):
    """-> (ok, message): does `need` fit in what is left of today's bucket for
    this model? The ledger is generate's own; the limit is per model."""
    limit = generate.TPD_LIMIT.get(provider)
    if not limit:
        return True, f"no TPD limit recorded for provider {provider!r}"
    used = generate.ledger_used(provider, model)
    ok = need <= limit - used
    msg = (f"token budget {provider}:{model} -- used {used:,}/{limit:,} "
           f"today, {limit - used:,} left; this step needs ~{need:,}")
    return ok, msg if ok else msg + "\n  REFUSING TO START."


def _extract(question, secs, extra, corpus, complete_guarded):
    """One reading of `secs`: up to two calls, the second told what was
    wrong with the first. -> dict(verdict, reply, quotes, used, left,
    tries, problem)

    verdict: "verified"    every quote is in its section and every figure
                           in a quote
             "unverified"  the model answered, but after the retry a check
                           still fails: the answer is shown with a note to
                           check it, and only the quotes that passed -- if
                           at least one did
             "not_found"   the model says these sections do not answer it
             "failed"      no usable reply

    SHOWN, NOT HIDDEN (2026-12-10). The priority now is answering nearly
    every question; an answer the checks cannot fully confirm is shown with
    a warning rather than replaced by "not found". The forbidden-figure
    filter and the post-filter still run on it in app.ask."""
    ctx, used, left = context_block(secs, corpus,
                                    context_budget(question, extra))
    problem, tries, reply, quotes = "", [], None, []
    for _attempt in (1, 2):
        user = extract_user(question, ctx, extra, problem)
        text, mmeta = complete_guarded(SYSTEM, user)
        tries.append(mmeta)
        got = parse_json(text)
        if got is None:
            problem = "the reply was not one JSON object"
            continue
        reply = got
        quotes = [q for q in (reply.get("quotes") or [])
                  if isinstance(q, dict)]
        if reply.get("found") is not True:
            return dict(verdict="not_found", reply=reply, quotes=[],
                        used=used, left=left, tries=tries, problem="")
        problems = check(str(reply.get("answer") or ""), quotes, used,
                         corpus)
        if not problems:
            return dict(verdict="verified", reply=reply, quotes=quotes,
                        used=used, left=left, tries=tries, problem="")
        problem = "; ".join(problems)[:700]
    # Shown with a note only if at least ONE quote is the manual's own words:
    # an answer resting on nothing the manual says is not shown at all.
    good = [q for q in quotes if quote_ok(q, used, corpus)]
    if (reply and reply.get("found") is True and good
            and str(reply.get("answer") or "").strip()):
        return dict(verdict="unverified", reply=reply, quotes=good,
                    used=used, left=left, tries=tries, problem=problem)
    return dict(verdict="failed", reply=reply, quotes=[], used=used,
                left=left, tries=tries, problem=problem)


def quote_ok(q, chosen, corpus):
    """Is this one quote in its section word for word?"""
    sid = str((q or {}).get("section") or "").strip()
    ids = {s["id"] for s in chosen} | {s.get("twin") for s in chosen}
    if sid not in ids or sid not in corpus.by_id:
        return False
    flat = _squash(str(q.get("text") or ""))
    return len(flat) >= 6 and flat in corpus.by_id[sid]["_canon"]


def answer_one(row, floor=None, system=None, glossary=False,
               registry_rules=True, corpus=None, complete=None):
    """-> (answer_record, meta_record), the shape generate.answer_one returns.

    `row` carries what the page has: question_bn, question_id, answer_lang,
    chunks (Plan.chunks) and sections (Plan.sections). `floor` and `glossary`
    are accepted and unused: there is no score to floor, and the glossary is
    measured-not-adopted.

    THE REGISTRY RUNS ON BOTH SIDES OF THE MODEL, as in generate.answer_one:
    a question whose answer has been withdrawn is answered from data/registry
    alone and the sections are never sent; the registry's rules, the
    programme label and clean-up then shape what comes back.
    """
    corpus = corpus or load()
    def complete_guarded(s, u):
        return generate.complete_guarded(s, u, max_tokens=EXTRACT_MAX_TOKENS)
    if complete is not None:
        complete_guarded = lambda s, u: complete(s, u)      # noqa: E731
    chunks = row.get("chunks") or []
    secs = row.get("sections") or []
    question = row["question_bn"]
    lang = row.get("answer_lang")
    base = {"id": row["question_id"], "top_fused": 1.0 if chunks else 0.0,
            "n_chunks": len(chunks), "wrapper": True}
    reg = None
    if registry_rules:
        import registry as _registry
        reg = _registry.load()
        if reg.withheld_for(question, chunks):
            text, cites, rmeta = _registry.apply_rules(
                question, "", [], chunks, reg, lang=lang)
            return ({"id": row["question_id"], "answer": text,
                     "citations": cites},
                    dict(base, floor_fired=False, model=None, provider=None,
                         retries=0, prompt_tokens=None, output_tokens=None,
                         **rmeta))

    abstained = not chunks
    shown = []
    if abstained:
        answer, cites = (generate.ABSTAIN_TEXT_EN if lang == "en"
                         else generate.ABSTAIN_TEXT), []
        meta = dict(floor_fired=True, abstain_reason="the router chose no "
                    "section; no extraction call made", model=None,
                    provider=None, retries=0, prompt_tokens=None,
                    output_tokens=None)
    else:
        extra = "\n\n".join(b for b in (
            generate.status_block(question, reg),
            generate.language_block(question, lang)) if b)
        t0 = time.time()
        r = _extract(question, secs, extra, corpus, complete_guarded)
        looks = [r]
        # THE SECOND LOOK (2026-12-10). The chosen sections did not hold the
        # answer: read the next best word matches once before saying so.
        # One more call, and only for a "not found".
        reserve = [x for x in (row.get("reserve") or [])
                   if x["id"] not in {u["id"] for u in r["used"]}]
        if r["verdict"] == "not_found" and reserve:
            r2 = _extract(question, reserve[:RESERVE], extra, corpus,
                          complete_guarded)
            looks.append(r2)
            if r2["verdict"] in ("verified", "unverified"):
                r = r2
        tries = [m for x in looks for m in x["tries"]]
        verdict, used, quotes = r["verdict"], r["used"], r["quotes"]
        cmeta = {}
        if verdict in ("verified", "unverified"):
            answer = str(r["reply"]["answer"]).strip()
            cites, shown = cites_of(quotes, used, corpus)
            # the chunks of the sections the answer came from, so the
            # registry rules and the programme label read what was read
            chunks = [c for s in used for c in chunk_records(s)]
            answer, cmeta = generate.clean_answer(answer, cites, chunks,
                                                  question, lang)
        else:
            answer, cites = (generate.ABSTAIN_TEXT_EN if lang == "en"
                             else generate.ABSTAIN_TEXT), []
        last = tries[-1]
        meta = dict(floor_fired=False,
                    **{k: v for k, v in last.items()
                       if k not in ("prompt_tokens", "output_tokens")})
        meta.update(cmeta)
        meta.update(
            prompt_tokens=sum(m.get("prompt_tokens") or 0 for m in tries)
            or None,
            output_tokens=sum(m.get("output_tokens") or 0 for m in tries)
            or None,
            verify=verdict, verify_problem=r["problem"],
            extract_attempts=len(tries), second_look=len(looks) > 1,
            extract_guards=[m.get("guard") for m in tries],
            extract_seconds=round(time.time() - t0, 2),
            sections_sent=[s["id"] for x in looks for s in x["used"]],
            sections_answered=[s["id"] for s in used]
            if verdict in ("verified", "unverified") else [],
            sections_left_out=[s["id"] for s in r["left"]],
            quotes=[{"section": q.get("section"), "text": q.get("text")}
                    for q in quotes])

    if registry_rules:
        import registry as _registry
        answer, cites, rmeta = _registry.apply_rules(
            question, answer, cites, chunks, reg, abstained=abstained,
            lang=lang)
        meta.update(rmeta)
    from gold_eval import is_abstention
    labelled = (answer if is_abstention(answer)
                else generate.programme_label(answer, cites, chunks,
                                              question, lang))
    meta["programme_label"] = labelled != answer
    if meta.get("verify") == "unverified":
        import ui_strings
        labelled += "\n\n" + ui_strings.t("answer_unverified",
                                           "en" if lang == "en" else "bn")
    meta["quote_chunks"] = shown
    return ({"id": row["question_id"], "answer": labelled,
             "citations": cites}, dict(base, **meta))


def answer(question, lang=None, hints=None, question_id="W-0",
           corpus=None, complete=None):
    """Both steps. -> (answer_record, meta). For evaluation; the page uses
    plan() and answer_one() so it can run its guards between them."""
    corpus = corpus or load()
    p = plan(question, lang, hints, corpus, complete)
    row = {"question_id": question_id, "question_bn": question,
           "answer_lang": lang, "chunks": p.chunks, "sections": p.sections,
           "reserve": p.reserve}
    a, meta = answer_one(row, corpus=corpus, complete=complete)
    meta.update(p.meta)
    return a, meta
