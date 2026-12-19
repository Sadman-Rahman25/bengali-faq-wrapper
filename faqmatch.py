"""Reviewed answers first: an officer's question matched to an approved FAQ.

When a question asked on the Ask anything tab matches an approved FAQ
question, the page shows that reviewed answer -- text a person checked
against the manuals -- instead of generating one. Only when nothing matches
does the question go to retrieval and the model.

    python faqmatch.py --measure    # the threshold's evidence

TWO TESTS, AND BOTH MUST PASS.

  1. Similarity. The question is embedded once -- same embedder, task and
     normalisation the retriever uses, so the same vector then serves
     retrieval if nothing matches -- and compared with the 48 approved
     questions in both languages (96 texts, cached by content under
     out/faq_match/). The closest must score at least THRESHOLD.
  2. Coverage. Every content word of the question must appear in that FAQ's
     question or answer, allowing one case ending (registry._term_rx, the
     registry's own word matcher). Question words and grammar are ignored.

WHY SIMILARITY ALONE IS NOT ENOUGH, measured on data/faq/match_tests.csv:
an embedding measures topic, not whether the thing asked is answered.
"মাইগ্রেশন লোন কোন কোন দেশে যাওয়ার জন্য দেওয়া হয়?" scores 0.907 against
the Migration Loan answer, which lists no countries, while the real question
"প্রত্যাশা লোনের সার্ভিস চার্জ কত?" scores 0.815 against the answer that does
state the charge. No threshold separates those. Coverage does: 28 of the 29
must-not-match questions -- 20 near misses (same product, a fact its
reviewed answer lacks) and 9 off-topic -- have a word the closest answer
does not contain (দেশে, মেয়াদ, প্রশিক্ষণ, বয়সসীমা, ...).

THE THRESHOLD then guards what coverage cannot: a question whose words a
NEIGHBOURING answer happens to contain. On the test set those were two -- a
DPS question closest to the monthly-profit scheme's answer (0.843), and the
29th, "কল সেন্টারের নম্বর কত?", against the complaints answer, which names
the call centre but not its number (0.617). THRESHOLD is 0.005 above the
higher. At it: 76 of 123 should-match questions get their reviewed answer,
0 of 29 must-not-match questions do, and no question gets the wrong one.
The other 47 are answered as before, by retrieval and the model -- a miss
here costs nothing that existed yesterday. Of the 47: 19 score below the
threshold, 3 are closest to a different FAQ, and 25 have a word the reviewed
answer puts differently (ঋণসীমা for a limit it states as a range, ডকুমেন্ট
for কাগজপত্র) -- coverage takes no synonyms, so it cannot be argued into a
wrong match.

Banglish rarely matches (2 of 8): its words are Latin script and the
answers are Bengali, so coverage fails and it goes to the model -- which is
the side of the line to fail on. Its asking words (ki, ekhon, jabe, ...) are
stop words like their Bengali ones (2026-11-26), so a question that is only
a product's name and "is it available now?" reaches that product's answer.

ONLY APPROVED TEXT IS EVER SHOWN: questions come from faq.shown(), answers
through faq.view(), which falls back to the approved Bengali when the
English is not approved.
"""
import argparse
import csv
import functools
import hashlib
import io
import re
import sys
from pathlib import Path

import faq
from bn_shared import canon

CACHE = Path("out/faq_match")
TESTS = Path("data/faq/match_tests.csv")
MODEL = "gemini-embedding-001"
# Measured 2026-10-26 by `python faqmatch.py --measure`; see the docstring.
THRESHOLD = 0.848

# Words that ask, or carry grammar, and so say nothing about WHAT is asked.
# Compared after canon(), so spelling variants of য়/ড় cannot slip past.
_STOP_BN = """কী কি কে কারা কাকে কার কাদের কত কতো কোন কোনো কোথায় কখন কবে কেন
কীভাবে কিভাবে কেমন এবং ও বা আর অথবা এই সেই যে যা যদি তা হয় হলে হবে করতে করে
করা করব করবো করবে করেন করবেন দিতে দেওয়া দেয়া দেয় দেন নিতে নেওয়া নেয় নেন পাওয়া
পায় পান পাবে পাবেন যায় যাবে যাবেন লাগে থাকলে থাকে আছে নেই জন্য সম্পর্কে বলুন
জানতে চাই এখন এখনও সাথে সঙ্গে চাইলে হচ্ছে হয়ে উপায় নিয়ম প্রক্রিয়া যাওয়া পারে
পারি পারব পারবে পারবেন পারেন আসে আসেন হওয়া হতে করার রাখা রাখতে রাখে যাওয়ার
যেতে চালু স্থগিত বিষয়ে"""
_STOP_EN = """a an the is are was were what who whom whose how much many do does did
i can could get gets of for to in on and or it its this that when which be there
with my me we you your take make made should would will must about tell happen
happens out their them now"""
# The same asking words in Banglish, so "sadhin loan ki ekhon deya jabe?"
# is held to its content words as "স্বাধীন লোন কি এখন দেওয়া যাবে?" is.
_STOP_BANGLISH = """ki naki ekhon akhon deya dewa deoa dea jabe jay jai ache achhe
ase chalu pawa paowa paoa nite neya newa nea hoy hobe"""
STOP = ({canon(w) for w in _STOP_BN.split()} | set(_STOP_EN.split())
        | set(_STOP_BANGLISH.split()))
_WORD = re.compile(r"[ঀ-৿]+|[A-Za-z0-9+]+")
_BN = re.compile(r"[ঀ-৿]")


def _sha(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:16]


def query_text(q):
    """The text the retriever embeds for a question -- the same here, so one
    vector serves both."""
    import embed
    return embed.query_text(embed.expand_banglish(q or ""))


def _load_cache(path, dim=None):
    """{key: vector} from a cache file, or {} when there is none -- or when it
    cannot be read whole: half-written, truncated, not an npz, or vectors of
    another dimension. A bad cache is a cache miss, never an error: the app
    reads this file on every question, and an exception here used to crash
    every question until someone deleted it (QA hunt 2026-11-24, BUG-14)."""
    import time
    import zipfile
    import numpy as np
    if not path.exists():
        return {}
    for _ in range(100):
        try:
            with np.load(path) as data:
                keys, vecs = data["keys"].tolist(), np.array(data["vecs"])
            break
        except PermissionError:
            # Windows refuses the open for the instant another session's
            # atomic replace swaps the file in; a miss here would re-embed
            # every FAQ question, so wait it out
            time.sleep(0.01)
        except (OSError, EOFError, ValueError, KeyError, zipfile.BadZipFile):
            return {}
    else:
        return {}
    if vecs.ndim != 2 or len(keys) != len(vecs) or (
            dim is not None and vecs.shape[1] != dim):
        return {}
    return dict(zip(keys, vecs))


def encode(model, texts, name, model_name=MODEL):
    """Unit vectors for `texts`, cached by content under out/faq_match/.
    -> np.ndarray (len(texts), dim)

    THE CACHE IS SHARED by every session of the app, so it is rewritten
    under shared_files.locked, merged with whatever another session wrote
    meanwhile, and swapped in atomically -- np.savez in place used to let a
    concurrent reader load half a file (BUG-14)."""
    import io
    import numpy as np
    import embed
    import shared_files
    path = CACHE / f"{name}.{model_name}.npz"
    dim = getattr(model, "dim", None)
    have = _load_cache(path, dim)
    qts = [query_text(t) for t in texts]
    keys = [_sha(t) for t in qts]
    todo, seen = [], set()          # each new text once, in order
    for i, k in enumerate(keys):
        if k not in have and k not in seen:
            todo.append(i)
            seen.add(k)
    new = {}
    for s in range(0, len(todo), 50):  # the API takes at most 100 a request
        part = todo[s:s + 50]
        V = embed._encode(model, [qts[i] for i in part], "query")
        for i, v in zip(part, V):
            new[keys[i]] = v
    if new:
        with shared_files.locked(path):
            merged = _load_cache(path, dim)
            merged.update(new)
            buf = io.BytesIO()
            np.savez(buf, keys=np.array(list(merged)),
                     vecs=np.stack(list(merged.values())))
            shared_files.atomic_write_bytes(path, buf.getvalue())
        have.update(new)
    return np.stack([have[k] for k in keys])


def questions(rows=None):
    """[(faq id, language, question)] for every answer approved in Bengali:
    its Bengali question, and its English one when the English is approved
    too."""
    out = []
    for r in faq.shown(rows if rows is not None else faq.load()):
        out.append((r["id"], "bn", r["question_bn"]))
        if faq.approved(r, "en") and r["question_en"].strip():
            out.append((r["id"], "en", r["question_en"]))
    return out


def content_words(question):
    """The words of a question that say what is asked."""
    return [w for w in _WORD.findall(canon(question or ""))
            if (len(w) >= 2 or w.isdigit()) and w.lower() not in STOP]


def _covered(word, text):
    import registry
    if _BN.search(word):
        return any(registry._term_rx(s).search(text)
                   for s in registry._stems(word))
    # A FIGURE IS A WHOLE NUMBER, a plural loses one "s" (BUG-20): "৬ মাস"
    # passed for the 18-month loan (single digits were dropped), "২০ টাকা"
    # was covered by 200, and "loss" stemmed to "lo" matched "loan".
    if word.isdigit():
        return re.search(r"(?<![0-9])%s(?![0-9])" % word, text) is not None
    w = word.lower()
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    return re.search(r"(?<![a-z])" + re.escape(w), text.lower()) is not None


def fold_i(s):
    """ী read as ি. The manuals print গবাদিপ্রাণি, the reviewed FAQ says
    গবাদিপ্রাণী (Pilot review, 2026-11-26), and an officer types either:
    a spelling must not turn a reviewed answer into "not covered"."""
    return s.replace("\u09c0", "\u09bf")


def _fold_words(s):
    """For matching only, never shown: পশু read as প্রাণি -- the FAQ says
    গবাদিপ্রাণি, the manuals' spelling (wording review 2026-11-27), and
    officers still type গবাদিপশু -- then ী as ি (fold_i), so either
    spelling reaches the same answer. Both sides are folded alike."""
    return fold_i(s.replace("পশু", "প্রাণি"))


def uncovered(question, row):
    """Content words of `question` that the FAQ row's question and answer,
    in the question's script, do not contain. -> [word]"""
    bn = bool(_BN.search(question or ""))
    text = canon((row["question_bn"] + "\n" + row["answer_bn"]) if bn
                 else (row["question_en"] + "\n" + row["answer_en"]))
    if not bn:
        # the registry's Banglish name of the product the row is about
        # ("Shadhin Loan" for an answer that says "Sadhin Loan")
        import registry
        text += "\n" + " ".join(
            p["name_banglish"] for p in
            registry.load().products_named(row["question_bn"]))
    text = _fold_words(text)
    return [w for w in content_words(question)
            if not _covered(_fold_words(w), text)]


def best(qv, model, rows=None):
    """-> (faq id, score, language of the closest question) or None."""
    qs = questions(rows)
    if not qs:
        return None
    M = encode(model, [t for _i, _l, t in qs], "faq_questions")
    if qv is None or M.ndim != 2 or M.shape[1] != getattr(qv, "shape", (0,))[-1]:
        return None             # vectors from two embedders: no comparison
    sims = M @ qv
    j = int(sims.argmax())
    return qs[j][0], float(sims[j]), qs[j][1]


def match(question, qv, model, rows=None, threshold=THRESHOLD):
    """The approved FAQ answer this question asks for, or None -- with the
    reason either way, for the log. -> (hit or None, why)"""
    rows = rows if rows is not None else faq.load()
    if not content_words(question):
        # nothing in the question for coverage to check: similarity alone
        # would decide, on a threshold measured with content words (BUG-29)
        return None, {"faq_rejected": "no content words"}
    b = best(qv, model, rows)
    if b is None:
        return None, {"faq_rejected": "no approved FAQ"}
    fid, score, qlang = b
    why = {"faq_candidate": fid, "faq_score": round(score, 4)}
    if score < threshold:
        return None, dict(why, faq_rejected="below threshold")
    # among APPROVED rows: a draft sharing the id must never be the answer
    # shown as reviewed (QA hunt 2026-11-24, BUG-19)
    row = next(r for r in faq.shown(rows) if r["id"] == fid)
    missing = uncovered(question, row)
    if missing:
        return None, dict(why, faq_rejected="not covered",
                          faq_uncovered=missing)
    return {"id": fid, "score": round(score, 4), "lang": qlang}, why


# BANGLISH: a Latin-script question with a Bengali asking or grammar word
# in it. An English question has none (match_tests.csv: all 8 Banglish
# questions and none of the 12 English ones).
_BANGLISH = set(_STOP_BANGLISH.split()) | set("""koto kivabe kibhabe keno kobe
kothay kon ke kara kader er ar na korbo korte kori korle lage lagbe dite dibe
pabo pabe jonno somporke jante chai bolen bolun kemon ajke""".split())


def is_banglish(question):
    """Bengali in Latin letters: an asking or grammar word in Banglish, or
    -- a terse question with no English one -- a product's or programme's
    Banglish name. "Progoti genarel loan?" has no asking word at all and was
    taken for English, so the Bangla interface answered it in English
    (answer sweep X-01, 2026-11-29). "What is the Progoti loan?" stays
    English: it has English words of its own."""
    q = question or ""
    if _BN.search(q):
        return False
    words = [w.lower() for w in re.findall(r"[A-Za-z]+", q)]
    if any(w in _BANGLISH for w in words):
        return True
    return (not any(w in _STOP_EN.split() for w in words)
            and any(w in _banglish_names() for w in words))


# English words inside the Banglish names (Wash Loan, Money Plant ...):
# a question made of them alone is English
_NOT_BANGLISH = set("""loan loans service charge premium approve tk wash
migration remittance agribusiness refinance rescheduled money plant fire
safety insurance general""".split())


@functools.lru_cache(maxsize=1)
def _banglish_names():
    """The products' and programmes' names as officers type them in Latin
    letters -- registry.products.csv name_banglish, productmatch's one-word
    programme names (Dabi, Progoti) -- and embed's Banglish words, less the
    English among them. Read from the owners, never typed (CONVENTIONS rule
    2). -> set"""
    import embed
    import productmatch as pm
    import registry
    words = set(embed.BANGLISH)
    for _bn, aliases in pm.PROGRAMME_NAMES.values():
        words |= {a.strip().lower() for a in aliases.split(";")
                  if a.strip().isascii() and a.strip().isalpha()
                  and not a.strip().isupper()}
    for p in registry.load().products:
        words |= {w.lower() for w in re.findall(r"[A-Za-z]+",
                                                p.get("name_banglish") or "")}
    return words - _NOT_BANGLISH - set(_STOP_EN.split())


def answer_lang(question, ui_lang):
    """The officer's language: Bengali script asks in Bengali, English in
    English, and Banglish -- Bengali in Latin letters -- in the language of
    the interface they read (2026-11-26). -> "bn" or "en"."""
    if _BN.search(question or ""):
        return "bn"
    if is_banglish(question):
        return "bn" if ui_lang == "bn" else "en"
    return "en"


# ------------------------------------------------------------ measurement
def measure(model):
    """Score every test question by both tests; derive the threshold.
    -> report dict"""
    tests = list(csv.DictReader(io.open(TESTS, encoding="utf-8")))
    rows = faq.load()
    by = {r["id"]: r for r in rows}
    qs = questions(rows)
    M = encode(model, [t for _i, _l, t in qs], "faq_questions")
    T = encode(model, [r["query"] for r in tests], "match_tests")
    out = []
    for r, tv in zip(tests, T):
        sims = M @ tv
        j = int(sims.argmax())
        top = qs[j][0]
        out.append(dict(r, top=top, score=float(sims[j]),
                        unc=uncovered(r["query"], by[top])))
    pos = [r for r in out if r["expect"] != "none"]
    neg = [r for r in out if r["expect"] == "none"]
    # what coverage lets through that must not be shown
    leak = [r for r in out if not r["unc"]
            and (r["expect"] == "none" or r["top"] != r["expect"])]
    threshold = round(max([r["score"] for r in leak] + [0]) + 0.005, 3)
    kept = [r for r in pos if r["top"] == r["expect"] and not r["unc"]
            and r["score"] >= threshold]
    shown_wrong = [r for r in out if not r["unc"] and r["score"] >= threshold
                   and (r["expect"] == "none" or r["top"] != r["expect"])]
    return {"rows": out, "pos": pos, "neg": neg, "leak": leak,
            "threshold": threshold, "kept": kept, "shown_wrong": shown_wrong}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--measure", action="store_true")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if not args.measure:
        ap.print_help()
        return 0
    import embed
    model = embed.load_model(MODEL)
    if hasattr(model, "max_attempts"):
        # a batch job, like the index build: wait out the per-minute cap
        model.max_attempts = model.ATTEMPTS_BATCH
    rep = measure(model)
    pos, neg, kept = rep["pos"], rep["neg"], rep["kept"]
    print(f"test questions: {len(pos)} should match, {len(neg)} must not")
    print("passing coverage although wrong:")
    for r in sorted(rep["leak"], key=lambda r: -r["score"]):
        print(f"  {r['score']:.4f} -> {r['top']} (want {r['expect']})  "
              f"{r['query']}")
    print(f"threshold: {rep['threshold']} (in code: {THRESHOLD})")
    print(f"at it: {len(kept)} of {len(pos)} should-match questions get "
          f"their reviewed answer; {len(rep['shown_wrong'])} get a wrong one")
    by_kind = {}
    for r in pos:
        k = by_kind.setdefault(r["kind"], [0, 0])
        k[1] += 1
        k[0] += r in kept
    print("by kind:", {k: f"{a}/{b}" for k, (a, b) in by_kind.items()})
    return 0 if not rep["shown_wrong"] else 1


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
