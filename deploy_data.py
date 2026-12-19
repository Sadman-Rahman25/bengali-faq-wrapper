"""Put the deployed app's data files where the app reads them.

The wrapper ships three groups, each in deploy/ and copied to its working
path on a fresh container (Streamlit Community Cloud checks the repository
out; the app reads data/ and out/):

    chunks     data/processed/chunks_*_final.jsonl
               the manuals' chunks, withheld ones already dropped. The
               answer does not read them (it reads deploy/sections.json,
               built from these same files), but the registry, the quiz's
               explanation check and the manifest tools do

    faq        out/faq_match/faq_questions.gemini-embedding-001.npz
               the approved FAQ questions' vectors, so the FAQ match embeds
               only the one new question
    forbidden  out/forbidden.hashed.json
               the figures the post-filter must never let through, hashed

The forbidden-figure hashes are built here too: `python deploy_data.py
--forbidden` rebuilds deploy/out/forbidden.hashed.json from out/forbidden.json
with FORBIDDEN_FIGURES_KEY, and `--check` reports whether the bundled hashes
are present, hashed, openable with this machine's key and current.

There is no index group: the retrieval version also installed the FAISS
index from here. The wrapper reads deploy/sections.json and deploy/toc.json
in place (wrapper.py).

ONE INSTALL AT A TIME, EACH FILE WHOLE. A second session starting mid-copy
must not see a half-installed group (QA hunt 2026-11-24, BUG-14): the install
runs under shared_files.locked, every file is written atomically, a group an
interrupted install left partial is completed, and a group holding any other
file is a local build: never overwritten, never mixed with the bundle.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

BUNDLE = Path("deploy")
FAQ_VECTORS = "out/faq_match/faq_questions.gemini-embedding-001.npz"
# forbidden_store.HASHED, named here because importing it would pull the
# page's modules into a build script
FORBIDDEN = "out/forbidden.hashed.json"
CHUNKS = ["data/processed/chunks_dabi_2025_final.jsonl",
          "data/processed/chunks_progoti_final.jsonl",
          "data/processed/chunks_livestock_grow_2026_final.jsonl"]
GROUPS = {"chunks": CHUNKS, "faq": [FAQ_VECTORS], "forbidden": [FORBIDDEN]}


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def files():
    return [p for g in GROUPS.values() for p in g]


def install(root="."):
    """Copy each bundle group into place where it is not there already.
    -> [installed path]. Called by app.main(); a no-op on a machine that
    already has the files."""
    import shared_files
    root = Path(root)
    done = []
    with shared_files.locked(root / "out" / "deploy_install"):
        for group in GROUPS.values():
            present = [p for p in group if (root / p).exists()]
            if len(present) == len(group):
                continue
            if not all((root / BUNDLE / p).exists() for p in group):
                continue
            if any(_sha(root / p) != _sha(root / BUNDLE / p) for p in present):
                continue
            for p in group:
                if (root / p).exists():
                    continue
                shared_files.atomic_write_bytes(
                    root / p, (root / BUNDLE / p).read_bytes())
                done.append(p)
    return done


# ------------------------------------------------- the forbidden figures
def build_forbidden(root="."):
    """deploy/out/forbidden.hashed.json from out/forbidden.json, keyed with
    FORBIDDEN_FIGURES_KEY (.env) -- the key the deployed app must hold in
    st.secrets. HMAC is deterministic, so a rebuild of unchanged figures
    under the same key writes the same bytes. -> the hashed store"""
    import forbidden_store
    root = Path(root)
    raw = json.loads((root / forbidden_store.RAW).read_text(encoding="utf-8"))
    dst = root / BUNDLE / FORBIDDEN
    k = forbidden_store.secret()
    if not k:
        raise SystemExit("%s is not set: put it in .env (and the same value "
                         "in the app's Secrets) before building"
                         % forbidden_store.KEY_ENV)
    store = forbidden_store.hashed(raw, k)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(store, ensure_ascii=False, indent=1,
                              sort_keys=True) + "\n",
                   encoding="utf-8", newline="\n")
    return store


def forbidden_problems(bundle=BUNDLE, raw_path=None):
    """The bundle's forbidden-figure hashes: present, hashed (no raw figure
    in a tracked file), openable with FORBIDDEN_FIGURES_KEY, and -- where
    the local raw file exists -- built from it as it stands now. -> [str]"""
    import forbidden_store
    f = bundle / FORBIDDEN
    if not f.exists():
        return []           # reported as missing by problems()
    store = json.loads(f.read_text(encoding="utf-8"))
    if not forbidden_store.is_hashed(store):
        return [f"{FORBIDDEN}: holds raw figures, not hashes"]
    why = forbidden_store.problem(store)
    if why:
        return [f"{FORBIDDEN}: {why}"]
    raw_p = Path(raw_path or forbidden_store.RAW)
    if not raw_p.exists():
        return []
    raw = json.loads(raw_p.read_text(encoding="utf-8"))
    bad = []
    text = f.read_text(encoding="utf-8")
    plain = [x for k, v in raw.items() if not k.startswith("_") for x in v]
    plain += [x for v in (raw.get("_units") or {}).values() for x in v]
    if any(json.dumps(x, ensure_ascii=False) in text for x in plain):
        bad.append(f"{FORBIDDEN}: holds a raw figure")
    if forbidden_store.hashed(raw, forbidden_store.secret()) != store:
        bad.append(f"{FORBIDDEN}: stale -- {raw_p} changed since it was "
                   f"built; run deploy_data.py --forbidden")
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--forbidden", action="store_true",
                    help="rebuild the forbidden-figure hashes")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.forbidden:
        build_forbidden()
        print(f"  {FORBIDDEN}: rebuilt")
    if args.forbidden or args.check:
        missing = [p for p in files() if not (BUNDLE / p).exists()]
        bad = [f"missing from the bundle: {p}" for p in missing]
        bad += forbidden_problems()
        for b in bad:
            print("  PROBLEM", b)
        print("bundle: " + ("clean" if not bad else f"{len(bad)} problem(s)"))
        return 1 if bad else 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
