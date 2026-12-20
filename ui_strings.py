"""ui_strings.py -- every interface string, in English and in Bengali.

ONE TABLE. app.py and quiz_app.py hold no interface text of their own: a
tab name, a button, a card state, an empty state, the footer note and every
error lead-in come from here through t(). A string typed anywhere else is a
string the language switch cannot reach, and it shows up as one English
sentence on an otherwise Bengali page.

WHAT IS NOT IN HERE, deliberately:
  - ANSWERS. They come from the model, in the language of the question,
    with roles, products and clause numbers in Bengali either way. That rule
    lives in generate.py and the switch does not touch it.
  - DATA. Manual titles, clause numbers, product names, chunk ids, model
    names and file paths are values read from the manifest, the registry or
    the configuration. They are shown as they are in both languages.
  - UPSTREAM ERROR TEXT. A provider error or a token-budget refusal arrives
    from generate.py as an English sentence. The lead-in around it is
    translated; the sentence itself is shown as received, because rewording
    a diagnostic is how it stops matching the log it came from.

PRODUCT NAMES ARE NOT TYPED HERE (Convention 2). Where a string names a
programme, it carries {dabi} / {progoti} and the caller fills them from
productmatch.PROGRAMME_NAMES -- see programme_names().

BENGALI. Spelling follows the Prothom Alo style the brand guide names
(BRAND.md 10.2 -- not on this machine when this was written; see journal
4m). Numbers in Bengali text are Bengali numerals: t() converts every int
or float it is given, and num() converts a number that has already been
formatted as a string. Identifiers that merely contain digits -- a model
name, a chunk id -- are passed as strings and are never converted.
"""

LANGS = ("en", "bn")
DEFAULT_LANG = "en"

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

STRINGS = {
    # ---------------------------------------------------------- page frame
    "page_title": {
        "en": "BRAC Field Assistant",
        "bn": "ব্র্যাক ফিল্ড অ্যাসিস্ট্যান্ট"},
    "logo_alt": {"en": "BRAC", "bn": "ব্র্যাক"},
    # The app's name, beside the logo with its clear space (Direction B).
    "title": {
        "en": "Field Assistant",
        "bn": "ফিল্ড অ্যাসিস্ট্যান্ট"},
    "subtitle": {
        "en": "Dabi and Progoti operations manuals",
        "bn": "{dabi} ও {progoti} অপারেশন ম্যানুয়াল"},

    # ------------------------------------------------------------ switches
    "lang_label": {"en": "Language", "bn": "ভাষা"},
    # SHORT, IN THE PAGE'S OWN LANGUAGE (2026-12-09, asked for): BN / EN
    # on the English page, বং / ইং on the Bangla one. The labels now differ
    # by language, so the switch holds its choice by key (app.keep_choice),
    # not by label.
    "lang_en": {"en": "EN", "bn": "ইং"},
    "lang_bn": {"en": "BN", "bn": "বং"},
    "theme_to_dark": {"en": "Switch to dark theme", "bn": "ডার্ক থিমে যান"},
    "theme_to_light": {"en": "Switch to light theme",
                       "bn": "লাইট থিমে যান"},

    # ---------------------------------------------- Direction B (2026-11-24)
    # The redesign's own words, in one block. Programme names are filled
    # from productmatch in Bangla (Convention 2); "Dabi" and "Progoti" are
    # the English names the interface already uses.
    "prog_dabi": {"en": "Dabi", "bn": "{dabi}"},
    "prog_progoti": {"en": "Progoti", "bn": "{progoti}"},
    "hero_title": {"en": "Ask the manual.",
                   "bn": "ম্যানুয়ালকে জিজ্ঞাসা করুন।"},
    "hero_sub": {
        "en": ("Rules, limits and products from the Dabi and Progoti "
               "manuals, answered with the clause they come from."),
        "bn": ("{dabi} ও {progoti} অপারেশন ম্যানুয়াল থেকে উত্তর, প্রতিটির "
               "সাথে তার ধারা।")},
    "samples_label": {"en": "Or try a sample question",
                      "bn": "অথবা একটি নমুনা প্রশ্ন বেছে নিন"},
    "samples_more": {"en": "Show all {n}", "bn": "সব {n}টি দেখুন"},
    "samples_fewer": {"en": "Show fewer", "bn": "কম দেখুন"},
    "checked_head": {"en": "Already checked", "bn": "ইতিমধ্যে যাচাই করা"},
    "checked_sub": {
        "en": "Answers a person has checked against the manuals.",
        "bn": "এই উত্তরগুলো একজন মানুষ ম্যানুয়ালের সাথে মিলিয়ে দেখেছেন।"},
    "checked_open": {"en": "Read the answer", "bn": "উত্তর পড়ুন"},
    "checked_all": {"en": "See all {n} in the FAQ",
                    "bn": "প্রশ্নোত্তরে সব {n}টি দেখুন"},
    "you_asked": {"en": "You asked:", "bn": "আপনার প্রশ্ন:"},
    # THE THREE KINDS OF ANSWER, as the status pill names them.
    "answer_checked": {"en": "Checked answer", "bn": "যাচাই করা উত্তর"},
    "answer_manual": {
        "en": "Written from the manual, not reviewed yet",
        "bn": "ম্যানুয়াল থেকে লেখা, এখনো যাচাই হয়নি"},
    "answer_products": {"en": "From the product list",
                        "bn": "পণ্য তালিকা থেকে"},
    "followup_label": {"en": "Ask another question",
                       "bn": "আরেকটি প্রশ্ন করুন"},
    "fb_question": {"en": "Did this help?",
                    "bn": "উত্তরটি কি কাজে লেগেছে?"},
    "fb_yes": {"en": "Yes", "bn": "হ্যাঁ"},
    "fb_report": {"en": "Report a problem", "bn": "সমস্যা জানান"},
    "fb_form_help": {"en": "Opens a short form in a new tab.",
                     "bn": "নতুন ট্যাবে একটি ছোট ফর্ম খুলবে।"},
    "fb_thanks_yes": {"en": "Thank you. Your answer was noted.",
                      "bn": "ধন্যবাদ। আপনার মতামত লিখে রাখা হয়েছে।"},
    "fb_thanks_problem": {
        "en": "Thank you. The problem was noted with this answer.",
        "bn": "ধন্যবাদ। সমস্যাটি এই উত্তরের সাথে লিখে রাখা হয়েছে।"},
    "manual_head": {"en": "In the manual", "bn": "ম্যানুয়ালে"},
    "clause_open": {"en": "Open the whole clause",
                    "bn": "পুরো ধারাটি দেখুন"},
    "clause_missing": {"en": "The text of this clause is not available here.",
                       "bn": "এই ধারার লেখা এখানে নেই।"},
    "clause_none": {"en": "This answer cites no clause.",
                    "bn": "এই উত্তরে কোনো ধারার উল্লেখ নেই।"},
    "clause_products": {
        "en": ("This answer comes from the product list, not from a clause "
               "of the manual."),
        "bn": "এই উত্তর পণ্য তালিকা থেকে, ম্যানুয়ালের কোনো ধারা থেকে নয়।"},
    "clause_unavailable": {
        "en": "No clause to show for this question.",
        "bn": "এই প্রশ্নের জন্য দেখানোর মতো কোনো ধারা নেই।"},
    "related_head": {"en": "A related checked answer",
                     "bn": "সম্পর্কিত যাচাই করা উত্তর"},
    "filter_label": {"en": "Show", "bn": "দেখান"},
    "filter_all": {"en": "All", "bn": "সব"},
    # The pill names the language it opens, in that language's own words
    # (as the language switch does): the other language is always the
    # other one of the interface's two.
    "faq_other_lang": {"en": "বাংলায় পড়ুন", "bn": "Read in English"},
    "faq_more_head": {"en": "Not in the list?", "bn": "তালিকায় নেই?"},
    "faq_more_body": {
        "en": "Ask the manual. The answer comes with the clause it is drawn from.",
        "bn": "ম্যানুয়ালকে জিজ্ঞাসা করুন। উত্তরের সাথে থাকবে যে ধারা থেকে নেওয়া।"},
    "faq_more_button": {"en": "Ask a question", "bn": "প্রশ্ন করুন"},
    "quiz_q_of": {"en": "Question {i} of {n}", "bn": "প্রশ্ন {i}, মোট {n}টি"},
    "quiz_your_answer": {"en": "Your answer", "bn": "আপনার উত্তর"},
    "quiz_right_answer": {"en": "Right answer", "bn": "সঠিক উত্তর"},
    # ------------------------------------- the locked design (2026-11-25)
    "q_label_main": {"en": "Your question", "bn": "আপনার প্রশ্ন,"},
    "q_label_rest": {"en": "in Bangla, English or Banglish",
                     "bn": "বাংলা, ইংরেজি বা বাংলিশে"},
    "example_tag": {"en": "Example in Banglish", "bn": "বাংলিশে উদাহরণ"},
    # beside "You asked": the question back in the emptied box
    "edit_question": {"en": "Edit question", "bn": "প্রশ্নটি বদলান"},
    # the typed example's language (ui_deco.typing_examples)
    "example_tag_bangla": {"en": "Example in Bangla", "bn": "বাংলায় উদাহরণ"},
    "example_tag_english": {"en": "Example in English",
                            "bn": "ইংরেজিতে উদাহরণ"},
    "tiles_head": {"en": "What you can do here", "bn": "এখানে যা করতে পারেন"},
    "tile_clause_head": {"en": "Every answer shows its clause",
                         "bn": "প্রতিটি উত্তরের সঙ্গে ধারা"},
    "tile_clause_body": {
        "en": ("Open the manual text behind any answer and check it "
               "yourself before acting."),
        "bn": ("যে লেখা থেকে উত্তর এসেছে, খুলে নিজে মিলিয়ে নিন, তারপর "
               "কাজ করুন।")},
    "tile_answer": {"en": "Answer", "bn": "উত্তর"},
    "tile_from": {"en": "From {prog} § {clause}", "bn": "{prog} § {clause} থেকে"},
    "tile_quiz_head": {"en": "Practise with a quick quiz",
                       "bn": "ছোট কুইজে অনুশীলন করুন"},
    "tile_quiz_body": {
        "en": "{n} questions a round, each answer checked against the manual.",
        "bn": ("প্রতি রাউন্ডে {n}টি প্রশ্ন, প্রতিটি উত্তর ম্যানুয়ালের সঙ্গে "
               "মিলিয়ে দেখা।")},
    "tile_quiz_link": {"en": "Start a round", "bn": "রাউন্ড শুরু করুন"},
    "tile_topic_head": {"en": "Browse by topic", "bn": "বিষয় ধরে দেখুন"},
    "tile_topic_body": {"en": "Open the checked answers for one topic.",
                        "bn": "একটি বিষয়ের যাচাই করা উত্তরগুলো খুলুন।"},
    "tile_talk_head": {"en": "Ask the way you talk",
                       "bn": "যেভাবে কথা বলেন, সেভাবেই জিজ্ঞাসা করুন"},
    "talk_bangla": {"en": "Bangla", "bn": "বাংলা"},
    "talk_english": {"en": "English", "bn": "ইংরেজি"},
    "talk_banglish": {"en": "Banglish", "bn": "বাংলিশ"},
    # The three examples are questions as officers type them: content, the
    # same in both interface languages.
    "talk_ex_bangla": {"en": "{progoti} লোনের সার্ভিস চার্জ কত?",
                       "bn": "{progoti} লোনের সার্ভিস চার্জ কত?"},
    "talk_ex_english": {"en": "Who approves a loan above the branch limit?",
                        "bn": "Who approves a loan above the branch limit?"},
    "talk_ex_banglish": {"en": "sadhin loan ki ekhon deya jabe?",
                         "bn": "sadhin loan ki ekhon deya jabe?"},
    "checked_form": {"en": "Forms", "bn": "ফর্ম"},
    "checked_pdf": {"en": "PDF form", "bn": "PDF ফর্ম"},
    "filter_forms": {"en": "Forms", "bn": "ফর্ম"},
    "topic_ceiling": {"en": "Loan ceiling", "bn": "ঋণসীমা"},
    "topic_charge": {"en": "Service charge", "bn": "সার্ভিস চার্জ"},
    "faq_showing": {"en": "{n} of the {total} checked answers",
                    "bn": "{total}টির মধ্যে {n}টি যাচাই করা উত্তর"},
    "faq_showing_all": {"en": "All {total} checked answers",
                        "bn": "সব {total}টি যাচাই করা উত্তর"},
    "faq_followup": {"en": "Ask a follow-up", "bn": "আরও জিজ্ঞাসা করুন"},
    "quiz_hero_title": {"en": "Test yourself.", "bn": "নিজেকে যাচাই করুন।"},
    "quiz_hero_sub": {
        "en": ("{n} questions a round from the Dabi and Progoti manuals. "
               "Every answer shows the clause it comes from."),
        "bn": ("প্রতি রাউন্ডে {dabi} ও {progoti} ম্যানুয়াল থেকে {n}টি প্রশ্ন। "
               "প্রতিটি উত্তরের সঙ্গে থাকে সেই ধারা।")},
    "quiz_right_so_far": {"en": "right so far", "bn": "এখন পর্যন্ত সঠিক"},
    "quiz_photo_alt": {"en": "A woman rowing a boat on a river",
                       "bn": "নদীতে নৌকা বাইছেন একজন নারী"},
    "quiz_how_head": {"en": "How a round works", "bn": "রাউন্ড যেভাবে চলে"},
    "quiz_how_1": {"en": "Pick one of four answers.",
                   "bn": "চারটি উত্তরের একটি বেছে নিন।"},
    "quiz_how_2": {"en": "Read the clause it comes from.",
                   "bn": "উত্তরটি কোন ধারা থেকে, পড়ে নিন।"},
    "quiz_how_3": {"en": "After {n}, see your score.",
                   "bn": "{n}টি শেষে আপনার স্কোর দেখুন।"},
    "quiz_pick_hint": {
        "en": "Pick an answer. The clause it comes from opens straight after.",
        "bn": "একটি উত্তর বেছে নিন। সঙ্গে সঙ্গে ধারাটি খুলে যাবে।"},
    "quiz_read_clause": {"en": "Read {prog} §{clause}",
                         "bn": "{prog} §{clause} পড়ুন"},
    "quiz_got_it": {"en": "Right. It's {x}.", "bn": "ঠিক। উত্তর {x}।"},
    "quiz_not_this_time": {"en": "Not this time. It's {x}.",
                           "bn": "এবার হয়নি। সঠিক উত্তর {x}।"},
    "quiz_next": {"en": "Next question", "bn": "পরের প্রশ্ন"},
    "quiz_finish": {"en": "See your score", "bn": "ফলাফল দেখুন"},
    "quiz_round_over": {"en": "Round finished", "bn": "রাউন্ড শেষ"},
    "quiz_done": {"en": "{score} of {n} right.",
                  "bn": "{n}টির মধ্যে {score}টি সঠিক।"},
    "quiz_so_far": {"en": "{score}/{n} right so far",
                    "bn": "এ পর্যন্ত {n}টির মধ্যে {score}টি সঠিক"},
    "quiz_side_head": {"en": "This round", "bn": "এই রাউন্ড"},
    "quiz_mark_right": {"en": "Question {i}: right", "bn": "প্রশ্ন {i}: সঠিক"},
    "quiz_mark_wrong": {"en": "Question {i}: wrong", "bn": "প্রশ্ন {i}: ভুল"},
    "quiz_mark_now": {"en": "Question {i}: now", "bn": "প্রশ্ন {i}: এখন"},
    "quiz_mark_todo": {"en": "Question {i}: to do", "bn": "প্রশ্ন {i}: বাকি"},
    "quiz_legend_right": {"en": "Right", "bn": "সঠিক"},
    "quiz_legend_wrong": {"en": "Wrong", "bn": "ভুল"},
    "quiz_legend_now": {"en": "Now", "bn": "এখন"},
    "quiz_legend_todo": {"en": "Still to do", "bn": "বাকি"},
    "quiz_new_round": {"en": "Start a new round",
                       "bn": "নতুন রাউন্ড শুরু করুন"},

    # ---------------------------------------------------------- stat cards
    "stat_chunks": {"en": "indexed chunks", "bn": "সূচিভুক্ত অংশ"},
    "stat_manuals": {"en": "manuals", "bn": "ম্যানুয়াল"},
    "stat_violations": {
        "en": "forbidden-figure violations",
        "bn": "নিষিদ্ধ সংখ্যা ব্যবহারের ঘটনা"},
    "stat_citation": {"en": "citation accuracy", "bn": "সূত্র উল্লেখের নির্ভুলতা"},
    "stat_citation_note": {
        "en": "on achievable questions ({hit}/{scored})",
        "bn": "উত্তরযোগ্য প্রশ্নে ({hit}/{scored})"},

    # ---------------------------------------------------------------- tabs
    "tab_ask": {"en": "Ask", "bn": "জিজ্ঞাসা"},
    # No number in the label: it said 50, and the tab shows what a person
    # has approved, which is a different and moving count.
    "tab_faq": {"en": "FAQ", "bn": "প্রশ্নোত্তর"},
    "tab_quiz": {"en": "Test yourself", "bn": "নিজেকে যাচাই"},

    # -------------------------------------------------------- ask controls
    "mode_label": {
        "en": "How would you like to ask?",
        "bn": "কীভাবে প্রশ্ন করবেন?"},
    "mode_browse": {
        "en": "Sample questions",
        "bn": "নমুনা প্রশ্ন"},
    "mode_own": {"en": "Ask your own", "bn": "নিজের প্রশ্ন লিখুন"},
    "gold_select": {
        "en": "{n} sample questions",
        "bn": "{n}টি নমুনা প্রশ্ন"},
    "gold_placeholder": {
        "en": "Choose a question to put it in the box",
        "bn": "একটি প্রশ্ন বাছুন, সেটি নিচের ঘরে বসবে"},
    "gold_mark_no": {
        "en": "[no answer in the manual]",
        "bn": "[ম্যানুয়ালে উত্তর নেই]"},
    "gold_mark_partial": {
        "en": "[partly answerable]",
        "bn": "[আংশিক উত্তর আছে]"},
    # THE ACCEPTED LANGUAGES, the one place the interface lists them. All
    # three work: an English question too. "Bangla", not "Bengali", in the
    # English, as everywhere in the interface.
    "input_label": {
        "en": "Your question in Bangla, English or Banglish",
        "bn": "আপনার প্রশ্ন: বাংলা, ইংরেজি বা বাংলিশে"},
    # Banglish in both languages, and not Bengali: see render_ask().
    "input_placeholder": {
        "en": "progoti loner service charge koto?",
        "bn": "progoti loner service charge koto?"},
    "submit": {"en": "Ask", "bn": "জিজ্ঞাসা করুন"},
    "spinner": {"en": "Searching the manuals…", "bn": "ম্যানুয়ালে খোঁজা হচ্ছে…"},

    # ------------------------------------------------------- token budget
    "budget_head": {
        "en": "Token budget nearly spent.",
        "bn": "আজকের টোকেন-সীমা প্রায় শেষ।"},
    "budget_body": {
        "en": ("{used} of {limit} tokens used today on {model}. The limit "
               "is per model per day; a query that will not fit is refused "
               "before it is sent, not part-way through."),
        "bn": ("আজ {model} মডেলে {limit}টি টোকেনের মধ্যে {used}টি ব্যবহার "
               "হয়েছে। এই সীমা প্রতিটি মডেলের জন্য দৈনিক। যে প্রশ্ন সীমার "
               "মধ্যে ধরবে না, তা পাঠানোর আগেই ফিরিয়ে দেওয়া হয়, মাঝপথে নয়।")},

    # --------------------------------------------------------- answer card
    "answer_label": {"en": "Answer", "bn": "উত্তর"},
    "empty": {
        "en": ("Ask about a product, a clause or an approval limit. Answers "
               "are drawn from the Dabi and Progoti operations manuals only."),
        "bn": ("কোনো পণ্য, ধারা বা অনুমোদনের সীমা নিয়ে জানতে চান। উত্তর "
               "শুধু {dabi} ও {progoti} অপারেশন ম্যানুয়াল থেকে নেওয়া হয়।")},

    # THE FOURTH CARD STATE: the machine, not the index. See ask().
    "infra_head": {
        "en": ("No answer. The machine ran out of memory before the "
               "question could be searched."),
        "bn": ("উত্তর নেই। প্রশ্নটি খোঁজার আগেই কম্পিউটারের মেমরি "
               "ফুরিয়ে গেছে।")},
    # The officer's version of the memory card (DEV off): what to do, and who
    # to tell. The diagnosis below it is for whoever runs the machine.
    "infra_simple": {
        "en": ("Searching could not start on this computer just now. Close "
               "other programs, then reload the page. If it keeps happening, "
               "tell the person who looks after this system."),
        "bn": ("এই কম্পিউটারে এখন খোঁজা শুরু করা যায়নি। অন্য প্রোগ্রাম বন্ধ "
               "করে পাতাটি আবার খুলুন। বারবার এমন হলে যিনি এই ব্যবস্থাটি "
               "দেখাশোনা করেন, তাঁকে জানান।")},
    "infra_flag_head": {
        "en": "Nothing is wrong with the manuals or the index.",
        "bn": "ম্যানুয়াল বা সূচিতে কোনো সমস্যা নেই।"},
    "infra_flag_body": {
        "en": ("Loading the search model needs more memory than this machine "
               "can commit right now. Two things help, and on this machine "
               "the second is usually the one that works:<br>"
               "&nbsp;&nbsp;{one}. Close other applications and reload the "
               "page.<br>"
               "&nbsp;&nbsp;{two}. Raise the Windows page file, then restart."
               "<br>The limit here is the <b>commit ceiling</b>, not free "
               "RAM – at the last failure only {resident} GB was actually "
               "resident against a {ceiling} GB commit limit, so closing "
               "applications on its own may not free enough. The question was "
               "not sent to any model, and nothing was retrieved."),
        "bn": ("খোঁজার মডেলটি চালু করতে যতটা মেমরি লাগে, এই কম্পিউটার এখন "
               "ততটা দিতে পারছে না। দুটি উপায়ে কাজ হয়; এই কম্পিউটারে সাধারণত "
               "দ্বিতীয়টিতেই হয়:<br>"
               "&nbsp;&nbsp;{one}. অন্য অ্যাপ্লিকেশন বন্ধ করে পাতাটি আবার "
               "খুলুন।<br>"
               "&nbsp;&nbsp;{two}. উইন্ডোজের পেজ ফাইল বাড়িয়ে কম্পিউটার আবার "
               "চালু করুন।<br>এখানে সীমাটি খালি র‍্যামের নয়, <b>কমিট "
               "সীমার</b> – গতবার ব্যর্থ হওয়ার সময় {ceiling} জিবি কমিট "
               "সীমার বিপরীতে মাত্র {resident} জিবি আসলে ব্যবহৃত ছিল। তাই শুধু "
               "অ্যাপ্লিকেশন বন্ধ করলে যথেষ্ট জায়গা না-ও হতে পারে। প্রশ্নটি "
               "কোনো মডেলে পাঠানো হয়নি, কিছু খোঁজাও হয়নি।")},
    "infra_note_head": {
        "en": "Recorded as an infrastructure failure.",
        "bn": "পরিকাঠামোর ত্রুটি হিসেবে লেখা হয়েছে।"},
    "infra_note_body": {
        "en": ("The meta row for {id} carries {flag}, so this cannot be read "
               "later as a refusal – a refusal is a decision the system made, "
               "and this is not one."),
        "bn": ("{id}-এর মেটা সারিতে {flag} লেখা আছে, তাই পরে এটিকে উত্তর "
               "দিতে অস্বীকার বলে পড়া যাবে না। অস্বীকার হলো সিস্টেমের নেওয়া "
               "সিদ্ধান্ত; এটি তা নয়।")},

    # The officer's version of the error card (DEV off). The raw reason from
    # generate.py is a diagnostic and is shown only with the switch on.
    "error_simple": {
        "en": ("No answer. The answer service cannot be used just now. "
               "Please try again in a little while."),
        "bn": ("উত্তর নেই। এই মুহূর্তে উত্তর দেওয়ার সেবাটি ব্যবহার করা যাচ্ছে "
               "না। কিছুক্ষণ পর আবার চেষ্টা করুন।")},
    "error_head": {
        "en": "No answer. The provider was not called.",
        "bn": "উত্তর নেই। মডেল সেবায় প্রশ্ন পাঠানো হয়নি।"},
    "error_reason": {"en": "Reason.", "bn": "কারণ।"},
    # The post-filter's data is missing, so no answer is given at all
    # (app.ask, BUG-03). The reader cannot fix it; the person running the
    # app can.
    "filter_missing": {
        "en": ("No answer. The answer checks could not be loaded, so answers "
               "are switched off. Please tell the person who runs this app."),
        "bn": ("উত্তর নেই। উত্তর যাচাইয়ের তথ্য লোড করা যায়নি, তাই উত্তর "
               "দেওয়া বন্ধ আছে। অ্যাপটি যিনি পরিচালনা করেন তাঁকে জানান।")},
    # Shown with the reason exactly as generate.py gave it; see the docstring.
    "error_untranslated": {
        "en": "",
        "bn": "(নিচের বার্তাটি সিস্টেম থেকে যেমন এসেছে তেমনই, ইংরেজিতে।)"},

    # The floor and the post-filter. Formerly FLOOR_NOTE_BN / FILTER_NOTE_BN,
    # Bengali only; the Bengali is unchanged.
    "floor_note": {
        "en": ("Nothing in the manuals matches this question. Try again with "
               "the product name or the clause number."),
        "bn": ("ম্যানুয়ালে এই প্রশ্নের সাথে মেলে এমন কিছু পাওয়া যায়নি। "
               "পণ্যের নাম বা ধারা নম্বর লিখে আবার চেষ্টা করুন।")},
    "filter_note": {
        "en": ("A reliable answer to this question cannot be given, so no "
               "figure is shown."),
        "bn": ("এই প্রশ্নের নির্ভরযোগ্য উত্তর দেওয়া যাচ্ছে না, "
               "তাই কোনো সংখ্যা দেখানো হয়নি।")},
    # Shown when the hosted embedder cannot be reached or the day's quota is
    # spent. It says what the reader can do: "try again later" is
    # actionable; a 429 is not. Formerly EMBEDDER_DOWN_BN.
    # A PROVIDER'S RATE LIMIT (app.rate_limited) or the day's token budget.
    # Shown in both languages at once, never with the provider's text.
    # The model's limit, and the fallback's too (app.FALLBACK_MODELS): the
    # reviewed answers still match, so they still work (2026-11-29)
    "limit_reached": {
        "en": "Live answers are paused for now; checked FAQ answers still work.",
        "bn": ("লাইভ উত্তর আপাতত বন্ধ আছে; যাচাই করা উত্তরগুলো আগের মতোই "
               "পাওয়া যাবে।")},
    # The EMBEDDER's limit: matching a reviewed answer needs it too, so the
    # FAQ tab is where the checked answers are
    "limit_embedder": {
        "en": "Answers are paused for now. The checked answers are on the FAQ tab.",
        "bn": ("উত্তর আপাতত বন্ধ আছে। যাচাই করা উত্তরগুলো প্রশ্নোত্তর ট্যাবে "
               "পাওয়া যাবে।")},
    "embedder_down": {
        "en": ("The service cannot be used at the moment. Please try again "
               "in a little while."),
        "bn": ("এই মুহূর্তে সেবাটি ব্যবহার করা যাচ্ছে না। "
               "কিছুক্ষণ পর আবার চেষ্টা করুন।")},
    "abstain_head": {
        "en": "The clauses were read, and they do not give an answer.",
        "bn": "ধারাগুলো পড়া হয়েছে, কিন্তু সেখানে উত্তর নেই।"},
    "abstain_body": {
        # NEUTRAL: not every refused question asks for a figure (2026-11-24).
        "en": ("This is a refusal, not a blank. The clauses below were found "
               "and read, but they don't answer this question. Open them "
               "and judge for yourself."),
        "bn": ("এটি ইচ্ছাকৃতভাবে উত্তর না দেওয়া, ফাঁকা উত্তর নয়। নিচের "
               "ধারাগুলো খুঁজে এনে পড়া হয়েছে, কিন্তু সেগুলোতে এই প্রশ্নের "
               "উত্তর নেই। খুলে দেখে নিজে বিচার করুন।")},

    "filter_skip_head": {
        "en": "Post-filter not armed.",
        "bn": "পরবর্তী যাচাই চালু ছিল না।"},
    "filter_skip_off": {"en": "The post-filter is off", "bn": "পরবর্তী যাচাই বন্ধ"},
    "filter_skip_nogold": {
        "en": "The question is not in the gold file",
        "bn": "প্রশ্নটি যাচাই-সেটে নেই"},
    "filter_skip_body": {
        "en": ("{reason}. It holds per-question constraints and has none for "
               "this question, so it could not have fired. This is not a "
               "clean pass."),
        "bn": ("{reason}। এই যাচাই প্রতিটি প্রশ্নের জন্য আলাদা শর্ত দিয়ে চলে, "
               "আর এই প্রশ্নের জন্য কোনো শর্ত নেই, তাই এটি কাজ করার সুযোগই "
               "পায়নি। একে নির্ভুল ফল বলে ধরবেন না।")},

    "status_head": {"en": "Product status.", "bn": "পণ্যের অবস্থা।"},
    # The registry's own status values (data/registry/README.md), labelled.
    "status_active": {"en": "active", "bn": "চালু"},
    "status_suspended": {"en": "suspended", "bn": "স্থগিত"},
    "status_pilot": {"en": "pilot", "bn": "পাইলট"},
    "status_unknown": {
        "en": "unknown – not in the registry",
        "bn": "অজানা – নিবন্ধনে নেই"},
    "status_note": {
        "en": ("From the field team's product registry: {populated} of "
               "{total} products have a status. Status is read at question "
               "time, so a suspended product still shows its terms – the "
               "terms bind existing clients either way."),
        "bn": ("মাঠ দলের পণ্য নিবন্ধন থেকে: {total}টি পণ্যের মধ্যে "
               "{populated}টির অবস্থা লেখা আছে। অবস্থা প্রশ্ন করার সময় পড়া "
               "হয়, তাই স্থগিত পণ্যের শর্তও দেখা যায় – বর্তমান গ্রাহকদের "
               "জন্য সেই শর্ত যেভাবেই হোক প্রযোজ্য।")},

    "meta_line": {
        "en": ("Answered by {model} · provider {provider} · k={k} · top fused "
               "{top} · {prompt} prompt + {output} output tokens · meta row "
               "{id} in {path}"),
        "bn": ("উত্তর দিয়েছে {model} · সেবা {provider} · খোঁজা অংশ {k}টি · সর্বোচ্চ "
               "স্কোর {top} · {prompt} প্রম্পট + {output} আউটপুট টোকেন · "
               "{path}-এ মেটা সারি {id}")},
    "meta_no_model": {
        "en": "no model – the floor fired",
        "bn": "কোনো মডেল নয় – ন্যূনতম স্কোরে পৌঁছায়নি"},

    # ------------------------------------------------------ retrieved list
    "chunks_title": {"en": "Clauses found in the manuals",
                     "bn": "ম্যানুয়ালে খুঁজে পাওয়া ধারা"},
    "orphan_head": {
        "en": "Cited but not found.",
        "bn": "উল্লেখ আছে, কিন্তু খুঁজে পাওয়া যায়নি।"},
    "orphan_body": {
        "en": ("named in the answer, but none of the clauses found carries "
               "it. It may be a mistake, or it may be in a manual this search "
               "did not reach. Treat the answer as unsupported on that "
               "point."),
        "bn": ("উত্তরে নাম আছে, কিন্তু খুঁজে পাওয়া কোনো ধারায় এটি নেই। এটি "
               "ভুল হতে পারে, অথবা এমন ম্যানুয়ালে থাকতে পারে, যেখানে এই খোঁজ "
               "পৌঁছায়নি। এই বিষয়ে উত্তরটিকে সমর্থনহীন ধরুন।")},
    "chunks_none": {"en": "No clauses found yet.",
                    "bn": "এখনো কোনো ধারা খোঁজা হয়নি।"},
    "chunks_infra": {
        "en": "Nothing was searched – the search could not start on this computer.",
        "bn": "কিছু খোঁজা হয়নি – এই কম্পিউটারে খোঁজা শুরু করা যায়নি।"},
    "chunks_embedder": {
        "en": "Nothing was searched – the search service could not be reached.",
        "bn": "কিছু খোঁজা হয়নি – খোঁজার সেবায় পৌঁছানো যায়নি।"},
    "no_clause": {"en": "no clause number", "bn": "ধারা নম্বর নেই"},
    "cited": {"en": "CITED", "bn": "উল্লেখিত"},
    "fused": {"en": "fused {score}", "bn": "স্কোর {score}"},

    # ------------------------------------------------------------- the FAQ
    # THE FAQ PHOTOS' ALT TEXT. Each key is named in app.FAQ_PHOTOS beside
    # its file, never built from the file name. What is IN the photo, not
    # what it is meant to say: a screen-reader user should learn what a
    # sighted reader sees.
    "faq_photo_alt_textile": {
        "en": ("Two people lean across a long table in a textile workshop, "
               "smoothing a length of yellow fabric together. One of them is "
               "smiling."),
        "bn": ("একটি কাপড়ের কারখানায় লম্বা টেবিলের ওপর ঝুঁকে দুজন মানুষ "
               "একসাথে একটি হলুদ কাপড় সমান করছেন। তাঁদের একজন হাসছেন।")},
    "faq_photo_alt_poultry": {
        "en": ("Two people dressed in white work in a poultry shed among "
               "hundreds of white chickens. One pours from a red jug into a "
               "metal pail; the other stands behind, holding a white cloth."),
        "bn": ("একটি মুরগির খামারে শত শত সাদা মুরগির মাঝে সাদা পোশাকে দুজন "
               "মানুষ কাজ করছেন। একজন একটি লাল মগ থেকে ধাতব বালতিতে ঢালছেন; "
               "পেছনে অন্যজন একটি সাদা কাপড় হাতে দাঁড়িয়ে আছেন।")},
    "photo_credit": {"en": "Photo: BRAC", "bn": "ছবি: ব্র্যাক"},
    "faq_heading": {"en": "Checked answers.", "bn": "যাচাই করা উত্তর।"},
    "faq_search_label": {"en": "Search the questions",
                         "bn": "প্রশ্ন খুঁজুন"},
    "faq_search_placeholder": {"en": "Search, e.g. service charge",
                               "bn": "খুঁজুন, যেমন: সার্ভিস চার্জ"},
    "faq_no_match": {"en": "No question matches “{q}”.",
                     "bn": "“{q}” মেলে এমন কোনো প্রশ্ন নেই।"},
    # The count is READ from data/faq/answers.csv, never typed: it is the
    # number of answers a person has approved as they now stand.
    "faq_intro": {
        "en": ("The {n} questions field officers ask most, each checked "
               "against the Dabi and Progoti manuals."),
        "bn": ("{n}টি উত্তর, প্রতিটি একজন মানুষ অপারেশন ম্যানুয়ালের সাথে "
               "মিলিয়ে দেখেছেন।")},
    # Under a wrapper answer the checks could not fully confirm (a quote not
    # word for word in the manual, or a figure in no quote): shown rather
    # than hidden, with this note (2026-12-10).
    # Under every chat-engine answer (chat_engine.py, 2026-12-14): the model
    # answered from what it knows, without the manual.
    "answer_general": {
        "en": ("General answer from the AI model, not from the BRAC "
               "operation manual. Confirm exact figures and rules with your "
               "supervisor."),
        "bn": ("এটি এআই মডেলের সাধারণ উত্তর, ব্র্যাকের অপারেশন ম্যানুয়াল "
               "থেকে নয়। নির্দিষ্ট অঙ্ক ও নিয়ম আপনার ঊর্ধ্বতন কর্মকর্তার "
               "কাছ থেকে নিশ্চিত হয়ে নিন।")},
    # The chat engine's fixed texts (chat_engine.py). chat_unknown must read
    # as a refusal to gold_eval.is_abstention: "no information" / "তথ্য নেই".
    "chat_unknown": {
        "en": ("The AI model has no information on BRAC's exact rule or "
               "figure for this: it does not read the BRAC Microfinance "
               "operation manual. Ask your supervisor or check the operation "
               "manual."),
        "bn": ("এ বিষয়ে ব্র্যাকের নির্দিষ্ট নিয়ম বা অঙ্কের নির্ভরযোগ্য তথ্য "
               "নেই, কারণ এআই মডেলটি ব্র্যাক মাইক্রোফাইন্যান্সের অপারেশন "
               "ম্যানুয়াল পড়ে উত্তর দেয় না। আপনার ঊর্ধ্বতন কর্মকর্তার কাছে "
               "জেনে নিন বা অপারেশন ম্যানুয়াল দেখুন।")},
    "chat_off_topic": {
        "en": ("This assistant answers questions about BRAC Microfinance "
               "only. Please ask about BRAC's programmes, loans, savings, "
               "insurance or field work."),
        "bn": ("এই সহায়ক শুধু ব্র্যাক মাইক্রোফাইন্যান্স বিষয়ে প্রশ্নের উত্তর "
               "দেয়। ব্র্যাকের কর্মসূচি, ঋণ, সঞ্চয়, বিমা বা মাঠের কাজ নিয়ে "
               "প্রশ্ন করুন।")},
    "chat_manual_note": {
        "en": "From the BRAC Microfinance operation manual",
        "bn": "ব্র্যাক মাইক্রোফাইন্যান্সের অপারেশন ম্যানুয়াল থেকে"},
    "chat_dabi_plus_which": {
        "en": ("Dabi+ is the programme's name. It has several loans, each "
               "with its own amount and term. Which loan do you mean: "
               "{loans}?"),
        "bn": ("দাবি + হলো কর্মসূচির নাম। এর আওতায় কয়েকটি লোন আছে, প্রতিটির "
               "পরিমাণ ও মেয়াদ আলাদা। আপনি কোন লোনের কথা জানতে চান: "
               "{loans}?")},
    "chat_suspended": {"en": "suspended", "bn": "স্থগিত"},
    "chat_figures_removed": {
        "en": ("Figures were left out: the AI model does not have BRAC's "
               "official amounts, rates or periods."),
        "bn": ("অঙ্কগুলো বাদ দেওয়া হয়েছে: ব্র্যাকের অফিশিয়াল পরিমাণ, হার বা "
               "মেয়াদ এআই মডেলের কাছে নেই।")},
    "answer_unverified": {
        "en": ("Part of this answer could not be matched word for word "
               "with the manual. Check it in the manual before you act on "
               "it."),
        "bn": ("এই উত্তরের কিছু অংশ ম্যানুয়ালের সাথে হুবহু মেলানো যায়নি। "
               "কাজে লাগানোর আগে ম্যানুয়ালে মিলিয়ে নিন।")},
    "faq_intro_prog": {
        "en": ("The {n} questions about {prog}, each checked against the "
               "{prog} manual."),
        "bn": ("{prog} নিয়ে {n}টি উত্তর, প্রতিটি একজন মানুষ {prog} "
               "ম্যানুয়ালের সাথে মিলিয়ে দেখেছেন।")},
    # A topic pill (Loans ... Forms): the topic and its count (2026-12-10).
    # {topic} is the pill's own word, lower-cased in English.
    "faq_intro_topic": {
        "en": ("The {n} questions about {topic}, each checked against the "
               "Dabi and Progoti manuals."),
        "bn": ("{topic} নিয়ে {n}টি উত্তর, প্রতিটি একজন মানুষ অপারেশন "
               "ম্যানুয়ালের সাথে মিলিয়ে দেখেছেন।")},
    "faq_intro_topic_one": {
        "en": ("The one question about {topic}, checked against the Dabi "
               "and Progoti manuals."),
        "bn": ("{topic} নিয়ে {n}টি উত্তর, একজন মানুষ অপারেশন ম্যানুয়ালের "
               "সাথে মিলিয়ে দেখেছেন।")},
    # The heading over the list when the All pill is on (2026-12-10).
    "faq_list_all": {"en": "All questions", "bn": "সব প্রশ্ন"},
    # the FAQ list's heading while a search is on (app.faq_search)
    "faq_search_heading": {"en": "Questions with “{q}”",
                           "bn": "“{q}” আছে এমন প্রশ্ন"},
    "faq_empty": {"en": "No reviewed answers yet.",
                  "bn": "এখনো কোনো যাচাই করা উত্তর নেই।"},
    "faq_cat_loan": {"en": "Loans", "bn": "ঋণ"},
    "faq_cat_savings": {"en": "Savings", "bn": "সঞ্চয়"},
    "faq_cat_insurance": {"en": "Insurance", "bn": "বিমা"},
    "faq_cat_procedure": {"en": "Procedures", "bn": "প্রক্রিয়া"},
    "faq_cat_policy": {"en": "Policies", "bn": "নীতিমালা"},
    # Shown in English mode when an answer's English is not yet approved:
    # the page shows the reviewed Bengali instead, and says why, so an
    # English reader is not left wondering.
    "faq_en_pending": {
        "en": ("The English version of this answer is waiting for review, "
               "so the reviewed Bangla is shown."),
        "bn": ("এই উত্তরের ইংরেজি অনুবাদ পর্যালোচনার অপেক্ষায়, তাই যাচাই "
               "করা বাংলা উত্তর দেখানো হচ্ছে।")},
    # DOWNLOAD BUTTONS, keyed "faq_dl_<file stem>" by the attachment column,
    # so a second form needs a string here and a row there, nothing else.
    "faq_dl_travelling_bill": {
        "en": "Download the travelling bill form",
        "bn": "ট্রাভেলিং বিল ফর্ম ডাউনলোড করুন"},
    # A REVIEWED ANSWER ON THE ASK TAB (faqmatch.py): the question matched
    # an approved FAQ question, so the page shows that answer instead of
    # generating one. {q} is the FAQ question it answers, in the answer's
    # language, so the officer can see what was matched.
    "reviewed_note": {
        "en": ("Reviewed answer – checked against the operations manuals by "
               "a person. It is the FAQ answer to: “{q}”"),
        "bn": ("যাচাই করা উত্তর – একজন মানুষ অপারেশন ম্যানুয়ালের সাথে "
               "মিলিয়ে দেখেছেন। এটি প্রশ্নোত্তরের এই প্রশ্নের উত্তর: “{q}”")},
    "reviewed_open": {"en": "Open it in the FAQ",
                      "bn": "প্রশ্নোত্তরে দেখুন"},
    "reviewed_meta": {
        "en": ("No model call: approved FAQ {id}, similarity {score} "
               "(threshold {threshold}) · {rid} · logged to {path}"),
        "bn": ("মডেল ডাকা হয়নি: অনুমোদিত প্রশ্নোত্তর {id}, মিল {score} "
               "(সীমা {threshold}) · {rid} · লগ: {path}")},
    "chunks_faq": {
        "en": "Nothing was searched – this is a reviewed FAQ answer.",
        "bn": "কিছু খোঁজা হয়নি – এটি প্রশ্নোত্তরের যাচাই করা উত্তর।"},

    # ------------------------------------------------------------ the quiz
    "quiz_no_bank": {"en": "No bank", "bn": "প্রশ্নভান্ডার নেই"},
    # A PRODUCT'S STATUS PILL, by product_id: the short form of its status
    # note (products.csv status_note_*), beside its FAQ question and on a
    # Home card. Never the note itself.
    # Any other suspended product (registry status "suspended") without a
    # pill of its own.
    "status_pill_suspended": {"en": "Suspended", "bn": "স্থগিত"},
    "status_pill_shadhin_loan": {
        "en": "Suspended, being redesigned",
        "bn": "সাময়িকভাবে স্থগিত, নতুনভাবে সাজানো হচ্ছে"},
    # Under a question shown in Bangla in English mode: its English is not
    # reviewed yet (quiz_app.view), as faq_en_pending says for the FAQ.
    "quiz_en_pending": {"en": "English version not yet reviewed",
                        "bn": "ইংরেজি সংস্করণ এখনো যাচাই করা হয়নি"},
    "quiz_not_ready": {"en": "The quiz is not ready yet.",
                       "bn": "কুইজ এখনো তৈরি হয়নি।"},
    "quiz_no_bank_body": {
        "en": "Nothing at {path}. Run {cmd} first.",
        "bn": "{path}-এ কিছু নেই। আগে {cmd} চালান।"},
    # The bank is there but does not parse -- a slip in a hand edit.
    "quiz_bank_broken": {"en": "Quiz unavailable", "bn": "কুইজ এখন বন্ধ"},
    "quiz_bank_broken_body": {
        "en": "The quiz cannot be shown right now. Asking questions still works.",
        "bn": "কুইজটি এখন দেখানো যাচ্ছে না। প্রশ্ন করার অংশটি ঠিকমতো কাজ করছে।"},
    "quiz_bank_broken_body_dev": {
        "en": "{path} does not parse. Run {cmd} to see where.",
        "bn": "{path} পড়া যাচ্ছে না। কোথায় ভুল, দেখতে {cmd} চালান।"},
    # The bank is there but no question is currently reviewed by a person:
    # waiting, not missing, so nothing here says to rebuild anything.
    "quiz_awaiting_review": {"en": "Waiting for review",
                             "bn": "পর্যালোচনার অপেক্ষায়"},
    "quiz_awaiting_review_body": {
        "en": ("The questions are still being checked by a person. They "
               "will appear here once they have been reviewed."),
        "bn": ("প্রশ্নগুলো এখনো একজন মানুষ যাচাই করছেন। যাচাই শেষ হলে এখানে "
               "দেখা যাবে।")},
    "quiz_awaiting_review_body_dev": {
        "en": ("The bank holds {total} questions, but none has been reviewed "
               "by a person in its current form. A question appears here once "
               "someone has read it and marked it correct. Nothing needs "
               "rebuilding."),
        "bn": ("ভান্ডারে {total}টি প্রশ্ন আছে, কিন্তু বর্তমান রূপে কোনোটিই "
               "এখনো কেউ পর্যালোচনা করেননি। কেউ পড়ে সঠিক বলে চিহ্নিত করার "
               "পর প্রশ্নটি এখানে দেখা যাবে। নতুন করে কিছু তৈরি করার দরকার "
               "নেই।")},
    "quiz_intro": {
        "en": "{n} questions, chosen at random. Every answer comes from the manuals.",
        "bn": "এলোমেলোভাবে বাছাই করা {n}টি প্রশ্ন। প্রতিটি উত্তর ম্যানুয়াল থেকে নেওয়া।"},
    "quiz_intro_dev": {
        "en": ("{n} questions, drawn at random from {total} in the bank, with "
               "no more than {cap} sharing a correct answer. Answers come from "
               "the manuals; nothing is generated while you take this."),
        "bn": ("ভান্ডারের {total}টি প্রশ্ন থেকে এলোমেলোভাবে {n}টি নেওয়া "
               "হয়েছে; একই সঠিক উত্তর {cap}টির বেশি প্রশ্নে নেই। উত্তর "
               "ম্যানুয়াল থেকে নেওয়া; আপনি উত্তর দেওয়ার সময় কিছুই তৈরি করা "
               "হয় না।")},
    "quiz_short_head": {
        "en": "{n} questions, not {want}.",
        "bn": "{want}টি নয়, {n}টি প্রশ্ন।"},
    "quiz_short_body": {
        "en": ("At most {cap} questions may share a correct answer, and the "
               "{total} in the bank support only {capacity} under that limit. "
               "The bank needs more distinct answers, not a bigger draw."),
        "bn": ("একই সঠিক উত্তর সর্বোচ্চ {cap}টি প্রশ্নে থাকতে পারে, আর এই "
               "সীমায় ভান্ডারের {total}টি প্রশ্ন থেকে মাত্র {capacity}টি "
               "নেওয়া যায়। ভান্ডারে আরও ভিন্ন উত্তর দরকার, বড় ড্র নয়।")},
    "quiz_question": {"en": "Question {i}", "bn": "প্রশ্ন {i}"},
    "quiz_submit": {"en": "Submit answers", "bn": "উত্তর জমা দিন"},
    "quiz_score": {"en": "Your score", "bn": "আপনার স্কোর"},
    "quiz_score_of": {"en": "{score} of {n}", "bn": "{n}টির মধ্যে {score}টি"},
    "quiz_right": {"en": "Correct.", "bn": "সঠিক।"},
    "quiz_unanswered": {"en": "Not answered.", "bn": "উত্তর দেওয়া হয়নি।"},
    "quiz_wrong": {"en": "Not correct.", "bn": "সঠিক নয়।"},
    "quiz_you_chose": {"en": "You chose", "bn": "আপনার উত্তর"},
    "quiz_correct_answer": {"en": "Correct answer", "bn": "সঠিক উত্তর"},
    "quiz_page_title": {
        "en": "BRAC Field Assistant – Quiz",
        "bn": "ব্র্যাক মাঠকর্মী সহায়ক – কুইজ"},
    "quiz_subtitle": {"en": "Practice quiz", "bn": "অনুশীলনের কুইজ"},

    # ------------------------------------------------------------- footer
    # The second sentence pair used to say product status was unconfirmed
    # and that the notice would stay "until the status sheet comes back".
    # The sheet is data/registry/products.csv, and the status panel reads it,
    # so that sentence became false the day the panel switched.
    "footer_note": {
        "en": ("Answers are drawn from the operations manuals and may be "
               "incomplete. Verify against the printed manual before acting. "
               "Product status comes from the field team's registry, not "
               "from the manuals."),
        "bn": ("উত্তরগুলো অপারেশন ম্যানুয়াল থেকে নেওয়া এবং অসম্পূর্ণ হতে "
               "পারে। কাজ করার আগে ছাপা ম্যানুয়ালের সাথে মিলিয়ে নিন। পণ্যের "
               "অবস্থা ম্যানুয়াল থেকে নয়, মাঠ দলের পণ্য নিবন্ধন থেকে নেওয়া।")},
    # THE PROGRAMME NAME, in the interface language, as the last line of
    # the footer. Plain text since Direction B (2026-11-24), no longer a
    # magenta bar. English throughout on an English page
    # (tests/test_interface_language.py).
    "footer_bar": {
        "en": "BRAC Microfinance Programme",
        "bn": "মাইক্রোফাইন্যান্স কর্মসূচি, ব্র্যাক"},
}


def num(s):
    """Bengali numerals for an already formatted number: '63.6%' -> '৬৩.৬%'.
    Only for numbers. Never pass an identifier through this."""
    return str(s).translate(BN_DIGITS)


def t(key, lang, **kw):
    """The string `key` in `lang`, formatted. -> str

    Ints and floats in `kw` are rendered with Bengali numerals in bn.
    Strings are inserted untouched -- a model name or a chunk id keeps its
    digits -- so a number already formatted as a string must go through
    num() first if it should change.

    A MISSING KEY RAISES. A silent fallback to English, or to the key, is
    exactly how an untranslated string reaches a Bengali page unnoticed.
    """
    s = STRINGS[key][lang]
    if not kw:
        return s
    if lang == "bn":
        kw = {k: num(v) if isinstance(v, (int, float)) else v
              for k, v in kw.items()}
    return s.format(**kw)


def missing():
    """[(key, lang)] for every entry without a non-empty value in a language.

    Empty is allowed only where it is the meaning -- error_untranslated is
    empty in English because there is nothing to say. Listed here so the
    exception is visible rather than inferred."""
    allowed_empty = {("error_untranslated", "en")}
    return [(k, lang) for k, v in STRINGS.items() for lang in LANGS
            if (k, lang) not in allowed_empty and not v.get(lang)]


# THE TOPIC CHIPS on Home ("Browse by topic"): Bangla in both interface
# languages, as the locked design shows them -- the officers' own words.
# (key, label, FAQ filter or None, FAQ search or None). The two programme
# chips take their names from productmatch (app.programme_names).
TOPIC_CHIPS = (
    # (key, label's string key, FAQ filter, search per language). The
    # searches are the answers' own words: the Bangla answers say সিলিং (as
    # the manuals do), never ঋণসীমা, which found nothing.
    ("dabi", "prog_dabi", "dabi", None),
    ("progoti", "prog_progoti", "progoti", None),
    ("ceiling", "topic_ceiling", None, {"en": "ceiling", "bn": "সিলিং"}),
    ("charge", "topic_charge", None,
     {"en": "service charge", "bn": "সার্ভিস চার্জ"}),
    ("savings", "faq_cat_savings", "savings", None),
    ("insurance", "faq_cat_insurance", "insurance", None),
    ("forms", "filter_forms", "forms", None),
)
