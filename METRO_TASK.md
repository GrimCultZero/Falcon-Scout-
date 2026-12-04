# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P7 (Oleh's 3 Dec answers, the pre-campaign spam test, the mini-audit draft) · Written: 2026-12-04 18:40 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md in full (item 34, Phase 4 item 6, Phase 6 item 3, Hard rules), DESIGN.md's Metro sections, the
newest METRO_HANDOFF.md entry (P6) and PLANNING_CHAT_HANDOFF.md. Branch metro/phase-7 from main. Start right away, no plan
approval. Decisions and questions go into the handoff.
Do the Parts IN ORDER; after EACH Part commit, merge to main, push, and append a short section to the handoff entry. If the
session runs short, stop after a finished Part with a handoff saying exactly where the next session starts.
Never touch the live DB; browser checks only via tools/scratch_check.py on a COPY.
NOTE: the CLI bridge's Claude login has a payment past due, so model calls fail. NOTHING in this task may need a live model call
(tests use fakes; everything here is rule-based).

## Part A - Oleh's 3 Dec answers (METRO_PLAN 34)
1. Niche check, non-agencies only. Change P6 Part C: a lead that IS a marketing agency but scores under 50 on the agency line is
   dropped as now; it is NEVER routed to the Direct line. Only leads that are clearly NOT marketing agencies go to "Check for the
   direct line". When the rules cannot tell (agency or not), the lead shows "Agency? Check by hand" and goes nowhere until Oleh
   picks "Agency" or "Not an agency" in the lead panel (stored, with date). The Leads table says which applies. Fix any lead P6
   already routed wrongly (a Direct candidate that is an agency goes back, and says why). Tests.
2. Prospect cards get a DEFAULT next step "Look at them: reach out personally?" due 90 days after the card is made. Only for leads
   NOT in an ongoing wave or rest: while a wave or rest runs, the reminder is held and its date moves to 90 days after that wave or
   rest ends. It never overwrites a next step Oleh set; a reply turns the card into a CRM card and an opt-out removes it (as P6).
   It shows in the "due today" pop-up like any other step. Tests for: new card, card in a wave, card in a rest, wave ends, Oleh's
   own step kept.
3. Catch-all emails are NOT a channel until Oleh clicks "I verified it" on the lead (stored with date and who). Until then the lead
   counts as having no email (LinkedIn-only or no channel), and the lead panel says "Catch-all: not used until verified". Leave a
   note in the code and DESIGN.md: review with the 25 Dec email-verification decision.
4. LinkedIn posts window: only posts from the last 90 days count as facts for hooks (P6 Part F). Older ones are kept but unused.

## Part B - the pre-campaign spam test (METRO_PLAN Phase 4 item 6)
Before a campaign's FIRST email send from a mailbox, Metro sends one test email and refuses to start sending until it has a pass.
1. The test email is a real E1 from THIS campaign (one approved chain, Oleh picks or Metro takes the first), rendered exactly as it
   will go out (same subject, body, signature, case-study hyperlink), sent to Oleh's own check addresses. Settings gets a list of
   check addresses (Oleh enters them; suggest one Gmail and one Outlook). TEST MODE allows only these and his own addresses, as now.
   It counts toward the mailbox's daily cap and is logged in the send log like any send.
2. Where it landed. Default: MANUAL. Metro shows "Open your check inbox and tell me where it landed: Inbox / Promotions / Spam /
   Not arrived". Optional: if Oleh adds a check mailbox in Settings > Mailboxes with role "check" (IMAP, he enters the password),
   Metro reads it itself (finds the message by its Message-ID, reports the folder, and reads the Authentication-Results header:
   SPF / DKIM / DMARC pass or fail). Gmail's Promotions tab is not visible over IMAP: say so, and treat it as "Inbox, check by hand".
3. Verdict: Inbox = pass. Promotions = warning, Oleh may confirm and start. Spam, Not arrived after 30 minutes, or any
   SPF / DKIM / DMARC fail = REFUSE (fail closed), with what to fix. A pass is valid for 7 days, per mailbox and campaign; a mailbox
   change or an edit to the campaign's E1 template shape needs a new test.
4. Free checks in code, shown with the verdict: a DNS lookup of the sending domain's SPF and DMARC records (present / missing);
   the message itself: link count (more than 2 = warning), any attachment, image-only body, ALL CAPS subject, words from a small
   spam-trigger list (keep the list in one file). No paid or outside checking service (Hard rules).
5. The campaign's Send button and the scheduler both check for a valid pass; the scheduler never starts without one.
Tests: every verdict, the 7-day expiry, a mailbox change, the scheduler refusal, the DNS check with fakes.

## Part C - the mini-audit draft (METRO_PLAN Phase 6 item 3)
The Direct line's chains promise a free mini-audit. Metro drafts it from what it ALREADY stored, for the team to finish.
1. A "Mini-audit draft" button on a Direct-line lead and on its CRM / prospect card. Rule-based, no model call, no new scraping.
2. The draft (one page): who it is for; what we checked, each with source and date (website scan, Ads Transparency, Business
   Profile, LinkedIn facts, hooks); what we found, each line tied to a stored fact; why it matters in plain words (a fixed wording
   per finding type, kept in one file, no invented numbers); 3 quick wins picked from the findings; "Check by hand before sending"
   (Ahrefs, page speed, Search Console if they give access, anything not scanned). Missing data = "Not checked yet", never a guess.
   The P4d voice rules apply to the fixed wordings.
3. The team edits it in Metro (stored, hand edits kept); statuses Draft -> Finished -> Sent (date). Export: copy as text and a
   print / PDF view in IT Force colors (no red). A matching IT Force case study can be added from the existing case list.
4. A CRM card whose reply asks for the audit links straight to its draft.
5. Agency line: NOT now (their pilot audit is for a client of theirs we have no data on). Say so in DESIGN.md.
6. Leave a disabled "Polish with Claude" button for later, with the reason shown (bridge unavailable), if it is cheap; else skip.
Tests: a lead with full data, a lead with almost none, the hand-edit kept on a redraw, no sentence without a stored source.

## Done means (per Part)
Tests for the Part's rules; a scratch_check on a COPY where a screen changed; a handoff section with what Oleh does by hand.
Commit, merge to main, push after each Part. `git add -u` plus new files BY NAME; never `git add -A`; never commit `.env`,
`*.local.json`, `u.db` or any DB.
