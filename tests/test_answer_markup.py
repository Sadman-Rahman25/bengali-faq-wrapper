"""A multi-line answer stays one HTML block and keeps its breaks (QA hunt
2026-11-24, BUG-15).

The page puts the escaped answer inside one markdown string; CommonMark ends
an HTML block at a blank line, so everything after it rendered as markdown
("- " and "**" literal beside rendered bullets), and with no break kept a
figure list ran together. All 48 reviewed FAQ answers have line breaks, 18 a
blank line. Checked on those real answers, parsed as Streamlit parses
markdown (markdown-it), through ui_parts.answer_html -- what the page draws
every answer and FAQ body with since Direction B: a blank line is a new
paragraph, a line break a <br>, a list a set of steps, and the markup has no
newline at all. Every line of the answer is kept as its own unit (a
paragraph, a line within one, or a step). CONVENTION 3: the canary is plain
esc(), which falls out of the block on the same answers.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _answers_with_a_blank_line():
    with open(ROOT / "data/faq/answers.csv", encoding="utf-8") as fh:
        return [r["answer_bn"] for r in csv.DictReader(fh)
                if "\n\n" in (r.get("answer_bn") or "")]


def _outside_html(markup):
    from markdown_it import MarkdownIt
    toks = MarkdownIt("commonmark").parse(markup)
    return [t.type for t in toks if t.type != "html_block"]


def test_answers_stay_inside_their_block_and_keep_breaks():
    import ui_parts
    answers = _answers_with_a_blank_line()
    assert answers, "no FAQ answer with a blank line to test"
    for a in answers:
        markup = ui_parts.answer_html(a)
        assert not _outside_html(markup), a[:60]
        # a table row is a unit too; its "|---|" rule is no line of text
        units = sum(markup.count(tag) for tag in ("<br>", "<p>", "<li",
                                                  "<tr"))
        lines = sum(1 for ln in a.splitlines() if ln.strip()
                    and not ui_parts._TABLE_RULE.match(ln))
        assert units >= lines, (a[:60], units, lines)


def canary():
    import app
    a = _answers_with_a_blank_line()[0]
    leaked = _outside_html('<div class="bfa-answer">%s</div>' % app.esc(a))
    print("  canary blank_line_ends_block  plain esc(): %s  [%s]"
          % (leaked[:3], "DETECTED" if leaked else "MISSED"))
    return bool(leaked)


def test_canary_fires():
    assert canary()


def test_tiers_are_a_table_and_steps_count_in_bengali():
    """2026-11-29: tiered figures (answer prompt rule 12) as a two-column
    table, header from the "|---|" row, cells escaped, one HTML block; a
    Bangla answer's numbered steps count ১, ২, ৩ (CSS counter, class bn)."""
    import ui_parts
    text = ("নিয়মিত সঞ্চয়:\n| ঋণের পরিমাণ | সর্বনিম্ন নিয়মিত সঞ্চয় |\n|---|---|\n"
            "| ২৫ হাজার থেকে ৩ লক্ষ টাকা | ৫০০ টাকা |\n"
            "| ১০ লক্ষ টাকার বেশি <b> | ২,০০০ টাকা |\nশেষ কথা।\n"
            "১. প্রথম ধাপ\n২. দ্বিতীয় ধাপ")
    html = ui_parts.answer_html(text)
    assert '<table class="bfa-table"><thead><tr><th>ঋণের পরিমাণ</th>' in html
    assert "<td>২৫ হাজার থেকে ৩ লক্ষ টাকা</td><td>৫০০ টাকা</td>" in html
    assert "&lt;b&gt;" in html and "<b>" not in html          # escaped
    assert "|" not in html and "---" not in html
    assert '<ol class="bfa-steps bn">' in html
    assert "<p>শেষ কথা।</p>" in html
    assert _outside_html(html) == [], _outside_html(html)
    # a lone pipe line is text, not a table
    assert "<table" not in ui_parts.answer_html("ক | খ |")
    # a lone bullet is a list, never a raw "- " (F-48's last line)
    one = ui_parts.answer_html("কথা।\n- একটি মাত্র কথা")
    assert '<ul class="bfa-facts"><li>একটি মাত্র কথা</li></ul>' in one, one


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", e)
    sys.exit(1 if fails else 0)
