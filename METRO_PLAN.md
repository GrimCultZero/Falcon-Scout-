# Metro - Build Plan for Claude Code

Agreed with Oleh on 24 Nov 2026. Live, commentable copy: https://claude.ai/artifact/KivpfVJfGd8TWbrM3ChWjk
Presentation page for the IT Force co-founders: https://claude.ai/artifact/DxLiGosUtxcHHkPyaRVTow

## Purpose and how to use it

Falcon Scout gets a second half, **Metro**: outbound to white-label agency partners and to direct clients by niche, over LinkedIn and email, built inside the existing app by adapting DevScout's tested machinery. The Upwork side keeps the name **Falcon Scout**. This plan is the brief for Claude Code; each phase ends with a check Oleh can run.

- **Repo:** `upwork-cockpit` (Falcon Scout). DevScout (`C:\Users\syzov\baba-leada`) is the source to copy from, read-only. Oleh owns both, so copying is free.
- **One phase per Claude Code session.** Start a session with: read `CLAUDE.md`, `DESIGN.md`, this file, then the phase. Do not start the next phase until the current one's acceptance checks pass.
- **Strategic changes** to anything in the decisions table go back to Oleh before code, per `CLAUDE.md`.
- Phase 0 records these decisions in a new `DESIGN.md` section, "Metro".

## Locked decisions

| Area | Decision |
| --- | --- |
| Where and name | Inside Falcon Scout as a walled-off module named **Metro**; header switch **Falcon Scout \| Metro**, each side with its own tabs. Metro's logo is a metro wagon carrying the IT Force mark; IT Force colours (ink #000c0e, teal #005669, cyan #37bbd5, ice #eaf6f9) and the Manrope typeface. Agency line colour: red #e6261f; niche line: cyan |
| DevScout code | Free to copy and adapt; pure logic and the extension are lifted with their tests; storage goes through Falcon Scout's backend |
| LinkedIn sending | Linked Helper sends connection requests; Metro sends messages after acceptance and checks replies; Linked Helper CSV (custom variables) is the fallback |
| LinkedIn safety | Alternating weeks. In a Linked Helper week no LinkedIn visits (pop-up confirm + a check that the Linked Helper program is closed); messages and reply checks are always allowed. Scraping cap 60/day default, adjustable to 80 |
| Accounts | Artem's account is the only messenger; extra accounts later are scraper-only; one Chrome profile per account |
| Email | IMAP/SMTP on the itforce.ua mailbox (hosting at Ukraine.com.ua; SPF, DKIM, DMARC pass; mail-tester 10/10); plain text; start at up to 20-30/day |
| Campaigns | Two types: Agency (US/Canada, then Europe) and Niche (one per month, with a niche brief); months alternate; a lead or company is in one active campaign at a time |
| Scoring | Layer 0 persona (CSV only) -> layer 1 business fit (domain, website scan, PageSpeed, Ads Transparency, Google Business Profile) -> layer 2 deep (Ahrefs for niche only, LinkedIn company page) |
| Emails | Linked Helper's email finder first (its Data credits), Apollo only as a fallback (decided 24 Nov); found emails are stored unverified, only verified addresses get email |
| Chain shape | Touches = number of distinct hooks, shared across channels, no fact reused (ledger); cap about 6; under 2 hooks gets a base chain of about 3 from the campaign brief |
| Channel order (agreed 24 Nov) | Sequential, never parallel. Every lead is enriched and has hooks before any message. Emails are looked up right after scoring and junk removal, while the connect campaign runs. Per-lead window: 14 days after the Linked Helper invite. Accepted by then -> LinkedIn first (about 3 messages from Artem), then email with the unused hooks if no reply. Not accepted -> email first, a longer email chain. Someone who accepts while on the email track: if they replied by email, the conversation stays on email; if they ignored the emails, they move to the combined track and get LinkedIn messages with unused hooks. Any reply on any channel stops everything else. In Linked Helper exports, "Successful" = accepted |
| Suppression (two kinds, 24 Nov) | **Hard** = never contact: IT Force clients, opt-outs, bounced addresses (the address only), approved Upwork domains. **Soft** = "previously contacted": the already_contacted list (1,817 member ids). Soft entries are excluded from any NEW invite list exported to Linked Helper, but a lead imported from our own Linked Helper campaign export keeps its invited / connected status and stays usable; its re-contact timing is governed by the cycle rules (Phase 6). Stored as `metro_suppression.strength` (`hard` / `soft`); a soft hit on a plain CSV is status `previously_contacted`, a hard hit is `suppressed` |
| Re-contact | Cycles: rest 60-90 days, new cycle only with new hooks, max 3 cycles a year; any reply, opt-out or bounce stops all channels |
| Case studies | The 89 English pages at itforce.ua/en/cases, matched by industry tag; the link is attached by code, never written by the AI |
| Offer | Direct clients: a free mini-audit. Agencies: "send a client you're struggling to deliver for" / pilot audit |
| Prices | Never in any message; enforced by a code check |
| Language, style | English only. DevScout's writing rules as the base, Artem's tone from the Upwork corpus, no deliberate typos or lowercase "i" |
| AI | Every call through the existing `/claude` proxy on the CLI bridge (subscription) |
| CRM and reminders (25 Nov) | **Auto card, stage Prospect**: the top 15% of each campaign by fit score, only leads with 2+ hooks (never mixed with Replied). **Any real reply** (either channel) makes a card or moves a Prospect card to Replied and raises its temperature (cold / warm / hot, suggested, accepted with a click); auto-replies never count (DevScout's classifier). **"Remove me / not interested"**: no card, the person goes to the hard suppression list, the reply is kept as junk. **No reply for 12 months**: the card is archived (hidden, history kept), never deleted. **Reminders**: a "due today" pop-up (Remind later / Dismiss for today), a desktop alert on a new reply plus a dot on the CRM tab, a once-a-day reminder email to Oleh's own inbox when sends are due. No weekly report for now. Copy from DevScout: `dueModal.js`, `realDue.js`, `desktopNotify.js`, `replyWatcher.js` (15-minute interval with back-off), `crmFromReplies.js`, `autoReply.js`, `crmAutoReply.js` |
| Personal emails (25 Nov) | A business address always wins. A personal address (gmail etc.) is a sending address only when the lead has no business one; it stays marked "personal". Reverses F3's rule that `emailable()` is false for every personal address (done in F4: a verified personal address is emailable; a business address found later replaces it, even a verified one) |
| Email verification (25 Nov, review 25 Dec) | No paid verifier for now. An address is sendable when its domain accepts mail (`domain_ok`, free MX check) or the provider calls it verified; the new mailbox sends 5-10 a day; any hard bounce suppresses that ADDRESS at once (never the company). If the bounce rate gets in the way, consider a paid bulk verifier for the shortlist. Oleh and the planning chat review this on 25 Dec 2026 |
| PageSpeed by segment (25 Nov) | PageSpeed runs ONLY for niche (direct client) campaigns. Agency campaigns skip it: we sell them delivery capacity, not fixes to their own site, and "your site is slow" would read as an insult. An agency's fit rests on what its site says it sells, size and clients. The fit score's agency layer must not count a missing PageSpeed as missing data |
| Brand refresh (approved 27 Nov) | Approved look: canvas https://claude.ai/artifact/GDNSqVDt9dG6PQeG9kNPJM (artboards Intro, Falcon, Metro, Board). Source copies in `docs/brand-refresh/*.dc.html` (reference only: the app is React, port the look, not the files). Assets in `frontend/public/brand/`: `hero-banner.png` (intro background, texts are live HTML on top), `falcon-mark.png` (Falcon Scout mark, transparent), `metro-mark.png` (Metro mark: lime + cyan arc over a train front). Real IT Force logo = the cyan chevrons SVG path + lowercase "itforce". Falcon Scout tone green-teal (#0B3A34 header, #EEF6F3 page, mint #2EE6A6 accent); Metro tone navy (#0B1F3B header, #EEF4FB page, acid #00E5FF primary). NO RED anywhere: Agency line = lime #B8F82C, Niche line = cyan #37bbd5. Intro loading screen on app start (banner fades in, lockups rise in, bar with the wagon, then the last-used side opens). Supersedes the 25 Nov badge/wagon SVGs for the header marks; the side wagon SVG stays for the progress strip |
| Chain shape (27 Nov, supersedes "touches = distinct hooks") | Agency chains follow DevScout's shape (baba-leada `docs/writing-rules.md`, `src/utils/writingRules.js`): ONE angle per agency carried through the chain ("you serve clients in X / you sell Y but not Z; we have done X; we can be your behind-the-scenes team"); only 2-3 real facts in the WHOLE chain (opener, a second fact, the close); every message has a fixed job (intro, hook email, second fact, approach = the only place for delivery details, a short thought, a practical tip usable without us, pointer, short close); message shape = observation with a lead-in, what it usually means, what we do tied to it, one soft question about THEM; human voice enforced by code after the model (contractions, soft question lead-ins, built LinkedIn intro and pointer). The old rule "one touch per distinct hook" made every email recite a new fact and read like a scraper |

## Architecture

One FastAPI process (`:8000`) and one SQLite file hold all Metro data, so every Chrome profile and every LinkedIn account works on the same leads and the same send log.

- Frontend `:5180`: switch Falcon Scout | Metro; Metro tabs: Campaigns, Leads, CRM, Senders, Settings.
- Backend: Upwork routes unchanged; `api/metro/` router (campaigns, leads, scoring, ledger), enrichment + chain writer with checks in code, mail sender + scheduler.
- Feeders: Linked Helper (desktop; CSVs moved by Oleh, never talks to the backend), Chrome profiles with the `metro-linkedin` extension (posts jobs and results to `:8000`).
- Outside: SQLite, `/claude` proxy (CLI bridge), itforce.ua mailbox (IMAP/SMTP), web sources (sites, PageSpeed, Ads Transparency, Google Business Profile, Ahrefs in the browser).

### Data model (new tables only)

| Table | Holds |
| --- | --- |
| `metro_campaigns` | type (agency / niche), region, status, niche or agency brief, offer |
| `metro_companies` | name, domain + where it came from, dated snapshots: website scan, PageSpeed, ads, Business Profile, Ahrefs |
| `metro_leads` | person, profile URL, member id, campaign, persona and fit scores, status, current cycle |
| `metro_hooks` | the fact, its source field, its date, the touch that used it (the ledger) |
| `metro_touches` | lead, cycle, step, channel, text, check results, scheduled / sent time, message ids |
| `metro_senders` | LinkedIn accounts and mailboxes, role (messenger / scraper), caps, today's counters |
| `metro_send_log` | every send attempt and its outcome; fail-closed |
| `metro_replies` | channel, kind (reply, auto-reply, bounce, opt-out), what it stopped |
| `metro_suppression` | person, company or address, reason, scope |
| `metro_case_links` | a KB case study's English URL and industry tags (the KB table itself is untouched) |
| `metro_settings` | week mode (Linked Helper / Metro), caps, test mode, persona rules |
| `metro_imports` | one row per CSV import into a campaign: file, source, counts per outcome (no lead data). Added in Phase 1 |
| `metro_suppression_candidates` | suppression entries proposed by Upwork-derived data, each waiting for Oleh's approve / reject. Added in Phase 1 |

### Accounts and weeks

- The backend hands scrape jobs to whichever scraper account has visits left today; message and reply jobs go only to Artem's account.
- Week mode is a switch in the Metro header. In a Linked Helper week the backend issues no LinkedIn job (profile or company page); jobs that never touch LinkedIn (Ads Transparency, Google Maps / Business Profile, Ahrefs) still run (changed 25 Nov, task F1); messages and reply checks still run.

## What to copy from DevScout, and what to rewrite

Copy logic with its tests; swap storage; rewrite everything that describes Developex. Paths are in `baba-leada`.

| Treatment | DevScout source | Becomes in Falcon Scout |
| --- | --- | --- |
| Copy as is, with tests | `src/utils/writingRules.js`, `chainMode.js` (ledger + `lintLeadChain`), `chainTemplates.js`, `sendSchedule.js`, `exclusions.js`, `optOut.js`, `placeholder.js`, `outreachSafety.js`, `replyTriage.js`, `replyKeywords.js`, `scoring.js` (CSV column detection), `profileParser.js`, `realDue.js`, `identityGate.js` | `frontend/src/metro/lib/` + `tests/metro/` |
| Copy, re-skin | `LeadsTab.jsx`, `PipelineBar.jsx`, `ProgressDock.jsx`, `progressJobs.js`, `CrmTab.jsx` + `crm*.js`, `CampaignProgress.jsx`, `UploadTab.jsx` | `frontend/src/metro/components/` |
| Copy, swap storage | `storage.js`, `crmStore.js`, `liCampaignStore.js` (same function names, IndexedDB replaced by calls to `/metro/*`) | `frontend/src/metro/lib/storage.js` |
| Fork | `extension/` (LinkedIn profile, company, jobs scrapers; website scraper; `li-limits.js`, `li-sender.js`, reply check) | new extension `metro-linkedin/`, posting to `:8000` |
| Port to Python | `gmail-sender.js` safety model (test mode, caps, gaps, fail-closed log, idempotency), `gmail-scheduler.js`, `mailSweep.js` | `api/metro/mail/` on IMAP/SMTP |
| Rewrite | `categories.js`, `CATEGORY_CONFIG`, `enrichment.js` prompt, `outreach.js` prompt, `hypothesis.js` signals, `NEVER_NAME`, pitch templates, `productDetect.js` | niche briefs, agency brief, marketing signals, IT Force prompts |
| Reuse from Falcon Scout | `ahrefs.js` (rekey from job to domain), website-inspect scraper, `groundingCheck.js`, `letterGuards.js` patterns, KB, `/claude` proxy, backup | shared |
| Leave behind | Email Wizard (Streak), event phases, Legacy/Waves/Train types, Goose gateway, `gws_com` Gmail path | not ported |

## Phases

Seven phases. After Phase 3 the first campaign can run, with sending through Linked Helper and CSV; Phases 4-6 move sending and learning into the app.

### Phase 0 - Foundation and safety

1. Fix the extension cross-talk: Falcon Scout Enricher must stop injecting `bridge.js` into ports 5173/5174 (DevScout) and stop broadcasting to tabs on those ports; limit it to 5180. Bump the manifest version.
2. Rename DevScout's extension from "Falcon Scout" to "DevScout Scraper" (in `baba-leada`, a one-line manifest change; Oleh commits it there with `push.bat`).
3. Upgrade the Falcon Scout frontend to React 19, alone, then run the Upwork side end to end. (Open question to Oleh in the doc; if he says no, keep React 18 and adapt copied components instead.)
4. Create `api/metro/` as its own FastAPI router (mounted with one line in `main.py`), `frontend/src/metro/`, `tests/metro/`.
5. Header switch (approved by Oleh 24 Nov 2026):
    - A **two-part segmented switch "Falcon Scout | Metro" right after the logo**, current side filled (Falcon Scout: dark fill; Metro: teal #005669 with white text). Not a single toggle button at the end of the header.
    - **The header changes identity with the side:** Falcon Scout keeps its existing logo (`frontend/public/falcon-scout-mark.png` family, as today); Metro shows the wagon logo `frontend/public/metro-wagon.svg` and a 3px cyan (#37bbd5) top edge, teal accents, Manrope.
    - The tabs after the switch belong to the current side: Falcon Scout keeps its tabs; Metro shows empty tabs Leads, Campaigns, CRM, Senders, Settings.
    - The right end of the header keeps each side's own status chips: Falcon Scout's existing chips; on Metro the week mode chip ("Linked Helper week" / "Metro week") and "Visits N of cap" (placeholders until Phase 2).
    - A small cyan dot on the other side's half of the switch when something there needs attention (wired in later phases; the slot exists now).
    - Each side remembers its last tab; the current side is remembered between visits; Ctrl+M switches sides. Switching never reloads the page.
6. New tables (data model above) with migrations; nothing in `jobs` or `proposals` changes.
7. Suppression list import: `Claude outputs/already_contacted_member_ids.csv` (1,818), existing IT Force clients (from Artem, when available), Upwork clients from the `proposals` table (changed 24 Nov: the 494 `upwork_job` ids are NOT imported; the 13 domains found are listed in Metro Settings as candidates that Oleh approves or rejects one by one, and nothing is suppressed until approved).
8. `DESIGN.md` gets a "Metro" section with the locked decisions.

**Accept when:** every Upwork tab still works (feed, analysis, letter, Outcomes, Dashboard); both test suites pass; opening DevScout and Falcon Scout in one Chrome profile shows no cross-talk in either console; the switch flips sides without a reload.

### Phase 1 - Campaigns, import, persona scoring

1. Campaigns: type (agency / niche), region, status, niche brief (who, assumed pains, allowed case tags, do-not-claim list, offer).
2. Import a Linked Helper or Sales Navigator CSV into a campaign, using DevScout's column detection.
3. Dedup: by LinkedIn member id / profile URL, then email, then name + company; against the suppression list and every active campaign (a lead and its company are in one active campaign only).
4. Layer 0 persona score from the CSV only: title, seniority, geography, junk patterns (freelancer, student, "open to work", recruiters). Rules editable in Settings.
5. Leads table with the pipeline cards (Import -> Enrich -> Write -> Send) and DevScout's "what you see runs" rule.
6. Linked Helper exports (agreed 24 Nov): import Linked Helper "Profiles downloaded" CSVs (both comma- and semicolon-delimited) with their campaign status (invited / connected); emails present in the export (1st-degree contact info) are used first and marked `source = linkedhelper`, so the paid finder runs only on the rest. Every imported list keeps a `source` field (which Sales Navigator seat / Linked Helper instance it came from). The "Profiles downloaded" files carry no status column, so the status is derived: invited = the invite date is filled; connected (accepted) = `connected_at` is filled or the member is DISTANCE_1; a file that does have an explicit status column uses it, "Successful" = accepted.
7. Campaign launch kit (agreed 24 Nov): each campaign stores the "package" it runs with: Artem's LinkedIn profile variant (headline, About, banner, featured items), the case studies and sample audits it may use, the brief and the offer. Starting a campaign shows a checklist of the manual steps (profile switched, featured items swapped, "share profile updates with network" off) and records when each was done. Metro never edits LinkedIn itself.

**Accept when:** the current campaign's Linked Helper export ("USA CAN Claude", US/Canada; Oleh imports it himself) imports with invited/connected status and its emails; the US agency list (`Claude outputs/US_CA_agency_owners_TierA.csv`) imports with zero manual column mapping; anyone in the 1,818 list is marked suppressed, never deleted; re-importing the same file adds nothing.

### Phase 2 - Enrichment

1. Domain resolution per company, in order: CSV, email-finder export, name patterns (at most 6 guesses, fetched and verified), AI web lookup (Sonnet with web search), LinkedIn (profile -> company page, Metro weeks only). Store the source. (Changed 25 Nov, F2: the first live run resolved 1 of 20 with a no-web Haiku guess; every guess is accepted only when its site is that company; see DESIGN.md section 25.)
2. Website scan (no LinkedIn visits): Google Ads tag, GA4, Tag Manager, Meta pixel, call tracking, booking form, CMS, services and location pages, blog freshness, public emails.
3. PageSpeed (Google's API, mobile score), Google Ads Transparency (running ads, since when), Google Business Profile (rating, review count, categories); paced, cached per domain.
4. Forked LinkedIn extension: profile and company scraping, account registry (who is signed in), per-account caps (default 60, max 80), the Linked Helper week gate.
5. Ahrefs: rekey `ahrefs.js` from job id to domain; niche campaigns only; short batches (Standard plan, shared seats).
6. Layer 1 and 2 scores; shortlist view.
7. AI enrichment through `/claude`: extract **hooks** as facts, each with its source field and date (SEEN), never assumed; plus angle and best-fit case tag.
8. Email-finder round trip: export the shortlist's profile URLs; import Linked Helper / Apollo results; keep only verified addresses for email.

**Phase 2 as built (24 Nov, Oleh's answers):**
- Week mode: a switch in the Metro header with a confirm pop-up in both directions. Entering a Metro week also checks the Windows process list for Linked Helper (`linked-helper.exe`, a setting); a running Linked Helper or an unreadable list refuses the switch. In a Linked Helper week the backend hands out **no LinkedIn job** (profile or company page); Ads Transparency, Google Maps / Business Profile and Ahrefs jobs still run, because they never touch LinkedIn (changed 25 Nov, F1; Phase 2 first blocked every extension job). The extension repeats the check by itself and asks the backend only for the kinds it may run. The backend's own website scan and PageSpeed make no LinkedIn visit and are not affected.
- Each LinkedIn visit is counted **before** the job is handed out, per account and Kyiv day; the default cap is 60 and no setting can raise it above 80. Jobs are paced (30-75 s between LinkedIn pages) and Ahrefs runs in short batches (15 a day on the shared Standard seat, Oleh's own seat in his browser).
- Website scan and PageSpeed run on the backend (paced, cached per domain, lifetimes in Settings). Ads Transparency, Business Profile, Ahrefs and the LinkedIn pages are read in Oleh's Chrome by the new `metro-linkedin/` extension (Google Business Profile is read from Maps in the browser; Google's Places API is a paid service and is not used). Domain resolution: CSV, email finder, AI lookup (the model only proposes; the site must carry the company name), LinkedIn company page.
- Hooks are written through `/claude` from a numbered evidence list of stored fields; code throws away any hook with an invented number, a URL, a price, hedged wording, a do-not-claim phrase or an evidence id that does not exist.
- Email finder round trip: export the shortlist as a Linked Helper list, import its results (an Apollo CSV as the fallback; no Apollo API call is made); emails start `unverified`; only a provider "verified" or Oleh's mark makes one emailable; a free DNS check can say `domain_ok` but never `verified`.

**Accept when:** on a 20-lead niche sample, every hook shown traces to a stored field and date; no LinkedIn visit happens while the week mode is "Linked Helper"; the visit counter never passes the cap.

### Phase 3 - Chains and export (first live campaign)

1. Import the 89 English case pages from itforce.ua/en/cases with URL and industry tags; Ukrainian-only cases stay unlinked background.
2. Agency brief and the first niche brief (Medicine / Health / Aesthetics).
3. Chain writer, one lead per call: touches = distinct hooks, split across the channels the lead can receive, ledger forbids reuse, cap about 6; under 2 hooks gets the base chain of about 3.
4. Checks in code (DevScout's `lintChain` + Falcon Scout's grounding): no prices, no URLs written by the AI, no placeholders, no em dashes, banned phrases, a hook must exist in the lead's data. A failing chain shows "Do not send as is".
5. Review drawer per lead; "Send anyway" with a stored date.
   Leads table layout (Oleh, 25 Nov): few columns, not DevScout's many: person + company, fit, a **Channels** cell (email: business / personal / none; LinkedIn: connected / invited / not; Open Profile), hooks count, and a **Chain** cell (not written / written N touches / issues / approved / sending step X). A click on a row opens the drawer: a short summary of everything known (company facts, why it scored, hooks with their evidence), then the chain in send order, each touch with channel, day and text, editable, with the checks' flags and Approve / Send anyway.
6. Exports: Linked Helper CSV with one custom variable per LinkedIn message; email CSV.

**Accept when:** 10 real leads per segment produce chains Oleh would send after light edits; the price and URL checks catch planted test cases; the Linked Helper import shows the right message per person on one test profile.

### Phase 4 - Email sending and replies

1. IMAP/SMTP sender with DevScout's safety model: test mode on by default, per-run limit, daily cap, 60-180 s gaps, stop at first error, fail-closed send log, idempotent per lead + step.
2. Own Message-ID per email; follow-ups reply with In-Reply-To / References; copy saved to Sent via IMAP.
3. Scheduler (Kyiv time, only while the app runs).
4. Inbox sweep: replies, bounces (address-level), auto-replies (not replies), opt-outs; any reply stops every channel for that person.
5. CRM card on reply, auto-reply handling, temperature, Prospect cards for the top 15% (2+ hooks), opt-outs to hard suppression with no card, 12-month archive (see the "CRM and reminders" decision).
6. Pre-campaign seed test: one email to a check address; refuse to start if it lands in spam.
7. Reminders: "due today" pop-up, desktop alert on a new reply, daily reminder email to Oleh's inbox; reply watcher every 15 minutes while the app runs.

**Accept when:** in test mode, a 3-email chain to Oleh's own addresses threads correctly in Gmail; a planted bounce and an out-of-office are classified right; a reply stops the rest.

### Phase 5 - LinkedIn messaging from Artem's account

1. Acceptance detection: import Linked Helper's export, or the extension reads new connections (decide in the phase).
2. DevScout's sender: caps (20/day, 60/week, 3/hour, 9-18 weekdays), refuse if any earlier conversation, crash = unconfirmed and never retried; allowed in both week modes.
3. Reply check through the Messages page (0 profile visits).
4. First live send = one watched message.

**Accept when:** one watched message goes out correctly; a reply on LinkedIn stops the email track and vice versa.

### Phase 6 - Cycles and learning

1. Rest 60-90 days, re-scrape and re-enrich, new cycle only with unused hooks, max 3 a year.
2. Results per campaign and per hypothesis (DevScout's counting rules: no winner under 100 contacts each).
3. Mini-audit draft from stored enrichment, for the team to finish.

**Accept when:** a lead with no new hooks is not re-contacted; a reused fact is refused by the ledger.

## Hard rules for Claude Code

These hold in every phase; breaking one means stopping and asking Oleh.

**Boundaries**
- No Metro code in `api/main.py` beyond mounting the router, and none in `JobDetail.jsx`. (Oleh, 25 Nov: a generic, non-Metro pass-through in the `/claude` proxy, such as the web flag, is allowed; it carries no Metro logic.) Shared helpers are extracted into small modules, never imported from those two files.
- Never change the `jobs` or `proposals` tables or the Upwork feed.
- `baba-leada` is read-only except the Phase 0 extension rename.
- **Metro never imports leads sourced from Upwork** (jobs, proposals, Upwork clients). Upwork-derived data may only *propose* suppression entries (for example client domains), which Oleh approves or rejects one by one in Metro Settings; nothing is suppressed until approved.

**Safety (fail closed)**
- Nothing is ever sent without an explicit button press and confirm; test mode is on by default for email and LinkedIn.
- No LinkedIn visit while the week mode is "Linked Helper"; no visit past the account's daily cap; the cap is checked before a visit is counted.
- A damaged send log refuses all sending; a crash mid-send is "unconfirmed" and never retried.
- A suppressed person or company is never written to; a bounce suppresses the address only, a reply or client mark the whole company.
- No message contains a price, an AI-written URL or an unfilled placeholder; the checks run in code, not only in the prompt.
- A hook is stated only when a stored field supports it (with its date); an assumed fact is never written as a fact.
- AI calls go only through `/claude`; no new paid service is called without Oleh's OK.

**Live database (added 26 Nov, F5, after a real incident)**
- Browser checks run ONLY through `tools/scratch_check.py` (scratch backend on :8001 + its own Vite on :5190 whose proxy points at the scratch backend). It refuses to start unless its database is a COPY outside the repo (never `upwork_jobs.db`, its `-wal`/`-shm`, a link to it, or the file `.env`'s DATABASE_URL names); `--copy-live` makes the copy. A page on :5180 always reaches the LIVE backend on :8000, so no check ever drives :5180.
- Never import `api.main` (or run any script that does) against the live database from a shell: its import runs the startup prune, which deletes old job postings. Use a copy, or the scratch launcher.
- A handoff may say "a copy was used" only for a run that went through the scratch launcher; it names the copy's path.

**Data and secrets**
- Mailbox password, API keys and tokens are entered by Oleh in Settings; never typed, logged or committed.
- Lead data (CSVs, exports, scraped pages) stays out of git; add any new data file to `.gitignore` before the first commit.

**Docs and process (Falcon Scout's protocol)**
- Read `DESIGN.md`, `PROJECT_HANDOFF.md`, `WORKLOG.md` at session start; append to `WORKLOG.md` and update `DESIGN.md` at the end.
- Commit with `git add -u` plus new files by name; never `git add -A`.
- Each phase ends with its acceptance checks written down as passed or failed, with evidence, in `WORKLOG.md`.
- **Every task ends with an entry in `METRO_HANDOFF.md`** (template at the top of that file), appended at the bottom, as the very last step after the commit and push. Oleh relays it to the planning chat by sending "W".

## Open items

None blocks Phases 0-2; the first two must be settled before Phases 3-4.

- [ ] **Email sender identity** - all as Artem from a new mailbox in his name, or Oleh on email? (Oleh asks Artem.) A new mailbox starts at 5-10 a day for the first two weeks.
- [ ] **Hosting daily sending limit** at Ukraine.com.ua (Artem or the hosting panel).
- [ ] **Linked Helper email credits** included in Pro, and how many a month; else Apollo plan.
- [ ] **Ahrefs seat** for Oleh (Standard has 3 seats).
- [ ] **Existing IT Force client list** for suppression (Artem).
- [ ] **Agency proof**: 1-2 anonymised white-label write-ups, or the one-pager's numbers as a page on itforce.ua; the one-pager's LinkedIn call to action to match the sender.
- [ ] **Next niche** after Medicine / Health / Aesthetics, ranked by contract value and IT Force's strength.
- [x] **React 19 upgrade** (Phase 0 step 3) - kept (Oleh, 24 Nov).
- [ ] **Email volume research** - on request.

## Queued for the next fix task (planning chat, 25 Nov evening)
F4 (25 Nov) did every item of the queue but the three below; F5 (26 Nov) did the live-database incident, PageSpeed by segment, the
automatic fit score, result lines, enrich labels, one place per message, the emblem and motion and the first pass on the Leads page.
P3 (26 Nov, Phase 3) did: the ETA on the strip chip, Metro opening where Oleh left it, the header badge padding and the wagon outline,
the company as one account, the hook review's six fixes, the attention-only strip on the Falcon Scout side, and the Leads table's
second pass (five columns and the lead panel). See METRO_HANDOFF.md, entry P3.
Still open:
- Email verification path before Phase 4: the free domain check is built ("domain accepts mail", never verified); the decision row "Email verification" (25 Nov, review 25 Dec) says what counts as sendable for now. P3 plans chains by that row (`email_sendable`: verified or domain_ok) but sending (Phase 4) still asks `emailable()` (verified only); the planning chat decides whether Phase 4 moves to the row.
- Company LinkedIn pages for companies already imported: the backfill found no stored rows (the first Data Enrichment file went through the email-results path, which kept none). Import that file once more with the new Import button and the pages are stored.
- [done P3b] The header legend still shows the Agency line in red (the brand refresh removes red: Agency line becomes lime #B8F82C once the look is approved).
- Falcon Scout notices on the Metro side (the other half of Oleh's 26 Nov strip rule): nothing of Falcon Scout draws on the Metro side today (its app is hidden while Metro shows); when Falcon Scout gets a notice that needs attention there, it must use the same attention-only rule.
- [done P3b] Oleh, 27 Nov (answers to P3's questions): (1) IT Force line in messages: "a Google Ads, SEO and web development team working since 2015; white-label, under the agency's brand, never contacts their client; European time zone, work done overnight" - DROP "from Ukraine". (2) Emails are signed by Artem and will be sent from a NEW itforce.ua mailbox in Artem's name (open item: create it; until then drafts only). (3) Case links: automatic pick, matched on the company's client niche AND the service (PPC/SEO) - not on one industry tag - plus a "Change case" picker in the lead panel. (4) The planning chat also flags: no "thanks for connecting" opener for people who accepted an empty invitation (DevScout's rule); generalisations like "Cases like those usually come with ad budgets" should be caught by the checks.

## Minor fixes list (Oleh + planning chat, collecting from 27 Nov; next small fix task takes them all)
P3b (27 Nov) did items 1-10; marked [done P3b] below, the details are in METRO_HANDOFF.md, entry P3b. Open from them: the Metro
intro loading screen does not exist yet (item 1 names it), CRM cards get logos when the CRM exists (item 2).
1. [done P3b] Metro logo in the header: replace the small round badge (metro-badge.svg) with the approved FRONT-VIEW wagon mark: `frontend/public/brand/metro-mark.png` (lime + cyan arc over a train front, from the approved brand board). Same mark for the Metro favicon / tab icon and the Metro intro. Size it to the header height, no frame, no clipping at the left edge.
2. [done P3b] Company logos on Leads (table rows, lead panel, shortlist) and CRM cards. Sources, cheapest first, never an extra LinkedIn visit just for a logo: (a) the company website the enrich run already reads (apple-touch-icon, og:image, favicon; DevScout's `/api/company-logo` route and `extension/img-thumb.js` already do this, copy them); (b) the company LinkedIn page when a deep reading visits it anyway; (c) a logo column in a Linked Helper export if one appears. Store a small thumbnail (max ~20 KB) on the company, show initials when there is none.
3. [done P3b] False "Cannot reach the backend (is falconscout.bat running?)" on the Senders tab WHILE a hooks run was going (27 Nov, 3/8 companies): the backend was running. Find why that request failed or timed out during a run (a blocking call on the event loop, a too-short timeout, a lock on SQLite) and fix it; while a run is going no tab may claim the backend is down. Only say "not running" after a real health check fails twice.
4. [done P3b] Starting falconscout.bat while it already runs must never kill work in progress. On 27 Nov Oleh, misled by #3, started it again: it restarted the backend and the hooks run (3 of 8 done) died. Fix both ends: (a) falconscout.bat first checks /health on :8000 and :5180; if the app is up it only opens the browser tab, it does not restart anything; (b) long runs (enrich, hooks, chains, domain retry) are resumable: their queue is kept in the DB, finished items are never redone, and after any backend restart the run continues from where it stopped (or offers "Resume" in the strip), like DevScout's auto-continue.
5. [done P3b] Button labels must say what they will actually process: "Write hooks (495 shown, shortlisted only)" made Oleh think it writes hooks for all 495; it wrote them for 8 companies (the 13 shortlisted leads). Label: "Write hooks (13 shortlisted · 8 companies)". Same rule for every action that filters its scope.
6. [done P3b] Button hierarchy (Oleh, 27 Nov): PRIMARY = acid blue #00E5FF (the one main action of a stage: Import CSV, Enrich next 20, Write chains, Send); SECONDARY = lime #B8F82C (important but not the main one: Write hooks, Emails (Linked Helper), Enrich next 50, Rescore, exports); TERTIARY = outline / text (More menus, Brief and settings, Close). Same volume style (gradient, inner highlight, shadow, press) as the approved board. Labels and result messages say exactly what will happen and to whom (see #5): e.g. "Write hooks (13 shortlisted · 8 companies)", never the count of rows merely shown.
7. [done P3b] No red anywhere in Metro (approved look): the Agency line becomes lime #B8F82C everywhere (header legend, chips, campaign cards, station lines, the wagon stripe, the "agency · draft" pill); the Niche line stays cyan / acid blue. Errors use deep orange #F2711C, never red. Search the code for #e6261f and any red and replace it.
8. [done P3b] Browser tab title and icon follow the side, always: on the Falcon Scout side the tab says "Falcon Scout" (with the falcon icon), on the Metro side "Metro" (with the Metro mark). Seen 27 Nov: on Falcon Scout > Jobs the tab still read "Metro" after switching sides. A running job keeps its prefix ("(Enriching 7/20) Metro"); Falcon Scout keeps its own new-jobs count in its title.
9. [done P3b] A run Oleh started must tell him it finished even if he switched to the Falcon Scout side meanwhile (27 Nov: chains finished while he was on Falcon Scout and he could not tell). On the other side show one small "done" chip for runs HE started (click = jump to Metro Leads), dismissable; ordinary background results stay on their own side (#9 refines the 26 Nov rule).
10. [done P3b] Chain writing style (planning chat's review of the live TISKON chain, 27 Nov): the angle is right (their gap: deep SEO, no Google Ads page) and the messages are short and checkable, but: (a) every email opens by reciting a fact about them ("TISKON positions itself as...", "TISKON's clients are...", "Your own description says...", "TISKON publishes case studies including <6 names>") - it reads like a scraper reading their site back to them. Rule: a hook is the REASON for the message, not its first sentence; vary openers; never quote their tagline back; never list more than two names. (b) Each message needs a logical link from the fact to the offer (step 3 jumps from "your client mix" to "our time zone"). (c) Subjects: sentence case with proper nouns capitalised ("Google Ads for TISKON clients"), not all lowercase. (d) Drop "from Ukraine" (decided). (e) Case match: a flower-shop PPC case for an SEO / e-commerce agency is weak (decided: match on niche AND service, plus "Change case"). (f) Never use follower counts or other vanity numbers about the person. (g) Consider 4-5 emails instead of 6 for agencies; the last one short and graceful.
- [done P3b] Oleh, 27 Nov: agency chains are WAVES (DevScout `wave-3e` / `wave-4e`): LinkedIn intro (only for connected) + 3-4 emails + a LinkedIn pointer to the email; the next wave only after 60-90 days and only with NEW facts (already the cycle rule).
- [done P3b] Oleh, 27 Nov: IT Force's role, in the agency chains: mainly "the behind-the-scenes Google Ads and SEO team for agencies, under your name"; "white-label" may be used too (e.g. in the approach email), never both in one message.
- [done P3b] Oleh, 27 Nov: agency proof: Metro may say IT Force already works behind other agencies, but only VAGUELY ("we already work behind a few agencies"); no numbers, countries, durations or names of partner agencies. Industry proof comes from IT Force's own case pages matched to the agency's client niche and the service.
- [done P3b] Oleh, 27 Nov: Artem's Linked Helper invitations were EMPTY. So the LinkedIn intro must not imply prior contact: DevScout's rule for blank-invite acceptances (greeting + one rotated line such as "glad to be in your network" / "good to be in your network"; never "thanks for connecting", "good to meet you", "following up"), then their role, one line on what we do tied to their business, a neutral rotated close; no question, no pitch, under 50 words. Built by code from the role, like DevScout's buildLinkedInIntro().
11. [done P4a] Campaign picker as CARDS, like DevScout's projects screen (baba-leada `src/components/ProjectsScreen.jsx`): when Metro has no campaign open, it shows a grid of campaign cards (name, line colour lime/cyan, segment and region, lead count, stage summary e.g. "15 shortlisted · 9 chains", last activity, status draft/running) plus a "+ New campaign" card; one click opens that campaign's Leads. The Leads tab keeps a small "All campaigns" link back to the grid (instead of the dropdown as the main way in). Combined with the "opens where I left it" rule: if a campaign was open last time, open it directly; the cards show only when none was open or it was closed. Seen 28 Nov: after a restart Metro landed on "Choose a campaign..." although a campaign had been open - check why the restore did not work.
12. [done P4a] Everything that shows a count opens what it counts: the "N hooks" cell (shortlist box and Leads table) opens the lead panel scrolled to its hooks; a row of the shortlist box opens the same lead panel (today only the main Leads table opens it). A plain-words tooltip on "Shortlist" and "Fit": "Shortlisted = enriched leads whose fit score is 50 or more; only they get hooks and chains."
13. [done P4a] One place for a lead's details (Oleh, 28 Nov): clicking a shortlist row or its hooks count today opens "Hooks and the stored evidence" far below the page, so he has to scroll to find it and cannot tell whose it is. Replace every such block with ONE lead panel that slides in from the right, fixed to the viewport (the page behind stays where it was), scrollable on its own, with the person and company at the top, tabs or sections Summary · Hooks (with evidence) · Chain, Prev / Next arrows (and keyboard up/down) to move to the next lead in the current list, and Esc / Close. The shortlist box and the Leads table both open this same panel; the old inline block goes away.
14. [done P4a] Oleh, 28 Nov: write a chain ONLY for a lead that has a channel now: a sendable email (verified or domain_ok) or a LinkedIn connection. Others show "waiting for an email" / "waiting for acceptance" in the Chain column and are not written. When a channel appears (a Linked Helper export brings an email or an acceptance), the lead becomes "ready to write" and the next "Write chains" click includes it (never written automatically: model calls stay a click). The Write chains label counts only leads with a channel ("Write chains (3 with a channel · 12 waiting)"). Note: of the 15 shortlisted on 28 Nov only 2 have an email (ATAK business, TISKON personal) and none is connected yet.
15. Oleh, 28 Nov: a lead that fails the AGENCY line is NOT dropped at once. Two-line check before any permanent drop: (1) "not an agency" (fit below 50 on agency rules, or a business that is clearly not a marketing agency, e.g. freehealth, Ayna Decors, Hammam Linen, Street Fight) moves the lead to "Check for Niche"; (2) score it with the NICHE line's fit rules (its company is the possible client itself: does it run or need Google Ads / SEO?). Niche fit 50 or more = add it to a Niche campaign (or a "Niche candidates" pool if no Niche campaign exists yet), keeping its Linked Helper state (connected) and email, shown with the cyan line colour; below 50 on BOTH lines = dropped for good (hard exclusion, never contacted, never re-imported). A lead with no company or no readable company (e.g. "Stealth Startup", no company) stays "Needs a company" instead of being dropped. The Leads table shows which line rejected it and why. Never automatic model spend: the Niche scoring is rule-based like the agency fit; anything needing the model stays a click.
16. [done P4a] Enrich card: when fewer leads are left than the smaller batch (e.g. 7 left), it shows two identical buttons "Enrich next 7" + "Enrich next 7". Show ONE button "Enrich the 7 left" instead (Oleh, 28 Nov).
17. Oleh, 28 Nov (feature, after 11-16): LinkedIn enrichment for leads that have a CHANNEL (a sendable email - business or personal, verified or domain_ok - OR a LinkedIn connection) AND are either shortlisted or unscored because no website was found (LinkedIn can supply the site; Oleh 28 Nov: email-only leads must not be left out). Never the whole campaign; leads with no channel wait until one appears. Per company, at most 1-2 LinkedIn visits, counted against the shared daily visit cap (40/day, Artem's account), reusing DevScout's extension scrapers (baba-leada `extension/`), not new ones. Reads, in value order: (1) open jobs on the company page - hiring a PPC / SEO / paid-media role is the strongest agency hook ("behind-the-scenes team instead of a hire"); (2) the company website from the company page (fixes "no website" leads, which get no fit score and no hooks); (3) headcount and its growth, specialties; (4) the person's last 2-3 posts (a personal hook, only if recent and on-topic). Each becomes a stored fact with its source and date, usable by hooks with evidence like every other hook. Never visits the same page twice within 30 days; a LinkedIn wall or limit pauses it, like DevScout's.
18. [done P4a, on Hunter instead of Apollo] Oleh, 28 Nov (feature): Apollo as an automated email-finding step, per lead with no BUSINESS email (none, or only a personal one), shortlisted first. Preferred route: Apollo's official API with Oleh's own key pasted in Settings (stored in .env / gitignored, never typed by Claude), one people-match call per lead, a button with the count and the credits it will spend (never automatic spend). Fallback only if the API is not available on his plan: the extension reads Apollo's page in his logged-in tab - check Apollo's terms first, since driving their UI by script may break them and risk the account. Result: a business email beats a personal one; source "apollo" shown on the email chip; verification status kept. First a free test on the 24 shortlisted to compare with Linked Helper before building. FOUND 28 Nov: Apollo's FREE plan has NO API access to people/match, bulk_match, mixed_people search or organizations (paid plans only). So: test via Apollo's own CSV enrichment in the web app (75 free credits/month); build the API step only if the test justifies a paid plan; until then Metro imports Apollo's enriched CSV like a Linked Helper export.
19. [done P4a] After a hooks run finishes, "Write hooks (8 shortlisted)" still says 8 although all 8 now have hooks (seen 28 Nov). The label must count only shortlisted leads WITHOUT hooks, refresh after the run, and grey out at 0 ("All shortlisted have hooks").
    - 28 Nov research: Hunter.io free plan = 50 credits/month WITH API access (Hunter help centre), Email Finder by name + domain, 1 credit per email found, verification 0.5. Anymail Finder: 100 one-time free credits, API on free. Plan: free test of Hunter (then Anymail Finder) on the leads with no business email via a small script reading HUNTER_API_KEY from .env; if the hit rate is good, build #18 on Hunter instead of Apollo.
20. [done P4a] Oleh, 28 Nov (feature): email finding without manual moves, inside Metro. (a) Linked Helper has NO public API to start campaigns and no web version found; it is a desktop app. But its campaign workflow has a "Send person to webhook" action (linkedhelper.com/integrations/webhooks). So Metro gets a local webhook endpoint (e.g. POST http://localhost:8000/api/metro/lh-webhook, a shared secret in the URL, kept in .env), and Artem's Linked Helper campaigns end with "Send person to webhook" after Data Enrichment and after an invite is accepted: Metro then receives emails, email type and connected status automatically, same matching as the CSV import (member_id / profile URL), never creating leads outside the campaign the CSV import would put them in. Check first that Linked Helper accepts a localhost URL (it runs on the same PC); if not, fall back to a tunnel only with Oleh's OK. The CSV import stays as a fallback. (b) Hunter (see 18) runs from Metro by button for leads still without a business email after Linked Helper. Order per lead: Linked Helper (free with his plan) -> Hunter (50 free/month) -> personal email only if nothing else. One "Find emails" button shows counts and credits before spending.
    - 28 Nov TEST RESULT (tools/hunter_test.py, Claude outputs/Hunter test results.csv): Hunter found a WORK email for 17 of 19 shortlisted leads that had none or only a personal one (14 "valid", 3 "accept_all" = catch-all domain, cannot be confirmed); 2 not found (Kenneth Bost, Daniyal Sanaullah). It replaced 4 personal addresses (Spera, Kanchwala, Rayes, Kujanek) with work ones. Cost about 17 of 60 free credits. Decision: build #18 on Hunter (free plan has API); Apollo dropped. Next task must also import this results CSV into Metro (email + source "hunter" + verification status; a work email beats a personal one; accept_all = not sendable without a check, like domain_ok).
21. [done P4a] Oleh, 28 Nov - email-finding policy (spend Hunter credits wisely): (1) Linked Helper Data Enrichment first, for everyone (free with his plan; arrives by webhook, see 20). (2) Hunter ONLY for shortlisted leads (fit 50+) still without a WORK email, best fit first. (3) ONE person per company: the highest-fit decision-maker (owner / founder / CEO / managing partner before other titles at equal fit); if Hunter finds nothing for them (a miss costs no credit), try the next person at that company; stop at the first work email found. Colleagues stay "held" like in chains. (4) The Find emails button shows companies, people and the credits it may spend, and the credits left this month (Hunter free = 50/month per its help centre; the account showed 60 remaining on sign-up). Never automatic spend. (5) Hunter Domain Search returns up to 10 emails per domain for 1 credit - consider it when the decision-maker is unknown.
22. [done P4b; the 50/50 test is a design note only] DECISION (Oleh, 28 Nov) - channel order for leads CONNECTED on LinkedIn: LinkedIn FIRST, email only if no reply (replaces P3b's mixed wave of intro + emails + pointer for connected leads). LinkedIn wave over about 2 weeks (10 working days): (1) intro, light, no pitch (code-built, as now); (2) a few working days later the observation + offer, shortened for chat (the hook email's content: stated fact, niche-specific reason, "behind-the-scenes Google Ads and SEO team under your name", one soft question); (3) short close with one easy way back. No reply after the LinkedIn wave -> the EMAIL wave starts, built on a DIFFERENT fact from the LinkedIn messages (ledger: nothing reused). A reply on either channel stops everything for that company (stop_company). Not connected = email wave only (unchanged); invited = email wave now (unchanged), and on acceptance no LinkedIn wave while the email wave is running. Why: the warmer channel first, one conversation in one place, Artem's email mailbox is not ready/warmed yet, simpler reply tracking. OPTION (later, Oleh decides): a 50/50 test on connected leads - half LinkedIn-first, half mixed - compared on replies after a month. Writing rules for both channels (Oleh's FIREBELLY review, 28 Nov): state the observed fact plainly ("your services cover social, creators, paid social and retail media, but not search") instead of vague praise ("strong on social and branding"); give a niche-specific reason (food and beverage: shoppers google "where to buy", Shopping and branded search turn a social campaign into a sale) instead of "I've seen that when an agency..."; no "Came across" opener. Queue: the task after P4a.
23. [done P4b] Found 28 Nov: 5 connected leads with real agency sites and business emails (Joe Freeman digitopia.agency, Bob Generale percepture.com, Gil Lantini growwithimg.com, Ilhami G. magnero.com, Bill Dinan streetfightmag.com) have NO fit score, so no hooks and no chain, because their 25 Nov website scan failed ("the site did not answer") and a failed scan counts as "enriched" forever, so no button re-tries it. Fix: (a) a failed scan is NOT "enriched": it shows as "site did not answer" in the table and in the Enrich card's count ("5 sites did not answer - Retry"); (b) "Retry website scan (N)" re-reads them (with a browser-like user agent and a longer timeout; then the browser reading as a fallback if the plain fetch is blocked); (c) a lead whose fit coverage is 0 is shown as "not scored: no website data", never as fit 0 / silently missing.
24. [done P4b] Oleh, 28 Nov (small wording fix, next task after P4a; do NOT edit writing.py while P4a is uncommitted): no false disclaimers. "No agenda beyond that" is untrue - we do have an agenda. In api/metro/writing.py INTRO_CLOSES replace "No agenda beyond that, just glad to be in touch." with "Just glad to be in touch." and add a lint rule (BANNED) for "no agenda", "nothing to sell", "not selling anything", "no pitch" and similar in every message the model or code writes. Chains already written keep the old line until rewritten: list the touches that contain it in the handoff so Oleh can rewrite or edit them before sending.
25. Oleh, 30 Nov: the presentation to his superiors moved to WEDNESDAY 2 Dec. The HTML showcase (generic outreach message vs Metro's) gets reworked only AFTER the planned builds are finished (P4a, then the fix task with #22 LinkedIn-first, the FIREBELLY writing rules, #23 retry scans, #24 no false disclaimers), so it shows the real final chains. Target: showcase ready Tuesday 1 Dec evening.
26. [built P5, 1 Dec: both wizards; first live sends by Oleh after Wednesday] DECISION (Oleh, 30 Nov) - LinkedIn Wizard and Email Wizard, built like DevScout's (Phases 4-5, now the next build after the Wednesday showcase).
    LinkedIn: Linked Helper STAYS for connect campaigns and Data Enrichment. The LinkedIn Wizard (Metro's own extension sender, DevScout's
    li-sender model and caps: 20 messages/day, 60/week, 3/hour, 9-18 weekdays; refuse if any earlier conversation; crash = unconfirmed,
    never retried; first launch = one watched message) sends the personalised messages to CONNECTED leads only - expected volume about
    100-150 messages a month out of ~1,000 connects. Several LinkedIn accounts, like DevScout (up to 3 messengers), each with its own caps
    and counters (metro_senders, role messenger / scraper). 2 more LinkedIn accounts will be added for SCRAPING only, each with its own
    daily visit budget, to raise the total scraping capacity (DevScout's per-account visit counting and monthly tally). Safety: one
    process per account per week (the existing week mode: a Linked Helper week or a Metro week), never Linked Helper and Metro on the
    same account in the same week; a setting for the safe limits.
    Email (settled earlier, METRO_PLAN "Email" row): the Email Wizard sends over IMAP/SMTP from the itforce.ua mailbox (hosting at
    Ukraine.com.ua; SPF, DKIM, DMARC pass; mail-tester 10/10), plain text, DevScout's safety model ported (test mode on by default, per-run
    limit, daily cap, 60-180 s gaps, stop at first error, fail-closed send log, idempotent per lead + step, scheduled sending in Kyiv time),
    own Message-ID and In-Reply-To threading, a copy to Sent via IMAP, inbox sweep for replies / bounces / auto-replies. Artem's NEW
    mailbox on that hosting is still to be created; it starts at 5-10 a day for two weeks. Several mailboxes allowed (metro_senders).
27. [done P4c] Found 30 Nov after the first big chain run (55 leads: 23 ready, 16 leads with flagged touches): most flags are FALSE POSITIVES of the
    chain checks, fix in the next small task: (a) `price` fires on "compare products and prices" - flag only a price or rate (a currency
    sign or a number with /hour, per month...), not the word "prices"; (b) `number` fires on a number inside the company's own name
    ("215 Marketing") - ignore numbers that are part of the company name or domain; (c) `delivery` fires on "demand jumps overnight" -
    match the delivery claim ("work done overnight", "overnight for you"), not every "overnight"; (d) `tagline` now contradicts the
    approved FIREBELLY rule (state the observed fact plainly, e.g. "your team already handles Shopify design, Google Ads and PPC") -
    flag only a quoted or near-verbatim slogan / meta description, not a plain list of their services; (e) `this_company` fired on a tip
    email opening "One setting that helps home services accounts..." - check the rule's trigger; (f) `names_list` for three CITIES is
    minor - allow places, keep the rule for client / brand names. Real ones stay: `call_ask`, `length` (L2 over 90 words).
    For Wednesday Oleh approves those touches with "Send anyway" or edits them in the panel.
28. [done P4c, except the clickable Write-card counts] Oleh, 30 Nov: he cannot see at a glance which leads have chains. Add a "Chain" column to the SHORTLIST box too (the same pill as the
    main Leads table: ready to review / do not send as is / approved / held / waiting for a channel / not written; a click opens the lead
    panel at its Chain tab), and a filter "Chain: any / ready to review / do not send as is / approved / held / waiting / not written" on
    the Leads table, plus counts in the Write card that are clickable and set that filter.
29. [done P4c] Oleh, 30 Nov: the P4c stepper becomes a METRO LINE. The five steps are stations
    on a line in the campaign's line colour (agency = lime #B8F82C, niche = cyan #37bbd5); passed stations filled, the current one a
    large ring with the wagon icon (brand/metro-wagon) above it, later ones hollow; each station's count under its name like a
    platform sign ("Shortlist · 79"); while a run is going, the segment between the stations it connects animates lightly (transform /
    opacity only). Metro opens each campaign on the step that needs Oleh next (e.g. Chains when chains wait for review), not on Import;
    runs keep going when he switches steps. Same look as the brand-refresh draft (docs/brand-refresh/Metro.dc.html).
30. [done P4d] Oleh, 1 Dec (cosmetic): the metro-line stations show a cyan rectangle (focus / hover outline box) around the station when hovered
    or clicked. Remove that frame: no outline box on hover or click; keep keyboard focus visible in a subtle way (e.g. the station ring
    thickens) so Tab still works.
31. [done P4d] Oleh, 1 Dec: messages must breathe - short paragraphs with blank lines (observation / why it matters / offer / question),
    none over ~45 words; 29 of 250 stored touches had a block over 55 words (Brian Dordevic's L2/L3). And the LinkedIn case line
    ("For your legal clients:" then the URL two lines below) reads as a dangling sentence: use the email shape "<case title>: <url>".
32. [done: second half P4d; the hyperlink P5 (renderer, multipart; Gmail rendering not checked live)] Oleh, 1 Dec (in P5, parked in METRO_TASK_NEXT_P5.md, Part A items 7-8): case studies in emails as a HYPERLINK on natural words
    ("Here's a similar case: <link>Google Ads for a refrigerator repair service</link>"), not a bare URL under the signature and not a
    PDF: multipart email (plain text + minimal HTML, no images or tracking); LinkedIn keeps "<case title>: <url>" (no hyperlinks there).
    And a second, different matching case in Email 3 when one exists (e.g. HVAC/plumbing + refrigerator repair for home-services
    agencies); never the same case twice in a wave, at most one case link per email.
33. [done P4d, see DESIGN.md section 25 "How P4d built it"] DECISION (Oleh, 1 Dec) - the VOICE PASS, a rule for all future chains (task P4e, collected with more fixes from Oleh's review):
    Structural AI tells to avoid (prompt + checks where a string check is honest): (1) explaining their own business to them (an agency
    for plumbers knows homeowners google plumbers) - say what WE see from our own work instead; (2) staged hypothetical scenes ("When a
    pipe bursts..., the homeowner googles..., and the business that ... gets the call"); (3) balanced pairs and triads everywhere ("X or
    Y", three-item lists); (4) "not just X but Y" / "it's less about X and more about Y"; (5) a stock softener on every question ("Just
    curious," "Out of curiosity,") - at most once per chain, most questions plain; (6) tidy moral endings; (7) even sentence lengths -
    vary them, a short sentence next to a long one. Extended word list: crucial, vital, robust, streamline, elevate, unlock, tailored,
    seamless, leverage, navigate, landscape, game-changer, "don't hesitate", "I'd love to", "excited to", moreover, furthermore,
    "it's worth noting", "that said". Human markers to ask for: assume they are the expert; one specific detail from our own work; plain
    verbs; uneven rhythm; a small honest admission is fine. Claims about our own work must stay true (say "we've run Google Ads for
    repair and home-service businesses", never an inflated "a lot of").
    APPROVED EXAMPLE (Oleh, 1 Dec), Brad L. / NetConnect Digital Agency, Email 1 - use it as a model in the prompt:
      "Hi Brad,
       Saw that most of NetConnect's clients are home services: movers, HVAC, plumbing, roofing.
       We've run Google Ads for repair and home-service businesses, often behind other agencies' names. Those accounts are steady until
       the weather turns, and then everyone needs more at once.
       If search ever gets more than your team can carry, we could take it on under your name.
       How do you handle it when several of those clients want more at the same time?
       Artem"
    Rewrite the unapproved drafts after it (one Write chains click, model calls).
    P4e notes (Oleh's review, 1 Dec, continued): (a) Eric Ritter / Digital Neighbor, Email 2 opened "Your family law SEO case study sits
    under Paid Media, next to a Google Ads one for ecommerce" - a fact about how their SITE is organised (menus, categories, page
    placement, footers) is never a hook: facts must be about their clients or their work and must lead to the offer. (b) The approach
    email's delivery paragraph is near-identical in every chain (under your name / never contact your client / European time zone /
    done by morning / behind a few agencies): keep the facts, vary the wording per chain, keep it to 1-2 sentences. Suggested shape:
      "Hi Eric, / Saw you've done SEO for a family law firm. Law firms usually want Google Ads running next to it, and that's the part we
       can take off your plate. / Everything goes out under Digital Neighbor's name, and we never talk to your client. Send us one
       account you're stretched on and we'll scope it, or start with a free pilot audit under your brand. / Which part of a law firm
       account takes your team the most time? / Artem"
    (c) Eric Ritter, Email 3 (the "value / tip" email): "add negatives like salary, jobs, school..." teaches a PPC agency PPC basics =
    tutoring the expert, and the question ("how do you handle negative keywords?") reads like a quiz. DECISION for the AGENCY line: no
    tip email at all. Email 3 instead carries the SECOND, different matching case (METRO_PLAN 32) with one plain line on what kind of
    work it was (only what the case page says, never invented detail), plus a soft close; no question required. Tips stay allowed for
    the NICHE line, where the reader is a business owner, not a marketer. Shape:
      "Hi Eric, / One more from our side, since you work with law firms: <case title as a link>. / If a law firm client ever needs more
       than your team has hours for, I'm here. / Artem"
34. Oleh's answers to P6's questions (3 Dec), queue for P7:
    (1) Niche check: ONLY non-agencies can become Direct candidates; a rejected lead that sells marketing itself is dropped
        from the Direct pool (it stays rejected on the agency line).
    (2) Prospect cards get a DEFAULT next step "Look at them: reach out personally?" due 90 days after the card is made, and
        only for leads NOT in an ongoing wave or rest: while a lead's chain is written, scheduled, sending or resting, the
        reminder is held and its date moves to 90 days after that wave or rest ends. No "due today" noise for leads already in
        play. Oleh can change or clear the date on the card.
    (3) Catch-all emails stay NOT a channel until Oleh clicks "I verified it" (for now; review with the 25 Dec email decision).
    (4) Posts window: planning chat's call, keep 90 days.

35. (Oleh, 5 Dec) Agency rule: a company with "Agency" or "Marketing" in its NAME counts as an agency automatically.
    "Media" / "Digital" alone stay "Agency? Check by hand". Claude Code's own P7 decisions (A a-e, B a-f, C a-e) are accepted.

36. (Oleh, 15 Dec) Backed claim: IT Force already works white-label behind a few agencies ("we already work behind a few
    agencies" is true). Use it at most once per wave, rotated with other delivery lines.

37. [done P8, 15 Dec] The same client's case is linked once per lead, in all waves; a sector claim needs a stored case of that sector
    AND service; one client niche and one service per wave, taken from client facts, never menu word counts; a likely service gap
    drives the angle but is never asserted; white-label vendors to agencies are not a fit. Item 36 is enforced: at most once per
    wave, rotated. Details: DESIGN.md 25, "How P8 built it".
38. [done P9, 16 Dec] An agency fact is used only with a sentence that ties it to the offer (never their own ads, badges, a rating,
    a profile category, their location or age); the offer said once per wave; one call to action; the case in THE sentence code
    builds ("conversions grew 85%", "about 15x"), before the call to action, never the opener; no store case for a service niche; no
    niche from one title; the LinkedIn link on its own last line; "Rewrite chain" on the Review chains card (R). Details: DESIGN.md
    25, "How P9 built it".

39. (Oleh, 18 Dec) The last message of every wave (Email 3 / L3) is a short close with NO new fact (2-3 sentences, one easy
    reply, rotated hand-made variants). A wave needs 2 usable facts (messages 1-2). The strongest founder-background fact opens
    message 1. Supersedes P6 Part A's "E3: short close on a fact".

40. (Oleh, 18 Dec) No probing closing questions ("How do you handle it when ..."). Message 1 ends with a warm line plus an offer
    to send case studies and a sample of our reporting; message 2 keeps one ask (scope one account / pilot audit); the last
    message is the short close (39).

41. (Oleh, 22 Dec) A wave may be written with ONE strong fact (a named client, a published result, an open role for the offered
    service) when message 2 has a fitting case of ours. Otherwise 2 facts stay the rule. Supersedes item 39's "2 usable facts" for that case.
42. (22 Dec, planning chat) A case result is told only with the service its page ties it to; a combined case is told as combined.
