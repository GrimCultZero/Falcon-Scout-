# P8 handoff (work in progress, 15 Dec 2026)

The task is "Read METRO_TASK.md and do task P8 exactly as written; commit, merge to main and push; report in METRO_HANDOFF.md."
P8 is titled "no repeated case in a chain, no self-narrating lines", Parts A-G. It is NOT finished.

- **Branch:** `metro/phase-8`, which has one WIP commit and has been pushed.
- **Not yet done:** nothing is merged to main, and there is no METRO_HANDOFF.md entry.
- **Delete this file** once P8 is merged; its content belongs in METRO_HANDOFF.md and WORKLOG.md.

Read CLAUDE.md, METRO_PLAN.md (the Hard rules) and METRO_TASK.md (P8) first. Rules that matter here:
- Never touch the live DB. Browser checks go ONLY through `tools/scratch_check.py --copy-live`.
- Never import `api.main` against the live DB.
- `git add -u` plus new files BY NAME. Never `git add -A`.
- Leave these untracked files alone; they are not ours: `API_FEED_NOT_FETCHING.md`, `PLANNING_CHAT_HANDOFF.md`, `docs/presentation/`.
- Bash quoting is mangled in this workspace. Do edits with small Python scripts (`old.count(a)==1` then replace), and set `PYTHONIOENCODING=utf-8`.

## Done (in the WIP commit)

**Part A: case identity, exclusion and seeding**
- `api/metro/db.py`: new nullable `MetroCaseLink` columns: `client_name`, `client_domain`, `client_line`, `results_json`, `page_read_at`, `description`, `description_source`, `sectors`, `excluded_at`, `excluded_reason`.
- `p8_cases_seed()` runs in `init_db` before `p4c_recheck_chains`. It fills empty fields from `case_seed.SEED` and excludes the masters-search case once.
- `api/metro/case_seed.py` (new): data for all 90 case pages, plus `EXCLUDE`.
- `api/metro/caseid.py` (new):
  - identity: the union-find of the same client domain or name, or near-identical client words;
  - helpers: `case_sectors`, `backed`/`is_backed`, `case_fact`, `case_numbers`, `wording`;
  - `fits(c, niche, service)`: the niche AND the service, plus a rule that a local venue never fits a "brand" niche;
  - `pick_case(...)`: never an identity in `taken`, LinkedIn only with an English URL, prefers non-Ukraine;
  - `used_identities(...)`: the cross-wave ledger.
- `api/metro/cases.py`:
  - `case_dict` gained the P8 fields;
  - new: `parse_case_page`, `read_case_pages`, `english_url`, `translated_title`;
  - `best_case`/`match_cases` skip excluded cases;
  - fixed a pre-existing bug: the `_VENUE` regex held literal backspace bytes instead of `\b`, so venue titles never matched.

**Parts B, D, E, F, G: the checks**
- `api/metro/claims.py` (new, pure) holds all the checks:
  - `phrase_hits`: self-narration, fillers, hedged lines, Metro counting, L3 gimmicks, cheesy lines;
  - `check_message`: echo, absence and personal facts; gap asserted; two services; service mix; dangling too/also; unbacked claim (D1); two industries or off-niche; "your X clients" without a client fact; Ukraine named; excluded case; case wording; case named twice; case fit; case URL on LinkedIn; subject rules;
  - `check_chain`: case_repeat across the chain and earlier waves; one niche per wave; once-per-wave lines;
  - `likely_gap`: needs 3+ services AND a services page read; it is only "likely";
  - `client_niches`: from client facts and logos or case studies, never menu word counts;
  - `white_label_vendor`.

**The writer**
- `api/metro/chains.py`:
  - `usable_facts` drops echo, personal and counting facts (P8);
  - `angle_of`: the gap only via `likely_gap`, otherwise capacity "Google Ads and SEO"; the niche from client facts;
  - `wave_context`: one niche and one service per wave; cases picked by `caseid.pick_case` with `taken`; agency E3 gets a second case of a different identity, else a spare fact, else a callback;
  - `build_prompt`: per-message service and niche tags, `_proof`, `_our_work` (backed or safe capability), the CASES line. The case instruction was printed twice for direct L2/approach; that is fixed;
  - `recheck` merges `claims.check_chain`, and `CHECKS_VERSION` is now 3;
  - `write_chain`: an agency white-label vendor gets the not-written "Not a fit: white-label vendor"; `ensure_gap_hook` stores the `service_gap` hook; steps store `service`/`industry`/`case_identity`;
  - the LinkedIn case URL goes inline after the case words.
- `api/metro/writing.py`:
  - the P8 phrase lists;
  - `METRO_COUNTING`: the bare "most often" was narrowed to "named/mentioned/listed/featured/cited most often", because a question like "which client asks most often" is fine;
  - `SAFE_CAPABILITY`, `NO_TIP_AGENCY`, `role_words`;
  - 5 delivery variants, with ONE given per lead;
  - the rewritten agency jobs and examples;
  - the intro: `INTRO_AGENCY` has 6 variants and `INTRO_DIRECT` has 5; the "Hi {first}," greeting comes from code; `INTRO_CLOSES = []`.
- `api/metro/mail/render.py`: the case anchor uses the description first.
- `api/metro/evidence.py`: the niche label is "(a word on their site, not a client fact)".

**Older suites updated to P8** (the rules were kept and the fixtures moved to client facts; nothing was weakened)
- phase3, phase3b, p4a, p4b, p4c, p4d, p5_part0, p6a, p6b and p6e: each passes on its own.
- The last full run (`node tests/run_all.mjs --python`) was interrupted. Rerun it first. Check that no stray node or python process from it is still running.

## Left to do, in order

1. **Full test run.** Run `node tests/run_all.mjs --python` and fix whatever else fails. Any suite not listed above was last seen passing before the latest edits: the `fits` venue rule, the `_VENUE` fix, the counting narrowing and the build_prompt case fix.
2. **Write `tests/metro/test_metro_p8.py`** covering every example in METRO_TASK.md P8, Parts A-G and "Done means":
   - Brad's two refrigerator cases (11 and 30 are one identity, fridgefix.us): the writer picks another case or none;
   - a repeated case fails; the cross-wave ledger;
   - each banned phrase fails; a clean chain passes;
   - the SaaS sentence fails D1 and D2; "SEO for B2B" is backed;
   - Eric's email fails D1 and E6; the SEO-only version passes;
   - Ryan's E1 fails; the law-firm version passes. Ryan's E3 fails F1-3; his wave fails F4;
   - Zak's E1 with and without the product-feed sentence; Zak's E3 self-narration;
   - Part G: counting, echo, absence, personal facts; the white-label vendor; the subjects ("More real estate work from US", "Your Hotel clients", "Search for jetfuel's food brands"); L3 gimmicks; hedged "Google Ads or SEO"; Ukraine; the LinkedIn transliterated URL;
   - the excluded case is never offered;
   - the intro variants are voice-checked;
   - a small UI JS test for the new screens.
3. **Routes and UI.** Nothing is built yet.
   - The Cases list: GET with identity groups, translated flags, description and excluded.
   - PATCH description, which sets `description_source="edited"`.
   - Exclude or include with a date and a reason.
   - "Read the case pages again": `import_cases` + `read_case_pages`, keeping exclusions.
   - A Settings Cases list UI in `frontend/src/metro/`.
   - "Rewrite flagged (N)" on the Write card / Chains station: it rewrites only flagged chains that are not approved, sending or hand-edited.
   - `chains/summary` returns that count and the `not_fit` count.
   - `set_case` refuses an excluded case; `case_options` drops excluded cases and matches with `caseid.fits`.
4. **Part C report**, on a COPY via the scratch launcher:
   - chains repeating a case;
   - new phrase hits;
   - the D/E hits;
   - the 18 old flags grouped by reason, with a count and an example each, from checks_json BEFORE the recheck. Do not fix them;
   - the white-label vendor count.
5. **Browser check:** `tools/scratch_check.py --copy-live`. Show the new reason on a Chains card (screenshot).
6. **Docs:**
   - DESIGN.md §25: "How P8 built it", including how the niche is now chosen;
   - METRO_PLAN.md: the backed-claim rule;
   - WORKLOG.md.
7. **Commit, merge and push.** Commit on `metro/phase-8`, merge to main, push. New files to add by name: `api/metro/caseid.py`, `api/metro/case_seed.py`, `api/metro/claims.py`, `tests/metro/test_metro_p8.py`, and any new UI files.
8. **Last: append the METRO_HANDOFF.md entry**, then commit and push again. Include:
   - the identity groups and how "near-identical" is decided. The work copy showed: c4{4,24}, c5{5,43}, c8{8,10,69}, c9{9,22}, c11{11,30}, c13{13,44}, c18{18,31}, c20{20,46,66}, c28{28,73}, c33{33,34,41}, c36{36,90}, c37{37,55,60}, c38{38,40}, c70{70,85,87};
   - the description list;
   - titles that read as translations: ids 17, 23, 29, 41, 43, 46, 48, 50, 54, 55, 59, 61, 62, 63, 64, 68, 69, 72, 73, 75, 77, 78, 80, 81, 87;
   - non-English URLs: 7, 13, 21, 24, 25, 26, 28, 32, 39, 41, 42, 44, 45, 47-61, 88;
   - the Part C report;
   - how the niche is chosen;
   - Oleh's manual steps: restart the backend, then click "Rewrite flagged".
   - No lead data in it.

## Gotchas found

- Menu niches (`website.niches`/`website.industries`) and `services`/`service_gap` hooks are no longer usable facts. Test fixtures need `website.client_logos`/`website.case_studies` client facts.
- `likely_gap` needs `pages_read` with a "service…" entry. Without it the angle is capacity (both services).
- The same case identity cannot be linked twice in a chain. That is why Brian's L2 legal case means his approach gets no case.
- `caseid.fits` adds "a local business, their clients are brands" only for brand niches. Applying it to local niches would wrongly kill case 29 (a law firm) for law-firm agencies.
