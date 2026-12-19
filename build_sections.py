"""Build the sections file and the table of contents the wrapper reads.

    python build_sections.py            # writes deploy/sections.json, deploy/toc.json
    python build_sections.py --check    # rebuilds in memory, fails if the files differ

WHY SECTIONS. The wrapper answers without a vector index: a small model reads
the table of contents (toc.json) and picks sections, then a second call reads
those sections WHOLE and extracts the answer with exact quotes. This script is
the one offline step that makes that possible, and it reads only the chunk
files the deployed app already ships (deploy/data/processed), so it needs no
API key and no network.

THE RULES (handover section 2):
  * A section is every chunk under one heading_path prefix of depth 2, in
    chunk order. A chunk with no heading (the title page) gets its own
    "front matter" section.
  * A section over LIMIT characters is split at depth 3, and a depth-3 group
    still over LIMIT is split between chunks. THE UNIT OF A SPLIT IS A CHUNK:
    the ingestion kept every table whole in one chunk (none is over LIMIT),
    so splitting between chunks never cuts inside a table. build() asserts it.
  * Dabi and Progoti share most of their text (every Dabi dup_group also
    occurs in Progoti). Both are kept, tagged by manual, so an answer cites the
    manual it read; the table of contents shows the manual on every line.
  * Livestock Grow keeps extraction_confidence "unverified", as its chunks do.

A section carries `chunks`: for each chunk its id, clause and the span of
display_text it occupies, so a verbatim quote can be traced to the clause it
came from without storing the text twice.
"""
import argparse
import json
import re
import sys
from pathlib import Path

from bnnorm import canon
from dedupe import clause_pair

CHUNK_FILES = {
    "dabi": "deploy/data/processed/chunks_dabi_2025_final.jsonl",
    "progoti": "deploy/data/processed/chunks_progoti_final.jsonl",
    "livestock": "deploy/data/processed/chunks_livestock_grow_2026_final.jsonl",
}
SECTIONS = Path("deploy/sections.json")
TOC = Path("deploy/toc.json")
LIMIT = 8000        # characters: split a section above this
MIN_PART = 1200     # a depth-3 group below this joins its neighbour
SEP = "\n\n"
FRONT = "(front matter)"
NUM = re.compile(r"^\s*(\d+(?:\.\d+)*)")


def read_chunks(path):
    return [json.loads(ln) for ln in
            Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]


def path_of(c):
    return list(c.get("heading_path") or [])


def key_at(c, depth):
    hp = path_of(c)
    return tuple(hp[:depth]) if hp else (FRONT,)


def groups(chunks, depth):
    """Chunks grouped by heading prefix, in order of first appearance."""
    out = {}
    for c in chunks:
        out.setdefault(key_at(c, depth), []).append(c)
    return list(out.items())


def size(cs):
    return sum(len(c.get("display_text") or c.get("text") or "") for c in cs)


def pack(cs):
    """Split a chunk list between chunks into parts of at most LIMIT."""
    parts, cur = [], []
    for c in cs:
        if cur and size(cur + [c]) > LIMIT:
            parts.append(cur)
            cur = []
        cur.append(c)
    if cur:
        parts.append(cur)
    return parts


def split(cs, key):
    """-> [(key, chunks)] for one depth-2 group."""
    if size(cs) <= LIMIT:
        return [(key, cs)]
    subs = groups(cs, 3)
    merged = []                       # join small neighbours forward
    for k, g in subs:
        if merged and size(merged[-1][1]) < MIN_PART:
            merged[-1] = (merged[-1][0], merged[-1][1] + g)
        else:
            merged.append((k, g))
    if len(merged) > 1 and size(merged[-1][1]) < MIN_PART:
        k, g = merged.pop()
        merged[-1] = (merged[-1][0], merged[-1][1] + g)
    out = []
    for k, g in merged:
        for i, part in enumerate(pack(g)):
            out.append((k, part))
    return out


def number(key):
    m = NUM.match(canon(key[-1]))
    return m.group(1) if m else None


def build(root="."):
    root = Path(root)
    sections, toc = [], []
    for manual, rel in CHUNK_FILES.items():
        chunks = read_chunks(root / rel)
        used = {}
        for key, cs in (g for k, c in groups(chunks, 2) for g in split(c, k)):
            base = number(key)
            if base is None:
                base = "front" if key == (FRONT,) else "s%03d" % (len(used) + 1)
            sid = f"{manual}:{base}"
            n = used.get(sid, 0)
            used[sid] = n + 1
            if n:
                sid = f"{sid}#{n + 1}"
            texts, spans, pos = [], [], 0
            for c in cs:
                d = c.get("display_text") or c.get("text") or ""
                if c.get("block_type") == "table":
                    assert len(d) <= LIMIT, c["chunk_id"]
                clause, shown = clause_pair(c) if c.get("heading_path") else ("", "")
                spans.append({"chunk_id": c["chunk_id"], "clause": clause,
                              "clause_display": shown,
                              "heading_path": path_of(c),
                              "dup_group": c.get("dup_group"),
                              "start": pos, "end": pos + len(d),
                              "block_type": c.get("block_type")})
                texts.append(d)
                pos += len(d) + len(SEP)
            hp = [p for p in key]
            sec = {
                "id": sid, "manual": manual,
                "manual_id": cs[0].get("manual_id") or cs[0].get("doc"),
                "heading_path": hp, "title": hp[-1],
                "text": SEP.join(c.get("text") or "" for c in cs),
                "display_text": SEP.join(texts),
                "chunks": spans,
            }
            if manual == "livestock":
                sec["extraction_confidence"] = "unverified"
                pages = sorted({c["page"] for c in cs if c.get("page")})
                if pages:
                    sec["page"] = pages
            sec["chars"] = len(sec["display_text"])
            sections.append(sec)
    pair_twins(sections)
    return {"limit": LIMIT, "sections": sections}, toc_lines(sections)


TWIN_MIN = 0.8      # Jaccard overlap of dup_groups that makes two sections twins


def pair_twins(sections):
    """Mark each Progoti section whose text a Dabi section repeats.

    The two manuals share most of their text: 103 of Progoti's 107 sections
    have a Dabi section holding the same dup_groups (102 exactly). Listing
    both in the table of contents doubles its tokens for nothing -- the
    router would read every heading twice. So the Dabi line names its twin
    ("= progoti:1.1.2") and the twin is left out; both stay in sections.json,
    each with `twin`, so the answer can still say which manuals print the
    passage. Greedy, in file order, best overlap first: deterministic."""
    dabi = [s for s in sections if s["manual"] == "dabi"]
    sets = {s["id"]: frozenset(c["dup_group"] for c in s["chunks"]
                               if c["dup_group"]) for s in sections}
    taken = set()
    for p in (s for s in sections if s["manual"] == "progoti"):
        best, bj = None, 0.0
        for d in dabi:
            if d["id"] in taken or not sets[p["id"]] or not sets[d["id"]]:
                continue
            j = (len(sets[p["id"]] & sets[d["id"]])
                 / len(sets[p["id"]] | sets[d["id"]]))
            if j > bj:
                best, bj = d, j
        if best is not None and bj >= TWIN_MIN:
            taken.add(best["id"])
            p["twin"], best["twin"] = best["id"], p["id"]
            p["twin_overlap"] = best["twin_overlap"] = round(bj, 3)


TOC_LINE_MAX = 90   # characters of heading shown per line


def toc_lines(sections):
    """The table of contents the router reads, as compact as it can be made
    without losing what picks a section.

    THE BUDGET DECIDES THE SHAPE. Groq's free tier allows 8,000 tokens a
    minute per model (generate.py, header x-ratelimit-limit-tokens), so a
    routing request must fit in well under that, and Bengali costs about
    2.6 characters per token (generate.CHARS_PER_TOKEN, measured). One line
    per section with the whole heading path measured 25,000 characters --
    about 10,000 tokens, over the limit by itself. So the chapter title is
    printed ONCE as a header, each line carries only what is below it, and a
    long heading is cut at TOC_LINE_MAX. Every line still starts with the
    section id and the manual, which is what the router must return and what
    an answer cites.

    Sections of one heading that were split for size are numbered [i/n], so
    the router can tell them apart.
    """
    count = {}
    for s in sections:
        count[(s["manual"], tuple(s["heading_path"]))] = count.get(
            (s["manual"], tuple(s["heading_path"])), 0) + 1
    seen, lines, last = {}, [], None
    for s in sections:
        if s["manual"] == "progoti" and s.get("twin"):
            continue                    # its Dabi twin's line names it
        hp = s["heading_path"]
        k = (s["manual"], tuple(hp))
        seen[k] = seen.get(k, 0) + 1
        head = (s["manual"], hp[0])
        if head != last and len(hp) > 1:
            lines.append("# %s: %s" % (s["manual"], hp[0]))
        last = head
        label = " > ".join(hp[1:] if len(hp) > 1 else hp)
        if len(label) > TOC_LINE_MAX:
            label = label[:TOC_LINE_MAX - 1] + "…"
        part = " [%d/%d]" % (seen[k], count[k]) if count[k] > 1 else ""
        tw = " = %s" % s["twin"] if s.get("twin") else ""
        lines.append("%s%s | %s%s" % (s["id"], tw, label, part))
    return lines


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=0, sort_keys=True) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    data, toc = build()
    a, b = dump(data), dump({"lines": toc})
    if args.check:
        same = (SECTIONS.exists() and SECTIONS.read_text(encoding="utf-8") == a
                and TOC.exists() and TOC.read_text(encoding="utf-8") == b)
        print("sections up to date" if same else "sections OUT OF DATE")
        return 0 if same else 1
    SECTIONS.write_text(a, encoding="utf-8", newline="\n")
    TOC.write_text(b, encoding="utf-8", newline="\n")
    secs = data["sections"]
    chars = len("\n".join(toc))
    print(f"{len(secs)} sections; largest {max(s['chars'] for s in secs)} chars; "
          f"toc {len(toc)} lines, {chars} chars, ~{chars / 2.578:,.0f} tokens "
          f"(at generate.CHARS_PER_TOKEN = 2.578; an estimate, not a count)")
    return 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
