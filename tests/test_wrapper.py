"""The wrapper's two steps and its checks, with the model replaced by a stub.

Nothing here calls Groq. A stub plays the router and the extractor, so what is
under test is what the wrapper does with a reply: which sections it sends,
what it accepts as verified, and what it refuses. The sections are the real
ones (deploy/sections.json), so a heading or id that moved fails here.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build_sections      # noqa: E402
import generate            # noqa: E402
import wrapper             # noqa: E402
from bnnorm import canon   # noqa: E402


@pytest.fixture(scope="module")
def corpus():
    return wrapper.load()


# ------------------------------------------------------------ the sections
def test_sections_file_is_current():
    r = subprocess.run([sys.executable, "build_sections.py", "--check"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_every_chunk_is_in_exactly_one_section(corpus):
    for manual, rel in build_sections.CHUNK_FILES.items():
        want = [c["chunk_id"] for c in build_sections.read_chunks(ROOT / rel)]
        got = [sp["chunk_id"] for s in corpus.sections
               if s["manual"] == manual for sp in s["chunks"]]
        assert sorted(got) == sorted(want), manual


def test_no_section_is_over_the_limit_and_ids_are_unique(corpus):
    ids = [s["id"] for s in corpus.sections]
    assert len(ids) == len(set(ids))
    assert max(s["chars"] for s in corpus.sections) <= build_sections.LIMIT


def test_a_table_is_never_split(corpus):
    """A table is one chunk and a section boundary falls between chunks, so
    the text of a table chunk is whole inside one section."""
    for manual, rel in build_sections.CHUNK_FILES.items():
        tables = {c["chunk_id"]: c for c in
                  build_sections.read_chunks(ROOT / rel)
                  if c.get("block_type") == "table"}
        for s in corpus.sections:
            for sp in s["chunks"]:
                if sp["chunk_id"] in tables:
                    want = tables[sp["chunk_id"]]["display_text"]
                    assert wrapper.span_text(s, sp) == want


def test_livestock_stays_unverified(corpus):
    lg = [s for s in corpus.sections if s["manual"] == "livestock"]
    assert lg and all(s["extraction_confidence"] == "unverified" for s in lg)


def test_twins_are_symmetric_and_toc_names_both(corpus):
    twins = [s for s in corpus.sections if s.get("twin")]
    assert len(twins) >= 150
    for s in twins:
        assert corpus.by_id[s["twin"]]["twin"] == s["id"]
        assert {s["manual"], corpus.by_id[s["twin"]]["manual"]} == \
            {"dabi", "progoti"}
    for ln in corpus.toc.splitlines():
        if ln.startswith("#"):
            continue
        sid = ln.split(" | ")[0].split(" = ")[0]
        assert sid in corpus.by_id, ln
    # a Progoti section with a Dabi twin has no line of its own
    for s in twins:
        if s["manual"] == "progoti":
            assert not any(ln.startswith(s["id"] + " ")
                           for ln in corpus.toc.splitlines())


def test_the_shortlist_holds_the_gold_section_for_every_gold_question():
    """The measurement behind the shortlist (2026-12-10): word match over
    the sections' whole text puts the gold section in the top 8 for every
    scoreable gold question. If a change to the sections or the matcher
    drops one, this says so before a paid run does."""
    import embed
    import yaml
    c = wrapper.load()
    qs = []
    for p in ("gold/bootstrap.yaml", "gold/bootstrap_livestock_grow.yaml"):
        qs += yaml.safe_load((ROOT / p).read_text(encoding="utf-8"))["questions"]
    chunks = embed.load_corpus()
    loc = embed.locate_gold_chunks(qs, chunks)
    st = embed.gold_scoreability(qs, chunks)
    where = {sp["chunk_id"]: s["id"] for s in c.sections for sp in s["chunks"]}

    def fam(sid):
        return {sid, c.by_id[sid].get("twin")} - {None}
    missed = []
    for q in qs:
        if st[q["id"]]["status"] != "scoreable":
            continue
        gold = set().union(*[v for v in loc[q["id"]].values() if v])
        want = set().union(*[fam(where[g]) for g in gold if g in where])
        got = set().union(*[fam(s) for s in wrapper.shortlist(
            q["question_bn"], c)])
        if not want & got:
            missed.append(q["id"])
    assert missed == list(KNOWN_SHORTLIST_MISSES), missed


# A question the word match cannot place, kept visible rather than dropped.
KNOWN_SHORTLIST_MISSES = {
    # Became scoreable 2026-12-17, when its gold was corrected to the
    # expansion §1.1.1 prints. বিসিইউপি is in 100+ passages and পূর্ণরূপ in
    # none, so no word in the question singles out §1.1.1. The chat engine
    # answers it from its prompt's glossary instead.
    "G-218": "acronym question; the acronym is everywhere",
}


def test_the_router_sees_the_passage_that_matches():
    """2026-12-10: shown each section's opening text, the router chose the
    right section for 7 of 14; the answer is usually further in. It is now
    shown the passage the question's words match best."""
    c = wrapper.load()
    q = "প্রগতি কর্মসূচিতে মামলা সংক্রান্ত বিল-ভাউচার কে অনুমোদন করবেন?"
    _m, _s, user, ids = wrapper.route_prompt(q, [], c)
    assert "progoti:3.9.5" in ids
    assert "বিল-ভাউচার অনুমোদন করবেন" in user


def test_the_extractor_is_told_a_neighbouring_figure_is_not_the_answer():
    """G-211, 2026-12-10: a yearly per-branch limit set by the Regional
    Manager was given as "the branch-level approval limit". Rule 17."""
    assert "\n17. A figure answers the question only if" in wrapper.SYSTEM


def test_toc_fits_a_routing_request():
    toc = wrapper.load().toc
    tokens = len(toc) / generate.CHARS_PER_TOKEN
    assert tokens < 6000, f"toc is ~{tokens:.0f} tokens; limit is 8000/minute"


# --------------------------------------------------------------- the router
def test_router_ids_are_validated(corpus):
    ids, rej = wrapper.pick_ids({"sections": ["dabi:1.2", "nope:9", "dabi:1.2",
                                              "dabi:1.1.1", "dabi:1.1.2",
                                              "dabi:front"]}, corpus)
    assert rej == ["nope:9"]
    assert ids == ["dabi:1.2", "dabi:1.1.1", "dabi:1.1.2"]       # max three


def test_router_twin_of_a_taken_id_is_dropped(corpus):
    ids, _ = wrapper.pick_ids({"sections": ["dabi:1.2", "progoti:1.2"]}, corpus)
    assert ids == ["dabi:1.2"]


def test_router_reply_with_prose_around_json():
    assert wrapper.parse_json('Sure: ```json\n{"sections": []}\n```') == \
        {"sections": []}
    assert wrapper.parse_json("no json") is None


def test_progoti_question_reads_the_progoti_copy(corpus):
    import productmatch as pm
    pro, dab = pm.PROGRAMME_NAMES["progoti"][0], pm.PROGRAMME_NAMES["dabi"][0]
    s = corpus.by_id["dabi:1.2"]
    tw = corpus.twin(s)
    assert wrapper.preferred(s, f"{pro} সঞ্চয় কী?", corpus) is tw
    assert wrapper.preferred(s, "What is Progoti savings?", corpus) is tw
    assert wrapper.preferred(s, "সঞ্চয় কী?", corpus) is s
    assert wrapper.preferred(s, f"{dab} ও {pro}", corpus) is s


# ---------------------------------------------------------------- the checks
def _figure_sentence(corpus):
    """A real sentence with a figure, and the section and chunk it is in."""
    for s in corpus.sections:
        if s["manual"] != "dabi" or "front" in s["id"]:
            continue
        for sp in s["chunks"]:
            if sp["block_type"] != "prose":
                continue
            for sent in re.split(r"(?<=।)\s", wrapper.span_text(s, sp)):
                if re.search(r"[০-৯]{2,}", sent) and 30 < len(sent) < 200:
                    return s, sp, sent.strip()
    raise AssertionError("no figure sentence")


def test_check_accepts_a_verbatim_quote_with_its_figures(corpus):
    s, sp, sent = _figure_sentence(corpus)
    nums = " ".join(re.findall(r"[০-৯]{2,}", sent))
    assert wrapper.check(f"ফিগার {nums}", [{"section": s["id"], "text": sent}],
                         [s], corpus) == []


def test_check_folds_digits_and_whitespace(corpus):
    s, sp, sent = _figure_sentence(corpus)
    ascii_digits = canon(sent).replace(" ", "  ")
    assert wrapper.check("ok", [{"section": s["id"], "text": ascii_digits}],
                         [s], corpus) == []


def test_check_rejects_a_quote_that_is_not_in_the_section(corpus):
    s, sp, sent = _figure_sentence(corpus)
    bent = sent.replace("টাকা", "রুপি", 1) if "টাকা" in sent else sent + " অতিরিক্ত"
    p = wrapper.check("ok", [{"section": s["id"], "text": bent}], [s], corpus)
    assert any("not in section" in x for x in p)


def test_check_rejects_a_quote_from_a_section_not_given(corpus):
    s, sp, sent = _figure_sentence(corpus)
    other = next(x for x in corpus.sections
                 if x["id"] != s["id"] and x["id"] != s.get("twin")
                 and x["manual"] == "dabi")
    p = wrapper.check("ok", [{"section": other["id"], "text": sent}], [s],
                      corpus)
    assert any("was not given" in x for x in p)


def test_check_rejects_a_number_no_quote_contains(corpus):
    s, sp, sent = _figure_sentence(corpus)
    p = wrapper.check("সীমা ৯৯৯৯৯৭ টাকা", [{"section": s["id"], "text": sent}],
                      [s], corpus)
    assert any("999997" in x for x in p)


def test_clause_numbers_and_manual_names_are_not_figures():
    assert wrapper.numbers_in("dabi_2025 §5.4 অনুযায়ী ৫০০ টাকা") == ["500"]
    assert wrapper.numbers_in("1. প্রথম\n2. দ্বিতীয় ৩৫") == ["35"]
    assert wrapper.numbers_in("১,৫০,০০০ টাকা") == ["150000"]


def test_no_quotes_is_a_problem(corpus):
    s = corpus.by_id["dabi:1.2"]
    assert wrapper.check("ok", [], [s], corpus)


# ---------------------------------------------------- the whole answer, stubbed
QUESTION = "মেয়াদী সঞ্চয় সম্পর্কে ম্যানুয়ালে কী আছে?"


class Stub:
    """Plays the router, then the extractor, from a list of replies. Records
    every prompt it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, user, **opts):
        self.calls.append((system, user, opts))
        r = self.replies.pop(0)
        r = r(user) if callable(r) else r
        return r, {"model": "stub", "prompt_tokens": 100,
                   "output_tokens": 20}


def _good(corpus, sec_id):
    s = corpus.by_id[sec_id]
    sp = next(x for x in s["chunks"] if x["block_type"] == "prose")
    sent = wrapper.span_text(s, sp).split("\n")[-1][:160]
    return s, json.dumps({"found": True, "answer": "ম্যানুয়াল অনুযায়ী: " + sent,
                          "quotes": [{"section": sec_id, "text": sent}]},
                         ensure_ascii=False), sent


def test_answer_verified_end_to_end(corpus):
    s, reply, sent = _good(corpus, "dabi:1.2")
    stub = Stub(json.dumps({"sections": ["dabi:1.2"], "reason": "x"}), reply)
    a, meta = wrapper.answer(QUESTION, "bn", corpus=corpus, complete=stub)
    assert len(stub.calls) == 2
    assert meta["verify"] == "verified" and meta["route_ids"] == ["dabi:1.2"]
    assert sent[:40] in a["answer"]
    assert meta["quote_chunks"] and a["citations"]
    # step A saw the word-match candidates, step B the section text and rules
    assert stub.calls[0][0] == wrapper.ROUTER_PICK_SYSTEM
    assert "### " in stub.calls[0][1] and corpus.toc[:200] not in stub.calls[0][1]
    assert s["display_text"][:60] in stub.calls[1][1]
    assert stub.calls[1][0] == wrapper.SYSTEM


def test_a_bad_quote_is_retried_once_with_the_error(corpus):
    s, good, sent = _good(corpus, "dabi:1.2")
    bad = json.dumps({"found": True, "answer": "x",
                      "quotes": [{"section": "dabi:1.2",
                                  "text": "এই বাক্যটি ম্যানুয়ালে নেই"}]},
                     ensure_ascii=False)
    stub = Stub(json.dumps({"sections": ["dabi:1.2"]}), bad, good)
    a, meta = wrapper.answer(QUESTION, "bn", corpus=corpus, complete=stub)
    assert meta["verify"] == "verified" and meta["extract_attempts"] == 2
    assert "REJECTED" in stub.calls[2][1] and "not in section" in stub.calls[2][1]


def test_two_bad_replies_show_the_not_found_message(corpus):
    bad = json.dumps({"found": True, "answer": "সীমা ৭৭৭৭৭৭ টাকা",
                      "quotes": [{"section": "dabi:1.2",
                                  "text": "এই বাক্যটি ম্যানুয়ালে নেই"}]},
                     ensure_ascii=False)
    stub = Stub(json.dumps({"sections": ["dabi:1.2"]}), bad, bad)
    a, meta = wrapper.answer(QUESTION, "bn", corpus=corpus, complete=stub)
    assert meta["verify"] == "failed"
    assert generate.ABSTAIN_TEXT in a["answer"]
    assert "777777" not in a["answer"] and not a["citations"]


def test_found_false_twice_shows_the_not_found_message(corpus):
    """Not found in the chosen sections, then not found on the second look
    at the next word matches: the not-found message."""
    nf = json.dumps({"found": False, "answer": "x", "quotes": []})
    stub = Stub(json.dumps({"sections": ["dabi:1.2"]}), nf, nf)
    a, meta = wrapper.answer(QUESTION, "bn", corpus=corpus, complete=stub)
    assert meta["verify"] == "not_found" and meta["second_look"] is True
    assert len(stub.calls) == 3
    assert generate.ABSTAIN_TEXT in a["answer"]


def test_the_second_look_reads_the_next_word_matches(corpus):
    p = wrapper.plan(QUESTION, "bn", corpus=corpus,
                     complete=Stub(json.dumps({"sections": ["dabi:1.2"]})))
    assert p.reserve and p.reserve[0]["id"] not in p.ids
    nxt = p.reserve[0]
    sp = next(x for x in nxt["chunks"] if x["block_type"] == "prose")
    sent = wrapper.span_text(nxt, sp).split("\n")[-1][:120]
    found = json.dumps({"found": True, "answer": "উত্তর",
                        "quotes": [{"section": nxt["id"], "text": sent}]},
                       ensure_ascii=False)
    stub = Stub(json.dumps({"sections": ["dabi:1.2"]}),
                json.dumps({"found": False, "answer": "x", "quotes": []}),
                found)
    a, meta = wrapper.answer(QUESTION, "bn", corpus=corpus, complete=stub)
    assert meta["verify"] == "verified" and meta["second_look"] is True
    assert nxt["id"] in stub.calls[2][1] and a["citations"]


def test_an_answer_with_one_good_quote_is_shown_with_a_note(corpus):
    """SHOWN, NOT HIDDEN: the checks still fail after the retry (a figure in
    no quote) but one quote is the manual's own words -- shown, with the
    note, listing only the good quote."""
    import ui_strings
    s, good, sent = _good(corpus, "dabi:1.2")
    bad = json.dumps({"found": True, "answer": "সীমা ৭৭৭৭৭৭ টাকা",
                      "quotes": [{"section": "dabi:1.2", "text": sent},
                                 {"section": "dabi:1.2",
                                  "text": "এই বাক্যটি ম্যানুয়ালে নেই"}]},
                     ensure_ascii=False)
    stub = Stub(json.dumps({"sections": ["dabi:1.2"]}), bad, bad)
    a, meta = wrapper.answer(QUESTION, "bn", corpus=corpus, complete=stub)
    assert meta["verify"] == "unverified"
    assert ui_strings.t("answer_unverified", "bn") in a["answer"]
    assert [q["text"] for q in meta["quotes"]] == [sent]


ENGLISH = "What is the office dress code?"


def test_an_english_question_uses_the_table_of_contents(corpus):
    assert not wrapper.word_match_ok(ENGLISH)
    mode, system, user, ids = wrapper.route_prompt(ENGLISH, [], corpus)
    assert mode == "toc" and system == wrapper.ROUTER_SYSTEM and not ids


def test_no_section_in_toc_mode_means_no_extraction_call(corpus):
    stub = Stub(json.dumps({"sections": [], "reason": "nothing"}))
    a, meta = wrapper.answer(ENGLISH, "en", corpus=corpus, complete=stub)
    assert len(stub.calls) == 1 and meta["floor_fired"] is True
    assert generate.ABSTAIN_TEXT_EN in a["answer"]


def test_a_shortlist_router_naming_nothing_still_reads_the_top_two(corpus):
    """ANSWER MORE: in shortlist mode an empty route reads the two best word
    matches anyway; the extractor decides."""
    nf = json.dumps({"found": False, "answer": "x", "quotes": []})
    stub = Stub(json.dumps({"sections": []}), nf, nf)
    a, meta = wrapper.answer(QUESTION, "bn", corpus=corpus, complete=stub)
    assert meta["route_fallback"] is True
    assert meta["route_ids"] == meta["route_shortlist"][:2]
    assert len(stub.calls) == 3


def test_unparseable_router_reply_is_an_empty_route(corpus):
    stub = Stub("I cannot help")
    _, meta = wrapper.answer(ENGLISH, "en", corpus=corpus, complete=stub)
    assert meta["route_parsed"] is False and meta["route_ids"] == []


# --------------------------------------------------- the prompt and the budget
def test_extractor_keeps_every_rule_of_the_current_prompt():
    for i in range(1, 15):
        assert f"\n{i}. " in wrapper.SYSTEM, f"rule {i} is gone"
    assert "CITATIONS:" not in wrapper.SYSTEM
    assert '"quotes"' in wrapper.SYSTEM and "rule 4" in wrapper.SYSTEM


def test_context_stops_at_the_budget_and_keeps_the_first(corpus):
    big = sorted(corpus.sections, key=lambda s: -s["chars"])[:3]
    ctx, used, left = wrapper.context_block(big, corpus, 9000)
    assert used and used[0] is big[0] and left
    assert len(ctx) <= 9000 + 1500


def test_estimate_fits_the_minute_limit_for_a_typical_question(corpus):
    secs = [corpus.by_id["dabi:1.2"]]
    a, b = wrapper.estimate_tokens(QUESTION, secs, corpus)
    assert a < wrapper.TPM_LIMIT and b < wrapper.TPM_LIMIT


def test_a_router_reply_cut_off_while_reasoning_is_retried(corpus):
    """2026-12-09, G-209/G-210: gpt-oss-20b spent its whole 400-token cap
    reasoning and wrote nothing. The router now asks for low effort with
    room to spare, and a cut-off reply is retried once at a higher cap."""
    caps = []

    def complete(system, user, max_tokens=None, reasoning_effort=None):
        caps.append((max_tokens, reasoning_effort))
        if len(caps) == 1:
            e = generate.ReplyTruncated("truncated during reasoning")
            e.meta = {"prompt_tokens": 5000, "output_tokens": max_tokens}
            raise e
        return json.dumps({"sections": ["dabi:1.2"]}), {
            "model": "stub", "prompt_tokens": 5000, "output_tokens": 50}
    saved = generate._STATE.get("provider")
    generate._STATE["provider"] = "groq"
    try:
        p = wrapper.plan(QUESTION, "bn", corpus=corpus, complete=complete)
    finally:
        generate._STATE["provider"] = saved
    assert caps == [(wrapper.ROUTER_MAX_TOKENS, "low"),
                    (wrapper.ROUTER_RETRY_TOKENS, "low")]
    assert p.ids == ["dabi:1.2"] and p.meta["route_attempts"] == 2
    assert p.meta["route_prompt_tokens"] == 10000      # both were billed


def test_the_extractor_asks_for_its_own_cap(corpus, monkeypatch):
    got = {}

    def guarded(system, user, max_tokens=None):
        got["max_tokens"] = max_tokens
        return json.dumps({"found": False, "answer": "-", "quotes": []}), {}
    monkeypatch.setattr(generate, "complete_guarded", guarded)
    s = corpus.by_id["dabi:1.2"]
    wrapper.answer_one({"question_id": "Q", "question_bn": QUESTION,
                        "answer_lang": "bn", "sections": [s],
                        "chunks": wrapper.chunk_records(s)}, corpus=corpus)
    assert got["max_tokens"] == wrapper.EXTRACT_MAX_TOKENS
