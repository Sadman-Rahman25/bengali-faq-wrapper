# BRAC product & policy registry — for the chatbot

Joined at query time to the manual text. The manual says what a product
IS; this registry says whether it is CURRENT. Never edit the manual
chunks from this.

All files: UTF-8 without BOM, Bengali NFC-normalised, header in row 1.
Read with `encoding="utf-8"` — no BOM handling needed.

## Files

| file | rows | key | what it holds |
|---|---|---|---|
| products.csv | 30 | product_id | status, availability, all three names and any aliases, the availability sentence, any status note |
| insurers.csv | 5 | insurer_id | whether each still carries BRAC policies, and what it covers |
| rule_updates.csv | 26 | rule_id | manual rules checked by the field team |
| term_updates.csv | 4 | old_term | job titles, system names and words that changed (ভুক্তভোগী → সারভাইভার, BRAND.md 10.1) |
| not_available.csv | 10 | item | what the bot must say it does not know |
| not_products.csv | 1 | name_bn | names the manual uses for something that is not a product |

`not_products.csv` exists because a question naming an unknown product is
refused only when its name word appears in neither manual. গুড কাস্টমার ঋণ
is printed in the manual -- as a §9.2.2 report -- so the text alone cannot
tell it from a real loan type like রিপিট ঋণ. A row here makes "গুড কাস্টমার
লোন" a refused product name; a question about the report itself is not
refused. Add a row when officers ask for a "product" whose name the manual
uses for something else.

## Values

- `status`: active · suspended (not offered now, may come back) · pilot
- `availability`: all_branches · limited_branches · demand_basis · situation_based · unspecified
- `verdict`: still_valid · changed · retired · not_confirmed
- `manual`: dabi · progoti · both. In rule_updates.csv and not_available.csv
  it scopes the row: a row scoped to progoti never changes an answer built
  from the Dabi manual.
- `topic_terms` (rule_updates, not_available): semicolon-separated words a
  question about THIS row would contain. A row applies only when the question
  contains one, so a retrieved clause alone never triggers it.
  - Each word matches as a whole Bengali word, with or without a case or
    plural ending: `প্রিমিয়াম` matches প্রিমিয়ামের, but `মুনাফা` does not
    match inside মুনাফাভিত্তিক.
  - `product:<key>` matches a product by its key in `productmatch.NAMED`
    (e.g. `product:money_plant_savings`), with every spelling productmatch
    knows. Use it when officers ask by the product's name. Do not give two
    rows on the same clause the same product key: the topic words are then
    the only thing that tells them apart (rules 23 and 24).
  - An unknown key stops the registry loading, by design.
  - `a+b|c` needs several words together: a, and b or c. A row with no
    clause also fires on such a term when the question names no product —
    row 8 answers "when did they stop?" that way.
- `lists` (not_available): a products.csv status, e.g. `suspended`. When the
  row fires on a general question, the reply ends with the products that have
  that status now, read from products.csv.

## Names

Every product has three names, and all three should match a question:

- `name_bn` — Bengali, used in answers
- `name_en` — official English, or the Banglish name where none exists
- `name_banglish` — romanised Bengali, so a question typed in Banglish matches

plus, where the manuals spell the name another way:

- `aliases` — other spellings, `;`-separated: ঋণ for লোন (মাইগ্রেশন ঋণ),
  a different letter (রি-শিডিউল লোন, মানিপ্ল্যান্ট), the manual's own short
  name (লাইভস্টক গ্রো). Matched like the three names, never shown. Add only
  spellings the manuals or officers' stored questions actually use;
  `tests/test_registry_name_variants.py` checks that each one does.

Spaces, hyphens and `+` between the parts of a name never need an alias:
রি-ফাইন্যান্স, রিফাইন্যান্স and রি ফাইন্যান্স all match the same name.

and, where `name_en` is Banglish, one more:

- `name_en_gloss` — plain English in brackets after the name on its first
  mention, e.g. "Dugdhojato Gavir Bima (dairy cow insurance)". Blank when
  `name_en` is real English, and blank for a brand name: the only gloss a
  brand could take is a description of the product (decided in the final
  English review, 2026-10-26). A gloss is not a name: it is not matched
  against questions ("general savings" is not the product's name), and
  English text should use these words, not new ones. `faq_check.py` holds
  the FAQ's English to it.

## How the chatbot uses it

1. A product is named in the question → look up `products.csv` and say
   its status line FIRST, in the reply's language: `status_line_bn`, or
   `status_line_en` (its English, 2026-11-26) when the reply is English --
   only once `status_line_en_reviewed_by` names who reviewed it (with
   `status_line_en_review_date`); until then the Bengali line is shown. If `status` is suspended, say that before
   giving any terms. If the row has a status note (`status_note_bn`,
   `status_note_en`), say it next, in the reply's language: the model's
   answer decides when there is one (a Banglish question answered in
   Bengali gets the Bengali), otherwise a question in Bengali script gets
   the Bengali. It is shown on every answer that names the product, a
   "the manual does not say" reply included.
2. A retrieved chunk's clause appears in `rule_updates.csv` with verdict
   changed, retired or not_confirmed → do not quote the manual's version
   as current. Say `current_rule_bn` and cite the clause as the outdated
   source.
3. An answer contains an `old_term` → use `new_term`, but keep citing the
   manual clause as written.
4. The question matches a `not_available.csv` topic → say `bot_says_bn`.
   Never fall back to the manual's old figure.

## Before loading

`product_id` values were assigned here. Reconcile them against the keys
in `products_catalogue.csv` and report any that do not match, rather than
creating new rows.
