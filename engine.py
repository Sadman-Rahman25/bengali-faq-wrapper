"""The simple engine: the whole BRAC manual and the question, in one call.

    answer(question, lang)  ->  (answer_record, meta)

THE SAME SHAPE AS THE BANGLA PDF SUMMARIZER (Sadman-Rahman25/Bangla-pdf-
summarizer): one short prompt, the whole text, one call to Gemini Flash, and
a retry on the next model when the first is busy. No section picking, no
quote checks: the model sees every page, so it does not have to be told
where to look.

WHY GEMINI AND NOT GROQ FOR THIS. The manuals together -- Progoti whole,
the parts of Dabi that Progoti does not repeat, and Livestock Grow -- are
about 164,000 tokens. Groq's free tier allows 8,000 tokens a minute, so the
whole text cannot go to Groq at all (that is what wrapper.py's section
picking is for). Gemini Flash's free tier reads it in one call. When
Gemini refuses (its per-minute or daily limit), app.ask falls back to the
Groq section-picking path.

FREE TIER ONLY (the project owner's decision, 2026-12-10). On Google's free
tier, what is sent may be used to improve Google's products: every
question sends the manual text. That is a known, accepted trade-off of
this version; BFA_ENGINE=groq turns it off.

WHAT STILL RUNS AROUND THE CALL, unchanged from the RAG app: the registry
(withdrawn answers never reach the model; product status notes), the
answer clean-up, the programme label; and in app.ask the reviewed FAQ, the
cache, the post-filter and the forbidden figures.
"""
import os
import re
import time

import generate
import wrapper

PROVIDER = "gemini"
# WHICH MODELS, AND WHY THESE (AI Studio, the app's project, 2026-12-10).
# Free tier: each full Flash model (3.8, 3.6, 3) allows 5 requests and
# 250,000 tokens a minute and only 20 requests a DAY; each Flash Lite
# (3.5, 3.1) allows 15, 250,000 and 500 a day. The whole manual is ~166,000
# tokens, so it fits either. Each model has its own buckets, so the engine
# moves to the next when one refuses: three full Flash models = ~60
# questions a day, then the Groq path.
# LITE IS OFF unless BFA_ENGINE_ALLOW_LITE=1: the RAG project measured a Lite
# model denying it had been given any context (generate.LITE_MARKERS) -- a
# false "not found". Measure it with wrapper_eval before turning it on.
# BFA_ENGINE_MODELS names the models outright, in order.
MODELS = tuple(m.strip() for m in os.environ.get(
    "BFA_ENGINE_MODELS", "").split(",") if m.strip())
ALLOW_LITE = os.environ.get("BFA_ENGINE_ALLOW_LITE", "").strip() == "1"
# NEVER THESE, whatever the key lists: generate.py measured gemini-2.5-flash
# putting forbidden figures into rule-4 traps (3 of 3), and app.py's own
# fallback leaves out it and -3-flash-preview for that reason.
EXCLUDED = ("gemini-2.5-flash", "gemini-3-flash-preview")
_FLASH = re.compile(r"^gemini-(\d+(?:\.\d+)?)-flash$")
_LITE = re.compile(r"^gemini-(\d+(?:\.\d+)?)-flash-lite$")


def _version(name, rx):
    return tuple(int(x) for x in rx.match(name).group(1).split("."))


def models():
    """The Gemini models to try, in order: BFA_ENGINE_MODELS if set;
    otherwise every full Flash model the key can see, newest first, then
    gemini-flash-latest, then -- only with BFA_ENGINE_ALLOW_LITE=1 -- the
    Flash Lite models, newest first. -> tuple of names"""
    if MODELS:
        return MODELS
    key = generate.load_key(PROVIDER)
    _client, listed = generate._gemini_models(key)
    flash = sorted((n for n in listed if _FLASH.match(n)
                    and n not in EXCLUDED),
                   key=lambda n: _version(n, _FLASH), reverse=True)
    out = flash + [n for n in ("gemini-flash-latest",) if n in listed]
    if ALLOW_LITE:
        lite = [n for n in generate._STATE.get("gemini_lite") or []
                if _LITE.match(n)]
        out += sorted(lite, key=lambda n: _version(n, _LITE), reverse=True)
    return tuple(out)
# A whole manual takes the model a while to read. The page waits this long
# per model before trying the next, then Groq.
TIMEOUT_S = 90

SYSTEM = """You are the BRAC Field Assistant. You answer BRAC field officers' questions using ONLY the BRAC microfinance manuals given below.

Rules:
1. Answer only from the manuals below. Never use outside knowledge and never guess.
2. If the manuals do not contain the answer, say so in one sentence, in the question's language, and nothing else. Do not offer a figure from a different rule, role, product or period instead.
3. Copy figures, limits, rates and conditions exactly as the manual writes them, and say which programme each belongs to (Dabi, Progoti, Livestock Grow). If the programmes differ, give each one.
4. Answer in the question's language. Bengali: Bengali throughout, Bengali digits (০-৯). English: English throughout, digits 0-9, product names with their Bengali name in brackets.
5. Money is taka only: "টাকা" in Bengali, "Tk" in English. Never ₹, Rs or $. No arrows or symbols such as → or ≥.
6. Be short: a few sentences or a short list. Use a two-column table only when a figure depends on another (tiers).
7. End with one line: CITATIONS: followed by the labels in square brackets that you used, e.g. CITATIONS: progoti §1.1.2, dabi_2025 §5.4. If you found nothing, write CITATIONS: none

THE MANUALS
Below is the manual text: all of it, or, when it is too long, the sections most related to the question. Each passage starts with its label in square brackets: [manual §clause]. "=" names the same passage in the other manual."""


# ------------------------------------------------------------ the manual
_TEXT = {}


def unique_sections(corpus=None):
    """Every Progoti and Livestock Grow section, and the Dabi sections
    Progoti does not repeat, in manual order. -> [section]"""
    corpus = corpus or wrapper.load()
    return [s for s in corpus.sections
            if not (s["manual"] == "dabi" and s.get("twin"))]


def render(secs, corpus=None):
    """The sections as the model reads them, each passage labelled
    [manual §clause] (and "= dabi_2025 §x" where Dabi prints the same
    passage). -> (text, [chunk records])"""
    corpus = corpus or wrapper.load()
    parts, chunks = [], []
    for sec in secs:
        twin = corpus.twin(sec)
        twin_clause = {}
        if twin:
            for sp in twin["chunks"]:
                if sp.get("dup_group"):
                    twin_clause[sp["dup_group"]] = sp["clause"]
        for rec in wrapper.chunk_records(sec):
            label = f"{rec['manual_id']} §{rec.get('clause') or '-'}"
            other = twin_clause.get(rec.get("dup_group"))
            if twin and other:
                label += f" = {twin['manual_id']} §{other}"
            parts.append(f"[{label}]\n{rec['display_text']}")
            chunks.append(rec)
    return "\n\n".join(parts), chunks


def manual_text(corpus=None):
    """The whole manual, built once. -> (text, [chunk records])"""
    corpus = corpus or wrapper.load()
    if id(corpus) not in _TEXT:
        _TEXT[id(corpus)] = render(unique_sections(corpus), corpus)
    return _TEXT[id(corpus)]


def system_prompt(corpus=None):
    return SYSTEM + "\n\n" + manual_text(corpus)[0]


def estimate_tokens(corpus=None):
    """Input tokens one question costs, from generate.CHARS_PER_TOKEN (a
    Groq-measured ratio: Gemini's own count is in meta["prompt_tokens"])."""
    return int(len(system_prompt(corpus)) / generate.CHARS_PER_TOKEN)


# ------------------------------------------------------ fitting the minute
# THE WHOLE MANUAL MAY NOT FIT (2026-12-10). The first live call was refused
# on every model with "quota exceeded" while the day's requests were barely
# used: the free tier's 250,000 input tokens a minute is a ceiling on ONE
# request too, and the ~166,000-token figure came from Groq's
# characters-per-token ratio. Gemini's tokenizer may cut Bengali finer.
#
# So the engine MEASURES: Gemini's count_tokens (free, not counted against
# the answer quota) gives the real size of the whole manual once per
# process. If it is under TOKEN_BUDGET the whole manual goes, as designed.
# If not, the sections that share the most words with the question go, as
# many as fit, in manual order -- still whole sections, still far more than
# a retrieval system's five passages.
# MEASURED 2026-12-10 (engine.py --probe on gemini-3.6-flash): the whole
# manual is 124,096 Gemini tokens; 2k, 30k, 60k and 90k-token requests a
# minute apart passed, and the 124k one was refused for
# GenerateContentInputTokensPerModelPerMinute-FreeTier (250,000), daily False
# -- the "minute" counts recent requests over a window longer than 60
# seconds. At 100,000 a request, two questions fit that window on one model
# (the whole manual: one); the engine moves to the next model when one
# refuses. The best word-matched sections fill the 100,000 (~80% of the
# manual).
TOKEN_BUDGET = int(os.environ.get("BFA_ENGINE_TOKEN_BUDGET", "100000"))
FALLBACK_RATIO = 1.2          # chars per token if counting fails: cautious
_RATIO = {}


def chars_per_token(corpus=None, count=None):
    """Characters per Gemini token on the whole manual: measured once with
    count_tokens, cached; FALLBACK_RATIO if it cannot be measured.
    -> (ratio, whole-manual tokens or None)"""
    if "r" in _RATIO:
        return _RATIO["r"], _RATIO.get("n")
    text = system_prompt(corpus)
    try:
        if count is None:
            key = generate.load_key(PROVIDER)
            client, _listed = generate._gemini_models(key)
            model = (models_cached() or ("gemini-flash-latest",))[0]

            def count(t):
                return client.models.count_tokens(
                    model=model, contents=t).total_tokens
        n = int(count(text))
        _RATIO.update(r=len(text) / max(n, 1), n=n)
    except Exception:                                 # noqa: BLE001
        _RATIO.update(r=FALLBACK_RATIO, n=None)
    return _RATIO["r"], _RATIO.get("n")


def manual_for(question, corpus=None, count=None):
    """The manual text one question sends: the whole manual if it fits
    TOKEN_BUDGET, else the best word-matched sections that fit, in manual
    order. -> (text, [chunk records], meta)"""
    corpus = corpus or wrapper.load()
    ratio, whole = chars_per_token(corpus, count)
    text, chunks = manual_text(corpus)
    est = whole or int((len(SYSTEM) + len(text)) / ratio)
    if est <= TOKEN_BUDGET:
        return text, chunks, {"manual_part": "whole", "manual_tokens": est,
                              "chars_per_token": round(ratio, 3)}
    secs = unique_sections(corpus)
    index = {s["id"]: i for i, s in enumerate(corpus.sections)}
    scores = wrapper._bm25(corpus).scores(wrapper.match_text(question))
    ranked = sorted(secs, key=lambda s: -scores[index[s["id"]]])
    room = int(TOKEN_BUDGET * ratio) - len(SYSTEM) - 2000
    keep, used = set(), 0
    for s in ranked:
        size = s["chars"] + 60 * len(s["chunks"])          # labels
        if used + size > room:
            continue
        keep.add(s["id"])
        used += size
    part = [s for s in secs if s["id"] in keep]
    text, chunks = render(part, corpus)
    return text, chunks, {
        "manual_part": f"{len(part)} of {len(secs)} sections",
        "manual_tokens": int((len(SYSTEM) + len(text)) / ratio),
        "whole_manual_tokens": est, "chars_per_token": round(ratio, 3)}


# ------------------------------------------------------------ the answer
_CITE = re.compile(r"([a-z_0-9]+)\s*§\s*([\d.]+)")


def _cited(cites, chunks):
    """The chunks the citations name, by manual and clause. -> [record]"""
    want = set()
    for c in cites:
        for m in _CITE.finditer(str(c)):
            want.add((m.group(1), m.group(2).rstrip(".")))
    return [c for c in chunks
            if (c["manual_id"], str(c.get("clause") or "")) in want]


def answer(question, lang=None, question_id="E-0", corpus=None,
           complete=None, registry_rules=True):
    """-> (answer_record, meta). Raises generate.ProviderError when every
    model refused or timed out: the caller falls back (app.ask) or records
    the error (wrapper_eval)."""
    corpus = corpus or wrapper.load()
    complete = complete or generate.complete_guarded
    text_all, chunks_all, part = manual_for(question, corpus)
    # What the question is about, for the registry's checks BEFORE the call
    # (a withdrawn answer must never reach the model) -- the best word
    # matches, not the whole manual, which would match every rule.
    near = [c for sid in wrapper.shortlist(question, corpus, k=3)
            for c in wrapper.chunk_records(corpus.by_id[sid])]
    base = {"id": question_id, "engine": PROVIDER, "n_chunks": len(chunks_all)}
    reg = None
    if registry_rules:
        import registry as _registry
        reg = _registry.load()
        if reg.withheld_for(question, near):
            out, cites, rmeta = _registry.apply_rules(
                question, "", [], near, reg, lang=lang)
            return ({"id": question_id, "answer": out, "citations": cites},
                    dict(base, model=None, provider=None, verify="registry",
                         prompt_tokens=None, output_tokens=None, **rmeta))

    extra = "\n\n".join(b for b in (
        generate.status_block(question, reg),
        generate.language_block(question, lang)) if b)
    user = (f"{extra}\n\n" if extra else "") + f"--- QUESTION\n{question}\n"
    t0 = time.time()
    raw, mmeta = complete(SYSTEM + "\n\n" + text_all, user)
    reply, cites = generate.split_citations(raw)
    cited = _cited(cites, chunks_all)
    from gold_eval import is_abstention
    found = bool(reply.strip()) and not is_abstention(reply)
    if not reply.strip():
        reply = (generate.ABSTAIN_TEXT_EN if lang == "en"
                 else generate.ABSTAIN_TEXT)
    ctx = cited or near
    reply, cmeta = generate.clean_answer(reply, cites, ctx, question, lang)
    meta = dict(base, **mmeta)
    meta.update(part)
    meta.update(cmeta)
    meta.update(verify="answered" if found else "not_found",
                seconds=round(time.time() - t0, 2),
                sections_sent=["(whole manual)"],
                quote_chunks=cited)
    if registry_rules:
        import registry as _registry
        reply, cites, rmeta = _registry.apply_rules(
            question, reply, cites, ctx, reg, abstained=not found,
            lang=lang)
        meta.update(rmeta)
    labelled = (reply if is_abstention(reply)
                else generate.programme_label(reply, cites, ctx, question,
                                              lang))
    meta["programme_label"] = labelled != reply
    return ({"id": question_id, "answer": labelled, "citations": cites},
            meta)


def answer_with_models(question, lang=None, question_id="E-0",
                       models=None, timeout_s=TIMEOUT_S,
                       wait_budget_s=60):
    """answer(), on each Gemini model in turn, like the summarizer's primary
    and fallback. Leaves generate configured for Gemini; the caller
    reconfigures for anything else. -> (answer_record, meta), or raises the
    last model's ProviderError."""
    errors = []
    for model in models or models_cached():
        generate.configure(PROVIDER, model, timeout_s=timeout_s,
                           wait_budget_s=wait_budget_s)
        generate._STATE["allow_lite"] = ALLOW_LITE
        try:
            return answer(question, lang, question_id)
        except generate.MissingKey:
            raise
        except generate.ProviderError as e:
            # every model's reason, not only the last (2026-12-10: five
            # refusals were lost and only gemini-flash-latest's was shown)
            errors.append(f"{model}: {_why(e)}")
            continue
    raise generate.ProviderError(
        "gemini engine: every model refused -- " + " | ".join(errors)
        if errors else "gemini engine: no Gemini model configured")


PROBE_SIZES = (2_000, 30_000, 60_000, 90_000, 124_000)


def probe(model=None, sizes=PROBE_SIZES, pause_s=65, complete=None,
          sleep=time.sleep):
    """Send prompts of growing size (Gemini tokens, cut from the manual) to
    ONE model, a minute apart, and stop at the first refusal: the largest
    size that passed is what one question may send. Each step is one real
    request, so this costs up to len(sizes) of that model's daily requests;
    no retries, so a refusal is not re-sent. -> 0, or 1 if even the
    smallest is refused (then the model has no usable free quota here)."""
    model = model or models_cached()[0]
    ratio, _whole = chars_per_token()
    text, _chunks = manual_text()
    generate.configure(PROVIDER, model, timeout_s=TIMEOUT_S, wait_budget_s=0)
    complete = complete or generate.complete
    passed = None
    for i, n in enumerate(sizes):
        if i:
            sleep(pause_s)                 # a new minute: a fresh budget
        part = text[:int(n * ratio)]
        busy = False
        for _try in (1, 2):
            try:
                _out, m = complete("Reply with the single word OK.",
                                   part + "\n\n--- Reply with OK.")
                passed = n
                print(f"  {model}  ~{n:,} tokens: OK "
                      f"(Gemini counted {m.get('prompt_tokens')})")
                busy = False
                break
            except generate.ProviderError as e:
                # 503 "high demand" is Google's servers, not a quota:
                # wait and try once more (2026-12-10, gemini-3.8-flash)
                busy = "'status': 503" in str(e) or "503" in str(e)[:40]
                if busy and _try == 1:
                    print(f"  {model}  ~{n:,} tokens: busy (503), "
                          f"retrying in {pause_s}s")
                    sleep(pause_s)
                    continue
                print(f"  {model}  ~{n:,} tokens: REFUSED -- {_why(e)}")
                break
        if passed != n:
            break
    if busy:
        print(f"{model}: Google's servers were busy (503) -- not a quota. "
              f"Try again later or probe another model (--model).")
        return 1
    if passed is None:
        print(f"{model}: even ~{sizes[0]:,} tokens was refused -- no usable "
              f"free quota for this model on this key's project")
        return 1
    print(f"{model}: the largest accepted was ~{passed:,} tokens. Set "
          f"BFA_ENGINE_TOKEN_BUDGET a little below it if it is under "
          f"{TOKEN_BUDGET:,}.")
    return 0


def main(argv=None):
    """python engine.py --count : the whole manual's real size in Gemini
    tokens (count_tokens: free, no answer quota), and what one question
    would send under TOKEN_BUDGET. Sends the manual text to Google, as
    every question does; generates nothing."""
    import argparse
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("--count", action="store_true")
    ap.add_argument("--probe", action="store_true",
                    help="find the largest prompt one model accepts")
    ap.add_argument("--model", default=None)
    import productmatch
    ap.add_argument("--question", default=productmatch.PROGRAMME_NAMES[
        "progoti"][0] + " লোনের সার্ভিস চার্জ কত?")
    args = ap.parse_args(argv)
    if args.probe:
        return probe(args.model)
    if not args.count:
        ap.print_help()
        return 0
    print("models, in the order tried:", ", ".join(models_cached()))
    ratio, whole = chars_per_token()
    print(f"whole manual: {len(system_prompt()):,} characters, "
          f"{whole if whole is not None else 'NOT MEASURED'} Gemini tokens, "
          f"{ratio:.3f} characters per token")
    print(f"budget per question: {TOKEN_BUDGET:,} tokens "
          f"(free tier: 250,000 input tokens a minute)")
    _t, _c, part = manual_for(args.question)
    print(f"one question sends: {part['manual_part']}, "
          f"~{part['manual_tokens']:,} tokens")
    return 0



def _why(exc):
    """The useful part of a provider error: which quota, if it says. Google
    names it (e.g. "...InputTokensPerMinute...", "...PerDay...") after
    boilerplate the 160-character cut used to keep instead."""
    t = str(exc)
    ids = re.findall(r"quota[_ ]?(?:metric|id)['\"]?\s*[:=]\s*['\"]?"
                     r"([\w./-]+)", t, re.I)
    ids += re.findall(r"([A-Za-z]*(?:PerMinute|PerDay)[A-Za-z]*)", t)
    head = t.replace("\n", " ")[:400]
    return (f"{head} [{', '.join(sorted(set(ids)))}]" if ids else head)


_MODELS = []


def models_cached():
    """models(), listed once per process (a list call is a network round
    trip; the key's models do not change while the app runs)."""
    if not _MODELS:
        _MODELS.extend(models())
    return tuple(_MODELS)


if __name__ == "__main__":
    import sys
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
