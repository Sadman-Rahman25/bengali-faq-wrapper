"""The chat engine (chat_engine.py): the question alone to the model, with a
BRAC Microfinance prompt -- no manual text. The model is a stub here."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import chat_engine  # noqa: E402
import generate     # noqa: E402
import productmatch  # noqa: E402
import ui_strings   # noqa: E402

PRO = productmatch.PROGRAMME_NAMES["progoti"][0]
Q = PRO + " লোন কী?"
SADHIN = next(n for k, n, _a, _p in productmatch.NAMED if k == "shadhin_loan")


def stub(reply):
    calls = []

    def complete(system, user):
        calls.append((system, user))
        return reply, {"model": "stub", "prompt_tokens": 900,
                       "output_tokens": 120}
    complete.calls = calls
    return complete


def test_the_prompt_keeps_to_brac_and_does_not_invent_figures():
    s = chat_engine.SYSTEM
    assert "BRAC Microfinance" in s and "[OFF_TOPIC]" in s
    assert "[UNKNOWN]" in s and "[MANUAL]" in s and "[GENERAL]" in s
    assert "usually approves" in s and "Never state a figure" in s
    assert "BCUP" in s and "beneficiaries" in s


def test_only_a_few_passages_are_sent_not_the_manual():
    f = stub(PRO + " একটি ঋণ কর্মসূচি।")
    a, meta = chat_engine.answer(Q, "bn", complete=f)
    system, user = f.calls[0]
    assert system == chat_engine.SYSTEM
    assert "[M1]" in user and "THE MANUALS" not in user
    assert 0 < meta["n_chunks"] <= chat_engine.EXCERPT_CHUNKS
    assert len(user) < chat_engine.EXCERPT_CHARS + 1500
    assert meta["verify"] == "general"      # no [MANUAL] mark from the stub


def test_every_answer_says_it_is_general():
    a, _ = chat_engine.answer(Q, "bn", complete=stub("উত্তর।"))
    assert ui_strings.t("answer_general", "bn") in a["answer"]
    a, _ = chat_engine.answer("What is a Progoti loan?", "en",
                              complete=stub("An answer."))
    assert ui_strings.t("answer_general", "en") in a["answer"]


def test_a_product_status_note_goes_to_the_model():
    import registry
    reg = registry.load()
    q = next(q for q in (
        SADHIN + " কি এখন পাওয়া যায়?", "Is the Sadhin loan available?")
        if generate.status_block(q, reg))
    f = stub("উত্তর।")
    chat_engine.answer(q, "bn", complete=f)
    assert "PRODUCT STATUS" in f.calls[0][1]


def test_an_empty_reply_is_the_not_known_text_without_the_note():
    a, meta = chat_engine.answer(Q, "bn", complete=stub(""))
    assert ui_strings.t("chat_unknown", "bn") in a["answer"]
    assert ui_strings.t("answer_general", "bn") not in a["answer"]
    assert meta["chat_status"] == "unknown"


def test_unknown_is_the_fixed_text_after_the_registry_status():
    """The registry's own status line comes first; whatever the model wrote
    before the mark goes (G-209.v1: its own "no information" line, then the
    fixed text saying the same)."""
    from gold_eval import is_abstention
    a, meta = chat_engine.answer(
        Q, "bn", complete=stub("এ বিষয়ে আমার কাছে তথ্য নেই।\n[UNKNOWN] ৬ মাস"))
    text = a["answer"]
    assert "আমার কাছে তথ্য নেই" not in text and "৬" not in text
    assert text.rstrip().endswith(ui_strings.t("chat_unknown", "bn"))
    assert meta["chat_status"] == "unknown" and is_abstention(text)
    for lang in ("en", "bn"):
        assert is_abstention(ui_strings.t("chat_unknown", lang))


def test_off_topic_is_the_fixed_text_without_the_note():
    a, meta = chat_engine.answer("What is the capital of France?", "en",
                                 complete=stub("[OFF_TOPIC]"))
    assert a["answer"] == ui_strings.t("chat_off_topic", "en")
    assert meta["chat_status"] == "off_topic"


def test_figures_are_dropped_g217():
    """G-217, 2026-12-14: an invented term and service charge for a
    suspended loan, softened with "usually" and "about"."""
    reply = ("এই ঋণ বর্তমানে স্থগিত আছে।\n\nবৈশিষ্ট্য:\n"
             "- মেয়াদ: সাধারণত ৬ মাস থেকে ২৪ মাসের মধ্যে।\n"
             "- সার্ভিস চার্জ: প্রায় ১\u2011২ %।\n"
             "এটি চিকিৎসা খরচ মেটাতে সাহায্য করে।")
    a, meta = chat_engine.answer(Q, "bn", complete=stub(reply))
    text = a["answer"]
    for gone in ("৬", "২৪", "%", "বৈশিষ্ট্য"):
        assert gone not in text, gone
    assert "স্থগিত" in text and "চিকিৎসা খরচ" in text
    assert meta["figures_removed"] == 2
    assert ui_strings.t("chat_figures_removed", "bn") in text


def test_figure_guard_keeps_what_is_not_a_figure():
    keep = ("BRAC was founded in 1972.", "ধারা ৫.৪ দেখুন।",
            "Dabi serves women members.")
    for t in keep:
        assert chat_engine.drop_figures(t) == (t, 0), t
    for t in ("The ceiling is Tk 5 lakh.", "Term is 12-24 months.",
              "রেট ২৪%।", "৫০,০০০ টাকা পর্যন্ত।", "Charge is 24 percent."):
        assert chat_engine.drop_figures(t)[1] == 1, t


def test_no_fixed_text_names_the_branch_manager():
    """G-213 forbids শাখা ব্যবস্থাপক: a note naming it failed that question."""
    for k in ("answer_general", "chat_unknown", "chat_off_topic",
              "chat_figures_removed"):
        assert "শাখা ব্যবস্থাপক" not in ui_strings.t(k, "bn")
        assert "Branch Manager" not in ui_strings.t(k, "en")


# -------------------------------------------------------------- the page
PAGE = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, generate, wrapper, forbidden_store
import streamlit as st
if not os.environ.get(forbidden_store.KEY_ENV):
    forbidden_store.problem = lambda fb: None
    forbidden_store.armed_but_missing = lambda g, fb: []
app.ENGINE = "chat"
app.OUT = __import__("pathlib").Path(os.environ["CH_OUT"])
app.DEMO_ANSWERS = app.OUT / "a.jsonl"
app.DEMO_META = app.OUT / "m.jsonl"
app.DEMO_RETRIEVED = app.OUT / "r.jsonl"
import answer_cache
answer_cache.DIR = app.OUT / "cache"
app.faq_match = lambda q, v, ix: (None, {{}})
class _Ix:
    def query_vector(self, q): return None
app.index = lambda: _Ix()
wrapper.budget = lambda *a, **k: (True, "ok")
CASE = os.environ["CH_CASE"]
def groq(system, user, cache_system, key, state, max_tokens=None,
         reasoning_effort=None):
    with open(os.environ["CH_LOG"], "a", encoding="utf-8") as f:
        f.write(system[:40] + "\\n")
    pin = generate._STATE.get("pin")
    with open(os.environ["CH_LOG"], "a", encoding="utf-8") as f:
        f.write("MODEL " + str(pin) + "\\n")
    if CASE == "first_limited" and pin == app.chat_engine.MODEL:
        raise generate.ProviderError(
            "every model failed; tried [{{'status': 429, 'daily': True}}] "
            "tokens per day (TPD)")
    if CASE == "limit":
        raise generate.ProviderError(
            "every model failed; tried [{{'status': 429, 'daily': True}}] "
            "tokens per day (TPD)")
    return "CHAT ANSWER about BRAC.", {{"model": "stub",
                                        "finish_reason": "stop"}}
generate._BACKENDS["groq"] = groq
os.environ.setdefault("GROQ_API_KEY", "stub")
st.session_state.setdefault("lang", "en")
if "asked" not in st.session_state:
    st.session_state["asked"] = "What is a BRAC Progoti loan?"
app.main()
"""


def _snapshot():
    """AppTest runs the page in this process, so the page's stubs would
    leak into every test that runs after it. Save what it changes."""
    import answer_cache
    import app
    import forbidden_store
    import wrapper
    names = {app: ("ENGINE", "OUT", "DEMO_ANSWERS", "DEMO_META",
                   "DEMO_RETRIEVED", "faq_match", "index"),
             wrapper: ("budget",), answer_cache: ("DIR",),
             forbidden_store: ("problem", "armed_but_missing")}
    attrs = [(m, n, getattr(m, n)) for m, ns in names.items() for n in ns
             if hasattr(m, n)]
    return attrs, dict(generate._BACKENDS), dict(os.environ)


def _restore(saved):
    attrs, backends, env = saved
    for m, n, v in attrs:
        setattr(m, n, v)
    generate._BACKENDS.clear()
    generate._BACKENDS.update(backends)
    os.environ.clear()
    os.environ.update(env)


def _page(case):
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    (d / "s.py").write_text(PAGE.format(root=str(ROOT)), encoding="utf-8")
    saved = _snapshot()
    os.environ.update(CH_CASE=case, CH_OUT=str(d), CH_LOG=str(d / "log"))
    try:
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120).run()
    finally:
        _restore(saved)
    md = "\n".join(m.value for m in at.markdown)
    log = (d / "log").read_text(encoding="utf-8") \
        if (d / "log").exists() else ""
    return at, md, log


def test_the_page_answers_from_the_chat_engine():
    at, md, log = _page("ok")
    assert not at.exception, at.exception
    assert "CHAT ANSWER about BRAC." in md
    assert log.startswith(chat_engine.SYSTEM[:40])        # one call
    assert ui_strings.t("answer_general", "en")[:30] in md


def test_the_page_says_paused_when_groq_is_out_of_quota():
    import app
    at, md, _log = _page("limit")
    assert not at.exception, at.exception
    assert app.t("limit_reached", "en") in md


def test_a_used_up_model_hands_over_to_the_fallback():
    """2026-12-20: the owner saw "Live answers are paused". Groq's limits are
    per model, so the fallback answers instead."""
    import app
    assert chat_engine.FALLBACK_MODELS
    at, md, log = _page("first_limited")
    assert not at.exception, at.exception
    assert "CHAT ANSWER about BRAC." in md
    assert app.t("limit_reached", "en") not in md
    tried = [ln[6:] for ln in log.splitlines() if ln.startswith("MODEL ")]
    assert tried[0] == chat_engine.MODEL
    assert tried[-1] == chat_engine.FALLBACK_MODELS[0]


# ------------------------------------------------ the hybrid (2026-12-15)
G213 = PRO + " কর্মসূচিতে মামলা সংক্রান্ত বিল-ভাউচার কে অনুমোদন করবেন?"


def test_passages_follow_the_programme_the_question_names():
    cites = [chat_engine.cite_of(c) for c in chat_engine.excerpts(G213)]
    assert cites and cites[0] == "progoti §3.9.6"
    assert not any(c and c.startswith("dabi") for c in cites)
    total = sum(len(c["display_text"]) for c in chat_engine.excerpts(G213))
    assert total <= chat_engine.EXCERPT_CHARS


def test_no_passages_for_an_off_topic_question():
    assert chat_engine.excerpts("What is the capital of France?") == []
    assert "(none matched)" in chat_engine.prompt_user(
        "What is the capital of France?", "en", None, [])


def test_a_manual_answer_is_cited_and_noted():
    seen = {}

    def f(system, user):
        seen["user"] = user
        return ("[MANUAL] আঞ্চলিক ব্যবস্থাপক এই সাময়িক খরচ অনুমোদন করবেন [M1]।",
                {"model": "stub", "provider": "groq"})
    a, meta = chat_engine.answer(G213, "bn", complete=f)
    assert "[M1] (progoti §" in seen["user"]
    assert "[M1]" not in a["answer"] and "[MANUAL]" not in a["answer"]
    assert "progoti §3.9.6" in a["citations"]
    assert meta["verify"] == "manual" and meta["chat_status"] == "manual"
    assert meta["quote_chunks"]
    assert ui_strings.t("chat_manual_note", "bn") in a["answer"]
    assert ui_strings.t("answer_general", "bn") not in a["answer"]


def test_a_manual_answer_keeps_only_figures_the_passage_prints():
    def f(system, user):
        return ("[MANUAL] আঞ্চলিক ব্যবস্থাপক অনুমোদন করবেন [M1]। "
                "খরচ ৯৯৯ টাকার বেশি হবে না [M1]।", {"model": "stub"})
    a, meta = chat_engine.answer(G213, "bn", complete=f)
    assert "৯৯৯" not in a["answer"] and meta["figures_removed"] == 1
    assert "আঞ্চলিক ব্যবস্থাপক" in a["answer"]


def test_manual_with_no_label_counts_as_general():
    a, meta = chat_engine.answer(
        G213, "bn", complete=stub("[MANUAL] সাধারণত আঞ্চলিক ব্যবস্থাপক।"))
    assert meta["chat_status"] == "general" and not a["citations"]
    assert ui_strings.t("answer_general", "bn") in a["answer"]


# ---------------------------------- after the hybrid's first run (2026-12-15)
def test_labels_in_other_brackets_still_cite():
    """G-212, G-213, G-215: (M1), 【M1】, [ M1 ] were read as no label."""
    for mark, label in (("(MANUAL)", "(M1)"), ("【MANUAL】", "【M1】"),
                        ("[ MANUAL ]", "[ M1 ]"), ("[MANUAL]", "[M১]")):
        reply = f"{mark} আঞ্চলিক ব্যবস্থাপক অনুমোদন করবেন {label}।"
        a, meta = chat_engine.answer(G213, "bn", complete=stub(reply))
        assert meta["chat_status"] == "manual", mark + label
        assert "progoti §3.9.6" in a["citations"]
        assert "M1" not in a["answer"] and "M১" not in a["answer"]


def test_a_named_product_brings_its_table_row():
    """M-008: 'WASH loan' in English never reached the table with its
    amounts; the word match sent the same 'loan' passages every time."""
    import registry
    reg = registry.load()
    for q in ("What is the maximum WASH loan amount?",
              "WASH loan er max amount koto?"):
        ch = chat_engine.excerpts(q, reg=reg)
        assert ch[0]["chunk_id"].endswith("0013_p2"), q
        assert "লক্ষ" in ch[0]["display_text"]


def test_a_manual_figure_from_the_table_is_kept():
    q = "What is the maximum WASH loan amount?"

    def f(system, user):
        return ("[MANUAL] For water treatment plant entrepreneurs the WASH "
                "loan is 1 lakh to 3 lakh taka [M1].", {"model": "stub"})
    a, meta = chat_engine.answer(q, "en", complete=f)
    assert "3 lakh" in a["answer"] and meta["figures_removed"] == 0


def test_window_keeps_the_part_that_names_the_product():
    import re
    text = "x" * 3000 + "\nWASH loan: 1 lakh\n" + "y" * 3000
    cut = chat_engine._window(text, 500, re.compile("WASH loan"))
    assert cut.startswith("WASH loan") and len(cut) == 500


def test_general_approver_claims_get_a_usually():
    reply = ("The branch manager approves the loan. Members repay weekly.\n"
             "- শাখা ব্যবস্থাপক ঋণ অনুমোদন করেন।")
    a, meta = chat_engine.answer("Who approves a loan at BRAC?", "en",
                                 complete=stub(reply))
    assert "Usually, the branch manager approves" in a["answer"]
    assert "Members repay weekly." in a["answer"]
    assert meta["roles_hedged"] == 2


def test_a_manual_answer_is_not_hedged():
    a, meta = chat_engine.answer(
        G213, "bn",
        complete=stub("[MANUAL] এলাকা ব্যবস্থাপক অনুমোদন করবেন [M1]।"))
    assert meta["roles_hedged"] == 0 and "সাধারণত" not in a["answer"]


# --------------------------------------------- second hybrid run (2026-12-17)
def test_english_amounts_match_the_manuals_bengali_ones():
    """M-004.en .. M-010.en lost correct amounts: "Tk 50,000" was 50000,
    the manual's "৫০ হাজার" was 50."""
    v = chat_engine._values
    assert v("Tk 50,000") == v("50 thousand") == {50000.0}
    assert v("৫০ হাজার", collapse=False) == {50000.0}
    assert v("১ লক্ষ ৫০ হাজার") == {150000.0}
    assert 150000.0 in v("১.৫ লক্ষ (দেড় লক্ষ)", collapse=False)
    passage = [{"chunk_id": "x",
                "display_text": "এই লোন: ১৫ হাজার থেকে ১ লক্ষ টাকা।"}]
    allowed = chat_engine.allowed_values(passage, None, set())
    text, n = chat_engine.drop_figures(
        "The WASH loan is Tk 15,000 to Tk 1,00,000.", allowed)
    assert n == 0 and "15,000" in text


def test_figures_from_another_products_row_are_dropped():
    """M-001.banglish gave the Prottasha loan's terms as the general loan's;
    M-007 and the table: only the asked product's row counts."""
    import registry
    reg = registry.load()
    q = "What is the maximum WASH loan amount?"
    table = chat_engine.excerpts(q, reg=reg)[0]
    assert table["chunk_id"].endswith("0013_p2")
    wash = chat_engine.allowed_values([table], reg, {"wash_loan"})
    every = chat_engine.allowed_values([table], reg, set())
    assert 15000.0 in wash and 20000.0 not in wash   # 20 হাজার: Projukti's
    assert 20000.0 in every


def test_the_general_loans_features_follow_its_heading():
    """M-001: the Dabi general loan's ceiling and term sit in the passage
    after the one that names it."""
    import registry
    reg = registry.load()
    ch = chat_engine.excerpts("Dabi general loan amount?", reg=reg)
    assert ch[0]["chunk_id"] == "dabi_2025_0011"
    vals = chat_engine.allowed_values(ch[:1], reg, {"dabi_general_loan"})
    assert 20000.0 in vals and 500000.0 in vals


def test_a_mid_sentence_product_name_does_not_start_a_block():
    import registry
    reg = registry.load()
    rows = chat_engine.owned_lines(
        "দাবি + সাধারণ লোন:\nবাধ্যতামূলক সাধারণ সঞ্চয় ৫%", None, reg.products)
    assert [o for o, _ in rows] == ["dabi_general_loan"] * 2


def test_bare_and_note_labels_are_read():
    """G-210: a bare "M2" and "(উপরের তথ্য M2 থেকে নেওয়া হয়েছে)"."""
    chunks = [{"chunk_id": "a"}, {"chunk_id": "b"}]
    text, used = chat_engine.read_labels(
        "ঋণ সিলিং ৩ লক্ষ M2।\n(উপরের তথ্য M2 থেকে নেওয়া হয়েছে)", chunks)
    assert used == [chunks[1]]
    assert "M2" not in text and "উপরের তথ্য" not in text


def test_headings_left_empty_by_the_figure_guard_go():
    """G-210: "নতুন ঋণ" and "রিপিট ঋণ" were left with nothing under them."""
    text, n = chat_engine.drop_figures(
        "সিলিং নিম্নরূপ।\nনতুন ঋণ\n- ৩ লক্ষ টাকা।\nরিপিট ঋণ\n- ৫ লক্ষ টাকা।")
    assert n == 2 and "নতুন ঋণ" not in text and "রিপিট ঋণ" not in text
    assert "সিলিং নিম্নরূপ।" in text


# ---------------------------------------------- third hybrid run (2026-12-17)
def test_two_bands_after_a_comma_are_not_joined():
    """M-008.banglish: "১ লক্ষ, ৫০ হাজার" was read as one 150000."""
    v = chat_engine._values
    assert v("১৫ হাজার থেকে ১ লক্ষ, ৫০ হাজার থেকে ৩ লক্ষ টাকা") == {
        15000.0, 100000.0, 50000.0, 300000.0}
    assert v("১ লক্ষ ৫০ হাজার") == {150000.0}


def test_a_range_shares_its_unit():
    """M-006.banglish: a correct "১–৩ লক্ষ" was dropped as an unknown 1."""
    v = chat_engine._values
    for t in ("১–৩ লক্ষ", "১-৩ লক্ষ", "1 to 3 lakh", "১ থেকে ৩ লক্ষ"):
        assert v(t) == {100000.0, 300000.0}, t
    assert v("৪/৬/৯ মাস") == {4.0, 6.0, 9.0}


def test_the_word_passages_never_reaches_the_reader():
    f = chat_engine.no_passage_word
    assert f("সিলিং passages‑এ দেওয়া নেই।") == "সিলিং ম্যানুয়ালে দেওয়া নেই।"
    assert "প্যাসেজ" not in f("প্যাসেজগুলোতে কোনো তথ্য নেই।")
    assert f("The passages do not give it.") == "The manual does not give it."


def test_the_raw_reply_is_kept_for_evals():
    a, meta = chat_engine.answer(Q, "bn", complete=stub("[GENERAL] উত্তর।"))
    assert meta["raw_reply"] == "[GENERAL] উত্তর।"


def test_the_prompt_says_dabi_plus_is_the_programme():
    assert '"Dabi+"' in chat_engine.SYSTEM
    assert "Never expand an abbreviation" in chat_engine.SYSTEM
    assert "CDO is a Community Development Officer" in chat_engine.SYSTEM
    assert 'never use the words "passages"' in chat_engine.SYSTEM


# ---------------------------------------------- fourth hybrid run (2026-12-17)
def test_rule_2_keeps_the_labels():
    """Rule 2 ("never mention labels") made the model drop its [Mn] labels:
    7 of 23 [MANUAL] replies named no passage."""
    s = chat_engine.SYSTEM
    assert "never mention" not in s.lower() or "labels" not in s.split(
        "never use the words")[1].split(".")[0]
    assert "labels after each fact are still required" in s


def test_an_unlabelled_manual_reply_cites_the_passage_printing_its_figures():
    """M-006.banglish: correct, [MANUAL], no label -> was 'not known'."""
    import registry
    q = "18 mas meyadi loane koto taka dewa hoy?"
    reply = ("[MANUAL] ১৮ মাস মেয়াদি লোনের জন্য নতুন লোনের পরিমাণ "
             "১ লক্ষ থেকে ৩ লক্ষ টাকা।")
    a, meta = chat_engine.answer(q, "bn", complete=stub(reply))
    assert meta["chat_status"] == "manual" and meta["labels_inferred"]
    assert "৩ লক্ষ" in a["answer"]
    assert any(c.startswith("dabi_2025 §") for c in a["citations"])
    assert registry.load().products_named(q)        # the alias is known


def test_an_unlabelled_manual_reply_with_an_unprinted_figure_stays_general():
    a, meta = chat_engine.answer(
        "18 mas meyadi loane koto taka dewa hoy?", "bn",
        complete=stub("[MANUAL] এটি দাবির একটি লোন। লোনের পরিমাণ ৯ লক্ষ টাকা।"))
    assert meta["chat_status"] == "general" and "৯" not in a["answer"]
    assert not a["citations"]


def test_digit_groups_split_by_narrow_spaces():
    """M-008.en, M-009.en: "50\u202f000" was read as 50 and dropped."""
    v = chat_engine._values
    assert v("50\u202f000 to 300\u202f000 taka") == {50000.0, 300000.0}
    assert v("20\u00a0000 up to 1\u202f00\u202f000") == {20000.0, 100000.0}


def test_numbers_in_words_are_figures():
    """M-001.en "twenty thousand up to five lakh"; G-217 "এক বছর"."""
    assert chat_engine._values("twenty thousand up to five lakh") == {
        20000.0, 500000.0}
    text, n = chat_engine.drop_figures(
        "মেয়াদ সাধারণত এক বছরের মধ্যে। এটি চিকিৎসার জন্য।")
    assert n == 1 and text == "এটি চিকিৎসার জন্য।"
    keep = "Only one loan is given per family."
    assert chat_engine.drop_figures(keep) == (keep, 0)


def test_bold_list_headings_left_empty_go():
    """M-007.banglish: "- **লোনের পরিমাণ**" stayed with its items gone."""
    t = ("ওয়াশ লোন দাবির আওতায় দেওয়া হয়।\n- **লোনের পরিমাণ**\n"
         "  - ১৫,০০০ থেকে ১,০০,০০০ টাকা।\n- **লোনের মেয়াদ**\n"
         "  - ১৫,০০০ থেকে ৫০,০০০ টাকা: ১২ মাস।\n- **কিস্তি** – মাসিক।")
    text, n = chat_engine.drop_figures(t)
    assert "লোনের পরিমাণ" not in text and "লোনের মেয়াদ" not in text
    assert "কিস্তি" in text and n == 2


def test_the_engines_refusal_wording_scores_as_a_refusal():
    """G-210 said "The operation manual does not give ..."."""
    from gold_eval import is_abstention
    assert is_abstention("The operation manual does not give the ceiling.")
    assert is_abstention("অপারেশন ম্যানুয়ালে এই তথ্য নেই।")


# ------------------------------------------- Dabi+ asks which loan (2026-12-18)
def _no_call(system, user):
    raise AssertionError("the model must not be called")


def test_a_dabi_plus_loan_question_asks_which_loan():
    """The owner's choice A: M-002 gave the 18-month row as "Dabi+"."""
    for q, lang in (("dabi+ loaner poriman ar meyad koto?", "bn"),
                    ("Dabi+ loan amount?", "en"),
                    ("Dabi plus loan term?", "en")):
        a, meta = chat_engine.answer(q, lang, complete=_no_call)
        assert meta["chat_status"] == "clarify" and meta["model_skipped"]
        assert not a["citations"]
    assert "18-month loan" in a["answer"] and "WASH Loan" in a["answer"]
    assert "(suspended)" in a["answer"]
    assert ui_strings.t("answer_general", "en") not in a["answer"]


def test_a_named_dabi_loan_or_a_rule_still_goes_to_the_model():
    import registry
    general = next(p["name_bn"] for p in registry.load().products
                   if p["product_id"] == "dabi_general_loan")
    for q in (general + " কত টাকা?", "WASH loan amount?"):
        a, meta = chat_engine.answer(q, "bn", complete=stub("[GENERAL] ঠিক।"))
        assert meta["chat_status"] == "general", q


# ---------------------------------------------- fifth hybrid run (2026-12-18)
def _sweep(rid, col):
    import csv
    with open(ROOT / "data/eval/sweep_questions.csv", encoding="utf-8") as fh:
        return next(r for r in csv.DictReader(fh) if r["id"] == rid)[col]


def test_labels_with_no_mark_are_a_manual_answer():
    """M-008.banglish, M-009.banglish: correct and labelled, no [MANUAL]
    mark -> treated as general, figures dropped, "not known"."""
    a, meta = chat_engine.answer(
        _sweep("M-009", "banglish"), "bn",
        complete=stub("প্রযুক্তি লোনের পরিমাণ ২০ হাজার টাকা থেকে ১ লক্ষ টাকা [M1]"))
    assert meta["chat_status"] == "manual" and meta["figures_removed"] == 0
    assert "২০ হাজার" in a["answer"] and a["citations"]


def test_narrow_space_groups_are_joined_before_the_clean_up():
    """M-001.en: "20\u202f000" made answer_clean replace the whole line."""
    raw = ("[MANUAL] The Dabi general loan is for working women aged 18-70, "
           "with only one loan per household [M1]. The loan amount can range "
           "from 20\u202f000 up to 5 lakh or more [M1].")
    a, meta = chat_engine.answer(_sweep("M-001", "en"), "en",
                                 complete=stub(raw))
    assert "20,000 up to 5 lakh" in a["answer"]
    assert "only one loan per household" in a["answer"]
    assert meta["figures_removed"] == 0
    assert len(a["citations"]) == len(set(a["citations"]))


def test_a_written_out_amount_does_not_take_the_next_unit():
    """"২০,০০০ থেকে ৫ লক্ষ" was read as 2,000,000,000."""
    v = chat_engine._values
    assert v("২০,০০০ থেকে ৫ লক্ষ") == {20000.0, 500000.0}
    assert v("20,000 to 5 lakh") == {20000.0, 500000.0}
    assert v("১–৩ লক্ষ") == {100000.0, 300000.0}


def test_number_words_need_a_unit():
    """"only one loan per household"; "প্রযোজ্য নয়" (not applicable, also
    "nine") are not figures."""
    f = chat_engine.drop_figures
    keep = "Only one loan is given per household."
    assert f(keep) == (keep, 0)
    bn = "১৮ মাস মেয়াদি লোনের ক্ষেত্রে প্রযোজ্য নয়।"
    assert f(bn, {18.0}) == (bn, 0)
    assert chat_engine.words_to_digits("twenty thousand taka").startswith("20")


def test_the_prompt_reads_banglish_question_words():
    """M-007.banglish read "kader" (whom) as a name."""
    assert '"kader"' in chat_engine.SYSTEM and "never names" in chat_engine.SYSTEM
