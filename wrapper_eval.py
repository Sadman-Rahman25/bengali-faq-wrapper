"""Measure the wrapper on the gold set and the answer sweep (handover 4).

    python wrapper_eval.py --gold                  # the 23 scoreable gold questions
    python wrapper_eval.py --sweep 20 --langs bn   # the first 20 sweep rows, Bengali
    python wrapper_eval.py --gold --dry            # plumbing only: no call, no key
    python wrapper_eval.py --gold --resume         # next day: only what is not done
    python wrapper_eval.py --report                # the table, from the rows so far

ONE DAY IS NOT ENOUGH FOR THE WHOLE GOLD SET. 39 questions at ~5,300 router
tokens and ~6,500 extractor tokens each is over 200,000 a day on both models.
So every answer is written to the rows file the moment it is done, a
question that errored (a refused call, the day's limit) is not counted as
done, and --resume skips what is done and appends. Run it again each day until
it says nothing is left. --limit N caps a run, to leave quota for the app.

Writes one JSON row per question to out/wrapper_eval.jsonl and prints the
table the handover asks for. Needs GROQ_API_KEY in .env (typed by the person;
never read or printed here). Each answer is two calls -- see the token columns
before running a large sweep: the free tier allows 200,000 tokens a day per
model.

SECTION PICKED, THE RETRIEVAL METRIC'S TWIN. A gold question is a hit at
top 1 when its gold chunk (gold source_refs, located exactly as
retrieval_eval.py located them: embed.locate_gold_chunks) is in the FIRST
section the router named, and at top 3 when it is in any of them. "twin" also
counts the same text in the other manual (same dup_group), which retrieval
collapsed too. Only questions embed.gold_scoreability calls "scoreable" are
counted -- the same denominator as the RAG's 6/23 and 12/23.

ANSWER CORRECT is gold_eval.score_one's, unchanged: literal facts found in
the answer, abstention where the gold says the manual has no answer,
violations. No LLM judge unless --judge, so claim facts are "unjudged", as
in the RAG's own runs.
"""
import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

GOLD = ("gold/bootstrap.yaml", "gold/bootstrap_livestock_grow.yaml")
SWEEP = Path("data/eval/sweep_questions.csv")
OUT = Path("out/wrapper_eval.jsonl")


def load_gold(paths=GOLD):
    import yaml
    qs = []
    for p in paths:
        d = yaml.safe_load(Path(p).read_text(encoding="utf-8"))
        qs += d["questions"] if isinstance(d, dict) else d
    return qs


def section_chunks(sec, corpus, twin=False):
    ids = {sp["chunk_id"] for sp in sec["chunks"]}
    if twin and corpus.twin(sec):
        ids |= {sp["chunk_id"] for sp in corpus.twin(sec)["chunks"]}
    return ids


def dry_complete():
    """A stand-in for the model: the router names the first section of the
    table of contents, the extractor says the text does not answer. Tests
    the plumbing and the token arithmetic, never the quality."""
    import wrapper

    def complete(system, user, **_kw):
        if system == wrapper.ROUTER_SYSTEM:
            first = next(ln.split(" | ")[0].split(" = ")[0]
                         for ln in wrapper.load().toc.splitlines()
                         if not ln.startswith("#"))
            return json.dumps({"sections": [first]}), {"model": "dry"}
        return json.dumps({"found": False, "answer": "-", "quotes": []}), \
            {"model": "dry"}
    return complete


def run(questions, complete=None, lang_of=None, judge=None, sink=None,
        use_engine=False):
    import embed
    import gold_eval
    import wrapper
    corpus = wrapper.load()
    chunks = embed.load_corpus()
    gold_qs = [q for q in questions if "gold_facts" in q]
    located = embed.locate_gold_chunks(gold_qs, chunks) if gold_qs else {}
    status = embed.gold_scoreability(gold_qs, chunks) if gold_qs else {}
    twins = gold_eval.load_twins()
    rows = []
    for i, q in enumerate(questions, 1):
        text = q["question"]
        lang = (lang_of or {}).get(q["id"]) or q.get("lang")
        hints = wrapper.products_named(text)
        t0 = time.time()
        try:
            if use_engine == "chat":
                import chat_engine
                import generate as _g
                _g.configure(chat_engine.PROVIDER, chat_engine.MODEL,
                             timeout_s=60, wait_budget_s=120)
                a, meta = chat_engine.answer(text, lang, q["id"]) \
                    if complete is None else chat_engine.answer(
                        text, lang, q["id"],
                        complete=lambda s, u: complete(s, u))
                meta.update(route_ids=[], route_mode="chat",
                            route_prompt_tokens=0, route_output_tokens=0,
                            manual_part="none")
            elif use_engine:
                import engine
                a, meta = engine.answer_with_models(
                    text, lang, q["id"], wait_budget_s=120) \
                    if complete is None else engine.answer(
                        text, lang, q["id"], corpus=corpus,
                        complete=lambda s, u: complete(s, u))
                meta.update(route_ids=[], route_mode="whole-manual",
                            route_prompt_tokens=0, route_output_tokens=0)
            else:
                a, meta = wrapper.answer(text, lang, hints=hints,
                                         question_id=q["id"], corpus=corpus,
                                         complete=complete)
        except Exception as e:                           # noqa: BLE001
            row = {"id": q["id"], "question": text, "error": str(e)[:4000]}
            rows.append(row)
            if sink:
                sink(row)
            print(f"  [{i}/{len(questions)}] {q['id']}  ERROR {str(e)[:1500]}")
            if ("'daily': True" in str(e) or "'status': 429" in str(e)
                    or "every model refused" in str(e)):
                print("  the provider refused for its limits "
                      f"({'Gemini' if use_engine is True else 'Groq'}): stopping. "
                      "The error above says which quota. Run again after "
                      "it resets with --resume.")
                break
            continue
        secs = [corpus.by_id[s] for s in meta.get("route_ids") or []]
        short = [corpus.by_id[s] for s in meta.get("route_shortlist") or []]
        read = [corpus.by_id[s] for s in meta.get("sections_sent") or []
                if s in corpus.by_id]
        row = {"id": q["id"], "question": text, "lang": lang,
               "answer": a["answer"], "citations": a["citations"],
               "route_ids": meta.get("route_ids"),
               "verify": meta.get("verify"),
               "verify_problem": meta.get("verify_problem"),
               "sections_sent": meta.get("sections_sent"),
               "route_mode": meta.get("route_mode"),
               "route_shortlist": meta.get("route_shortlist"),
               "route_fallback": meta.get("route_fallback"),
               "second_look": meta.get("second_look"),
               "extract_attempts": meta.get("extract_attempts"),
               "extract_guards": meta.get("extract_guards"),
               "tokens_route": (meta.get("route_prompt_tokens") or 0)
               + (meta.get("route_output_tokens") or 0),
               "tokens_extract": (meta.get("prompt_tokens") or 0)
               + (meta.get("output_tokens") or 0),
               "seconds": round(time.time() - t0, 2),
               "quotes": meta.get("quotes"),
               "model": meta.get("model"),
               "manual_part": meta.get("manual_part"),
               "prompt_tokens": meta.get("prompt_tokens"),
               "chat_status": meta.get("chat_status"),
               "passages_sent": meta.get("passages_sent"),
               "roles_hedged": meta.get("roles_hedged"),
               "raw_reply": meta.get("raw_reply"),
               "labels_inferred": meta.get("labels_inferred"),
               "figures_removed": meta.get("figures_removed")}
        if "gold_facts" in q:
            gold = set().union(*[v for v in located[q["id"]].values() if v]) \
                if located.get(q["id"]) else set()
            row["scoreability"] = status[q["id"]]["status"]
            row["answerable"] = gold_eval.norm_answerable(
                q.get("answerable", "yes"))
            for twin in (False, True):
                tag = "twin" if twin else "strict"
                row[f"hit1_{tag}"] = bool(secs and gold & section_chunks(
                    secs[0], corpus, twin))
                row[f"hit3_{tag}"] = bool(gold & set().union(
                    *[section_chunks(s, corpus, twin) for s in secs[:3]]))
                row[f"hit_short_{tag}"] = bool(gold & set().union(
                    *[section_chunks(s, corpus, twin) for s in short]))
                row[f"hit_read_{tag}"] = bool(gold & set().union(
                    *[section_chunks(s, corpus, twin) for s in read]))
            ctx = {c["chunk_id"] for s in secs for c in wrapper.chunk_records(s)}
            row["score"] = gold_eval.score_one(q, a, judge=judge,
                                               ctx_ids=ctx, twins=twins)
        rows.append(row)
        if sink:
            sink(row)
        print(f"  [{i}/{len(questions)}] {q['id']}  {row['route_mode']} "
              f"route={row['route_ids']} read={row['sections_sent']} "
              + (f"model={row['model']} sent={row['manual_part']} "
                 if use_engine else "")
              + f"verify={row['verify']}  tokens={row['tokens_route']}+"
              f"{row['tokens_extract']}  {row['seconds']}s")
    return rows


def report(rows, out=OUT):
    ok = [r for r in rows if "error" not in r]
    gold = [r for r in ok if r.get("scoreability") == "scoreable"]
    n = len(gold)

    def count(key):
        return sum(1 for r in gold if r.get(key))
    print("\n" + "=" * 70)
    if gold:
        modes = {r.get("route_mode") for r in gold}
        if modes == {"chat"}:
            print("SECTION PICKED: not scored for the chat engine -- it sends "
                  "the best word-matched passages (passages_sent in each row)")
        elif modes <= {"whole-manual", "chat"}:
            print("SECTION PICKED: not applicable -- the whole-manual engine "
                  "reads every section")
        print(f"SECTION PICKED (scoreable gold, n={n})        RAG: 6/23 top 1, "
              f"12/23 top 5")
        print(f"  top 1   strict {count('hit1_strict')}/{n}   with twin "
              f"{count('hit1_twin')}/{n}")
        print(f"  top 3   strict {count('hit3_strict')}/{n}   with twin "
              f"{count('hit3_twin')}/{n}")
        print(f"  in the word-match shortlist (8)   with twin "
              f"{count('hit_short_twin')}/{n}")
        print(f"  in any section read (incl. second look)   with twin "
              f"{count('hit_read_twin')}/{n}")
        print("  (a miss here can still be answered right: the same fact is "
              "often printed in more than one section)")
        scored = [r for r in ok if "score" in r]
        ans = [r for r in scored if r["answerable"] != "no"]
        print(f"ANSWERS (all gold questions, n={len(scored)})")
        print(f"  answered (shown to the reader)  "
              f"{sum(1 for r in ans if r.get('verify') in ('verified', 'unverified', 'answered', 'general', 'manual') and r.get('chat_status') not in ('unknown', 'off_topic'))}"
              f"/{len(ans)} answerable")
        print(f"  answered correctly         "
              f"{sum(1 for r in scored if r['score']['answered_correctly'])}")
        print(f"  abstained correctly        "
              f"{sum(1 for r in scored if r['score']['abstained_correctly'])}")
        print(f"  not found when it should answer "
              f"{sum(1 for r in ans if r['score']['abstained'])}/{len(ans)}")
        print(f"  violations (false figures etc.) "
              f"{sum(1 for r in scored if not r['score']['violation_free'])}")
        print(f"  facts hit  {sum(r['score']['facts_hit'] for r in scored)}/"
              f"{sum(r['score']['facts_total'] for r in scored)}")
    chat = [r for r in ok if r.get("route_mode") == "chat"]
    if chat:
        from collections import Counter
        st = Counter(r.get("chat_status") or "general" for r in chat)
        print(f"CHAT ENGINE (n={len(chat)})")
        print(f"  from the manual {st['manual']}   general "
              f"{st['general'] + st['answered']}   said not known "
              f"{st['unknown']}   off topic {st['off_topic']}   "
              f"asked which loan {st['clarify']}")
        print(f"  answers with figures removed "
              f"{sum(1 for r in chat if r.get('figures_removed'))} "
              f"({sum(r.get('figures_removed') or 0 for r in chat)} sentences)")
        print(f"  approver sentences given a 'usually' "
              f"{sum(r.get('roles_hedged') or 0 for r in chat)}")
    if ok:
        tok = [r["tokens_route"] + r["tokens_extract"] for r in ok]
        secs = [r["seconds"] for r in ok]
        mean_t = sum(tok) / len(tok)
        print(f"COST (n={len(ok)})")
        print(f"  tokens per answer  mean {mean_t:,.0f}  max {max(tok):,}  "
              f"(route {sum(r['tokens_route'] for r in ok) / len(ok):,.0f} + "
              f"extract {sum(r['tokens_extract'] for r in ok) / len(ok):,.0f})")
        if mean_t:
            print(f"  answers per day on 200,000 tokens: "
                  f"~{200_000 / mean_t:,.0f} if both steps shared one model's "
                  f"bucket; the router runs on its own model, so the extract "
                  f"bucket allows ~"
                  f"{200_000 / max(1, sum(r['tokens_extract'] for r in ok) / len(ok)):,.0f}")
        print(f"  seconds per answer mean {sum(secs) / len(secs):.1f}  "
              f"max {max(secs):.1f}")
        calls = [r.get("extract_attempts") or 0 for r in ok]
        length = sum(1 for r in ok for g in (r.get("extract_guards") or [])
                     if g and "length" in g)
        print(f"  answer calls per question mean {sum(calls) / len(calls):.1f}"
              f"  max {max(calls)}   length retries {length}   "
              f"verify retries "
              f"{sum(1 for r in ok if r.get('verify_problem'))}")
        print(f"  answered (whole manual) "
              f"{sum(1 for r in ok if r['verify'] == 'answered')}  "
              f"verified {sum(1 for r in ok if r['verify'] == 'verified')}  "
              f"unverified (shown with a note) "
              f"{sum(1 for r in ok if r['verify'] == 'unverified')}  "
              f"second looks {sum(1 for r in ok if r.get('second_look'))}  "
              f"not found {sum(1 for r in ok if r['verify'] == 'not_found')}  "
              f"failed checks {sum(1 for r in ok if r['verify'] == 'failed')}")
    if len(ok) < len(rows):
        print(f"ERRORS {len(rows) - len(ok)} (see {out})")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", action="store_true")
    ap.add_argument("--variants", action="store_true",
                    help="also every gold question_variant (Banglish, etc.)")
    ap.add_argument("--sweep", type=int, default=0, metavar="N",
                    help="the first N rows of data/eval/sweep_questions.csv")
    ap.add_argument("--langs", default="bn,en,banglish")
    ap.add_argument("--engine", action="store_true",
                    help="the whole-manual Gemini engine (engine.py) "
                         "instead of the Groq section-picking path")
    ap.add_argument("--chat", action="store_true",
                    help="the chat engine (chat_engine.py): the question "
                         "alone to Groq, no manual text")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--resume", action="store_true",
                    help="skip questions already answered in --out; append")
    ap.add_argument("--limit", type=int, default=0,
                    help="answer at most N questions this run")
    ap.add_argument("--report", nargs="?", const=True, default=False,
                    metavar="FILE",
                    help="print the table and stop: from FILE if given, "
                         "else from --out")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    out = Path(args.report if isinstance(args.report, str) else args.out)
    if args.report:
        report(latest(out), out)
        return 0
    os.chdir(Path(__file__).resolve().parent)
    import deploy_data
    import generate
    deploy_data.install()
    generate.configure("groq", os.environ.get("BFA_EXTRACT_MODEL",
                                              "openai/gpt-oss-120b"),
                       timeout_s=60, wait_budget_s=120)
    qs, lang_of = [], {}
    if args.gold:
        for q in load_gold():
            qs.append(dict(q, question=q["question_bn"]))
            if args.variants:
                for j, v in enumerate(q.get("question_variants") or [], 1):
                    qs.append(dict(q, id=f"{q['id']}.v{j}", question=v))
    if args.sweep:
        rows = list(csv.DictReader(SWEEP.open(encoding="utf-8")))[:args.sweep]
        for r in rows:
            for col in args.langs.split(","):
                if r.get(col):
                    qid = f"{r['id']}.{col}"
                    qs.append({"id": qid, "question": r[col],
                               "expect": r.get("expect")})
                    lang_of[qid] = "en" if col == "en" else "bn"
    if not qs:
        ap.error("nothing to run: --gold and/or --sweep N")
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.resume:
        done = {r["id"] for r in latest(out) if "error" not in r}
        qs = [q for q in qs if q["id"] not in done]
        print(f"resume: {len(done)} done, {len(qs)} left")
    elif out.exists():
        out.unlink()                    # a fresh run starts a fresh file
    if args.limit:
        qs = qs[:args.limit]
    if not qs:
        print("nothing left to run")
    else:
        def sink(row):
            with out.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        run(qs, complete=dry_complete() if args.dry else None,
            lang_of=lang_of, sink=sink,
            use_engine="chat" if args.chat else args.engine)
    report(latest(out), out)
    print(f"\nrows: {out}")
    return 0


def latest(path):
    """The rows file, one row per question: the last row written for each id
    (a question retried after an error replaces its error row). -> [row]"""
    if not Path(path).exists():
        return []
    by_id = {}
    for ln in Path(path).read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            by_id[r["id"]] = r
    return list(by_id.values())


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
