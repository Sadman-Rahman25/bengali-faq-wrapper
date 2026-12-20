"""The chat engine: the question to the model with a BRAC Microfinance
instruction prompt and, when the manual has matching passages, the few that
match best.

    answer(question, lang)  ->  (answer_record, meta)

WHY (the project owner, 2026-12-14): "forget the manual -- send the
question to Groq or Claude with an API key, and a harness so the answers are
about BRAC, especially BRAC Microfinance." One small call per question.

HYBRID (the owner chose options 2 and 3, 2026-12-15). With no manual text at
all, 9 of 10 gold questions came back "not known": most ask who approves
something or what a clause says, which only the manual holds. So:
  - the word match (wrapper's BM25) picks the best-matching passages --
    EXCERPT_CHUNKS of them, at most EXCERPT_CHARS characters -- and they go
    with the question (~3,000 tokens a call, ~50 answers a day on Groq's free
    tier, against ~250 with none);
  - if they answer it the model starts [MANUAL], answers from them and
    labels each fact [M1], [M2]...; the labels become the citations, and only
    figures printed in those passages survive;
  - if not it starts [GENERAL]: general BRAC and Bangladesh microfinance
    knowledge. Who approves something or how a procedure runs may be given
    as usual practice ("usually"), never as BRAC's rule (option 3). Figures
    are still dropped.

THE FIGURE GUARD (drop_figures). On G-217 (2026-12-14) the model, with no
manual, gave the Aroggo loan "usually 6 to 24 months" and "about 1-2%":
invented, and on no forbidden list. Any sentence stating an amount, rate or
period is dropped unless every number in it is printed in the passages sent
and the answer is a [MANUAL] one. Off-topic questions get [OFF_TOPIC] and the
fixed "chat_off_topic" text; [UNKNOWN] (nothing useful to say) the fixed
"chat_unknown" text, after the registry's status line if any. A general
answer carries the "answer_general" note; a manual one "chat_manual_note".

NO "BRANCH MANAGER" IN THE FIXED TEXTS. They point to "your supervisor":
G-213's gold forbids শাখা ব্যবস্থাপক (the Progoti approver is the Area
Manager), so a note naming the Branch Manager failed that question.

WHAT STILL RUNS AROUND IT, unchanged: in app.ask the reviewed FAQ (human-
checked answers, no tokens) and the answer cache come first; here the
registry's product status (e.g. Sadhin suspended) goes into the prompt and
its rules run on the reply; then app.ask's post-filter and forbidden figures.

PROVIDER. Groq by default (free tier). generate also has an "anthropic"
backend: BFA_CHAT_PROVIDER=anthropic and BFA_CHAT_MODEL switch to Claude --
which has no free tier.
"""
import os
import re
import time

import bnnorm

import generate

PROVIDER = os.environ.get("BFA_CHAT_PROVIDER", "groq").strip().lower()
MODEL = os.environ.get("BFA_CHAT_MODEL", "openai/gpt-oss-120b").strip()
# WHEN MODEL'S LIMIT IS REACHED (2026-12-20: the owner's test showed "Live
# answers are paused" with no other way to answer). Groq's free limits --
# 8,000 tokens a minute, 200,000 a day -- are per MODEL, so another model has
# its own. These are tried in order after MODEL; empty turns it off.
FALLBACK_MODELS = tuple(m.strip() for m in os.environ.get(
    "BFA_CHAT_FALLBACK", "openai/gpt-oss-20b").split(",") if m.strip())
MAX_TOKENS = 1500
EXCERPT_CHUNKS = 3          # passages sent with the question
EXCERPT_CHARS = 4500        # ~1,750 tokens of Bengali (generate.CHARS_PER_TOKEN)

SYSTEM = """You are the BRAC Field Assistant, a helper for BRAC Microfinance field staff in Bangladesh (Branch Managers, Credit Officers, Programme Organisers and other field officers).

What you answer:
- Questions about BRAC and BRAC Microfinance: its programmes, loans, savings, microinsurance, members and groups, field work, branch operations, and general microfinance practice in Bangladesh.
- BRAC Microfinance programme names, written in Bengali or English, are always on topic: Dabi (group financing for women), Progoti (loans for small entrepreneurs), BCUP (বর্গাচাষী উন্নয়ন প্রকল্প, Borga Chashi Unnayan Prokolpo, the tenant farmers' development project), CDP (Crop Diversification Programme), NCDP (North Crop Diversification Programme), SCDP (Second Crop Diversification Programme), and BRAC's loan, savings and insurance products.
- Field roles: CDO is a Community Development Officer (সিডিও).
- "Dabi+" or "দাবি +" is the Dabi programme's own name, not one loan. A question about the "Dabi+ loan" asks about the Dabi programme's loans: never give one loan's figures (such as the 18-month loan's) as "Dabi+"'s.
- Questions may be in Banglish (Bengali in Latin letters): "ke", "kara", "kader" mean who / whom; "koto" how much; "ki" what; "kobe" when; "kivabe" how. They are question words, never names.
- If a question has nothing to do with BRAC, microfinance or the officer's field work, reply with exactly [OFF_TOPIC] and nothing else.

Manual passages: below the question there may be passages from BRAC Microfinance's operation manuals, labelled [M1], [M2] and so on. They are BRAC's official rules.

Start your reply with exactly one of these marks:
[MANUAL] -- the passages answer the question. Answer from them only. Copy figures, role names and rules exactly as the passages print them, and put the passage's label in square brackets right after each fact, e.g. "... approves it [M2]". Write no other note about where a fact came from. Do not add anything the passages do not say. If they answer only part of the question, answer that part and say the rest is not in the passages.
   - A figure belongs only to the product, row or tier it is printed with. Never give one product's figures for another. If the passages have no row or block for the product asked about, say that the operation manual extract does not give its figures.
   - When a row pairs amount bands with their own terms, keep each band with its own term exactly as the row pairs them.
   - If the passages give different rules for different programmes (for example Dabi and Progoti), give each rule with its programme.
   - If a passage spells out a term's full form, use the passage's spelling.
   - Keep every condition exactly as printed, with what it applies to: "(applies only to X)" stays about X.
[GENERAL] -- the passages do not answer it, or there are none. Answer from what you know about BRAC and microfinance in Bangladesh:
   - Who usually approves something, or how a procedure usually runs, may be given as usual practice ("usually" / "সাধারণত"), never as BRAC's exact rule.
   - Never state a figure: no loan ceiling, term, service charge or interest rate, savings amount, instalment, fee, premium, age or income limit, number of days or months -- not even as "about", "around" or a range.
   - Never say what a numbered clause of a BRAC manual says.
[UNKNOWN] -- you have nothing useful and true to say. Write only [UNKNOWN].

How to answer:
1. Be accurate. Never make up a policy, a name or a number. Never expand an abbreviation unless a passage or the lists above give its full form: write it as the question does.
2. In your sentences never use the words "passages" or "excerpts": the reader does not see them. Say "the operation manual" instead, e.g. "the operation manual does not state this figure" / "অপারেশন ম্যানুয়ালে এই তথ্য নেই". This is about your wording only: in a [MANUAL] answer the [M1], [M2] labels after each fact are still required -- they are removed before the reader sees the answer.
3. If a PRODUCT STATUS note is given, it is BRAC's current, official status: follow it, and put it first.
4. Answer in the language of the question. Bengali: Bengali throughout. English: English throughout, with Bengali product names in brackets where useful.
5. No currency symbols such as ₹, Rs or $, and no arrows or symbols such as → or ≥.
6. Be short and practical: a few sentences or a short list, written for a busy field officer.
7. Be respectful and use people-first words: "members", "participants" or "clients", not "beneficiaries"; "people living in poverty", not "the poor"."""


# THE FIGURE GUARD. Rule 2 is not enough on its own: on G-217 (2026-12-14)
# the model gave the Aroggo loan a term of "usually 6 to 24 months" and a
# service charge of "about 1-2%" -- invented, and not on any forbidden list,
# so nothing downstream caught them. The model has no source for any BRAC
# figure, so every sentence holding an amount, rate or period is dropped.
_NUM = "[0-9০-৯][0-9০-৯.,]*"
_DASH = "[-‐‑‒–—]"
_UNIT = ("%|%|শতাংশ|"        # % শতাংশ
         "টাকা|"                       # টাকা
         "লক্ষ|লাখ|"     # লক্ষ লাখ
         "হাজার|কোটি|"  # হাজার কোটি
         "মাস|বছর|দিন|"  # মাস বছর দিন
         "সপ্তাহ|"           # সপ্তাহ
         "কিস্তি|"           # কিস্তি
         r"tk\b|taka|lakh|lac|thousand|crore|percent|"
         r"months?\b|years?\b|days?\b|weeks?\b|instal?ments?\b")
FIGURE = re.compile(
    rf"(?:{_NUM}\s*(?:{_DASH}|থেকে|to)?\s*)?{_NUM}\s*(?:{_UNIT})"
    rf"|(?:\btk\.?|৳)\s*{_NUM}", re.I)
_UNIT_AFTER = re.compile(
    "[\\s\u2010\u2011-]*(?:" + _UNIT + "|lakhs?|lacs?|thousand|crore|"
    "\u09b2\u0995\u09cd\u09b7|\u09b2\u09be\u0996|\u09b9\u09be\u099c\u09be\u09b0|"
    "\u0995\u09cb\u099f\u09bf|\u099f\u09be\u0995\u09be)", re.I)   # লক্ষ লাখ হাজার কোটি টাকা
_SENT = re.compile(r"(?<=[।.!?])\s+")
_BULLET = re.compile("^\\s*(?:[-*•–]|[0-9০-৯]+[.)])\\s*")
MARK = re.compile(r"[\[(\u3010\uff3b]\s*(UNKNOWN|OFF_TOPIC)\s*[\])\u3011\uff3d]", re.I)
# The model writes its marks and labels in more than one bracket: (M1),
# 【M1】, [ M1 ] (2026-12-15: five answers lost their citations and figures
# because only [M1] was read). Any of [ ( 【 ［ with any spacing is accepted.
_OPEN, _CLOSE = "[\\[(\u3010\uff3b]", "[\\])\u3011\uff3d]"
MODE = re.compile(rf"^\s*{_OPEN}\s*(MANUAL|GENERAL)\s*{_CLOSE}\s*", re.I)
LABEL = re.compile(rf"\s*{_OPEN}\s*M\s*([0-9\u09e6-\u09ef]+)\s*{_CLOSE}")


_MULT = {"\u09b2\u0995\u09cd\u09b7": 1e5, "\u09b2\u09be\u0996": 1e5,      # লক্ষ লাখ
         "lakh": 1e5, "lac": 1e5, "lakhs": 1e5,
         "\u09b9\u09be\u099c\u09be\u09b0": 1e3, "thousand": 1e3,             # হাজার
         "\u0995\u09cb\u099f\u09bf": 1e7, "crore": 1e7}                       # কোটি
_VAL = re.compile(r"(\d+(?:[.,]\d+)*)\s*(" + "|".join(
    sorted(map(re.escape, _MULT), key=len, reverse=True)) + r")?", re.I)


_RANGE = re.compile("\\s*(?:[-\u2010-\u2014/]|to|\u09a5\u09c7\u0995\u09c7)\\s*", re.I)  # থেকে


_GROUP_SPACE = re.compile("(?<=\\d)[\u202f\u00a0\u2009\u2007](?=\\d{2,3}(?!\\d))")

# NUMBERS IN WORDS. "twenty thousand up to five lakh" (M-001.en) and
# "মেয়াদ এক বছরের মধ্যে" (G-217, 2026-12-17) passed the figure guard, which
# looked for digits. Number words are read as digits for the guard's checks
# only; the answer keeps its wording.
_EN_NUM = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100, "a hundred": 100,
    "half": 0.5}
_BN_NUM = {                        # spelled with escapes: some carry a nukta
    "\u098f\u0995": 1, "\u09a6\u09c1\u0987": 2, "\u09a4\u09bf\u09a8": 3,
    "\u099a\u09be\u09b0": 4, "\u09aa\u09be\u0981\u099a": 5,
    "\u099b\u09af\u09bc": 6, "\u09b8\u09be\u09a4": 7, "\u0986\u099f": 8,
    "\u09a8\u09af\u09bc": 9, "\u09a6\u09b6": 10, "\u09ac\u09be\u09b0\u09cb": 12,
    "\u0986\u09a0\u09be\u09b0\u09cb": 18, "\u09ac\u09bf\u09b6": 20,
    "\u099a\u09ac\u09cd\u09ac\u09bf\u09b6": 24, "\u09a4\u09bf\u09b0\u09bf\u09b6": 30,
    "\u099b\u09a4\u09cd\u09b0\u09bf\u09b6": 36, "\u09aa\u099e\u09cd\u099a\u09be\u09b6": 50,
    "\u09a6\u09c7\u09a1\u09bc": 1.5, "\u0986\u09a1\u09bc\u09be\u0987": 2.5}
_EN_WORDS = re.compile(r"\b(" + "|".join(sorted(map(re.escape, _EN_NUM), key=len,
                                                reverse=True)) + r")(?:[\s-]+("
                       + "|".join(k for k, v in _EN_NUM.items() if 0 < v < 10)
                       + r"))?\b", re.I)
_BN_WORDS = None


def words_to_digits(text):
    """Number words as digits: "twenty thousand" -> "20 thousand",
    "এক বছর" -> "1 বছর". Bengali is matched on canon text."""
    global _BN_WORDS
    if _BN_WORDS is None:
        _BN_WORDS = re.compile(
            "(?<![\u0980-\u09ff])(" + "|".join(
                bnnorm.canon_pattern(w) for w in sorted(_BN_NUM, key=len,
                                                        reverse=True))
            + ")(?![\u0980-\u09ff])")
    canon_bn = {bnnorm.canon(k): v for k, v in _BN_NUM.items()}

    # Only a number word with a unit or amount word after it is a figure:
    # "only one loan per household" (M-001.en) is not, nor "প্রযোজ্য নয়"
    # ("not applicable": নয় is also "nine") -- 2026-12-18.
    def unit_after(m):
        return bool(_UNIT_AFTER.match(m.string, m.end()))

    def en(m):
        if not unit_after(m):
            return m.group(0)
        v = _EN_NUM[m.group(1).lower()] + (_EN_NUM[m.group(2).lower()]
                                          if m.group(2) else 0)
        return f"{v:g}"
    text = _EN_WORDS.sub(en, text)
    t = bnnorm.canon(text)
    return _BN_WORDS.sub(
        lambda m: (f"{canon_bn.get(bnnorm.canon(m.group(1)), 0):g}"
                   if unit_after(m) else m.group(0)), t)


def _values(text, collapse=True):
    """The amounts a text states, as values: "Tk 50,000", "50 thousand" and
    "৫০ হাজার" are all 50000, and "১.৫ লক্ষ" and "১ লক্ষ ৫০ হাজার" both
    150000. English answers lost correct manual amounts when "Tk 50,000"
    (50000) was compared with the manual's "৫০ হাজার" (read as 50) --
    M-004.en, M-008.en, M-009.en, M-010.en (2026-12-17).

    collapse=True (an answer's sentence): "১ লক্ষ ৫০ হাজার" gives only the
    sum. collapse=False (a passage): the parts and the sum, so either way of
    writing it is found."""
    import wrapper
    t = wrapper.canon(words_to_digits(text or ""))
    # "50 000", "1 00 000": groups split by a narrow or no-break space
    # (U+202F, U+00A0, U+2009, U+2007) -- M-008.en, M-009.en (2026-12-17)
    # were read as 50 and 0 and their correct amounts dropped.
    t = _GROUP_SPACE.sub("", t)
    t = wrapper._CITE_NUM.sub(" ", t)
    t = wrapper._LIST_MARK.sub("", t)
    found, gaps = [], []
    for m in _VAL.finditer(t):
        raw = m.group(1)
        num = raw.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{2,3})+", raw) \
            else raw.replace(",", ".") if raw.count(",") == 1 and \
            len(raw.split(",")[1]) != 3 else raw.replace(",", "")
        try:
            v = float(num)
        except ValueError:
            continue
        mult = _MULT.get((m.group(2) or "").lower(), 1)
        found.append([v, mult, m.start(), m.end()])
    # A range shares its unit: "১–৩ লক্ষ", "1 to 3 lakh", "১ থেকে ৩ লক্ষ" is
    # 100000 to 300000, not 1 and 300000 (M-006.banglish, 2026-12-17: a
    # correct "১–৩ লক্ষ" was dropped as an unknown "1").
    for a, b in zip(found, found[1:]):
        # ...but only when the first is the smaller number: "২০,০০০ থেকে ৫
        # লক্ষ" is 20000 to 500000, not 2,000,000,000 (M-004, 2026-12-18)
        if (a[1] == 1 and b[1] > 1 and a[0] < b[0]
                and _RANGE.fullmatch(t[a[3]:b[2]])):
            a[1] = b[1]
    found = [(round(v * mult, 2), mult, a, e) for v, mult, a, e in found]
    out = set()
    i = 0
    while i < len(found):
        v, mult, _a, end = found[i]
        nxt = found[i + 1] if i + 1 < len(found) else None
        # "১ লক্ষ ৫০ হাজার" is one amount -- but only with nothing but space
        # between: "১ লক্ষ, ৫০ হাজার থেকে ৩ লক্ষ" is two bands (M-008.banglish,
        # 2026-12-17: joined across the comma into 150000 and dropped).
        if (nxt and mult > nxt[1] > 1 and not t[end:nxt[2]].strip()):
            out.add(round(v + nxt[0], 2))
            if not collapse:
                out.update((v, nxt[0]))
            i += 2
            continue
        out.add(v)
        i += 1
    return out


def _numbers(text):
    """Kept for callers outside: the passage's values, every way of
    writing them."""
    return _values(text, collapse=False)


# WHICH PRODUCT A LINE IS ABOUT. The figure guard checked only that a
# number was printed somewhere in the passages sent, and three answers moved
# printed figures to the wrong loan (2026-12-17): the Prottasha loan's terms
# given as the Dabi general loan's, the 18-month loan's row given as
# "Dabi+". A line whose text starts with a product's name (a table row
# "ওয়াশ লোন — ...", a heading "দাবি + সাধারণ লোন:", "১. প্রত্যাশা লোন:")
# starts that product's block; the lines after it belong to it until the
# next such line, across the passages of one section in order. A product
# named mid-sentence ("বাধ্যতামূলক সাধারণ সঞ্চয়") does not start a block.
_LEAD = re.compile("^\\s*(?:[-*\u2022\u2013]|[0-9\u09e6-\u09ef]+[.)]|"
                   "[\u0995-\u09b9][.)])?\\s*")
_OWNERS = {}


def _line_owner(line, products):
    t = bnnorm.canon(line)
    t = t[_LEAD.match(t).end():]
    for p in products:
        if p.get("_rx") is not None and p["_rx"].match(t):
            return p["product_id"]
    return None


def owned_lines(text, start, products):
    """-> [(owner, line)] for a passage's text, the first lines belonging to
    `start` (the product whose block the passage opens inside)."""
    out, owner = [], start
    for line in text.splitlines():
        owner = _line_owner(line, products) or owner
        out.append((owner, line))
    return out


def chunk_owners(reg):
    """chunk_id -> (owner at its start, [(owner, line)]) over the corpus,
    worked out once per registry."""
    import wrapper
    key = id(reg)
    if key not in _OWNERS:
        corpus, table = wrapper.load(), {}
        for sec in corpus.sections:
            owner = None
            for sp in sec["chunks"]:
                lines = owned_lines(wrapper.span_text(sec, sp), owner,
                                    reg.products)
                table[sp["chunk_id"]] = (owner, lines)
                if lines:
                    owner = lines[-1][0]
        _OWNERS.clear()
        _OWNERS[key] = table
    return _OWNERS[key]


def allowed_values(used, reg, product_ids):
    """The values a [MANUAL] answer may state: every amount printed in the
    passages it cites -- but when the question names products, only from
    lines outside any other product's block."""
    vals = set()
    owners = chunk_owners(reg) if (reg is not None and product_ids) else {}
    for c in used:
        if not product_ids or c["chunk_id"] not in owners:
            vals |= _values(c["display_text"], collapse=False)
            continue
        start = owners[c["chunk_id"]][0]
        for owner, line in owned_lines(c["display_text"], start,
                                       reg.products):
            if owner is None or owner in product_ids:
                vals |= _values(line, collapse=False)
    return vals


def _window(text, room, rx=None):
    """At most `room` characters of a passage. When it is too long, the part
    around the first match of `rx` (the product the question names), from the
    start of that line; otherwise its head. M-008 (2026-12-15): the WASH
    amounts sit deep in a long product table and were cut off."""
    if len(text) <= room:
        return text
    m = rx.search(text) if rx is not None else None
    if not m:
        return text[:room]
    start = text.rfind("\n", 0, m.start()) + 1
    start = max(0, min(start, len(text) - room))
    return text[start:start + room]


def excerpts(question, k=EXCERPT_CHUNKS, budget=EXCERPT_CHARS, reg=None):
    """The manual passages for the question. -> [chunk record]
    (wrapper.chunk_records shape), at most k, together at most `budget`
    characters.

    PRODUCTS FIRST. A product the registry finds in the question (in any
    script: WASH loan, ওয়াশ লোন) brings the passage of its own clause that
    names it, cut around that name. The word match alone sent the same
    "loan" passages to 17 of 20 English and Banglish questions and almost
    never the product table that holds the answers (2026-12-15).

    Then the word match (wrapper's BM25) fills the rest; [] from it when it
    cannot read the question. A twin's copy of a passage already taken is
    skipped, and a question naming only Progoti or only Dabi reads only that
    programme's manual (plus the others, e.g. Livestock Grow)."""
    import wrapper
    corpus = wrapper.load()
    bm, spans = wrapper._chunk_bm25(corpus)
    named = wrapper.programmes_named(question) & {"progoti", "dabi"}
    other = ({"progoti", "dabi"} - named) if len(named) == 1 else set()
    out, groups, taken, total = [], set(), set(), 0

    def take(sec, sp, rx=None):
        nonlocal total
        if sp["chunk_id"] in taken or (
                sp.get("dup_group") and sp["dup_group"] in groups):
            return False
        room = budget - total
        if room < 300 or len(out) == k:
            return False
        rec = wrapper.chunk_records(sec)[sec["chunks"].index(sp)]
        text = re.sub(r"[ \t]+", " ", rec["display_text"]).strip()
        rec["display_text"] = _window(text, room, rx)
        total += len(rec["display_text"])
        out.append(rec)
        taken.add(sp["chunk_id"])
        if sp.get("dup_group"):
            groups.add(sp["dup_group"])
        return True

    products = reg.products_named(question)[:2] if reg is not None else []
    owners = chunk_owners(reg) if products else {}
    where = {sp["chunk_id"]: (sid, sp) for sid, sp in spans}
    for prod in products:
        pid, rx = prod["product_id"], prod.get("_rx")
        # The passages holding a line of this product's block: its table row,
        # or the features that follow its heading in the next passage (the
        # Dabi general loan's ceiling and term sit after the passage that
        # names it, 2026-12-17).
        hits = []
        for cid, (_start, lines) in owners.items():
            mine = [ln for o, ln in lines if o == pid]
            if not mine or cid not in where:
                continue
            sid, sp = where[cid]
            sec = corpus.by_id[sid]
            if sec.get("manual") in other:
                continue
            digits = sum(len(re.findall("[0-9\u09e6-\u09ef]", ln))
                         for ln in mine)
            own = (sec.get("manual") == prod.get("manual")
                   and sp.get("clause") == prod.get("clause"))
            hits.append((not own, -digits, spans.index((sid, sp)), sid, sp))
        hits.sort(key=lambda h: h[:3])
        for *_k, sid, sp in hits[:2 if len(products) == 1 else 1]:
            take(corpus.by_id[sid], sp, rx)

    if not wrapper.word_match_ok(question):
        return out
    scores = bm.scores(wrapper.match_text(question))
    for i in sorted(range(len(scores)), key=lambda i: -scores[i]):
        if scores[i] <= 0 or len(out) == k:
            break
        sid, sp = spans[i]
        sec = corpus.by_id[sid]
        # A question naming one programme does not read the other's manual:
        # G-213 (Progoti) got Dabi's §3.9.6 too, whose approver differs.
        if sec.get("manual") in other:
            continue
        pref = wrapper.preferred(sec, question, corpus)
        if pref is not sec and sp.get("dup_group"):
            twin = [x for x in pref["chunks"]
                    if x.get("dup_group") == sp["dup_group"]]
            if twin:
                sec, sp = pref, twin[0]
        take(sec, sp)
    return out


def passages_block(chunks):
    parts = []
    for i, c in enumerate(chunks, 1):
        where = c["manual_id"] + (f" §{c['clause_display'] or c['clause']}"
                                  if c.get("clause") else "")
        head = " > ".join(c.get("heading_path") or [])
        parts.append(f"[M{i}] ({where}{'; ' + head if head else ''})\n"
                     f"{c['display_text']}")
    return "\n\n".join(parts)


def _is_heading(line):
    """A heading: ends with ':', or a markdown heading or bold line (also as
    a list item: "- **লোনের পরিমাণ**", M-007.banglish 2026-12-17), or a short
    line of at most 4 words with no sentence end (G-210: "নতুন ঋণ")."""
    t = line.strip()
    if not t:
        return False
    m = _BULLET.match(line)
    body = line[m.end():].strip() if m else t
    if body.endswith((":", "\uff1a")) or body.startswith("#") or (
            body.startswith("**") and body.endswith("**")):
        return True
    return (len(t.split()) <= 4 and not m
            and not t.endswith(("\u0964", ".", "!", "?")))


def _indent(line):
    return len(line) - len(line.lstrip(" \t"))


def drop_figures(text, allowed=frozenset()):
    """-> (text without any sentence that states a figure, sentences dropped).
    A figure sentence stays only if every number in it is in `allowed` (the
    numbers printed in the passages a [MANUAL] answer was given).
    A list item or line left empty goes too, and so does a heading line
    (ending ':') whose list was emptied."""
    dropped, lines = 0, []              # (indent, None) marks a line that went
    for line in text.splitlines():
        if not FIGURE.search(words_to_digits(line)):
            lines.append((_indent(line), line))
            continue
        m = _BULLET.match(line)
        head, body = (line[:m.end()], line[m.end():]) if m else ("", line)
        keep = []
        for sent in _SENT.split(body):
            nums = _values(sent)
            if FIGURE.search(words_to_digits(sent)) and not (
                    allowed and nums and nums <= allowed):
                dropped += 1
            else:
                keep.append(sent)
        rest = " ".join(keep).strip()
        lines.append((_indent(line),
                      head + rest if re.search(r"\w", rest) else None))
    out = []
    for i, (ind, line) in enumerate(lines):
        if line is None:
            continue
        if _is_heading(line):
            after = [x for x in lines[i + 1:] if x[1] is None or x[1].strip()]
            # its own items: the lines indented under it, if it is a list item
            kids = []
            if _BULLET.match(line):
                for x in after:
                    if x[0] <= ind:
                        break
                    kids.append(x)
            if kids:
                if all(x[1] is None for x in kids):
                    continue                    # every item under it went
                out.append(line)
                continue
            went = bool(after) and after[0][1] is None
            nxt = next((x[1] for x in after if x[1] is not None), "")
            if not nxt or _is_heading(nxt) or (
                    went and not _BULLET.match(nxt)):
                continue
        out.append(line)
    return "\n".join(out).strip(), dropped


# THE ROLE HEDGE. Option 3 lets a general answer say who USUALLY approves
# something, never as BRAC's rule -- but G-209, M-005.en, M-009.en and
# M-010.banglish (2026-12-15) named approvers as plain fact. A general-answer
# sentence naming an approval and a role, with no "usually", gets one.
_APPROVE = re.compile("\u0985\u09a8\u09c1\u09ae\u09cb\u09a6\u09a8|\u09ae\u099e\u09cd\u099c\u09c1\u09b0|"
                      r"approv|sanction|authori[sz]", re.I)   # অনুমোদন মঞ্জুর
_ROLE = re.compile("\u09ac\u09cd\u09af\u09ac\u09b8\u09cd\u09a5\u09be\u09aa\u0995|\u09ae\u09cd\u09af\u09be\u09a8\u09c7\u099c\u09be\u09b0|"
                   "\u0985\u09ab\u09bf\u09b8\u09be\u09b0|\u0995\u09b0\u09cd\u09ae\u0995\u09b0\u09cd\u09a4\u09be|"
                   r"manager|officer|organi[sz]er|\bBM\b|\bPO\b|\bCO\b", re.I)
_HEDGE = re.compile(
    "|".join(bnnorm.canon_pattern(w) for w in (
        "\u09b8\u09be\u09a7\u09be\u09b0\u09a3\u09a4",            # সাধারণত
        "\u09b8\u09be\u09a7\u09be\u09b0\u09a3\u09ad\u09be\u09ac\u09c7",  # সাধারণভাবে
        "\u09b8\u099a\u09b0\u09be\u099a\u09b0",                  # সচরাচর
        "\u09b9\u09af\u09bc\u09a4\u09cb"))                        # হয়তো
    + r"|usually|typically|generally|normally|often|may\b|might\b", re.I)


def hedge_roles(text, lang):
    """-> (text, sentences hedged). Each sentence that names an approval and
    a role but no hedge is opened with "সাধারণত" / "Usually,"."""
    n, lines = 0, []
    for line in text.splitlines():
        m = _BULLET.match(line)
        head, body = (line[:m.end()], line[m.end():]) if m else ("", line)
        sents = []
        for sent in _SENT.split(body):
            flat = bnnorm.canon(sent)
            if (_APPROVE.search(flat) and _ROLE.search(flat)
                    and not _HEDGE.search(flat)):
                n += 1
                stripped = sent.lstrip()
                if re.match(r"[A-Za-z]", stripped):
                    keep = stripped if re.match(r"[A-Z]{2}", stripped) \
                        else stripped[:1].lower() + stripped[1:]
                    sent = "Usually, " + keep
                else:
                    sent = "\u09b8\u09be\u09a7\u09be\u09b0\u09a3\u09a4 " + stripped
            sents.append(sent)
        lines.append(head + " ".join(sents))
    return "\n".join(lines), n


# "passages" in a Bengali answer (G-210, G-211, G-217, 2026-12-17: "passages-এ",
# "প্যাসেজগুলোতে") is jargon the reader never saw. Rule 2 forbids it; this
# replaces what slips through with "the manual".
_MANUAL_BN = "\u09ae\u09cd\u09af\u09be\u09a8\u09c1\u09af\u09bc\u09be\u09b2"   # ম্যানুয়াল
_PASSAGE_SUBS = (
    (re.compile(r"\bthe (?:manual )?(?:passages|excerpts) (do not|don't|are not|aren't|do|are)\b",
                re.I), lambda m: "the manual " + {
                    "do not": "does not", "don't": "doesn't", "are not": "is not",
                    "aren't": "isn't", "do": "does", "are": "is"}[m.group(1).lower()]),
    (re.compile(r"\bthe (?:manual )?(?:passages?|excerpts?)\b", re.I), "the manual"),
    (re.compile(r"\b(?:passages?|excerpts?)\b", re.I), "manual"),
    (re.compile("passages?\\s*[-\u2010\u2011]?\\s*\u098f(?![\u0980-\u09ff])"), _MANUAL_BN + "\u09c7"),
    (re.compile("\u09aa\u09cd\u09af\u09be\u09b8\u09c7\u099c(?:\u0997\u09c1\u09b2\u09cb|\u0997\u09c1\u09b2\u09bf)?"
                "(?:\u09a4\u09c7|\u09c7)"), _MANUAL_BN + "\u09c7"),     # প্যাসেজ(গুলো)(তে|ে)
    (re.compile("\u09aa\u09cd\u09af\u09be\u09b8\u09c7\u099c(?:\u0997\u09c1\u09b2\u09cb|\u0997\u09c1\u09b2\u09bf)?"),
     _MANUAL_BN),
)


def no_passage_word(text):
    for rx, rep in _PASSAGE_SUBS[3:]:          # Bengali forms first
        text = rx.sub(rep, text)
    for rx, rep in _PASSAGE_SUBS[:3]:
        text = rx.sub(lambda m, rep=rep: _same_case(
            m.group(0), rep(m) if callable(rep) else rep), text)
    return text


def _same_case(old, new):
    return new[:1].upper() + new[1:] if old[:1].isupper() else new


# "DABI+ LOAN" ASKS WHICH LOAN (the owner's choice A, 2026-12-18). Dabi+
# (দাবি +) is the programme's name, and its loans -- general, 18-month, WASH,
# Projukti, Sadhin -- each have their own amount and term. The model gave the
# 18-month loan's row as "the Dabi+ loan" (M-002.banglish, twice). A question
# about "Dabi+ loan" that names no single loan gets a fixed reply listing the
# programme's loans from the registry, and no model call. "দাবি + কর্মসূচিতে
# ঋণ অনুমোদন ..." (a rule, not a loan) still goes to the model: the loan word
# must follow the "+" directly.
_DABI_PLUS_LOAN = None


def _dabi_plus_loan():
    """The programme's name from productmatch's own tables (no programme
    literal outside productmatch), then "+" / plus, then a loan word."""
    global _DABI_PLUS_LOAN
    if _DABI_PLUS_LOAN is None:
        import productmatch as pm
        bn = dict(pm.PROGRAMME_PATTERNS)["dabi"]
        latin = [re.escape(a.strip()) for a in
                 pm.PROGRAMME_NAMES["dabi"][1].split(";")
                 if a.strip() and a.strip().isascii()]
        _DABI_PLUS_LOAN = re.compile(
            "(?:" + "|".join([bn] + latin) + ")"
            "\\s*(?:\\+|plus|\u09aa\u09cd\u09b2\u09be\u09b8)\\s*"          # প্লাস
            "(?:\u09b2\u09cb\u09a8|\u098b\u09a3|loan|rin)", re.I)    # লোন ঋণ
    return _DABI_PLUS_LOAN


def dabi_plus_which(question, reg, lang):
    """-> the fixed "which loan do you mean?" reply, or None."""
    import ui_strings
    if reg is None or not _dabi_plus_loan().search(bnnorm.canon(question)):
        return None
    if reg.products_named(question):
        return None                         # a single loan is named
    ui = "en" if lang == "en" else "bn"
    names = []
    for p in reg.products:
        if p.get("manual") != "dabi" or p.get("category") != "loan":
            continue
        name = p["name_bn"]
        if ui == "en":
            name = p["name_en"].split("/")[0].strip()
            if p.get("name_en_gloss"):
                name += f" ({p['name_en_gloss']})"
        if p.get("status") == "suspended":
            name += " (" + ui_strings.t("chat_suspended", ui) + ")"
        names.append(name)
    if not names:
        return None
    return ui_strings.t("chat_dabi_plus_which", ui, loans=", ".join(names))


def read_marks(reply):
    """-> (reply, status). status is "off_topic", "unknown" or None. On
    [UNKNOWN] only what came before the mark (a product status line) is kept;
    the caller adds the fixed "not known" text."""
    m = MARK.search(reply)
    if not m:
        return reply, None
    if m.group(1).upper() == "OFF_TOPIC":
        return "", "off_topic"
    return reply[:m.start()].strip(), "unknown"


def prompt_user(question, lang, reg, chunks=()):
    extra = "\n\n".join(b for b in (
        generate.status_block(question, reg),
        generate.language_block(question, lang)) if b)
    passages = (f"--- MANUAL PASSAGES\n{passages_block(chunks)}\n"
                if chunks else "--- MANUAL PASSAGES\n(none matched)\n")
    return ((f"{extra}\n\n" if extra else "")
            + f"--- QUESTION\n{question}\n\n{passages}")


_BARE = re.compile("(?<![A-Za-z])M\\s?([0-9\u09e6-\u09ef]+)(?![0-9A-Za-z])")
_NOTE = re.compile("[(\uff08][^()\uff08\uff09\n]{0,80}?(?<![A-Za-z])M\\s?[0-9\u09e6-\u09ef]+"
                   "(?![0-9A-Za-z])[^()\uff08\uff09\n]{0,80}?[)\uff09]")
_BARE_AFTER = re.compile("(?<=[^\\s\\[(\u3010\uff3b])\\s+M([0-9\u09e6-\u09ef]+)(?=[\\s\u0964.,;:!?]|$)")
_BN_DIGITS = str.maketrans("\u09e6\u09e7\u09e8\u09e9\u09ea\u09eb\u09ec\u09ed\u09ee\u09ef",
                           "0123456789")


def supporting(reply, chunks, reg=None):
    """For a [MANUAL] reply with no label: -> the sent passages that print
    every value the reply states (each value found in at least one of them,
    and only passages that hold one), or [] when the reply states none or
    one is printed nowhere."""
    want = _values(reply)
    if not want or not chunks:
        return []
    pids = set()
    if reg is not None:
        pids = {x["product_id"] for x in reg.products_named(reply)}
    have = [(c, allowed_values([c], reg, pids) if reg is not None
             else _values(c["display_text"], collapse=False)) for c in chunks]
    if not want <= set().union(*(v for _c, v in have)):
        return []
    return [c for c, v in have if v & want]


def read_labels(reply, chunks):
    """-> (reply without [Mn] labels, [cited chunk records]). A label naming
    no passage is dropped."""
    # A parenthetical that only says where a fact came from, "(উপরের তথ্য
    # M2 থেকে নেওয়া হয়েছে)" (G-210, 2026-12-17), is read for its label and
    # removed; so is a bare "M2" after a fact.
    notes = []

    def _note(m):
        notes.extend(_BARE.findall(m.group(0)))
        return ""
    reply = _NOTE.sub(_note, reply)
    reply = _BARE_AFTER.sub(lambda m: f" [M{m.group(1)}]", reply)
    reply += "".join(f" [M{n}]" for n in notes)
    used = []
    for m in LABEL.finditer(reply):
        i = int(m.group(1).translate(_BN_DIGITS)) - 1
        if 0 <= i < len(chunks) and chunks[i] not in used:
            used.append(chunks[i])
    text = LABEL.sub("", reply)
    return re.sub(r"[ \t]+([\u0964.,;:!?])", r"\1", text), used


def cite_of(c):
    return f"{c['manual_id']} §{c['clause']}" if c.get("clause") else None


def answer(question, lang=None, question_id="C-0", complete=None,
           registry_rules=True):
    """-> (answer_record, meta). Raises generate.ProviderError as a call
    does; the caller decides what the reader sees (app.ask)."""
    import registry as _registry
    from gold_eval import is_abstention
    import ui_strings
    reg = _registry.load() if registry_rules else None
    base = {"id": question_id, "engine": "chat", "n_chunks": 0,
            "sections_sent": []}
    if reg is not None and reg.withheld_for(question, []):
        out, cites, rmeta = _registry.apply_rules(
            question, "", [], [], reg, lang=lang)
        return ({"id": question_id, "answer": out, "citations": cites},
                dict(base, model=None, provider=None, verify="registry",
                     prompt_tokens=None, output_tokens=None, **rmeta))
    t0 = time.time()
    if complete is None:
        def complete(s, u):
            return generate.complete_guarded(s, u, max_tokens=MAX_TOKENS)
    which = dabi_plus_which(question, reg if reg is not None
                            else _registry.load(), lang)
    if which:
        meta = dict(base)
        meta.update(verify="general", chat_status="clarify",
                    seconds=round(time.time() - t0, 2), quote_chunks=[],
                    figures_removed=0, roles_hedged=0, n_chunks=0,
                    passages_sent=[], raw_reply="", model_skipped=True,
                    model=None, provider=None, prompt_tokens=0,
                    output_tokens=0)
        return ({"id": question_id, "answer": which, "citations": []}, meta)
    chunks = excerpts(question, reg=reg if reg is not None
                      else _registry.load())
    raw, mmeta = complete(SYSTEM, prompt_user(question, lang, reg, chunks))
    ui = "en" if lang == "en" else "bn"
    reply, status = read_marks((raw or "").strip())
    mode, used, dropped, hedged = "general", [], 0, 0
    if status is None:
        # "50 000" with a narrow or no-break space is written "50,000"
        # before anything reads the numbers: answer_clean, too, read it as
        # 50 and 000 and replaced a whole line (M-001.en, 2026-12-18).
        reply = _GROUP_SPACE.sub(",", reply)
        m = MODE.match(reply)
        if m:
            mode, reply = m.group(1).lower(), reply[m.end():]
        reply, used = read_labels(reply, chunks)
        if not m and used:
            # labelled facts with no mark: 7 of 30 replies (2026-12-18)
            # lost their correct figures as "general" answers
            mode = "manual"
        reply = no_passage_word(reply)
        inferred = False
        if mode == "manual" and not used:
            # 7 of 23 [MANUAL] replies named no passage (2026-12-17), and
            # correct figures were dropped with them (M-006.banglish). The
            # passages that print every value the reply states are its
            # source; with no value to match, it is a general answer.
            used = supporting(reply, chunks, reg)
            inferred = bool(used)
            if not used:
                mode = "general"
        allowed = set()
        if mode == "manual":
            reg_ = reg if reg is not None else _registry.load()
            pids = {x["product_id"] for x in reg_.products_named(question)}
            allowed = allowed_values(used, reg_, pids)
        reply, dropped = drop_figures(reply, allowed)
        hedged = 0
        if mode == "general":
            reply, hedged = hedge_roles(reply, lang)
        if not reply.strip():               # it was nothing but figures
            status = "unknown"
    if status == "off_topic":
        reply = ui_strings.t("chat_off_topic", ui)
    elif status == "unknown":
        # What the model wrote before the mark is dropped: it is either its
        # own "I don't know" (said twice with the fixed text, G-209.v1) or a
        # status line, and registry.apply_rules below puts the official
        # status line first anyway.
        reply, used = ui_strings.t("chat_unknown", ui), []
    reply, cmeta = generate.clean_answer(reply, [], used, question, lang)
    meta = dict(base, **mmeta)
    meta.update(cmeta)
    cites = list(dict.fromkeys(c for c in (cite_of(x) for x in used) if c))
    meta["raw_reply"] = (raw or "")[:4000]   # what the model wrote, for evals
    meta.update(verify="manual" if mode == "manual" and status is None
                else "general",
                seconds=round(time.time() - t0, 2),
                quote_chunks=used, chat_status=status or mode,
                figures_removed=dropped, roles_hedged=hedged,
                labels_inferred=locals().get("inferred", False),
                n_chunks=len(chunks),
                sections_sent=[c["section"] for c in chunks],
                passages_sent=[cite_of(c) or c["chunk_id"] for c in chunks])
    if reg is not None:
        reply, cites, rmeta = _registry.apply_rules(
            question, reply, cites, used, reg, lang=lang)
        meta.update(rmeta)
    if status is None and not is_abstention(reply):
        if dropped:
            reply += "\n\n" + ui_strings.t("chat_figures_removed", ui)
        note = "chat_manual_note" if mode == "manual" else "answer_general"
        reply += "\n\n" + ui_strings.t(note, ui)
        if mode == "manual" and cites:
            reply += " (" + ", ".join(cites) + ")"
    return ({"id": question_id, "answer": reply, "citations": cites}, meta)
