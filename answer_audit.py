"""What is wrong with an answer, as a reader would see it (2026-11-29).

One set of checks for three uses: the answer sweep (answer_sweep.py), the
gate's test on saved answers (tests/test_answer_audit.py), and our own text
-- the UI strings, the reviewed FAQ answers, the quiz, the status lines.

    problems(text, lang, ...) -> [(check, detail)]

Each check is in CHECKS with what it catches. A check that needs something
the caller did not give (the clauses, the meta row, the interface language)
is skipped, never guessed. canary_selftest() proves every check can fire
(CONVENTIONS rule 3)."""
import re

import answer_clean as ac

CHECKS = {
    "currency": "₹, Rs, $ or INR; 'Tk' in Bangla or 'টাকা' in English",
    "symbols": "arrows, ~, comparison signs, stray ** or ## (raw markdown)",
    "mixed_language": "English words or Western digits in a Bangla answer; "
                      "Bangla in an English one (product names apart)",
    "decimal_lakh": "an amount like ০.২৫ লক্ষ / 0.25 lakh",
    "figure_not_in_clause": "a figure the shown clause does not state",
    "missing_clause": "a generated answer that shows no clause",
    "false_no_info": "'the manual has no information' when a relevant "
                     "clause was found",
    "misspelling": "স্বাধীণ, ফরম, গবাদিপ্রাণী; পশু in our own text",
    "beneficiary": "'beneficiary' / 'উপকারভোগী' in our own wording",
    "empty": "an empty answer",
    "cut_off": "an answer the model stopped mid-way",
    "too_long": "longer than 1,500 characters (TOO_LONG)",
    "lang_mismatch": "the answer's language is not the interface's",
    "suspended_available": "a suspended product described as available",
}
TOO_LONG = 1500

MISSPELT = ac.SPELLING                 # answer_clean corrects these too
OWN_ONLY = (("পশু", "প্রাণি / গবাদিপ্রাণি"),)  # noqa: C2 spelling check, never a matcher

_CUR_ANY = re.compile(r"₹|\bRs\.?(?=\s*[0-9০-৯])|\bINR\b|\$|\brupees?\b", re.I)
_CUR_BN = re.compile(r"\bTk\b\.?|\bBDT\b|৳|\btaka\b", re.I)
_CUR_EN = re.compile(r"টাকা|৳|\bBDT\b|\btaka\b", re.I)
_ARROWS = re.compile(r"→|⟶|➔|➜|⇒|=>|->|~|≥|≤|[<>]\s*[0-9০-৯]")
_HASH = re.compile(r"^\s*#|##", re.M)
_DEC_LAKH = re.compile(r"[0-9০-৯]+\.[0-9০-৯]+\s*(?:লক্ষ|লাখ|lakhs?|lacs?)",
                       re.I)
_RAW_CITE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)*\s*§\s*[0-9০-৯.]+")
_LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z'’\-]*")
_BN_RUN = re.compile(r"[%s][%s\s+\-–]*[%s]|[%s]" % ((ac.BN,) * 4))


def lang_of(text):
    """'bn' when the text has more Bengali letters than Latin, else 'en'."""
    return "bn" if ac._bn_count(text) > ac._latin_count(text) else "en"


def _unpaired_bold(text):
    return any(ln.count("**") % 2 for ln in text.splitlines())


# not words: a format placeholder, a tag or entity, an address
_NOT_WORDS = re.compile(r"\{[^{}]*\}|<[^<>]*>|&\w+;|\S+@\S+|https?://\S+")


def _mixed(text, lang, clauses):
    t = _NOT_WORDS.sub(" ", _RAW_CITE.sub(" ", text))
    if lang == "bn":
        known = (clauses or "").lower()
        words = [w for w in _LATIN_WORD.findall(t)
                 if not (w.isupper() and len(w) <= 6)        # BM, ERP, NID
                 and w.lower() not in known]
        digits = re.findall(r"[0-9]+", ac._LATIN_NUM.sub(" ", t))
        out = []
        if words:
            out.append("English: " + ", ".join(dict.fromkeys(words)))
        if digits:
            out.append("Western digits: " + ", ".join(dict.fromkeys(digits)))
        return "; ".join(out)
    runs = [r.strip() for r in _BN_RUN.findall(t)]
    bad = [r for r in runs if not ac._is_product(r)]
    return ("Bangla: " + ", ".join(dict.fromkeys(bad))) if bad else ""


def _suspended_available(text):
    import registry
    reg = registry.load()
    hits = []
    for s in re.split(r"(?<=[।.?!])\s+|\n", text):
        if s.rstrip().endswith("?"):        # asking is not claiming
            continue
        named = [p for p in reg.products_named(s) if p["status"] == "suspended"]
        if named and registry.claims_available(s):
            hits.append(f'{named[0]["name_bn"]}: "{s.strip()[:80]}"')
    return "; ".join(hits)


def problems(text, lang, *, ui_lang=None, clauses=None, shown=None,
             own=False, meta=None, relevant=None):
    """-> [(check, detail)] for one answer.

    lang      the language the text should be in ("bn" or "en")
    ui_lang   the interface's language (lang_mismatch)
    clauses   the text the model was given (Latin words it uses are fine)
    shown     the text of the clauses the page shows (figure_not_in_clause,
              missing_clause); None skips both
    own       our own text (FAQ, UI, quiz, status): পশু and every
              'beneficiary' count; nothing is a model answer
    meta      the answer's meta row (cut_off, missing_clause)
    relevant  a relevant clause was found (false_no_info)"""
    from gold_eval import is_abstention
    text = text or ""
    out = []
    if not text.strip():
        return [("empty", "")]
    # the currency word by each line's own script, as the clean-up writes
    # it: a Bengali line in an English answer is mixed_language, not this
    hit = _CUR_ANY.findall(text) + [
        h for ln in text.splitlines()
        for h in (_CUR_BN if ac.line_lang(ln, lang) == "bn"
                  else _CUR_EN).findall(ln)]
    if hit:
        out.append(("currency", ", ".join(dict.fromkeys(hit))))
    sym = _ARROWS.findall(text) + _HASH.findall(text)
    if sym or _unpaired_bold(text):
        out.append(("symbols", ", ".join(dict.fromkeys(
            [s.strip() for s in sym] + (["**"] if _unpaired_bold(text)
                                        else [])))))
    mixed = _mixed(text, lang, clauses)
    if mixed:
        out.append(("mixed_language", mixed))
    dec = _DEC_LAKH.findall(text)
    if dec:
        out.append(("decimal_lakh", ", ".join(dec)))
    abstains = not own and is_abstention(text)
    if shown is not None and not own and not abstains:
        known = ac.values(shown)
        bad = [f for ln in text.splitlines() for f, v in ac.figures(ln)
               if not v & known]
        if bad and shown.strip():       # no clause shown: missing_clause
            out.append(("figure_not_in_clause", ", ".join(dict.fromkeys(bad))))
        # a question back ("which product?") cites nothing, and need not
        if not shown.strip() and (meta or {}).get("model") \
                and not text.rstrip().endswith("?"):
            out.append(("missing_clause", ""))
    if abstains and relevant:
        out.append(("false_no_info", ""))
    for rx, right in MISSPELT + (OWN_ONLY if own else ()):
        found = re.findall(r"[%s]*%s[%s]*" % (ac.BN, rx, ac.BN), text)
        if found:
            out.append(("misspelling", ", ".join(dict.fromkeys(found))
                        + " -> " + right))
    ben = re.findall(r"beneficiar\w*|উপকারভোগী\w*", text, re.I)
    if ben and (own or not re.search(r"beneficiar|উপকারভোগী", clauses or "",
                                     re.I)):
        out.append(("beneficiary", ", ".join(dict.fromkeys(ben))))
    if meta is not None:
        import generate
        if generate._cut_off(meta) or generate.degenerate(text):
            out.append(("cut_off", meta.get("finish_reason") or "loops"))
    if len(text) > TOO_LONG:
        out.append(("too_long", str(len(text))))
    if ui_lang and lang_of(text) != ui_lang:
        out.append(("lang_mismatch", f"{lang_of(text)} answer, {ui_lang} UI"))
    sus = _suspended_available(text)
    if sus:
        out.append(("suspended_available", sus))
    return out


def canary_selftest(verbose=True):
    """Every check fires on a text made to fail it, and a clean answer
    passes them all. -> bool"""
    clause = "নিয়মিত সঞ্চয়ঃ ২৫ হাজার থেকে ৩ লক্ষ টাকা পর্যন্ত লোনে - ন্যূনতম ৫০০ টাকা"
    import registry
    sus = next((p for p in registry.load().products
                if p["status"] == "suspended"), None)
    cases = {
        "currency": ("সর্বনিম্ন ₹৫০০", "bn", {}),
        "symbols": ("লোন → ৫০০ টাকা", "bn", {}),
        "mixed_language": ("Loan ৫০০ টাকা minimum", "bn", {}),
        "decimal_lakh": ("০.২৫ লক্ষ টাকা", "bn", {}),
        "figure_not_in_clause": ("সর্বনিম্ন ৫০ টাকা।", "bn", {"shown": clause}),
        "missing_clause": ("সর্বনিম্ন ৫০০ টাকা।", "bn",
                           {"shown": "", "meta": {"model": "m"}}),
        "false_no_info": ("এই প্রশ্নের উত্তর ম্যানুয়ালে পাওয়া যায়নি।", "bn",
                          {"relevant": True}),
        "misspelling": ("ফরম পূরণ করুন।", "bn", {}),
        "beneficiary": ("The beneficiary pays.", "en", {"own": True}),
        "empty": ("  ", "bn", {}),
        "cut_off": ("সর্বনিম্ন", "bn", {"meta": {"finish_reason": "length"}}),
        "too_long": ("ক" * (TOO_LONG + 1), "bn", {}),
        "lang_mismatch": ("The minimum is Tk 500.", "en", {"ui_lang": "bn"}),
        "suspended_available": ((sus["name_bn"] + " এখন দেওয়া যাবে।")
                                if sus else "", "bn", {}),
    }
    ok = True
    for check, (text, lang, kw) in cases.items():
        got = {c for c, _d in problems(text, lang, **kw)}
        fired = check in got
        ok &= fired
        if verbose:
            print(f"  canary {check:<22} {'PASS' if fired else 'FAIL'}")
    clean = problems("সর্বনিম্ন ৫০০ টাকা (" + "progoti §1.1.2" + ")।", "bn",
                     shown=clause, meta={"model": "m"}, ui_lang="bn",
                     clauses=clause)
    ok &= not clean
    if verbose:
        print(f"  canary clean answer passes   {'PASS' if not clean else clean}")
    return ok


if __name__ == "__main__":
    import sys
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(0 if canary_selftest() else 1)
