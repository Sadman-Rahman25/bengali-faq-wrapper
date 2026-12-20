All visual design follows docs/BRAND.md. Where it conflicts with anything else, it wins.

# Field Assistant -- the WRAPPER version

This is the second copy of the Field Assistant. It answers **without a vector
database**. The retrieval version (`Sadman-Rahman25/bengali-faq-assistant`,
main at `a63ed69`) stays live and unchanged as the baseline: do not touch that
repository or its deployed app from here. Both versions are kept; the
comparison is to learn where each is stronger, not to replace one.

## The chat engine -- the default (2026-12-14, hybrid since 2026-12-15)

`chat_engine.py`: one Groq call (`openai/gpt-oss-120b`, free tier) with a
BRAC Microfinance prompt (`chat_engine.SYSTEM`, programme glossary included)
and the question. Since 2026-12-15 (the owner chose "hybrid + looser
guards") the word match also sends the best-matching manual passages:
`EXCERPT_CHUNKS` (3), at most `EXCERPT_CHARS` (4,500) characters, labelled
[M1].. -- ~3,000 tokens a call, ~50 answers a day. A question naming only
Progoti or only Dabi reads only that programme's manual (G-213: Dabi's
§3.9.6 names a different approver).

The reply starts with a mark:
- **[MANUAL]**: answered from the passages, each fact labelled [Mn]. The
  labels become the citations and the quotes shown; the note is
  `chat_manual_note` plus the clauses. A [MANUAL] reply naming no passage is
  treated as general.
- **[GENERAL]**: general BRAC / Bangladesh microfinance knowledge. Who
  usually approves something may be given as usual practice ("usually"),
  never as BRAC's rule. Note: `answer_general`.
- **[UNKNOWN]**: the fixed `chat_unknown` text (gold_eval reads it as a
  refusal), after the registry's status line. **[OFF_TOPIC]**:
  `chat_off_topic`, no note.

`drop_figures` removes any sentence stating an amount, rate or period
unless the answer is [MANUAL] and every number in it is printed in a cited
passage (G-217 had invented "6 to 24 months", "about 1-2%"). **No fixed text
names the Branch Manager** -- "your supervisor": G-213 forbids শাখা ব্যবস্থাপক.

After the first hybrid run (2026-12-15, fixed 2026-12-17):
- Marks and labels are read in any bracket -- (M1), 【M1】, [ M1 ], [M১] --
  five answers had lost citations and figures to that.
- **Products first**: a product the registry finds in the question (any
  script) brings its own clause's passage with figures right after the
  name (the product table), cut around the name (`_window`). The word match
  alone sent the same "loan" passages to 17 of 20 sweep questions.
- **Role hedge** (`hedge_roles`): a general-answer sentence naming an
  approval and a role with no "usually" gets "সাধারণত" / "Usually,".
- Groq's `APIConnectionError` / `APITimeoutError` are retried
  (generate.RETRY_ERRORS); the app waits up to `CHAT_RATE_LIMIT_WAIT_S`
  (60 s) for the per-minute limit instead of showing "paused" after 10 s.

After the second hybrid run (2026-12-17):
- **Figures compare as values** (`_values`): "Tk 50,000" = "50 thousand" =
  "৫০ হাজার"; "১.৫ লক্ষ" = "১ লক্ষ ৫০ হাজার". English answers had lost
  correct amounts.
- **Product blocks** (`owned_lines`, `chunk_owners`): a line starting with a
  product's name (table row, heading, numbered item) starts its block, which
  runs across a section's passages. When the question names products, a
  [MANUAL] answer may state only figures from those products' blocks (or
  lines in no block) -- the Prottasha terms had been given as the general
  loan's. Product passages are picked by block, so the general loan's
  features (the passage after its heading) arrive.
- Bare "M2" labels and "(... M2 থেকে নেওয়া হয়েছে)" notes are read and removed;
  headings the figure guard empties (short lines, bold, '#', ':') go.
- Prompt: a figure belongs to its own product/row/tier; keep bands with
  their own terms; give per-programme rules with their programme.
- Not fixable in code: a tier mispairing inside one product's row (M-007).

After the third hybrid run (2026-12-17):
- `_values`: a range shares its unit ("১–৩ লক্ষ" = 100000-300000); a lakh +
  thousand pair joins only with nothing but space between (a comma means two
  bands). Both had dropped correct Banglish answers.
- `no_passage_word`: "passages"/"প্যাসেজ" in an answer becomes "manual"/
  "ম্যানুয়াল"; the prompt also forbids mentioning passages.
- Prompt: "Dabi+" is the programme's name, not one loan; never expand an
  abbreviation without a source (CDO = Community Development Officer, from
  the owner, is in the prompt's list); keep conditions with what they apply to.
- Each eval row keeps the model's `raw_reply` (4,000 characters).

After the fourth hybrid run (2026-12-17, raw replies read):
- Rule 2 had said "never mention labels", and 7 of 23 [MANUAL] replies
  dropped their [Mn] labels. It now forbids only the WORDS "passages" /
  "excerpts" and says the labels are still required.
- A [MANUAL] reply with no label cites the sent passages that print every
  value it states (`supporting`, meta `labels_inferred`); otherwise general.
- `_values`: digit groups split by U+202F / U+00A0 / U+2009 / U+2007 join
  ("50 000"); number words count (`words_to_digits`: "twenty thousand",
  "এক বছর"), for the guard's checks only.
- Bold / colon headings on list items whose indented items all went are
  removed.
- products.csv: Latin aliases for the 18-month loan ("18-month loan", "18
  mas meyadi loan", ...), so English and Banglish questions get its row.
- gold_eval.ABSTAIN_EN reads "does not give/include/list" as a refusal.

"Dabi+ loan" asks which loan (the owner's choice A, 2026-12-18):
`dabi_plus_which` -- a question with Dabi+ / দাবি + / Dabi plus followed
directly by a loan word, and no single loan named, gets the fixed
`chat_dabi_plus_which` reply listing the Dabi loans from the registry
(suspended ones marked), with no model call (chat_status "clarify"). The
model had given the 18-month loan's row as "the Dabi+ loan". A named loan
("দাবি + সাধারণ লোন") or a rule ("দাবি + কর্মসূচিতে ঋণ অনুমোদন") still goes
to the model. CDO = Community Development Officer everywhere (the owner,
2026-12-18; was "Credit Development Officer").

After the fifth hybrid run (2026-12-18): every [MANUAL] reply kept its
labels, but 7 of 30 dropped the MARK. Now: labels with no mark = [MANUAL];
narrow/no-break spaces in digit groups become "," in the reply before
anything reads it (answer_clean had replaced a line); the range rule shares
a unit only when the first number is smaller ("২০,০০০ থেকে ৫ লক্ষ"); number
words count only before a unit ("one loan", "প্রযোজ্য নয়" are not figures);
citations are de-duplicated; the prompt lists Banglish question words
(kader = whom, not a name); eval rows save labels_inferred.
Still model-level: WASH term tiers shifted by one (M-002.banglish).

A FALLBACK MODEL (2026-12-20). The owner's test showed "Live answers are
paused": the one model's Groq limit had been reached. Groq's free limits are
per model, so app.ask now tries chat_engine.MODEL, then each of
chat_engine.FALLBACK_MODELS (`BFA_CHAT_FALLBACK`, default
`openai/gpt-oss-20b`), each with its own budget check; the first waits at
most CHAT_FIRST_MODEL_WAIT_S (20 s) for a per-minute limit, the last
CHAT_RATE_LIMIT_WAIT_S (60 s). "Paused" only when none can answer; meta
`fallback_from` records a hand-over.

THE FAQ SEARCH BOX (2026-12-20). It compared each word literally: on the
Bangla page "dabi" found nothing, Banglish ("kisti", "jamindar") found
nothing, a half-typed name found only stray letter matches. Now
`app.faq_search_groups`: a Latin name or word also stands for its Bengali
form (registry glossary, registry products' names and aliases, embed.BANGLISH
-- no literals), multi-word names are one group, a Latin word of 3+ letters
that only begins a known name stands for every name it begins ("dab",
"prog", "sadh"), and programme / product names match by their productmatch
pattern, so "dabi" no longer finds বিমাদাবি. Every word must still match.
Same day, the owner: "just make it Ctrl+F type, don't make it complex; the
name of the section should also change" -- "Fo" had shown 43 of 48.
`app.faq_search(views, query, rows, lang)`, case never matters: (1) text
inside a section's pill name (either language) shows those sections and the
heading names them ("fo" -> Forms, "pro" -> "Progoti · Procedures"); (2)
otherwise the questions whose id or title (English or Bangla) holds it,
heading 'Questions with "..."'. Answers are not searched.
`tests/test_faq_search.py`.

Around it, unchanged: the reviewed FAQ and the answer cache first
(app.ask); the registry's status in the prompt and its rules on the reply
(with the cited passages); the post-filter and forbidden figures after.
`BFA_CHAT_PROVIDER=anthropic` + `BFA_CHAT_MODEL` switch to Claude (no free
tier). `BFA_ENGINE=gemini` or `groq` brings back the engines below.

Measuring: `python wrapper_eval.py --gold --chat` (Bengali gold);
`--sweep N --langs en,banglish --chat` for English and Banglish.
`--report FILE` prints the table with a CHAT ENGINE block (from the manual /
general / not known / off topic, figures removed). The page tests need
GROQ_API_KEY and GEMINI_API_KEY present (stubs will do).

## The two manual-based engines (2026-12-10)

`app.ENGINE` (`BFA_ENGINE`, default `gemini`) picks how an Ask answer is made.

- **gemini -- the whole manual in one call** (`engine.py`). The same shape as
  the Bangla PDF summarizer: a short "answer only from the BRAC manuals"
  prompt, the whole manual text (~166,000 tokens: Progoti, the Dabi passages
  Progoti does not repeat, Livestock Grow, each labelled `[manual §clause]`),
  and the question, to Gemini Flash on the FREE tier
  (`engine.models()`). Free tier on the app's project (AI Studio,
  2026-12-10): each full Flash model (3.8, 3.6, 3) 5 requests and 250,000
  tokens a minute, **20 requests a day**; each Flash Lite 15, 250,000, 500 a
  day. The engine tries the full Flash models newest first (~60 questions a
  day), then the Groq path. Lite only with `BFA_ENGINE_ALLOW_LITE=1` -- the
  RAG project measured a Lite model denying it had context
  (`generate.LITE_MARKERS`); measure it before turning it on.
  `BFA_ENGINE_MODELS` names the models outright. Never `gemini-2.5-flash`
  or `gemini-3-flash-preview` (`engine.EXCLUDED`: they leaked forbidden
  figures).
  **Size (measured 2026-12-10).** The whole manual is 124,096 Gemini
  tokens (3.455 characters per token). The free tier's limit is
  `GenerateContentInputTokensPerModelPerMinute-FreeTier`, 250,000, and
  `engine.py --probe` showed it counts recent requests over a window
  longer than 60 seconds: 90k then 124k a minute apart was refused. So
  `TOKEN_BUDGET` is 100,000 (`BFA_ENGINE_TOKEN_BUDGET`): the best
  word-matched whole sections, ~80% of the manual, two questions per
  window per model. `python engine.py --count` shows the sizes (free);
  `python engine.py --probe --model X` finds a model's ceiling (costs up
  to 5 requests). A 503 "high demand" is Google's servers, not a quota. The registry, clean-up and programme label run around it as in
  the RAG app; the page lists the passages it cites.
  Free tier means Google may use what is sent: every question sends the
  manual. Accepted by the project owner; no paid tier is to be used.
- **groq -- section picking** (`wrapper.py`, below). Groq's free tier
  allows 8,000 tokens a minute, so the whole manual cannot go to Groq. Used
  when `BFA_ENGINE=groq`, and as the fallback whenever the Gemini engine
  refuses, times out or has no key.

`python wrapper_eval.py --gold --engine` measures the Gemini engine;
without `--engine`, the Groq path.

## How an Ask answer is found

`app.ask` -> forbidden-figure check -> reviewed FAQ match -> answer cache ->
**wrapper** -> post-filter -> clean-up -> cache put. Only the wrapper step is
new; everything before and after it is the retrieval version's, unchanged.

1. **Step A, route** (`wrapper.plan`).
   - **Word-match shortlist** (`wrapper.shortlist`): Python ranks every
     section by the words it shares with the question (BM25 over the whole
     section text; no embeddings, no vector index) and keeps the best 8.
     On the gold set the right section is in those 8 for 24 of 24.
   - The small model (`wrapper.ROUTER_MODEL`, default `openai/gpt-oss-20b`,
     low reasoning effort, its own daily bucket) sees those 8 -- id, heading,
     and the 700 characters of each that best match the question -- and names
     up to 3. If it names none, the two best word matches are read anyway.
   - A question the word match cannot read (English with no Banglish words
     the table maps) uses the table of contents `deploy/toc.json` instead.
   - WHY: with the table of contents alone, the first full gold run
     (2026-12-10) put the right section first for 3 of 24 and 20 of 30
     answerable questions came back "not found" -- headings often do not
     name what is under them.
2. **Step B, extract** (`wrapper.answer_one`). `app.MODEL` reads the chosen
   sections WHOLE (the top-ranked first, while they fit the minute budget) and
   returns `{"found", "answer", "quotes": [{"section", "text"}]}`. Its prompt
   is `generate.SYSTEM_PROMPT` rules 1-14 with the CITATIONS line replaced
   (built from it, not copied -- a test checks every rule is still there).
   If it says "not found", it reads the next 2 word matches once (the second
   look) before giving the not-found message. Rule 17 (added after G-211): a
   figure for a neighbouring role, level, unit or period is not the answer.
3. **Checked in code** (`wrapper.check`): every quote must be in its section
   word for word (after `bnnorm.canon`, whitespace collapsed) and every
   number in the answer must be in a quote. A failure is retried once with
   the error. If it still fails but at least one quote is the manual's own
   words, the answer is SHOWN with a "check this in the manual" note
   (`verify=unverified`); otherwise the not-found message. Priority since
   2026-12-10: answer nearly every question, flag doubt rather than hide.
4. The registry rules, the programme label and `answer_clean` run exactly as
   in `generate.answer_one`. The page lists the quoted passages under the
   answer, each with its manual, clause and heading.

The reviewed-FAQ match still needs ONE Gemini embedding of the question
(`faqindex.py`, against `out/faq_match/`). The manual itself is embedded
nowhere. If the embedder is down, the FAQ match is skipped and the question is
answered anyway.

## The sections file

`python build_sections.py` (offline, no key) builds `deploy/sections.json` and
`deploy/toc.json` from `deploy/data/processed/chunks_*_final.jsonl`. Rerun it
whenever the chunk files change; `python build_sections.py --check` and
`tests/test_wrapper.py` fail if it is stale.

- Sections are depth-2 headings; one over 8,000 characters is split at depth 3,
  then between chunks. A table is one chunk, so it is never split.
- Dabi and Progoti share most text: 103 of Progoti's 107 sections have a Dabi
  twin. Both are kept (`twin` on each); the table of contents lists the pair on
  one line (`dabi:1.2 = progoti:1.2`), which is what makes it fit.
- Livestock Grow keeps `extraction_confidence: unverified`.

## The budget (free tier only, no paid plans)

Groq free tier, measured in `generate.py`: **8,000 tokens a minute** and
**200,000 tokens a day, per model**. Bengali is about 2.58 characters per token
(`generate.CHARS_PER_TOKEN`).

- **Never put a whole manual in one prompt.** Each manual is 330,000-360,000
  characters, about 130,000 tokens: far past the 8,000-a-minute limit.
- Step A with the shortlist: ~2,300 billed tokens (estimate ~3,300 with the
  1,000-token reserve). With the table of contents instead: ~6,200 billed
  (measured, 39 gold questions) -- Bengali headings cost more per character
  than the 2.58 average.
- Step B: capped by `wrapper.PROMPT_CHARS` (prompt) plus
  `EXTRACT_MAX_TOKENS` 2,500 (reply) so a call stays under 8,000. A retry or
  a second look adds a whole call. Measured: 3,730 mean with the table of
  contents router; 9,934 mean (35,740 max) with the shortlist, 4 sections,
  a 1,500 cap and a 3-section second look -- ~20 answers a day on the
  120b model. Fix 5 cut sections to 3, the second look to 2 and raised the
  cap to avoid length retries; measure again.
- These are estimates from the character ratio. `python wrapper_eval.py`
  reports the billed figures; trust those.
- If it costs too much, try in this order: a shorter table of contents,
  at most 2 sections, a smaller router model. The Gemini fallback stays OFF
  unless `BFA_GEMINI_FALLBACK=1`.

## Measuring

`python wrapper_eval.py --gold` (needs `GROQ_API_KEY`) runs the gold set and
prints: right section picked at top 1 and top 3 (RAG: 6/23 and 12/23), answers
correct, not-found when it should answer, false answers, tokens and seconds
per answer. `--sweep N --langs bn,en,banglish` adds the answer sweep;
`--dry` checks the plumbing with no call. A full sweep is ~660 questions,
far more than one day's free budget: run it in slices.

## Rules carried over (non-negotiable)

- **Keys.** Never read, print or echo `.env` or `.streamlit/secrets.toml`. Keys
  go in `.env` locally and in Streamlit Secrets when deployed; the person types
  them. Keep the `.claude/settings.json` deny rules.
- **The gate, before every commit:** `python -m pytest tests`,
  `python conventions_check.py`, `python secret_scan.py`, and the
  forbidden-figures check on the sweep answers (`answer_audit.py`).
- **The UI looks identical to the retrieval version.** Compare screenshots:
  3 pages x phone and desktop x light and dark x Bangla and English.
- British English, the Bangla spelling rules (CONVENTIONS.md) and the BRAC tone
  stay the same. No product or programme literal outside `productmatch.py`.
- Deploy only when asked, as a **separate** Streamlit app.

## UI changes made here (2026-12-09)

- The page style is two blocks: `ui_theme.static_style()` (never changes) and
  `ui_theme.theme_style()` (the theme's roles). The theme button is a
  fragment (`app.theme_switch`), so a theme click no longer reruns the page.
- The language switch reads BN / EN on the English page and বং / ইং on the
  Bangla one; it is a `keep_choice` widget (`lang`, widget `lang_w`).
- The FAQ band names the programme when the Dabi or Progoti pill is on.
- Clause excerpts (FAQ links, the manual panel) are read from the sections
  file, not the index metadata.


## Ported from the RAG app (2026-12-19)

The RAG repo moved on after a63ed69; these commits are now in the wrapper:
- f02347d (theme split, BN/EN, FAQ programme heading) was already here;
  its `tests/test_style_split.py` was added.
- a59a40c, a378937: the FAQ heading and list heading name the pill that is
  on (topics and Forms too, singular "The one question..."), topic
  subheadings under All / Dabi / Progoti. `tests/test_faq_band_line.py`.
- 1dfbd14, fc19067: F-48's travelling bill form is an editable Word file
  (`assets/forms/travelling_bill.docx`, the PDF gone), F-48's row taken
  from RAG with its approval ("Pilot review", 2026-12-10).
- 7579ede: the BRAC logo / app name opens the Ask page
  (`tests/test_logo_home.py`).
  Since 2026-12-20 (`app.go_home`) it also clears the question, so from an
  answer it shows the welcome card (hero) again; cached answers are kept.
The CDO rename (2026-12-18) changed the English of F-27, F-33, F-37, F-38,
F-39 and F-41; the owner re-approved their English the same day
("Pilot review"), so all 48 show in both languages.

## The repo (2026-12-19)

github.com/Sadman-Rahman25/bengali-faq-wrapper. Created private; made
PUBLIC the same day at the owner's request, like the RAG repo (which already
ships the same manual chunks in deploy/). The deploy bundle carries the
manual text, so it is readable by anyone. `.env`,
`.streamlit/secrets.toml` and `out/` are ignored; the deploy bundle's FAQ
vectors (`deploy/out/faq_match/*.npz`) are tracked, other `*.npz` are not.