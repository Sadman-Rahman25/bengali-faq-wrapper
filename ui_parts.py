"""ui_parts.py -- Direction B's pieces: the band, the cards, the panels.

LOOK ONLY. Nothing here retrieves, generates, matches an FAQ, reads the
registry's rules or scores the quiz. It lays out what app.py and quiz_app.py
already decided, and every value it shows is read from them.

ESCAPED, ALWAYS. Every piece of manual text, answer text, FAQ text, quiz
text and user text that reaches custom HTML goes through esc() first;
button labels, which Streamlit renders as markdown, go through md_label().
Only strings built here from the interface table are trusted as markup.

app.py imports this module, so this one imports app at CALL time (_app),
never at module scope -- the same arrangement as quiz_app. Importing it
reads no file and writes none (Convention 1).
"""
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

import streamlit as st

import ui_deco

# How much of a clause the manual panel shows before "Open the whole clause".
EXCERPT_CHARS = 420
# The programme each manual belongs to, for the programme marks. Manual ids
# are the corpus's own keys; a manual with no programme gets no mark.
MANUAL_PROGRAMME = {"dabi_2025": "dabi", "progoti": "progoti"}
PROGRAMMES = ("dabi", "progoti")
# The locked design's content: the reviewed answer the clause tile quotes,
# the three "Already checked" cards, and the two photos it adds.
TILE_FAQ = "F-01"
CHECKED_IDS = ("F-08", "F-32", "F-48")
QUIZ_TILE_PHOTO = "assets/faq-poultry.webp"
QUIZ_PHOTO = "assets/quiz-photo-boat.jpg"


def _app():
    import app
    return app


def esc(s):
    """HTML-escape text, quotes included. The only door into markup."""
    return html.escape(s or "", quote=True)


_MD_SPECIAL = re.compile(r"([\\`*_\[\]{}<>#~|!])")


def md_label(s):
    """Text for a widget label, which Streamlit renders as markdown: the
    characters markdown would act on are escaped, so a question with an
    asterisk or a bracket shows as typed."""
    return _MD_SPECIAL.sub(r"\\\1", s or "")


def t(key, lang, **kw):
    return _app().t(key, lang, **kw)


def _mark(field, content_html, key, lang, **kw):
    """An interface sentence with one piece of CONTENT inside it, at the
    placeholder `field`. The sentence is escaped as text, and the content
    -- already escaped by the caller, in its own class -- is spliced in at
    a private-use marker, the way app.py quotes an FAQ question."""
    marker = ""
    return esc(t(key, lang, **{**kw, field: marker})).replace(
        marker, content_html)


# ------------------------------------------------------------- which view
def active_tab():
    """The open tab's key ("tab_ask", ...), from the tabs' stored label in
    either language. -> str"""
    app = _app()
    import ui_strings
    label = st.session_state.get("tabs")
    for k in app.TABS:
        if any(label == app.t(k, lang) for lang in ui_strings.LANGS):
            return k
    return app.TABS[0]


def view():
    """The header's look: the magenta band on every page (the locked
    design). -> "band"."""
    return "band"


def goto(tab_key, lang):
    """A button callback: open another tab."""
    st.session_state["tabs"] = t(tab_key, lang)


# ------------------------------------------------------------ shared bits
def top_html(lang):
    """The logo, a thin divider and the app's name, top left, on the band.
    The logo is the official vector; theme.css colours it white and keeps
    its clear space."""
    app = _app()
    return ('<div class="bfa-top"><div class="bfa-brand">'
            + app.svg_html(app.LOGO_SVG, "bfa-logo",
                           label=t("logo_alt", lang))
            + '<span class="bfa-divider" aria-hidden="true"></span>'
            f'<span class="bfa-appname">{esc(t("title", lang))}</span>'
            '</div></div>')


def programme_marks(manual_ids, lang):
    """A small square in the programme's colour, then its name; one per
    programme the manuals belong to, in a fixed order. -> html"""
    progs = {MANUAL_PROGRAMME.get(m) for m in manual_ids}
    return "".join(
        f'<span class="bfa-prog"><i class="sq {p}" aria-hidden="true"></i>'
        f'{esc(t(f"prog_{p}", lang))}</span>'
        for p in PROGRAMMES if p in progs)


def footer_html(lang):
    """Plain text after the content: the note, then the programme."""
    return ('<div class="bfa-footer">'
            f'<p class="note">{esc(t("footer_note", lang))}</p>'
            f'<p class="name">{esc(t("footer_bar", lang))}</p></div>')


# A line the SOURCE numbers ("1.", "১.", "2)"), and a bulleted line. Only
# the first become numbered circles: a list of facts is not a procedure.
_NUMBERED = re.compile(r"^\s*\(?[0-9০-৯]{1,2}[.)।:]\s+")
_BULLET = re.compile(r"^\s*[-•*·▪●]\s+")
# "label: value" on a bullet (the label may be **bold**): a row.
_KV = re.compile(r"^\*{0,2}([^:*]{1,40}?):\*{0,2}\s+(\S.*)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
# a markdown table: "| a | b |" rows, "|---|---|" under the header
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _inline(s):
    """One escaped line, with the model's **bold** kept as bold. The text
    is escaped FIRST; the bold markers are then matched in escaped text, so
    nothing the text holds can become markup."""
    return _BOLD.sub(r"<strong>\1</strong>", esc(s))


def answer_html(text, cls="bfa-answer"):
    """An answer as paragraphs, numbered steps, bullet lists and tables
    (markdown pipe rows: tiers, rule 12 of the answer prompt). -> html

    NUMBERED CIRCLES ONLY WHERE THE SOURCE NUMBERS ITS LINES (two or more
    "1." / "১." lines): a procedure. Bulleted lines are a plain list -- a
    line that reads "label: value" a row, label in bold -- because a list
    of facts (ceiling, term, charge) is not a sequence of steps. Lettered
    lines ("a.", "ক.") stay as written. The text itself is unchanged: only
    a bullet glyph or a number is replaced by its drawn mark.

    Steps are drawn by CSS counters in the ANSWER's numerals: Bengali when
    the answer is in Bengali, whatever the interface language."""
    lines = (text or "").replace("\r", "").split("\n")
    kinds = {"steps": _NUMBERED, "facts": _BULLET}
    counts = {k: sum(1 for ln in lines if rx.match(ln))
              for k, rx in kinds.items()}
    # The answer's own script decides the numerals: an English answer that
    # quotes one Bengali term still counts 1, 2, 3.
    bengali = (len(re.findall("[ঀ-৿]", text or ""))
               > len(re.findall("[A-Za-z]", text or "")))
    out, para, items, kind, table = [], [], [], None, []

    def flush_table():
        # TIERS AS A TABLE (2026-11-29): "| ঋণের পরিমাণ | ... |", a "|---|"
        # row under the header. A lone pipe line is just text.
        if len(table) < 2:
            para.extend(table)
        else:
            cells = [[c.strip() for c in r.strip().strip("|").split("|")]
                     for r in table if not _TABLE_RULE.match(r)]
            head = cells.pop(0) if _TABLE_RULE.match(table[1]) else None
            html = '<table class="bfa-table">'
            if head:
                html += "<thead><tr>" + "".join(
                    f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead>"
            html += "<tbody>" + "".join(
                "<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r)
                + "</tr>" for r in cells) + "</tbody></table>"
            out.append(html)
        table.clear()

    def flush_para():
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()

    def flush_list():
        nonlocal kind
        if items:
            tag, cl = (("ol", "bfa-steps" + (" bn" if bengali else ""))
                       if kind == "steps" else ("ul", "bfa-facts"))
            out.append(f'<{tag} class="{cl}">' + "".join(items)
                       + f"</{tag}>")
            items.clear()
        kind = None

    def item(k, body):
        m = _KV.match(body) if k == "facts" else None
        if m:
            return (f'<li class="kv"><span class="k">{_inline(m.group(1))}:'
                    f'</span> <span class="v">{_inline(m.group(2))}</span>')
        return f"<li>{_inline(body)}"

    for ln in lines:
        if _TABLE_ROW.match(ln):
            flush_para()
            flush_list()
            table.append(ln)
            continue
        if table:
            flush_table()
            flush_para()
        # steps need two numbered lines (one "১." can be a sentence); a lone
        # bullet is still a bullet -- its "- " showed raw (F-48, 2026-11-29)
        k = next((k for k, rx in kinds.items()
                  if counts[k] >= (2 if k == "steps" else 1)
                  and rx.match(ln)), None)
        if k:
            flush_para()
            if k != kind:
                flush_list()
                kind = k
            items.append(item(k, kinds[k].sub("", ln, count=1)) + "</li>")
        elif not ln.strip():
            flush_para()
            flush_list()
        elif items and ln.startswith((" ", "\t")):
            # an item's 2nd line
            items[-1] = items[-1][:-5] + "<br>" + _inline(ln.strip()) + "</li>"
        else:
            flush_list()
            para.append(ln)
    if table:
        flush_table()
    flush_para()
    flush_list()
    return f'<div class="{cls}">' + "".join(out) + "</div>"


# --------------------------------------------------------------- the ask
def sewn(tab_key):
    """Draw this page's needle stitch still? Every page is drawn still
    except the open one the first time it is open: that run sews it (the
    reveal and the needle, once). A rerun then draws it still, so no click
    sews it again; a page opened later is re-rendered and sewn then."""
    if active_tab() != tab_key:
        return True
    key = f"_sewn_{tab_key}"
    done = st.session_state.get(key, False)
    st.session_state[key] = True
    return done


def _hero(page, tab_key, title_html, lede, art):
    """A page's hero: the band, its stars and stitch, the heading and one
    line on the left, the art on the right. -> html"""
    return (f'<div class="bfa-hero {page}">' + ui_deco.stars(page)
            + ui_deco.needle_stitch(page, sewn(tab_key))
            + '<div class="bfa-hero-in"><div class="bfa-hero-text">'
            f'<h1 class="bfa-h1">{title_html}</h1>'
            f'<p class="bfa-lede">{esc(lede)}</p></div>'
            f'<div class="bfa-hero-art">{art}</div></div></div>')


def hero_html(lang):
    """Home's hero: "Ask the manual.", its words rising in; the official
    illustration on the right, floating; stars, and the stitch low behind
    the question card."""
    app = _app()
    words = "".join(f'<span class="w" style="animation-delay:{.05 + .12 * i:.2f}s">'
                    f'{esc(w)}</span> '
                    for i, w in enumerate(t("hero_title", lang).split()))
    return _hero("home", "tab_ask", words.strip(), t("hero_sub", lang),
                 app.svg_html(app.ILLUSTRATION_SVG, "bfa-illus"))


def _faq_rows():
    app = _app()
    import faq
    p = faq.PATH
    return faq.shown(app.faq_rows(str(p), p.stat().st_mtime
                                  if p.exists() else 0))


def _manual_ids(row):
    import faq
    return [c.partition(" §")[0] for c in faq.cite_list(row)]


def faq_question_html(row, lang):
    """An FAQ question in both languages where both are reviewed; the
    interface language first. Content: each in its own class."""
    import faq
    en = (f'<p class="bfa-faq-q en">{esc(row["question_en"])}</p>'
          if faq.approved(row, "en") and row["question_en"] else "")
    bn = f'<p class="bfa-faq-q bn" lang="bn">{esc(row["question_bn"])}</p>'
    return en + bn if lang == "en" else bn + en


def _first_line(text):
    """An answer's first sentence, without its list mark or bold. -> str"""
    line = next((ln for ln in (text or "").splitlines() if ln.strip()), "")
    line = _BULLET.sub("", _NUMBERED.sub("", line)).replace("**", "").strip()
    m = re.search(r"^(.+?[.।?!])(\s|$)", line)
    return m.group(1) if m else line


def _clause_tile_html(lang):
    """"Every answer shows its clause", from a real reviewed answer: its
    first sentence, the clause it cites, and that clause's heading and
    first lines as the manual prints them (never edited). '' when the
    answer or its clause text is missing. -> html"""
    import faq
    app = _app()
    row = next((r for r in _faq_rows() if r["id"] == TILE_FAQ), None)
    cites = faq.cite_list(row) if row else []
    if not cites:
        return ""
    mid, _sep, clause = cites[0].partition(" §")
    prog = MANUAL_PROGRAMME.get(mid)
    cids = _clause_chunks(cites[0])
    texts = chunk_texts()
    if not (prog and cids and cids[0] in texts):
        return ""
    heading, body = texts[cids[0]]
    head = heading[-1] if heading else ""
    excerpt = body if len(body) <= 150 else body[:150].rstrip() + " …"
    v = faq.view(row, lang, app.manifest()[1])
    alang = v["lang_used"]
    sq = f'<i class="sq {prog}" aria-hidden="true"></i>'
    # THE CONNECTOR: one SVG in the 80px column between the cards, its
    # dots part of it -- from the card's edge 40px down (the "Answer"
    # label) to the page's edge 72px down (the heading). theme.css holds
    # both offsets fixed.
    stitch = ('<div class="bfa-conn" aria-hidden="true"><svg width="80" '
              'height="80" viewBox="0 0 80 80" focusable="false">'
              '<path d="M0 40 C 40 40, 40 72, 80 72"/>'
              '<circle cx="0" cy="40" r="4"/><circle cx="80" cy="72" r="4"/>'
              '</svg></div>')
    return (
        '<div class="bfa-clause">'
        f'<div class="bfa-tile-text"><h3 class="bfa-h3">'
        f'{esc(t("tile_clause_head", lang))}</h3>'
        f'<p class="bfa-tile-body">{esc(t("tile_clause_body", lang))}</p></div>'
        '<div class="bfa-clause-row">'
        '<div class="bfa-ans-card">'
        f'<span class="k">{esc(t("tile_answer", lang))}</span>'
        f'<span class="v bfa-tile-ans {alang}" lang="{alang}">{esc(_first_line(v["answer"]))}</span>'
        f'<span class="bfa-from">{sq}{esc(t("tile_from", lang, prog=t(f"prog_{prog}", lang), clause=app.n(clause, lang)))}</span>'
        '</div>' + stitch +
        '<div class="bfa-sheets"><span class="sheet a" aria-hidden="true"></span>'
        '<span class="sheet b" aria-hidden="true"></span>'
        '<div class="bfa-pagecard">'
        f'<div class="top"><span>{sq}{esc(_manual_name(mid, lang))}</span>'
        f'<span>§ {esc(app.n(clause, lang))}</span></div>'
        f'<p class="hd bn" lang="bn"><span class="hl">{esc(head)}</span></p>'
        f'<p class="ex bn" lang="bn">{esc(excerpt)}</p></div></div>'
        '</div></div>')


def open_topic(filt, query, lang):
    """A topic chip: the FAQ, filtered by a topic or searched for a word."""
    st.session_state["faq_filter"] = filt or "all"
    st.session_state["faq_q"] = query or ""
    goto("tab_faq", lang)


def home_tiles(lang):
    """"What you can do here": four tiles on a six-column grid (theme.css
    stacks them below 900px, in this order)."""
    import quiz_app
    import ui_strings
    app = _app()
    with st.container(key="tiles"):
        st.markdown(f'<h2 class="bfa-h2 bfa-sec">{esc(t("tiles_head", lang))}'
                    '</h2>', unsafe_allow_html=True)
        wide, narrow = st.columns([4, 2], gap="small")
        with wide.container(key="tile_clause"):
            st.markdown(_clause_tile_html(lang), unsafe_allow_html=True)
        with narrow.container(key="tile_quiz"):
            st.markdown(
                ui_deco.framed_photo(QUIZ_TILE_PHOTO,
                                     t("faq_photo_alt_poultry", lang),
                                     t("photo_credit", lang), "tilt-l small"),
                unsafe_allow_html=True)
            # the text at the tile's foot, clear of the tilted photo
            with st.container(key="tile_quiz_text"):
                st.markdown(
                    f'<h3 class="bfa-h3 sm">{esc(t("tile_quiz_head", lang))}</h3>'
                    f'<p class="bfa-tile-body sm">{esc(t("tile_quiz_body", lang, n=app.n(quiz_app.N_PER_SESSION, lang)))}</p>',
                    unsafe_allow_html=True)
                st.button(t("tile_quiz_link", lang), key="tile_quiz_go",
                          on_click=goto, args=("tab_quiz", lang),
                          type="tertiary")
        wide, narrow = st.columns([4, 2], gap="small")
        with wide.container(key="tile_topic"):
            st.markdown(
                f'<h3 class="bfa-h3">{esc(t("tile_topic_head", lang))}</h3>'
                f'<p class="bfa-tile-body">{esc(t("tile_topic_body", lang))}</p>'
                + ui_deco.kantha([(18, 7, 0, "faint"), (44, 7, 1.6, "mag"),
                                  (70, 7, 3.1, "faint"), (96, 7, 4.4, "fainter")]),
                unsafe_allow_html=True)
            with st.container(key="topic_chips", horizontal=True, gap="small"):
                for key, label, filt, query in ui_strings.TOPIC_CHIPS:
                    st.button(t(label, lang), key=f"topic_{key}",
                              on_click=open_topic,
                              args=(filt, query and query[lang], lang))
        with narrow.container(key="tile_talk"):
            bubble = ('<p class="bfa-bubble {side}"><span class="q {cls}" '
                      'lang="{ql}">{q}</span><span class="lab">{lab}</span></p>')
            st.markdown(
                f'<h3 class="bfa-h3">{esc(t("tile_talk_head", lang))}</h3>'
                + bubble.format(side="in", cls="bn", ql="bn",
                                q=esc(t("talk_ex_bangla", lang)),
                                lab=esc(t("talk_bangla", lang)))
                + bubble.format(side="out", cls="en", ql="en",
                                q=esc(t("talk_ex_english", lang)),
                                lab=esc(t("talk_english", lang)))
                + bubble.format(side="in", cls="en", ql="en",
                                q=esc(t("talk_ex_banglish", lang)),
                                lab=esc(t("talk_banglish", lang))),
                unsafe_allow_html=True)


def checked_cards(lang):
    """ "Already checked": three reviewed answers as cards -- the design's
    F-08, F-32 and F-48 (the form), or the first three if one is missing --
    each opening its FAQ entry; and the way to all of them."""
    import faq
    app = _app()
    rows = _faq_rows()
    by_id = {r["id"]: r for r in rows}
    picks = [by_id[i] for i in CHECKED_IDS if i in by_id] or rows[:3]
    if not picks:
        return
    with st.container(key="checked"):
        with st.container(key="checked_head", horizontal=True,
                          vertical_alignment="bottom"):
            st.markdown(f'<h2 class="bfa-h2 bfa-sec sm">'
                        f'{esc(t("checked_head", lang))}</h2>',
                        unsafe_allow_html=True)
            st.button(t("checked_all", lang, n=app.n(len(rows), lang)),
                      key="checked_all", on_click=goto,
                      args=("tab_faq", lang), type="tertiary")
        looks = ("pink", "grey", "dark")
        for col, r, look in zip(st.columns(len(picks), gap="small"), picks,
                                looks):
            form = bool(r.get("attachment"))
            look = "dark" if form else look
            with col.container(key=f"chk_{r['id']}_{look}"):
                marks = (f'<span>{esc(t("checked_form", lang))}</span>' if form
                         else programme_marks(_manual_ids(r), lang))
                pill = status_pill(r, lang)
                if pill:
                    marks += f'<span class="bfa-status-tag">{esc(pill)}</span>'
                en_ok = faq.approved(r, "en") and r["question_en"]
                main = r["question_en"] if lang == "en" and en_ok else r["question_bn"]
                mlang = "en" if lang == "en" and en_ok else "bn"
                foot = (f'<span class="bfa-card-foot pdf">'
                        f'{esc(t("checked_pdf", lang))}</span>' if form else
                        f'<span class="bfa-card-foot bn" lang="bn">'
                        f'{esc(r["question_bn"])}</span>' if mlang == "en" else "")
                st.markdown(
                    f'<div class="bfa-chk"><span class="bfa-chk-top">'
                    f'<span class="bfa-fid">{esc(r["id"])}</span>{marks}</span>'
                    f'<span class="bfa-chk-q {mlang}" lang="{mlang}">{esc(main)}</span>'
                    f'{foot}</div>', unsafe_allow_html=True)
                st.button(t("checked_open", lang) + f" {r['id']}",
                          key=f"chk_open_{r['id']}",
                          on_click=app.open_in_faq, args=(r["id"], lang),
                          type="tertiary")


TYPING_EXAMPLES = Path("data/faq/typing_examples.csv")


def typing_examples(lang):
    """The examples typed into the empty question box, each with its tag:
    questions that reach a reviewed FAQ answer (2026-11-29), so trying one
    shows a checked answer and spends no model call. From
    data/faq/typing_examples.csv, whose `expect` column
    tests/test_typing_examples.py checks against the matcher. -> [dict]"""
    import csv
    tag = {"banglish": t("example_tag", lang),
           "bangla": t("example_tag_bangla", lang),
           "english": t("example_tag_english", lang)}
    with TYPING_EXAMPLES.open(encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["text"].strip()]
    # the interface's own language first: the box's placeholder is the
    # first example, and English mode shows no Bengali until it types one
    rows.sort(key=lambda r: (r["kind"] == "english") == (lang == "bn"))
    return [{"text": r["text"], "tag": tag[r["kind"]],
             "lang": "bn" if r["kind"] == "bangla" else "en"} for r in rows]


_TYPER_JS = r"""(function () {
  // THE TYPED EXAMPLE in the question box (ui_parts.typing_example). Runs
  // in the page. Only the input's placeholder and the example tag's words
  // change: never the value, the focus or the Ask button.
  var W = window, D = document, ME = W.__bfaTypingVersion;
  var i = 0, g = [], k = 0, phase = 'hold', ver = null, state = '';
  var found = false, mq = W.matchMedia('(prefers-reduced-motion: reduce)');
  var box = function () {   // Home's box, or the one under an answer
    return D.querySelector('.st-key-ask input[type="text"]'); };
  var tag = function () { return D.querySelector('.st-key-qcard .bfa-extag'); };
  var cfg = function () { return W.__bfaTypingCfg || {examples: []}; };
  var log = function (m) { W.console.info('[Field Assistant] typed example: ' + m); };
  var say = function (s, why) {   // <html data-bfa-typing>, and the console
    if (s === state) { return; }
    state = s;
    D.documentElement.setAttribute('data-bfa-typing', s);
    if (why) { log(why); }
  };
  var parts = function (s, lang) {
    // graphemes: a Bangla letter keeps its vowel signs and conjuncts
    if (W.Intl && Intl.Segmenter) {
      return Array.from(new Intl.Segmenter(lang, {granularity: 'grapheme'})
                        .segment(s), function (x) { return x.segment; });
    }
    // Firefox before 125 has no Intl.Segmenter: marks (vowel signs, the
    // virama) join the letter before, and a letter after a virama or a
    // joiner joins too -- conjuncts stay whole
    var out = [];
    Array.from(s).forEach(function (ch) {
      var last = out.length ? out[out.length - 1] : '';
      if (last && (/\p{M}/u.test(ch) || ch === '\u200d' || ch === '\u200c'
                   || /[\u09cd\u200d]$/.test(last))) {
        out[out.length - 1] = last + ch;
      } else { out.push(ch); }
    });
    return out;
  };
  function whole(el) {      // the current example in full, and its tag
    var ex = cfg().examples[i];
    if (!ex) { return; }
    g = parts(ex.text, ex.lang); k = g.length; phase = 'hold';
    if (el) { el.setAttribute('placeholder', ex.text); }
    var t = tag(); if (t) { t.textContent = ex.tag; }
  }
  function pause(why) {      // at once, not at the next step
    var el = box();
    if (W.__bfaTypingVersion !== ME || !el || mq.matches) { return; }
    if (state !== 'paused') { whole(el); }
    say('paused', 'paused -- ' + why);
  }
  D.addEventListener('focusin', function (e) {
    if (e.target === box()) { pause('the box has focus'); } }, true);
  D.addEventListener('input', function (e) {
    if (e.target === box()) { pause('the box has text'); } }, true);
  log('started (' + ME + ')');
  function tick() {
    if (W.__bfaTypingVersion !== ME) { return; }   // a newer copy took over
    var c = cfg(), el = box();
    if (c.version !== ver) { ver = c.version; i = 0; whole(el); }
    if (!el || !c.examples.length) {
      say('waiting', 'waiting for the question box');
      return W.setTimeout(tick, 600);
    }
    if (!found) { found = true; log('found the question box'); }
    if (mq.matches) {       // AS DESIGNED: one static example; and on the
      if (state !== 'off-reduced-motion') { whole(el); }   // day the setting
      say('off-reduced-motion', 'off -- this browser asks for reduced '
          + 'motion (prefers-reduced-motion: reduce)');     // changes, it runs
      return W.setTimeout(tick, 1000);
    }
    var busy = D.activeElement === el ? 'the box has focus'
             : (el.value ? 'the box has text' : '');
    if (busy) {             // paused, the example whole; it resumes later
      if (state !== 'paused') { whole(el); }
      say('paused', 'paused -- ' + busy);
      return W.setTimeout(tick, 400);
    }
    if (state !== 'running') {
      whole(el);
      say('running', state ? 'running again' : 'running');
      return W.setTimeout(tick, 1800);
    }
    var ex = c.examples[i], wait = 70;
    if (phase === 'type') {
      k += 1;
      if (k >= g.length) { k = g.length; phase = 'hold'; wait = 1800; }
    } else if (phase === 'hold') {
      phase = 'delete'; wait = 40;
    } else if (phase === 'delete') {
      k -= 1; wait = 28;
      if (k <= 0) {
        k = 0; phase = 'type'; wait = 450;
        i = (i + 1) % c.examples.length; ex = c.examples[i];
        g = parts(ex.text, ex.lang);
        var t = tag(); if (t) { t.textContent = ex.tag; }
      }
    }
    el.setAttribute('placeholder', g.slice(0, k).join(''));
    W.setTimeout(tick, wait);
  }
  W.setTimeout(tick, 300);
})();"""

# THE LOADER, in components.html's iframe (same origin: Streamlit's sandbox
# allows it). It hands the page this language's examples on every run, and
# injects the script only when the page does not run this version yet -- so
# reruns add nothing, and a tab left open across a server restart takes the
# new version (the old copy sees the version change and stops).
_TYPER = """<script>
(function () {
  try {
    var P = window.parent;
    P.__bfaTypingCfg = %s;
    if (P.__bfaTypingVersion === %s) { return; }
    P.__bfaTypingVersion = %s;
    var s = P.document.createElement('script');
    s.textContent = %s;
    P.document.head.appendChild(s);
  } catch (e) {     // no page to reach: the static example stays
    console.warn('[Field Assistant] typed example: cannot reach the page', e);
  }
})();
</script>"""


def typing_example(lang):
    """The question box types its examples: the placeholder, one grapheme
    at a time, then held, deleted and the next, the tag naming each one's
    language. Paused while the box has focus or text, and resumed after;
    one static example under reduced motion (the user's setting, followed
    live). The page says which on <html data-bfa-typing> and in its
    console. -> None"""
    import hashlib
    import json
    import streamlit.components.v1 as components
    ex = typing_examples(lang)
    cfg = json.dumps({"version": lang, "examples": ex}, ensure_ascii=False)
    version = json.dumps("v-" + hashlib.sha1(_TYPER_JS.encode()).hexdigest()[:8])
    with st.container(key="typer"):
        components.html(_TYPER % (cfg.replace("</", "<\\/"), version, version,
                                  json.dumps(_TYPER_JS).replace("</", "<\\/")),
                        height=0)


def ask_start(lang):
    """Home before the first question: the hero, the question card over
    its lower edge, what you can do here, and the reviewed answers."""
    app = _app()
    st.markdown(hero_html(lang), unsafe_allow_html=True)
    with st.container(key="qcard"):
        st.markdown(
            '<div class="bfa-qhead"><p class="bfa-qlabel">'
            f'<b>{esc(t("q_label_main", lang))}</b> '
            f'{esc(t("q_label_rest", lang))}</p>'
            f'<span class="bfa-extag" aria-hidden="true">'
            f'{esc(typing_examples(lang)[0]["tag"])}</span></div>',
            unsafe_allow_html=True)
        app.ask_controls(lang)
    typing_example(lang)
    home_tiles(lang)
    checked_cards(lang)


# --------------------------------------------------------- the answer
def answer_status(result):
    """Which of the three answers this is. -> "checked" | "manual" |
    "products" | None (no answer: an error, a limit, the machine)."""
    if not result:
        return None
    if result.get("faq"):
        return "checked"
    if "answer" not in result:
        return None
    meta = result.get("meta") or {}
    fired = meta.get("rules_fired") or []
    # The registry answered on its own: an unknown or withdrawn product, an
    # ambiguous name, or a status that IS the answer. No model text in it.
    # A status note's rules only thin the model's text (registry.said_once):
    # its answer, unless nothing of it was left.
    thinned = {"1:product_status", "1:status_said_once", "1:status_contradicted"}
    if (meta.get("status_is_answer")
            or any(r.split(":")[0] in ("1", "4", "6") and r not in thinned
                   for r in fired)
            or (set(fired) & thinned - {"1:product_status"}
                and not meta.get("answer_kept"))):
        return "products"
    return "manual"


def asked_html(question, status, lang):
    """ "You asked: ..." and the status pill. The question is the
    officer's own text: content, escaped, in its own class."""
    pill = (f'<span class="bfa-status-pill {status}">'
            f'{esc(t(f"answer_{status}", lang))}</span>' if status else "")
    return ('<div class="bfa-asked">'
            f'<p class="bfa-asked-q"><span class="k">'
            f'{esc(t("you_asked", lang))}</span> '
            f'<span class="bfa-quote">{esc(question)}</span></p>'
            f'{pill}</div>')


def answer_card_html(body):
    """The answer card around the body app.py built. -> html"""
    return '<div class="bfa-answer-card">' + "".join(body) + '</div>'


FEEDBACK = "demo_feedback.jsonl"
# The Google Form Yes / Report a problem open, by its name in st.secrets.
FORM_SECRET = "FEEDBACK_FORM_URL"
# What the form link may ask to have filled in, as {name} in the link.
FORM_FIELDS = ("id", "feedback", "lang", "kind")
# Never put in the link, even when it asks: a question can name a client,
# and the link reaches Google as soon as the form opens. Blanked instead.
NEVER_SENT = ("question",)
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def is_local(url):
    """True for a URL whose host is this machine. -> bool"""
    try:
        return urlsplit(url or "").hostname in LOCAL_HOSTS
    except ValueError:             # a malformed URL is not localhost
        return False


def on_localhost():
    """True when the browser reached the app at localhost: the one place
    the local feedback file is written and can be read back. On Streamlit
    Cloud, or any other host, False."""
    try:
        url = st.context.url
    except Exception:              # noqa: BLE001 -- no context: not local
        return False
    return is_local(url)


def form_url():
    """The feedback form's link from st.secrets, or None. Only an https
    link to a Google Form is taken; anything else counts as not set, so a
    typo hides the buttons rather than sending people somewhere else. No
    secrets file is not an error (load_if_toml_exists, as app.load_secrets
    reads it)."""
    try:
        if not st.secrets.load_if_toml_exists():
            return None
        url = str(st.secrets.get(FORM_SECRET) or "").strip()
    except Exception:              # noqa: BLE001 -- malformed secrets.toml
        return None
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.hostname != "docs.google.com"
            or not parts.path.startswith("/forms/")):
        return None
    return url


def prefilled(url, values):
    """The form link with each {name} in it -- as typed, or as Google's
    "Get pre-filled link" writes it, %7Bname%7D -- replaced by its value,
    URL-encoded. A name the link does not use is skipped; a NEVER_SENT
    name is replaced by nothing. -> url"""
    for name in FORM_FIELDS + NEVER_SENT:
        v = "" if name in NEVER_SENT else quote(str(values.get(name, "")),
                                                 safe="")
        for token in ("{%s}" % name, "%7B" + name + "%7D",
                      "%7b" + name + "%7d"):
            url = url.replace(token, v)
    return url


def _record_feedback(rid, question, value):
    """One line per click, beside the demo's meta rows. LOCALHOST ONLY
    (see feedback): on Streamlit Cloud the file does not outlive a
    restart."""
    app = _app()
    app.OUT.mkdir(parents=True, exist_ok=True)
    rec = {"id": rid, "question": question, "feedback": value,
           "ts": datetime.now(timezone.utc).isoformat()}
    with (app.OUT / FEEDBACK).open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    st.session_state[f"fb_{rid}"] = value


def feedback(result, question, lang):
    """Yes / Report a problem, under an answer. WHERE A CLICK GOES:

      - a Google Form is set (FEEDBACK_FORM_URL in st.secrets): each
        button opens it in a new tab, pre-filled with the answer's id, the
        choice, the language and the kind of answer -- never the question
        (NEVER_SENT); the form asks for it in its own words
      - no form, on localhost: one line in out/demo_feedback.jsonl, once
        per answer
      - no form, anywhere else (Streamlit Cloud): no buttons. The file
        would not outlive a restart, and nobody would read it."""
    url = form_url()
    if not url and not on_localhost():
        return
    rid = result.get("id") or ""
    done = None if url else st.session_state.get(f"fb_{rid}")
    with st.container(key="feedback", horizontal=True, gap="small",
                      vertical_alignment="center"):
        if done:
            st.markdown(f'<p class="bfa-fb-done">'
                        f'{esc(t("fb_thanks_" + done, lang))}</p>',
                        unsafe_allow_html=True)
            return
        st.markdown(f'<p class="bfa-fb-q">{esc(t("fb_question", lang))}</p>',
                    unsafe_allow_html=True)
        if url:
            values = {"id": rid, "lang": lang,
                      "kind": answer_status(result) or ""}
            for value, label in (("yes", "fb_yes"), ("problem", "fb_report")):
                st.link_button(md_label(t(label, lang)),
                               prefilled(url, dict(values, feedback=value)),
                               key=label, help=t("fb_form_help", lang),
                               icon=":material/open_in_new:",
                               icon_position="right")
            return
        st.button(t("fb_yes", lang), key="fb_yes", on_click=_record_feedback,
                  args=(rid, question, "yes"))
        st.button(t("fb_report", lang), key="fb_report",
                  on_click=_record_feedback, args=(rid, question, "problem"))


# ------------------------------------------------------ the manual panel
@st.cache_resource(show_spinner=False)
def _texts(path, mtime):
    """{chunk_id: (heading_path, display_text)} from the sections file
    (deploy/sections.json) -- the text the answer was drawn from. The
    retrieval version read the vector index's meta.jsonl; the wrapper has
    no index, and every chunk's text is in its section. READ ONLY: a shared
    object (cache_resource), not a copy -- the FAQ's clause links call it
    60 times a run."""
    import wrapper
    out = {}
    if not Path(path).exists():
        return out
    for sec in wrapper.load(Path(path)).sections:
        for sp in sec["chunks"]:
            out[sp["chunk_id"]] = (sp.get("heading_path") or [],
                                   wrapper.span_text(sec, sp))
    return out


def chunk_texts():
    p = Path(_app().INDEX_DIR)
    return _texts(str(p), p.stat().st_mtime if p.exists() else 0)


@st.cache_resource(show_spinner=False)
def _clause_index(path, mtime):
    """({(manual_id, clause): [chunk_id]}, {manual_id: name}) from the
    manifest, built once per manifest file; a chunk is listed under its
    clause and its clause_display. READ ONLY (shared, not copied: see
    _texts). `mtime` is in the key so a rebuilt manifest is picked up."""
    rows, manuals = _app().manifest(path)
    idx = {}
    for cid, r in rows.items():
        for c in {r.get("clause"), r.get("clause_display")} - {None}:
            idx.setdefault((r.get("manual_id"), c), []).append(cid)
    return idx, manuals


def _manifest_index():
    p = Path(_app().MANIFEST)
    return _clause_index(str(p), p.stat().st_mtime if p.exists() else 0)


def _clause_chunks(cite):
    """The chunk ids a "manual §clause" citation names, from the manifest.
    -> [chunk_id]"""
    mid, sep, clause = cite.partition(" §")
    if not sep:
        return []
    return list(_manifest_index()[0].get((mid, clause.strip()), []))


def _manual_name(mid, lang):
    import faq
    if lang == "en":
        return faq.MANUAL_EN.get(mid, mid)
    return _manifest_index()[1].get(mid, mid)


def _clause_label(cid, lang):
    """§ and the clause, in the interface's numerals. -> str"""
    r = _app().manifest()[0].get(cid) or {}
    c = (r.get("clause_display") if lang == "bn" else r.get("clause")) or ""
    return f"§{c}" if c else ""


def _excerpt(text):
    """The start of a clause, ending at a sentence where one ends near the
    limit. -> (excerpt, more?)"""
    if len(text) <= EXCERPT_CHARS:
        return text, False
    cut = text[:EXCERPT_CHARS]
    end = max(cut.rfind("।"), cut.rfind(". "), cut.rfind("\n"))
    if end > EXCERPT_CHARS // 2:
        cut = cut[:end + 1]
    return cut.rstrip() + " …", True


def page_card_html(cid, lang):
    """One cited clause, as a page: the manual's name, the clause number,
    its heading and its text. NO PAGE NUMBER: the corpus records none, and
    one is never made up. NO HIGHLIGHT: a citation names a clause, not a
    sentence, so nothing in it is marked as the cited one."""
    r = _app().manifest()[0].get(cid) or {}
    heads, text = chunk_texts().get(cid, ([], ""))
    heads = heads or r.get("heading_path") or []
    mid = r.get("manual_id") or cid.rsplit("_", 1)[0]
    head = (f'<p class="bfa-clause-head" lang="bn">{esc(heads[-1])}</p>'
            if heads else "")
    if text:
        short, more = _excerpt(text)
        body = f'<div class="bfa-excerpt" lang="bn">{esc(short)}</div>'
        if more:
            # the details FIRST in the markup, so an open one hides the
            # short excerpt with a sibling rule (theme.css orders them back)
            body = ('<details class="bfa-whole"><summary>'
                    f'{esc(t("clause_open", lang))}</summary>'
                    f'<div class="bfa-excerpt" lang="bn">{esc(text)}</div>'
                    '</details>') + body
    else:
        body = f'<p class="bfa-note">{esc(t("clause_missing", lang))}</p>'
    return ('<div class="bfa-page">'
            '<div class="bfa-page-top">'
            f'<span class="bfa-manual">{esc(_manual_name(mid, lang))}</span>'
            f'<span class="bfa-clause-no">{esc(_clause_label(cid, lang))}'
            '</span></div>' + head + body + '</div>')


def cited_chunk_ids(result):
    """The clauses an answer cites, in order, without repeats. A reviewed
    answer's from its FAQ row; a generated one's through app.cite_match,
    the metric's own comparison. -> [chunk_id]"""
    app = _app()
    if result.get("faq"):
        import faq
        ids = []
        for cite in faq.cite_list(result["faq"]["row"]):
            ids += _clause_chunks(cite)[:1]
        return list(dict.fromkeys(ids))
    chunks = result.get("chunks") or []
    by_chunk, _orphans = app.cite_match(
        (result.get("answer") or {}).get("citations"), chunks)
    return [c["chunk_id"] for c in chunks if c["chunk_id"] in by_chunk]


def manual_panel(result, status, lang):
    """The grey "In the manual" panel: one tab per cited clause, each a
    page-like card. Says so plainly when there is no clause to show."""
    ids = cited_chunk_ids(result) if status else []
    with st.container(key="manual"):
        st.markdown(f'<h2 class="bfa-panel-head">{esc(t("manual_head", lang))}'
                    '</h2>', unsafe_allow_html=True)
        if not ids:
            key = ("clause_products" if status == "products"
                   else "clause_none" if status else "clause_unavailable")
            st.markdown(f'<p class="bfa-note">{esc(t(key, lang))}</p>',
                        unsafe_allow_html=True)
            return
        num = lambda i: _app().n(i + 1, lang)    # ১, ২, ৩ in Bangla
        plain = [_clause_label(cid, lang) or num(i)
                 for i, cid in enumerate(ids)]
        # Twins in two manuals carry one clause number: each tab then names
        # its programme ("Dabi §6.3", "Progoti §6.3"), or its place.
        rows = _app().manifest()[0]
        labels = []
        for i, (cid, lab) in enumerate(zip(ids, plain)):
            prog = MANUAL_PROGRAMME.get((rows.get(cid) or {}).get("manual_id"))
            if plain.count(lab) > 1:
                lab = (f"{t(f'prog_{prog}', lang)} {lab}" if prog
                       else f"{lab} · {num(i)}")
            labels.append(lab)
        # Two pieces of one clause in one manual: number them.
        labels = [f"{lab} · {num(i)}" if labels.count(lab) > 1 else lab
                  for i, lab in enumerate(labels)]
        if len(ids) == 1:
            st.markdown(page_card_html(ids[0], lang), unsafe_allow_html=True)
            return
        for tab, cid in zip(st.tabs(labels), ids):
            with tab:
                st.markdown(page_card_html(cid, lang), unsafe_allow_html=True)


def related(result, lang):
    """Below the manual card: the reviewed FAQ answer closest to the
    question, when faqmatch found one and did not use it. -> drawn"""
    app = _app()
    why = ((result.get("meta") or {}).get("faq_match")) or {}
    fid = why.get("faq_candidate")
    row = next((r for r in _faq_rows() if r["id"] == fid), None) if fid \
        else None
    if not row:
        return
    with st.container(key="related"):
        st.markdown(
            f'<p class="bfa-kicker">{esc(t("related_head", lang))}</p>'
            '<div class="bfa-chk-top">'
            f'<span class="bfa-fid">{esc(row["id"])}</span>'
            + programme_marks(_manual_ids(row), lang) + '</div>'
            + faq_question_html(row, lang), unsafe_allow_html=True)
        st.button(t("reviewed_open", lang), key="related_open",
                  on_click=app.open_in_faq, args=(row["id"], lang))


# ------------------------------------------------------------------ FAQ
def faq_band_html(n, lang, pick=None):
    """The FAQ's hero: the heading and the count; the framed photo, tilted
    -3 degrees; stars and the stitch rising behind the photo.

    WITH A PROGRAMME PICKED (the Dabi or Progoti pill), the line names that
    programme and counts its answers. It used to say "the 48 questions ...
    the Dabi and Progoti manuals" whichever pill was on, so clicking Dabi
    or Progoti changed the list but not the words above it (reported
    2026-12-09).

    WITH A TOPIC PICKED (Loans ... Forms), the line names the topic and
    its count the same way; it stayed on the general line before
    (reported 2026-12-10). One answer reads as one, not "1 questions"."""
    app = _app()
    if pick in PROGRAMMES:
        line = t("faq_intro_prog", lang, n=app.n(n, lang),
                 prog=t(f"prog_{pick}", lang))
    elif pick and pick != "all":
        topic = faq_filter_label(pick, lang)
        if lang == "en":
            topic = topic.lower()
        key = "faq_intro_topic_one" if n == 1 else "faq_intro_topic"
        line = t(key, lang, n=app.n(n, lang), topic=topic)
    else:
        line = t("faq_intro", lang, n=app.n(n, lang))
    return _hero("faq", "tab_faq", esc(t("faq_heading", lang)), line,
                 app.faq_photo_html(lang))


def faq_list_heading(pick, lang):
    """The heading over the FAQ list: the pill that is on, without its
    count -- "All questions", "Dabi", "Loans", "Forms". -> str"""
    if pick in (None, "all"):
        return t("faq_list_all", lang)
    return faq_filter_label(pick, lang)


def faq_filters(rows):
    """The filter pills' option keys: All, the programmes, the topics the
    reviewed answers actually have, and Forms where an answer carries
    one. -> tuple"""
    import faq
    progs = [p for p in PROGRAMMES
             if any(MANUAL_PROGRAMME.get(m) == p
                    for r in rows for m in _manual_ids(r))]
    cats = [c for c in faq.CATEGORIES if any(r["category"] == c for r in rows)]
    forms = ["forms"] if any(r.get("attachment") for r in rows) else []
    return ("all", *progs, *cats, *forms)


def faq_filter_label(key, lang, rows=None):
    """A pill's words, and with `rows` its count: "Dabi 26". -> str"""
    if key == "all":
        label = t("filter_all", lang)
    elif key in PROGRAMMES:
        label = t(f"prog_{key}", lang)
    elif key == "forms":
        label = t("filter_forms", lang)
    else:
        label = t(f"faq_cat_{key}", lang)
    if rows is None:
        return label
    return f"{label}  {_app().n(sum(faq_keep(r, key) for r in rows), lang)}"


def faq_keep(row, key):
    """Does `row` pass the filter `key`? -> bool"""
    if key in (None, "all"):
        return True
    if key in PROGRAMMES:
        return any(MANUAL_PROGRAMME.get(m) == key for m in _manual_ids(row))
    if key == "forms":
        return bool(row.get("attachment"))
    return row["category"] == key


def clause_link_html(cite, lang, cls=""):
    """"Read Dabi §1.1.1", with the programme's mark, opening on the
    clause's text as the manual prints it. The programme stays in the
    words: both manuals number their clauses alike. -> html"""
    import faq
    app = _app()
    mid, _sep, clause = cite.partition(" §")
    prog = MANUAL_PROGRAMME.get(mid)
    if prog and clause:
        label = t("quiz_read_clause", lang, prog=t(f"prog_{prog}", lang),
                  clause=app.n(clause, lang))
    elif clause:
        label = faq.cite_text(cite, lang)
    else:
        label = _manual_name(mid, lang)
    texts = chunk_texts()
    body = "\n\n".join(texts[c][1] for c in _clause_chunks(cite) if c in texts)
    sq = f'<i class="sq {prog}" aria-hidden="true"></i>' if prog else ""
    if not body:
        return f'<p class="bfa-clause-link {cls}">{sq}{esc(label)}</p>'
    # Open, it names the manual (and its edition) above the clause's text.
    src = _manual_name(mid, lang) + (f" · § {app.n(clause, lang)}" if clause else "")
    return (f'<details class="bfa-whole bfa-clause-link {cls}"><summary>{sq}'
            f'{esc(label)}</summary><p class="bfa-excerpt-src">{esc(src)}</p>'
            f'<div class="bfa-excerpt" lang="bn">{esc(body)}</div></details>')


def noted_products(text):
    """The registry's products named in `text` that carry a status note
    (products.csv status_note_bn / status_note_en). -> [row]"""
    import registry
    return [p for p in registry.load().products_named(text or "")
            if (p.get("status_note_bn") or "").strip()]


def status_pill(row, lang):
    """The short status of the product an FAQ row asks about: its own pill
    string (status_pill_<product_id>) when it has one, else "Suspended" for
    a suspended product. -> str"""
    import registry
    import ui_strings
    for p in registry.load().products_named(row["question_bn"]):
        key = f"status_pill_{p['product_id']}"
        if key in ui_strings.STRINGS:
            return t(key, lang)
        if p["status"] == "suspended":
            return t("status_pill_suspended", lang)
    return ""


def status_note(question, answer, row=None, lang_used=None):
    """The status note an Ask answer leads with, in a box: of a product the
    question names, or the reviewed FAQ answer's question does. In the
    reviewed answer's language when there is one, else the reply's as the
    registry chose it (registry.status_notes). '' when there is none."""
    import registry
    named = noted_products(question)
    if row is not None:
        named += [p for p in noted_products(row["question_bn"])
                  if p not in named]
    else:
        # a live answer naming a suspended product leads with its note
        # (registry rule 1, 2026-11-29): the box shows it there too
        named += [p for p in noted_products(answer)
                  if p not in named and p["status"] == "suspended"]
    if not named:
        return ""
    if lang_used:
        col = "status_note_bn" if lang_used == "bn" else "status_note_en"
        return named[0][col]
    notes = registry.status_notes(question, named, answer)
    return notes[0] if notes else ""


def status_box_html(note):
    """The note above an answer, in the amber of the status pill. -> html"""
    return f'<div class="bfa-status-box" role="note">{esc(note)}</div>'


def noted_answer_html(text, note, cls="bfa-answer"):
    """A product's status note in its amber box, then the answer without
    it: the note is the one place the status is said. -> html"""
    if not note:
        return answer_html(text, cls)
    return status_box_html(note) + answer_html(without_note(text, note), cls)


def without_note(text, note):
    """`text` with the note it carries taken out once: the box above says
    it. -> str"""
    if not note:
        return text
    for piece in (note + " ", " " + note, note):
        if piece in text:
            return text.replace(piece, "", 1).strip()
    return text


def faq_item_label(v, row, lang):
    """The closed row's words, as markdown: the F-number in bold, the
    question, and each programme as inline code (Dabi) or emphasis
    (Progoti), which theme.css draws as the programme's mark. -> str"""
    progs = {MANUAL_PROGRAMME.get(m) for m in _manual_ids(row)}
    marks = "".join(f" `{t('prog_dabi', lang)}`" if p == "dabi"
                    else f" *{t('prog_progoti', lang)}*"
                    for p in PROGRAMMES if p in progs)
    pill = status_pill(row, lang)
    # Streamlit's badge directive: a span theme.css draws as the amber pill
    badge = f" :orange-badge[{md_label(pill)}]" if pill else ""
    return f"**{v['id']}** {md_label(v['question'])}{badge}{marks}"


def faq_item_body(v, row, lang):
    """An open FAQ answer: the answer (label/value rows where it lists
    facts), a note if its English is pending, the clause links and the
    other language; then a follow-up. The lotus on the right is theme.css's
    (the details' ::after, hidden on a phone): no column block and no
    drawing per row, 48 times a run."""
    import faq
    cls = "bfa-answer" if v["lang_used"] == "bn" else "bfa-faq-en"
    note = status_note(row["question_bn"], v["answer"], row, v["lang_used"])
    parts = [noted_answer_html(v["answer"], note, f"{cls} bfa-faq-body")]
    if v["fell_back"]:
        parts.append(f'<p class="bfa-note">{esc(t("faq_en_pending", lang))}'
                     '</p>')
    links = "".join(clause_link_html(c, lang) for c in faq.cite_list(row))
    # THE OTHER LANGUAGE, only where a person approved it: Bengali always,
    # English only with its own approval (faq.view's rule).
    other = None
    if v["lang_used"] == "en":
        other = (row["question_bn"], row["answer_bn"], "bn")
    elif faq.approved(row, "en") and row["answer_en"]:
        other = (row["question_en"], row["answer_en"], "en")
    if other:
        q, a, ol = other
        ocls = "bfa-answer" if ol == "bn" else "bfa-faq-en"
        onote = status_note(row["question_bn"], a, row, ol)
        links += ('<details class="bfa-other">'
                  f'<summary lang="{ol}">{esc(t("faq_other_lang", lang))}'
                  '</summary>'
                  f'<p class="bfa-faq-q {ol}" lang="{ol}">{esc(q)}</p>'
                  + noted_answer_html(a, onote, f"{ocls} bfa-faq-body")
                  + '</details>')
    parts.append(f'<div class="bfa-faq-actions">{links}</div>')
    st.markdown("".join(parts), unsafe_allow_html=True)
    st.button(t("faq_followup", lang), key=f"fu_{v['id']}",
              on_click=goto, args=("tab_ask", lang), type="tertiary")


def faq_end(lang):
    """The dark panel at the end of the list: not here? ask."""
    with st.container(key="faq_more"):
        st.markdown(f'<h2 class="bfa-h2">{esc(t("faq_more_head", lang))}</h2>'
                    f'<p>{esc(t("faq_more_body", lang))}</p>',
                    unsafe_allow_html=True)
        st.button(t("faq_more_button", lang), key="faq_more_ask",
                  on_click=goto, args=("tab_ask", lang), type="primary")


# ----------------------------------------------------------------- quiz
def _quiz_pick(qid, option):
    answers = st.session_state.setdefault("quiz_answers", {})
    answers.setdefault(qid, option)          # the first pick stands


def _quiz_next():
    st.session_state["quiz_pos"] = st.session_state.get("quiz_pos", 0) + 1


def _quiz_restart():
    """A new round: the next run draws again, through quiz_app.draw."""
    for k in ("quiz_ids", "quiz_answers", "quiz_pos"):
        st.session_state.pop(k, None)


def _tile_html(i, option, state, lang, olang="bn"):
    """One answered option: its key, the value, and a tag. The state is in
    WORDS as well as colour; the layout is the unanswered tile's, so
    nothing moves when an answer lands. -> html"""
    tag = {"right": "quiz_right_answer", "both": "quiz_right_answer",
           "wrong": "quiz_your_answer"}.get(state)
    tick = '<span aria-hidden="true">✓ </span>' if state in ("right", "both") else ""
    word = f'<span class="tag">{tick}{esc(t(tag, lang))}</span>' if tag else '<span class="tag"></span>'
    tagged = " tagged" if tag else ""      # theme.css: its key spans two rows
    return (f'<div class="qz-tile {state or "dim"}{tagged}"><span class="qz-key">{"ABCD"[i]}</span>'
            f'<span class="qz-opt" lang="{olang}">{esc(option)}</span>{word}</div>')


def quiz_hero_html(lang):
    """The quiz's hero: the heading, one line, the framed boat photo
    tilted +3 degrees, stars and the stitch."""
    import quiz_app
    app = _app()
    return _hero("quiz", "tab_quiz", esc(t("quiz_hero_title", lang)),
                 t("quiz_hero_sub", lang,
                   n=app.n(quiz_app.N_PER_SESSION, lang)),
                 ui_deco.framed_photo(QUIZ_PHOTO, t("quiz_photo_alt", lang),
                                      t("photo_credit", lang), "tilt-r"))


def _marks(chosen, answers, pos):
    """One state per question, the score and how many are answered."""
    marks, right = [], 0
    for i, q in enumerate(chosen):
        got = answers.get(q["id"])
        ok = got is not None and got == q["correct"]
        right += ok
        marks.append("right" if ok else "wrong" if got is not None
                     else "now" if i == pos else "todo")
    return marks, right, sum(1 for q in chosen if q["id"] in answers)


def quiz_round(chosen, qs, lang, en_ok=frozenset()):
    """SURFACE 3, one question at a time. Left: the question and four
    options; after an answer, the options say which was yours and which was
    right, then the explanation, the clause and Next. Right: "This round"
    -- the score, a mark per question, a new round, how a round works. On
    a phone the score and marks become a strip above the question and "how
    a round works" moves below the options.

    THE QUIZ'S RULES ARE quiz_app's, untouched: the draw (one per session,
    quiz_app.draw), what ships (quiz_app.shippable) and the score -- an
    answer is right when it equals the question's `correct`. So are the
    languages: quiz_app.view shows a question's English only once a person
    has reviewed it (`en_ok`), the reviewed Bangla otherwise, marked."""
    import quiz_app
    answers = st.session_state.setdefault("quiz_answers", {})
    pos = min(st.session_state.get("quiz_pos", 0), len(chosen))
    marks, right, done = _marks(chosen, answers, pos)
    left, side = st.columns([7, 3], gap="large")
    with left:
        st.markdown(_score_html(marks, right, done, lang, "strip"),
                    unsafe_allow_html=True)
        if pos >= len(chosen):
            st.markdown(
                '<div class="qz-card qz-done">'
                f'<p class="bfa-kicker">{esc(t("quiz_round_over", lang))}</p>'
                f'<p class="qz-q">{esc(t("quiz_done", lang, score=right, n=len(chosen)))}'
                '</p></div>', unsafe_allow_html=True)
        else:
            _quiz_question(chosen[pos], pos, len(chosen), answers, lang,
                           quiz_app.view(chosen[pos], lang, en_ok))
        with st.container(key="qz_how_m"):
            st.markdown(_how_html(len(chosen), lang), unsafe_allow_html=True)
            st.button(t("quiz_new_round", lang), key="qz_restart_m",
                      on_click=_quiz_restart)
    with side:
        _quiz_side(chosen, qs, marks, right, done, lang, quiz_app)


def _quiz_question(q, pos, total, answers, lang, v):
    """One question. `v` is quiz_app.view: the text in the language shown,
    the option LABELS (the picks stay the Bangla values, so the score is the
    same in either language) and `fell_back` when English mode shows the
    Bangla because its English is not reviewed yet."""
    app = _app()
    qlang = "en" if v["cls"] else "bn"

    def label(o):
        return v["labels"].get(o, o)
    got = answers.get(q["id"])
    prog = MANUAL_PROGRAMME.get(q["manual_id"])
    num = t("quiz_q_of", lang, i=app.n(pos + 1, lang), n=app.n(total, lang))
    if prog:
        num += f", {t(f'prog_{prog}', lang)}"
    size = ("xl" if len(v["question"]) <= 60 else
            "l" if len(v["question"]) <= 110 else "m")
    pending = (f'<p class="qz-note qz-en-pending">'
               f'{esc(t("quiz_en_pending", lang))}</p>' if v["fell_back"] else "")
    st.markdown(
        f'<div class="qz-card"><p class="qz-num">{esc(num)}</p>'
        f'<h2 class="qz-q {size}" lang="{qlang}">{esc(v["question"])}</h2>'
        f'{pending}</div>', unsafe_allow_html=True)
    opts = list(q["options"])
    short = "s" if all(len(label(o)) <= 12 for o in opts) else "l"
    if got is None:
        with st.container(key=f"qz_tiles_{short}"):
            for row in (opts[:2], opts[2:4]):
                for col, opt in zip(st.columns(2, gap="small"), row):
                    i = opts.index(opt)
                    col.button(md_label(label(opt)), key=f"qz_opt_{q['id']}_{i}",
                               on_click=_quiz_pick, args=(q["id"], opt),
                               width="stretch")
        st.markdown(
            '<div class="qz-hint">' + ui_deco.lotus("hint")
            + f'<div><p>{esc(t("quiz_pick_hint", lang))}</p>'
            + ui_deco.kantha([(8, 5, 0, "mag"), (26, 5, 2.2, "faint")],
                             width=600, height=36, cls="thin")
            + '</div></div>', unsafe_allow_html=True)
        return
    ok = got == q["correct"]
    tiles = []
    for i, opt in enumerate(opts):
        state = ("both" if opt == got and ok else "right"
                 if opt == q["correct"] else "wrong" if opt == got else "")
        tiles.append(_tile_html(i, label(opt), state, lang, qlang))
    st.markdown(f'<div class="qz-grid {short}">' + "".join(tiles) + '</div>',
                unsafe_allow_html=True)
    correct = (f'<span class="{"bn" if qlang == "bn" else ""}" lang="{qlang}">'
               f'{esc(label(q["correct"]))}</span>')
    verdict = _mark("x", correct, "quiz_got_it" if ok else "quiz_not_this_time",
                    lang)
    cite = (f'{q["manual_id"]} §{q["clause"]}' if q.get("clause")
            else q["manual_id"])
    with st.container(key=f"qz_fb_{'right' if ok else 'wrong'}",
                      horizontal=True, vertical_alignment="center"):
        st.markdown(
            f'<div class="qz-fb-text"><p class="qz-verdict">{verdict}</p>'
            + answer_html(whole_sentences(v["explanation"]), "qz-exp")
            + clause_link_html(cite, lang, "qz-clause") + '</div>',
            unsafe_allow_html=True)
        last = pos + 1 >= total
        st.button(t("quiz_finish" if last else "quiz_next", lang),
                  key="qz_next", on_click=_quiz_next, type="primary")


def whole_sentences(text):
    """An explanation quiz_build cut at 400 characters ("...") taken back to
    its last whole sentence (ending ।, or . ? ! in English), or to its
    last whole word when it
    has none. Never mid-word: the clause link below carries the rest.
    -> str"""
    t = (text or "").rstrip()
    if not t.endswith(("...", "…")):
        return text
    body = t.rstrip(".…").rstrip()
    ends = [m.end() for m in re.finditer(r"[।.?!](?=\s|$)", body)]
    if ends:
        return body[:ends[-1]]
    j = body.rfind(" ")
    return (body[:j] if j > 0 else body) + " …"


def _score_html(marks, right, done, lang, where):
    """The big score and one mark per question: "right" a magenta square,
    "wrong" an outlined circle, "now" a ringed circle, "todo" grey. On the
    side panel (`where` "side") or as the phone's strip ("strip"). -> html"""
    app = _app()
    cls = "qz-mark" if where == "side" else "qz-dot"
    dots = "".join(
        f'<li class="{cls} {m}" title="{esc(t(f"quiz_mark_{m}", lang, i=i + 1))}">'
        f'<span class="vh">{esc(t(f"quiz_mark_{m}", lang, i=i + 1))}</span></li>'
        for i, m in enumerate(marks))
    return (f'<div class="qz-score-wrap {where}">'
            f'<p class="qz-score"><span class="big">{esc(app.n(right, lang))}'
            f'<span class="of">/{esc(app.n(done, lang))}</span></span> '
            f'<span class="sofar">{esc(t("quiz_right_so_far", lang))}</span></p>'
            f'<ol class="qz-marks">{dots}</ol></div>')


def _how_html(n, lang):
    """"How a round works": three numbered steps. -> html"""
    app = _app()
    steps = "".join(
        f'<li><span class="no">{esc(app.n(i, lang))}</span>'
        f'{esc(t(f"quiz_how_{i}", lang, n=app.n(n, lang)))}</li>'
        for i in (1, 2, 3))
    return (f'<div class="qz-how"><h3 class="bfa-h4">'
            f'{esc(t("quiz_how_head", lang))}</h3><ol>{steps}</ol></div>')


def _quiz_side(chosen, qs, marks, right, done, lang, quiz_app):
    app = _app()
    legend = "".join(
        f'<li><span class="qz-mark {m}" aria-hidden="true"></span>'
        f'{esc(t(f"quiz_legend_{m}", lang))}</li>'
        for m in ("right", "wrong", "todo"))
    notes = []
    if app.DEV:
        notes.append(esc(t("quiz_intro_dev", lang, n=len(chosen),
                           total=len(qs), cap=quiz_app.MAX_SAME_ANSWER)))
    if len(chosen) < quiz_app.N_PER_SESSION:
        notes.append("<b>" + esc(t("quiz_short_head", lang, n=len(chosen),
                                   want=quiz_app.N_PER_SESSION)) + "</b> "
                     + (esc(t("quiz_short_body", lang,
                              cap=quiz_app.MAX_SAME_ANSWER, total=len(qs),
                              capacity=quiz_app.answer_capacity(qs)))
                        if app.DEV else ""))
    with st.container(key="qz_side"):
        st.markdown(
            f'<h2 class="bfa-h4">{esc(t("quiz_side_head", lang))}</h2>'
            + _score_html(marks, right, done, lang, "side")
            + f'<ul class="qz-legend">{legend}</ul>'
            + "".join(f'<p class="qz-note">{x}</p>' for x in notes),
            unsafe_allow_html=True)
        st.button(t("quiz_new_round", lang), key="qz_restart",
                  on_click=_quiz_restart)
        st.markdown('<div class="qz-divider" aria-hidden="true"></div>'
                    + _how_html(len(chosen), lang)
                    + ui_deco.lotus("corner"), unsafe_allow_html=True)
