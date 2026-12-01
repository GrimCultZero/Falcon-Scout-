# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P5 (Email Wizard on IMAP/SMTP + LinkedIn Wizard on the Metro extension, both ported from DevScout; Part 0 small fixes first) · Written: 2026-11-30 22:00 Kyiv, Part 0 added 2026-12-01 16:00

## How to work
Read CLAUDE.md, METRO_PLAN.md in full (the "Email" row, Phases 4 and 5, the week-mode rules, items 22 and 26), DESIGN.md, and the
newest METRO_HANDOFF.md entry (P4b). Branch metro/phase-5 from main. Start right away, no plan approval. Decisions and questions go
into the handoff. Stop and ask only if something would break a Hard rule. Browser checks ONLY through tools/scratch_check.py with a COPY.
TIMING: Oleh presents on Wednesday 2 Dec. NOTE (1 Dec): the CLI bridge's Claude login has a payment past due, so model calls fail until Oleh renews it; this task needs no model call (tests use fakes). Work on the branch; merging to main is
fine, but write in the handoff that Oleh restarts the app on the new code only AFTER Wednesday. Never touch the live DB.
Do Part A first and finish it (tests, handoff section) before Part B. If the session runs short, stop after A with a full handoff:
a solid Email Wizard beats two half wizards.

DevScout is Oleh's code (C:\Users\syzov\baba-leada), copy freely. Study before porting:
- Email: `gmail-sender.js` (safety model: TEST MODE, per-run limit, daily cap, gaps, stop at first error, fail-closed send log with
  temp + fsync + .bak, idempotent per lead + step + action), `gmail-scheduler.js` + `src/utils/gmailSchedule.js` (scheduled sending,
  Kyiv time, snapshot of rows), `src/utils/mailSweep.js` + `replyTriage.js` + `replyKeywords.js` (replies, bounces, auto-replies,
  opt-outs), `src/components/GmailSenderPanel.jsx` and `CampaignTab.jsx` (front page of campaigns, campaign workspace, pre-flight,
  SendProgress), docs/gmail-sender.md and docs/scheduled-sending.md (every rule and every past bug: read "Damaged send log",
  "What counts as a reply", "Lost connection pauses a send", "Bounce report").
- LinkedIn: `src/components/LinkedInWizard.jsx`, `src/utils/liCampaigns.js`, `extension/li-limits.js`, `li-sender.js`, `li-tally.js`,
  `li-page-actions.js`, `li-cdp.js`, `src/components/LiBudget.jsx`, `ReplyCheck.jsx`, the CLAUDE.md section "LinkedIn sender, header
  budget, LinkedIn Wizard", and docs/handoff-devscout.md entries on accounts, the monthly tally and the visit cap.

## Part 0 - two small fixes from the P4d questions (Oleh accepted the planning chat's answers, 1 Dec) - do these FIRST
1. Hooks that are not about the agency's clients or work are not usable facts, like the site-layout ones: directory / review-site
   profiles ("showcase on Upwork, UpCity, Clutch, Dribbble"), street addresses and office locations ("a Chicago studio on N Michigan
   Ave"), awards badges, follower counts. Drop them at the hook stage (stored with the reason, not shown as hooks to write from);
   tests with Brian Dordevic's two examples.
2. A second case for the agency Email 3 must be CLOSE to the client niche, not just share a tag: when the best second case is far
   from it (FIREBELLY food-and-beverage brands -> "an Irish pub in Switzerland"; Brian law firms -> "Online service for masters
   search"), Email 3 falls back to the short follow-up on the next unused fact. Define "close" in code (same niche tag AND a shared
   service or client type), test with these two examples and with Brad's refrigerator repair case (kept).
Commit Part 0 on its own before Part A.

## Part A - Email Wizard (Metro tab "Email Wizard"; Phase 4 items 1-4 and 7)
Transport: IMAP/SMTP on the itforce.ua mailbox (hosting at Ukraine.com.ua; SPF/DKIM/DMARC pass). The mailbox password is entered by
Oleh in Metro Settings and stored in `.env` (never typed by you, never logged, never committed, never in the DB or a response).
Several mailboxes may exist (metro_senders, kind mailbox). Artem's new mailbox is not created yet: everything must be testable with
any SMTP/IMAP account Oleh enters later, and with a local fake SMTP/IMAP server in tests.
1. Sender (`api/metro/mail/`): DevScout's safety model ported to Python: TEST MODE ON by default and server-owned (only the test
   addresses set in Settings are reachable; re-checked for every message), per-run limit, daily cap per mailbox (setting; new mailbox
   default 5-10 a day for two weeks, then 20-30), random 60-180 s gaps, stop at the first real error, a send log that fails CLOSED,
   idempotent per lead + step. Plain text. Own Message-ID per email; a follow-up in the same thread replies with In-Reply-To and
   References to the stored Message-ID; a copy goes to Sent via IMAP APPEND. Signature from Settings.
2. What can be sent: only APPROVED chains (or Send anyway with its date), only sendable addresses (verified or domain_ok; catch_all
   only after "I verified it"), never a suppressed address, never a company with a reply (stop_company). Email waves marked
   only_if_no_reply (P4b, connected leads) wait until the LinkedIn wave is over with no reply.
3. Scheduler: dates from the chain (working days, Kyiv time); "Send due now" and "Schedule at <Kyiv time>"; runs only while the app
   runs; a schedule keeps a snapshot and is skipped if the chain changed (DevScout's reconcile rule). Nothing ever sends by itself
   without a schedule Oleh set.
4. Inbox sweep (IMAP, while the app runs, every 15 minutes and on a button): replies (match by In-Reply-To / References, then by
   address), hard bounces (suppress that ADDRESS only, never the company), auto-replies (not replies), opt-outs (hard suppression).
   A real reply stops every channel for that company and creates / updates the CRM card. DevScout's keyword lists, five languages.
5. UI, like DevScout: a front page of email campaigns (cards: name, mailbox, sent / due / replies / bounces, Sending now N/M with a
   bar), a campaign workspace (rows = email touches with lead, step, subject, due date, status, reason for every skip), Preview,
   pre-flight (test mode, cap left, replies found, sendable addresses), Send due now, Schedule, Stop (never disabled). A campaign is
   made from the Leads page's approved chains ("Create email campaign (N approved)"). Progress in the header strip; every run ends
   with a notice. Settings: mailboxes (host, ports, user, password field that writes to .env, test addresses, daily cap, signature),
   Test connection (SMTP login + IMAP login, no send), TEST MODE switch with a confirm to turn it off.
6. Accept when (tests with a fake server; nothing sent to a real address): a 3-email chain threads (Message-ID / In-Reply-To /
   References right); test mode blocks a non-test address even if the client sends it; the daily cap and the gap hold; a damaged send
   log refuses to send; a planted bounce, an out-of-office and a reply are classified right; a reply stops the rest for that company.

7. Case links as HYPERLINKS (Oleh, 1 Dec; METRO_PLAN 32). Send each email as multipart/alternative: the plain-text part as today, plus
   a minimal HTML part (no images, no styling, no tracking, no unsubscribe pixel) where the case is a link on natural words inside the
   message instead of a bare URL under the signature: e.g. "Here's a similar case: <a href=url>Google Ads for a refrigerator repair
   service</a>." The plain-text part shows the same sentence with the URL in brackets. The chain writer marks the anchor phrase; the URL
   is still attached by code only, never written by the model. No PDFs. LinkedIn cannot carry hyperlinks: there the "<case title>:
   <url>" line stays (P4d shape). The review card shows the email as it will look (anchor underlined). Test that Gmail renders it.
8. [done in P4d, for the AGENCY line: Email 3 carries the second case, no tip email] A SECOND case in the wave when one exists (Oleh, 1 Dec): the approach email carries the best-matching case; Email 3 (the value /
   tip email) carries a DIFFERENT matching case when the case list has one for the same client niche (e.g. HVAC / plumbing and
   refrigerator repair for a home-services agency), never the same case twice in a wave, at most one case link per email. The email
   wave after a LinkedIn wave keeps P4b's rule (its cases differ from the LinkedIn one). Applies to new chains; existing drafts get it
   on the next Write chains click.

## Part B - LinkedIn Wizard (Metro tab "LinkedIn Wizard"; Phase 5)
Decision #26: Linked Helper stays for connect campaigns and Data Enrichment. The LinkedIn Wizard sends the personalised LinkedIn
waves (L1-L3 from P4b) to CONNECTED leads only, through Metro's own extension (metro-linkedin/, today "Metro LinkedIn Scraper"
0.2.0; rename it "Metro LinkedIn" and bump the version). Expected volume about 100-150 messages a month.
1. Port DevScout's sender into the Metro extension: caps (20 messages/day, 60/week, 3/hour, 9-18 weekdays in the account's local
   time; settings with DevScout's hard maxima), never send if ANY earlier message exists in the thread, not 1st degree, the employer
   does not match, or anything is unreadable; a crash mid-send = UNCONFIRMED and never retried; the first launch of a campaign sends to
   ONE lead so one message can be watched; dry-run mode. One step per launch, one confirmation.
2. Accounts (several, like DevScout): metro_senders rows of kind linkedin with role messenger or scraper. The extension detects which
   LinkedIn account its Chrome profile is logged into and reports it; each account has its own counters (messages, visits, the monthly
   tally by page kind, as DevScout's li-tally) and its own caps. Up to 3 messengers. Scraper accounts (2 more coming) have a daily VISIT
   budget each, used only for scraping jobs; the backend hands a job only to an account with budget left. One Chrome profile per
   account (DevScout's two-window model); the header shows each account's numbers ("this window" for the live one).
3. Week mode per account (extend the existing global switch): an account is in a Linked Helper week or a Metro week; in a Linked
   Helper week Metro issues no LinkedIn job and sends no LinkedIn message from that account. Never both on one account in one week.
   A setting for the safe limits. Explain the rule in one plain line next to the switch.
4. Reply check through the Messages page by name (0 profile visits, its own conversation cap, as DevScout's ReplyCheck). A reply on
   LinkedIn stops the email wave for that company and vice versa (stop_company).
5. UI, like DevScout's LinkedInWizard: campaign menu on the left that keeps campaigns after launch, a budget strip per account, a table
   of leads with L1-L3, their dates and status, launch buttons with one confirmation, Check for replies. A campaign is made from the
   Leads page's approved chains of connected leads. Linked Helper's CSV export stays as an alternative.
6. Accept when: the extension's limit logic is unit-tested (DevScout's li-limits tests ported); the wizard is browser-checked on a COPY
   with the extension in dry mode where possible; say plainly what could not be exercised (a real LinkedIn send needs Oleh's logged-in
   Chrome). First live send = one watched message, done by Oleh after Wednesday.

## Done means
- Tests for every rule above (Python for the backend, the extension's pure modules under node). tools/scratch_check.py on a DB COPY for
  both wizards' screens.
- Handoff entry in METRO_HANDOFF.md: what was built, what was not and why, decisions made on your own, questions, and what Oleh does
  by hand (after Wednesday: restart; enter the mailbox in Settings; Test connection; one test-mode send to his own address; reload the
  extension; log each LinkedIn account into its own Chrome profile; the one watched LinkedIn message).
- Commit on the branch, merge to main, push. `git add -u` plus new files BY NAME; never `git add -A`; never commit `.env`,
  `*.local.json`, `u.db` or any DB.
