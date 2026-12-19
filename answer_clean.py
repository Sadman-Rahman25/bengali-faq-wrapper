"""The last step before a generated answer is shown (2026-11-29).

FORMATTING ONLY, NEVER A FIGURE. The answer prompt already asks for all of
this (generate.py rules 10-13); this catches what the model lets slip:

  - currency: never ₹, Rs, $ or INR -- "টাকা" in a Bangla answer, "Tk" in
    an English one;
  - no arrows or symbols (→, =>, ~, <, ≥ ...) and no stray markdown (##,
    unpaired **): a sentence or a "label: value" line instead;
  - amounts read naturally: "২৫ হাজার", not "০.২৫ লক্ষ"; "Tk 25,000", not
    "0.25 lakh" -- in the clause's own word, লক্ষ or লাখ;
  - one language: Bangla digits and no English labels in a Bangla answer,
    Western digits and no Bangla glosses in an English one (product names
    keep their existing form: English name, Bengali name in brackets).

THEN THE FIGURES ARE CHECKED. Every figure left in a line must be a value
the clauses state (in any spelling: ৫,০০,০০০ = ৫ লক্ষ = 5 lakh). A line
with a figure that is not -- one the model changed, or one this step could
not make safe -- is replaced by a pointer to the clause, so a wrong number
never reaches the page.

Pure functions; no Streamlit, no I/O beyond registry.load()."""
import re

from bnnorm import fold_digits

BN = "ঀ-৿"
_BN_DIG = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_EN_DIG = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

NUM = r"[0-9০-৯]+(?:,[0-9০-৯]+)*(?:\.[0-9০-৯]+)?"
_LAKH = r"লক্ষ|লাখ|lakhs?|lacs?"
MULT = r"%s|হাজার|thousand|কোটি|crores?" % _LAKH
_MULT_V = (("লক্ষ", 1e5), ("লাখ", 1e5), ("lak", 1e5), ("lac", 1e5),
           ("হাজার", 1e3), ("thousand", 1e3), ("কোটি", 1e7), ("crore", 1e7))
CUR_PRE = r"₹|Rs\.?|INR|\$|৳|BDT|Tk\.?|TK\.?|Taka|টাকা"
CUR_POST = r"টাকা|taka|Taka|TAKA|BDT|INR|Rs\.?|rupees?|৳|₹"
_DASH = r"[–—-]|থেকে|হতে|to"

# an amount, or a range of two, with any currency mark before or after
AMOUNT = re.compile(
    r"(?P<pre>(?:%s)\s*)?(?P<a>%s)(?:\s*(?P<am>%s)(?![%s]))?"
    r"(?:(?P<sep>\s*(?:%s)\s*)(?P<b>%s)(?:\s*(?P<bm>%s))?)?"
    r"(?P<post>\s*(?:%s)(?![A-Za-z]))?"
    % (CUR_PRE, NUM, MULT, "a-z", _DASH, NUM, MULT, CUR_POST),
    re.IGNORECASE)
_COMPARE = re.compile(
    r"(?P<op><=|>=|≤|≥|<|>)\s*(?P<amt>(?:(?:%s)\s*)?%s(?:\s*(?:%s))?"
    r"(?:\s*(?:%s)(?![A-Za-z]))?)" % (CUR_PRE, NUM, MULT, CUR_POST),
    re.IGNORECASE)
# the sign AFTER its amount: "৫,০০,০০০ টাকা ≤ ..." -- the thing on the
# right is at least ৫,০০,০০০ (seen 2026-09-20 in the live app's log)
_COMPARE_AFTER = re.compile(
    r"(?P<amt>(?:(?:%s)\s*)?%s(?:\s*(?:%s))?(?:\s*(?:%s)(?![A-Za-z]))?)"
    r"\s*(?P<op><=|>=|≤|≥|<|>)(?!\s*[0-9০-৯])" % (CUR_PRE, NUM, MULT,
                                                 CUR_POST), re.IGNORECASE)
_FLIP = {"≤": "≥", "<=": ">=", "<": ">", "≥": "≤", ">=": "<=", ">": "<"}
_ARROW = re.compile(r"\s*(?:→|⟶|➔|➜|⇒|=>|->|—>)\s*")
_EQUALS = re.compile(r"\s+=\s+")
_TILDE_RANGE = re.compile(r"(?<=[0-9০-৯])\s*~\s*(?=[0-9০-৯])")
_TILDE = re.compile(r"~\s*")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*(.*?)\s*#*\s*$")
_RULE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_PAIRED = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*(?![\w*])")
_CITE = re.compile(r"§\s*[0-9০-৯]+(?:\.[0-9০-৯]+)*")
_LIST_MARK = re.compile(r"^\s*\(?[0-9০-৯]{1,2}[.)।:]\s+")
_CLAUSE_NO = re.compile(r"(?<![0-9০-৯.])[0-9০-৯]+(?:\.[0-9০-৯]+){2,}")
# a digit run that belongs to a Latin token (dabi_2025, NIBL-1, A4)
_LATIN_NUM = re.compile(r"(?:[A-Za-z_][A-Za-z_]*-?)[0-9][0-9]*")

# KNOWN MISSPELLINGS, corrected in the model's text and reported in ours
# (answer_audit). A spelling fix, not a matcher: no product is identified
# by them (CONVENTIONS rule 2's line exemption). The model copies স্বাধীণ
# from the changelog (D-20261126T054500489557Z).
SPELLING = (("স্বাধীণ", "স্বাধীন"),  # noqa: C2 spelling fix, never a matcher
            ("ফরম(?!া)", "ফর্ম"),
            ("গবাদিপ্রাণী", "গবাদিপ্রাণি"),  # noqa: C2 spelling fix, never a matcher
            # the model's misspellings of product names (answer sweep,
            # 2026-11-29: L-03, and "sadhin" taken from a Banglish question)
            ("প্রোগতি", "প্রগতি"),  # noqa: C2 spelling fix, never a matcher
            ("সদহিন", "স্বাধীন"))  # noqa: C2 spelling fix, never a matcher

# isolated English words in a Bangla line (the model's usual slips)
GLOSSARY_BN = (
    (r"per\s+month", "প্রতি মাসে"), (r"per\s+year", "প্রতি বছরে"),
    (r"minimum", "সর্বনিম্ন"), (r"maximum", "সর্বোচ্চ"),
    (r"loans?", "লোন"), (r"months?", "মাস"), (r"years?", "বছর"),
    (r"days?", "দিন"), (r"monthly", "মাসিক"), (r"weekly", "সাপ্তাহিক"),
    (r"savings", "সঞ্চয়"), (r"instalments?|installments?", "কিস্তি"),
    (r"service\s+charge", "সার্ভিস চার্জ"), (r"age", "বয়স"),
)
_GLOSS_BN = [(re.compile(r"(?<![A-Za-z])(?:%s)(?![A-Za-z])" % p, re.I), w)
             for p, w in GLOSSARY_BN]


def _num(s):
    return float(fold_digits(s).replace(",", ""))


def _inherits(a, b):
    """০.২৫–৩ লক্ষ: the first number of a range takes the second's
    multiplier only when it is the smaller (25,000–3 lakh does not)."""
    return _num(a) < _num(b)


def _mult(word):
    w = (word or "").lower()
    return next((v for k, v in _MULT_V if w.startswith(k)), 1.0)


def _group_in(v):
    """12,34,567: the subcontinent's grouping, as the manuals print it."""
    s = str(int(v))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head] + parts + [tail]) if head else ",".join(parts + [tail])


def natural(v, lang, lakh="লক্ষ"):
    """A taka value as people say it: ২৫ হাজার, ১ লক্ষ ৫০ হাজার; 25,000,
    1 lakh 50,000. None when it is not a whole number of taka."""
    if abs(v - round(v)) > 1e-6:
        return None
    v = int(round(v))
    big, rest = divmod(v, 100000)
    if lang == "bn":
        if not big:
            return f"{v // 1000} হাজার" if v % 1000 == 0 else _group_in(v)
        if not rest:
            return f"{big} {lakh}"
        return (f"{big} {lakh} {rest // 1000} হাজার" if rest % 1000 == 0
                else _group_in(v))
    if not big:
        return _group_in(v)
    if not rest:
        return f"{big} lakh"
    return f"{big} lakh {_group_in(rest)}" if rest % 1000 == 0 else _group_in(v)


def lakh_word(clauses):
    """The clause's own word: লাখ only where the clauses use it and never
    লক্ষ."""
    return "লাখ" if "লাখ" in clauses and "লক্ষ" not in clauses else "লক্ষ"


def _amount(m, lang, lakh, unsafe):
    """One amount or range, in the answer's currency word and natural
    form. Untouched unless something about it is wrong."""
    pre, post = (m.group("pre") or "").strip(), (m.group("post") or "").strip()
    a, am, b, bm = m.group("a"), m.group("am"), m.group("b"), m.group("bm")
    cur = bool(pre or post)
    tk_bn = lang == "bn" and re.match(r"tk", pre or post, re.I)
    want_post = lang == "bn" and cur
    lakh_dec = any(x and "." in x and re.match(_LAKH, y or "", re.I)
                   for x, y in ((a, am or (bm if b else None)), (b, bm)))
    wrong_word = any(y and not _word_ok(y, lang, lakh) for y in (am, bm))
    en_thousand = lang == "en" and any(re.match(r"thousand", y or "", re.I)
                                       for y in (am, bm))
    if not (lakh_dec or wrong_word or tk_bn or en_thousand
            or (cur and not (lang == "bn" and post == "টাকা" and not pre)
                and not (lang == "en" and re.fullmatch(r"Tk", pre)
                         and not post))):
        return m.group(0)

    def part(n, mult, inherited=None):
        mult_eff = mult or inherited
        if lang == "en" and re.match(r"thousand|হাজার", mult_eff or "", re.I) \
                and natural(_num(n) * 1e3, "en") is not None:
            return natural(_num(n) * 1e3, "en")       # Tk 25,000
        if "." in n and re.match(_LAKH, mult_eff or "", re.I):
            out = natural(_num(n) * 1e5, lang, lakh)
            if out is None:
                unsafe.append(m.group(0))
                return n + (" " + _word(mult, lang, lakh) if mult else "")
            return out
        return n + (" " + _word(mult, lang, lakh) if mult else "")

    left = part(a, am, bm if b and _inherits(a, b) else None)
    text = left
    if b:
        sep = m.group("sep")
        if left != a + (" " + _word(am, lang, lakh) if am else ""):
            sep = (" থেকে " if lang == "bn" else
                   sep if sep.strip().lower() == "to" else "–")
        elif lang == "en" and sep.strip() in ("থেকে", "হতে"):
            sep = " to "
        elif lang == "bn" and sep.strip().lower() == "to":
            sep = " থেকে "
        text += sep + part(b, bm)
    if lang == "en" and cur:
        return "Tk " + text
    if want_post:
        return text + " টাকা"
    return text


def _word_ok(word, lang, lakh):
    w = word.lower()
    if lang == "bn":
        return not re.match(r"[a-z]", w) and not (w in ("লক্ষ", "লাখ")
                                                  and w != lakh)
    return not re.match("[%s]" % BN, w) and w not in ("lakhs", "lac", "lacs")


def _word(word, lang, lakh):
    w = word.lower()
    if lang == "bn":
        if w.startswith(("lak", "lac", "লক্ষ", "লাখ")):
            return lakh
        return {"thousand": "হাজার", "crore": "কোটি",
                "crores": "কোটি"}.get(w, word)
    if w.startswith(("lak", "lac", "লক্ষ", "লাখ")):
        return "lakh"
    return {"হাজার": "thousand", "কোটি": "crore"}.get(w, word)


def _genitive(amt):
    """৫ লক্ষ টাকা -> ৫ লক্ষ টাকার; ৫,০০,০০০ -> ৫,০০,০০০-এর"""
    if amt.endswith("টাকা"):
        return amt + "র"
    if amt.endswith(("লক্ষ", "লাখ", "হাজার")):
        return amt + "ের"
    return amt + "-এর"


def _compare(m, lang, flip=False):
    op, amt = m.group("op"), m.group("amt").strip()
    op = _FLIP[op] if flip else op
    if lang == "bn":
        return {"<": _genitive(amt) + " কম", ">": _genitive(amt) + " বেশি",
                "≤": amt + " বা তার কম", "<=": amt + " বা তার কম",
                "≥": amt + " বা তার বেশি", ">=": amt + " বা তার বেশি"}[op]
    return {"<": "below " + amt, ">": "above " + amt,
            "≤": amt + " or less", "<=": amt + " or less",
            "≥": amt + " or more", ">=": amt + " or more"}[op]


def _markdown(line):
    m = _HEADING.match(line)
    if m:
        line = f"**{m.group(1).strip('* ')}**" if m.group(1).strip("* ") else ""
    if _RULE.match(line):
        return ""
    line = line.replace("`", "").replace("##", "")
    keep = []
    line = _PAIRED.sub(lambda x: keep.append(x.group(1)) or f"\x00{len(keep) - 1}\x00",
                       line)
    line = line.replace("**", "")
    line = _ITALIC.sub(r"\1", line)
    return re.sub("\x00(\\d+)\x00", lambda x: f"**{keep[int(x.group(1))]}**",
                  line).rstrip()


def _names():
    """(Latin name, Bengali name) for every programme and product, from
    productmatch and the registry -- longest first."""
    import productmatch as pm
    import registry
    out = []
    for bn, aliases in pm.PROGRAMME_NAMES.values():
        out += [(a.strip(), bn) for a in aliases.split(";")
                if a.strip().isascii() and a.strip()]
    for p in registry.load().products:
        for col in ("name_en", "name_banglish"):
            if (p.get(col) or "").strip().isascii() and p.get(col, "").strip():
                out.append((p[col].strip(), p["name_bn"]))
    return sorted(set(out), key=lambda x: -len(x[0]))


def _is_product(bn_text):
    """Is this bracket a product's or a programme's NAME, and nothing more?
    "বাধ্যতামূলক সাধারণ সঞ্চয়" holds a product's name inside a gloss; it is
    not one."""
    import productmatch as pm
    import registry
    from bnnorm import canon
    t = canon(bn_text).strip()
    names = [n for n, _a in pm.PROGRAMME_NAMES.values()]
    for p in registry.load().products:
        names += [p["name_bn"]] + registry.aliases(p)
    return any(canon(n).strip() == t for n in names if n)


def _latin_count(s):
    return len(re.findall("[A-Za-z]", s))


_TAG = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)*\s*§\s*[0-9০-৯.]+")


def line_lang(line, lang):
    """The script a line is written in: more Bengali letters than Latin is
    Bengali (a citation tag does not count); a line with neither is in the
    answer's language."""
    t = _TAG.sub(" ", line)
    b, l = _bn_count(t), _latin_count(t)
    return lang if b == l else ("bn" if b > l else "en")


def _bn_count(s):
    return len(re.findall("[%s]" % BN, s))


def _one_language(line, lang):
    if lang == "bn":
        # a line's English label glossed in Bengali -- "**Loan amount
        # (নতুন লোনের ক্ষেত্রে):**" -> the Bengali. Only a label at the
        # line's start: an English sentence is the prompt's to prevent.
        line = re.sub(r"^(\s*(?:[-•*·]\s+)?(?:\*\*)?)[A-Za-z][^()\n]{0,40}?"
                      r"\s*\(([^()]*[%s][^()]*)\)" % BN, r"\1\2", line)
        # "প্রগতি সাধারণ লোন (Progoti General Loan)" -> drop the gloss;
        # an acronym in brackets (BM, ERP) stays
        line = re.sub(r"(?<=[%s])\s*\((?=[^()]*[a-z])[^()%s]*\)" % (BN, BN),
                      "", line)
        for latin, bn in _names():
            line = re.sub(r"(?<![A-Za-z_])%s(?![A-Za-z_0-9])" % re.escape(latin),
                          bn, line, flags=re.I)
        glossed = line
        for rx, w in _GLOSS_BN:
            glossed = rx.sub(w, glossed)
        english = [w for w in re.findall(r"[A-Za-z]+", _TAG.sub(" ", glossed))
                   if not w.isupper()]
        return (glossed if _bn_count(line) > _latin_count(line) or not english
                else line)
    # English: a Bengali label glossed in English -> the English, unless it
    # is a product's name (then "English (Bengali)", the existing rule)
    def bn_gloss(m):
        pre, bn, en = m.group(1) or "", m.group(2).strip(), m.group(3).strip()
        if pre and en.lower().startswith(pre.strip().lower()):
            # "Progoti সাধারণ লোন (Progoti General Loan)": the programme
            # word belongs to the name
            bn = dict((k.lower(), v) for k, v in _names()).get(
                pre.strip().lower(), pre.strip()) + " " + bn
            pre = ""
        return pre + (f"{en} ({bn})" if _is_product(bn) else en)
    line = re.sub(r"([A-Za-z]+\s+)?([%s][%s\s+]*[%s])\s*"
                  r"\(([^()%s]*[A-Za-z][^()%s]*)\)" % (BN, BN, BN, BN, BN),
                  bn_gloss, line)

    def en_gloss(m):
        return m.group(0) if _is_product(m.group(1)) else ""
    return re.sub(r"(?<=[A-Za-z.])\s*\(([^()A-Za-z]*[%s][^()A-Za-z]*)\)"
                  % BN, en_gloss, line)


def _digits(line, lang):
    if lang == "bn":
        keep = []

        def hold(m):
            keep.append(m.group(0))
            return f"\x01{len(keep) - 1}\x01"
        # a raw tag ("progoti §1.1.3") is the page's to render; a clause
        # number after a Bengali name ("প্রগতি §1.1.3") is text (sweep L-08)
        line = _LATIN_NUM.sub(hold, _TAG.sub(hold, line)).translate(_BN_DIG)
        return _restore(line, keep)
    # English: Bengali digits to Western, except in a bracketed Bengali name
    parts = re.split(r"(\([^()]*[%s][^()]*\))" % BN, line)
    return "".join(p if p.startswith("(") and _bn_count(p) else
                   p.translate(_EN_DIG) for p in parts)


def _restore(line, keep):
    # the placeholders' own indices were turned into Bengali digits
    return re.sub("\x01([0-9০-৯]+)\x01",
                  lambda m: keep[int(fold_digits(m.group(1)))], line)


def values(text):
    """Every figure in `text` as numbers: its value and, where a multiplier
    follows (হাজার, লক্ষ, lakh ...), its value in taka. Clause numbers,
    citations, list markers and Latin tokens are not figures. -> set"""
    return {v for ln in (text or "").splitlines() for _f, vs in figures(ln)
            for v in vs}


# ONE AMOUNT IN TWO PARTS, as natural() writes it: "১ লক্ষ ৫০ হাজার",
# "1 lakh 50,000" -- the clause's ১.৫ লক্ষ, not ১ লক্ষ and ৫০ হাজার apart
_COMPOUND = re.compile(
    r"(?P<a>%s)\s*(?:লক্ষ|লাখ|lakh)\s+(?:(?P<k>%s)\s*(?:হাজার|thousand)"
    r"|(?P<n>[0-9]{1,2},[0-9]{3}))(?![0-9০-৯]|,[0-9])" % (NUM, NUM), re.IGNORECASE)


def figures(line):
    """[(figure text, {acceptable values})] in one answer line."""
    line = _LIST_MARK.sub(" ", _LATIN_NUM.sub(" ", _CLAUSE_NO.sub(
        " ", _CITE.sub(" ", line))))
    out = []
    for m in _COMPOUND.finditer(line):
        v = _num(m.group("a")) * 1e5 + (_num(m.group("k")) * 1e3
                                         if m.group("k") else _num(m.group("n")))
        out.append((m.group(0), {round(v, 6)}))
    line = _COMPOUND.sub(" ", line)
    rx = re.compile(r"(?P<a>%s)(?:\s*(?P<am>%s))?(?:(?P<sep>\s*(?:%s)\s*)"
                    r"(?P<b>%s)(?:\s*(?P<bm>%s))?)?" % (NUM, MULT, _DASH, NUM,
                                                        MULT), re.IGNORECASE)
    for m in rx.finditer(line):
        a, b = _num(m.group("a")), m.group("b")
        am = _mult(m.group("am") or (m.group("bm") if b and _inherits(
            m.group("a"), b) else None))
        out.append((m.group("a"), {round(a, 6), round(a * am, 6)}))
        if b:
            bv = _num(b)
            out.append((b, {round(bv, 6), round(bv * _mult(m.group("bm")), 6)}))
    return out


def pointer(lang, cite=""):
    """What replaces a line whose figure cannot be shown safely."""
    if lang == "bn":
        return (f"এই অংশের অঙ্ক ম্যানুয়ালের ধারায় দেখুন: {cite}।" if cite
                else "এই অংশের অঙ্ক ম্যানুয়ালের ধারায় দেখুন।")
    return (f"For the figures here, see the clause: {cite}." if cite
            else "For the figures here, see the clause in the manual.")


def clean(text, lang, clauses="", cite=""):
    """-> (text, [what changed]). `lang` is the answer's language ("bn" or
    "en"); `clauses` the text the model was given (its figures are the only
    ones an answer may show; empty skips the check); `cite` the clause a
    replaced line points to."""
    if not (text or "").strip():
        return text, []
    lakh = lakh_word(clauses or "")
    changes, out = [], []
    for raw in text.replace("\r", "").split("\n"):
        line = _markdown(raw)
        if line != raw.rstrip():
            changes.append("markdown")
        before = line
        line = _one_language(line, lang)
        if line != before:
            changes.append("language")
        before = line
        for wrong, right in SPELLING:
            line = re.sub(wrong, right, line)
        if line != before:
            changes.append("spelling")
        # EACH LINE IN ITS OWN SCRIPT from here: a Bengali line left in an
        # English answer keeps টাকা and Bengali digits, whole and readable
        # ("৩ লক্ষের উপর", never "3 lakhের উপর"); the wrong language is
        # the prompt's to prevent and answer_audit's to report.
        lang_ln = line_lang(line, lang)
        before = line
        line = _ARROW.sub(lambda m: ", " if ":" in line[:m.start()] else ": ",
                          line)
        line = _EQUALS.sub(": ", line)
        line = _TILDE_RANGE.sub("–", line)
        line = _TILDE.sub("প্রায় " if lang_ln == "bn" else "about ", line)
        line = _COMPARE.sub(lambda m: _compare(m, lang_ln), line)
        line = _COMPARE_AFTER.sub(lambda m: _compare(m, lang_ln, True), line)
        line = re.sub(r"\s*[≤≥]\s*", " ", line)     # a sign with no amount
        if line != before:
            changes.append("symbols")
        unsafe = []
        before = line
        line = AMOUNT.sub(lambda m: _amount(m, lang_ln, lakh, unsafe), line)
        if line != before:
            changes.append("amounts")
        before = line
        line = _digits(line, lang_ln)
        if line != before:
            changes.append("digits")
        line = re.sub(r"(?<=\S)[^\S\n]{2,}", " ", line).rstrip()
        if clauses and (unsafe or _unknown_figure(line, clauses)):
            changes.append("figure")
            if line.lstrip().startswith("|"):      # a table row stays a row
                cells = line.strip().strip("|").count("|") + 1
                line = f"| {pointer(lang, cite)} |" + " |" * (cells - 1)
            else:
                line = re.match(r"^\s*(?:[-•*·]\s+)?", line).group(0) \
                    + pointer(lang, cite)
        out.append(line)
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return cleaned, sorted(set(changes))


_VALUES = {}


def _unknown_figure(line, clauses):
    if clauses not in _VALUES:
        _VALUES.clear()
        _VALUES[clauses] = values(clauses)
    known = _VALUES[clauses]
    return any(not (vals & known) for _f, vals in figures(line))
