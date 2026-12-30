# Falcon Scout — Design Document
*(previously "Upwork Cockpit")*

**Last updated:** 2026-06-15
**Owner:** Artem Yatsuk
**Purpose of this file:** Capture every non-obvious decision, the architectural shape, the build sequence, and the negative-space choices ("we deliberately do NOT do X because Y") so future sessions can pick up without relitigating settled questions. Read this first whenever you open a new Cowork session on this project.

---

## 1. Product overview

Falcon Scout (by IT Force) is a local Windows tool that automates the front of the freelance pipeline for Artem (Google Ads / PPC / SEO specialist AND ecommerce web development — Shopify, WordPress/WooCommerce, OpenCart — 12 years in digital). It:

1. Listens to Telegram bot @OffersHunterBot for new Upwork job postings and persists them.
2. Enriches each job with deep client/job metadata scraped from upwork.com via a Chrome extension.
3. Lets Artem triage jobs in a 3-column dashboard: job details, Claude-generated fit analysis, Claude-generated proposal draft.
4. (In progress) Maintains a living knowledge base of Artem's case studies, sent proposals, client replies, and outcomes, and grounds Claude's analysis + proposals in that KB to eliminate hallucination.
5. (Planned) Tracks proposal outcomes (replied / interviewing / hired / ghosted) and feeds win-rate statistics back into the analyser so historically dead-end job shapes get scored lower.

The product is single-user, runs entirely on Artem's machine, and uses Claude as the language model via the Anthropic API.

---

## 2. Architecture and stack

| Layer | Tech | Port / Path |
|---|---|---|
| Telegram capture | Python + Telethon | `listener.py` |
| Message parsing | Python (regex) | `parser.py` |
| Persistence | SQLite via SQLAlchemy | `upwork_jobs.db` |
| Backend API | FastAPI + Uvicorn | `http://localhost:8000` |
| Frontend | React + Vite | `http://localhost:5180` |
| Enrichment | Chrome extension (Manifest V3) | `upwork-enricher/` |
| LLM | Claude via Anthropic API, proxied through `/claude` | model: `claude-sonnet-4-5` |
| Launcher | `falconscout.bat` | — |

### Key files
- `api/main.py` — FastAPI app. Routes: `/jobs`, `/jobs/{id}`, `/enrich`, `/claude` (proxy).
- `db.py` — SQLAlchemy `Job` model. ~40 columns: core fields + enrichment (job details, activity, client).
- `parser.py` — Parses @OffersHunterBot messages into the Job dict.
- `listener.py` — Telethon listener, watches the bot's chat, calls `parse_message`, saves via `save_job`.
- `frontend/src/App.jsx` — Top-level layout.
- `frontend/src/components/JobList.jsx` — Left column, list of captured jobs.
- `frontend/src/components/JobDetail.jsx` — Center+right columns. Contains `AIAnalysisColumn` and `ProposalColumn`. Currently houses the entire prompt logic for analysis and proposal generation.
- `upwork-enricher/manifest.json` — Extension manifest, host permissions for upwork.com.
- `upwork-enricher/content.js` — Scrapes job detail pages, POSTs to `/enrich`.

### Conventions
- Backend reads `.env` at repo root (`ANTHROPIC_API_KEY`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `BOT_USERNAME`, `BOT_CHAT_ID`, `DATABASE_URL`, `SESSION_NAME`).
- All Claude calls go through `/claude` (CORS-safe proxy). Frontend never calls Anthropic directly.
- Job dedup key is `upwork_job_id` (the `~01abc…` ID extracted from the Upwork URL).
- The user's voice rules, profile facts, and per-call "My Rules" are currently inline in the React components' system prompts. This will change in Phase 4 (see Build Sequence).

---

## 3. Current state — what's working, what isn't

### Working
- Telegram listener boots, resolves @OffersHunterBot's chat ID, captures messages, saves to DB.
- Chrome extension scrapes both old (`/jobs/~id`) and new (`/nx/s/job-details-viewer/jobs/~id`) Upwork URL formats; manifest matches both.
- Enrichment fields land in the Job row and surface in the dashboard.
- Analysis: Claude scores APPLY / MAYBE / SKIP with reasons and red flags. Output is structured JSON parsed in the frontend.
- Proposal generation: Claude writes in Artem's voice (lowercase i, casual, no corporate signoffs, no upfront price quote, under 150 words). Custom user rules are stored in `localStorage` and appended to the system prompt.
- Three-column layout with draggable dividers; "Open on Upwork" button; My Rules panel.

### Outstanding bugs / friction
1. ~~**Telegram URL extraction is broken.**~~ **Fixed** in `listener.py` via `_extract_entity_url(message)` which checks `MessageEntityTextUrl`, `MessageEntityUrl`, and `message.buttons` (Telethon's accessor over `reply_markup`). URLs are normalized to `www.upwork.com`. Bonus mechanisms shipped alongside:
   - `catchup_missed_jobs` — on startup, fetches every bot message newer than the persisted cursor in `.last_bot_message_id` and saves any not yet in the DB. First run falls back to last 200. Ensures zero data loss across restarts.
   - `repair_missing_urls` — one-shot backfill: scans last 500 bot messages, extracts URLs, matches existing DB rows by job_id or fuzzy title overlap, fills `url` and `upwork_job_id`. Runs on each startup; no-op if all jobs have URLs.
2. **`/enrich` fallback for title-matching is brittle.** Because URLs were historically missing, the extension's `api/main.py` step 4 (3-word title-overlap heuristic) is still in place. Now that new jobs reliably get URLs and `repair_missing_urls` backfills old ones, the title-matching fallback should be hit much less often. Keep it as a safety net but expect ID/URL matching to dominate.
3. **"Open on Upwork" fallback search URL is wrong.** Path is `/nx/jobs/search/` but Upwork's actual search lives at `/nx/search/jobs/`. Inconsequential post-fix because the search fallback path almost never triggers now, but worth correcting opportunistically.
4. **My Rules persistence.** Rules live in `localStorage`, so they evaporate if the browser is cleared. Should move to DB once we have a settings table (or fold into `kb_entries` with `type=rule`).

### Pending fix definitions

**Listener URL extraction (Phase 1 of the build sequence below):**

```python
# In listener.py, alongside handle_job

from telethon.tl.types import (
    KeyboardButtonUrl, MessageEntityTextUrl,
    ReplyInlineMarkup,
)

def _extract_message_urls(msg) -> list[str]:
    urls = []
    # 1. Inline keyboard buttons (the "Open url" rocket button)
    rm = getattr(msg, "reply_markup", None)
    if isinstance(rm, ReplyInlineMarkup):
        for row in rm.rows:
            for btn in row.buttons:
                if isinstance(btn, KeyboardButtonUrl) and btn.url:
                    urls.append(btn.url)
    # 2. Message entities (hyperlinks on the title)
    for ent in (msg.entities or []):
        if isinstance(ent, MessageEntityTextUrl) and ent.url:
            urls.append(ent.url)
    return urls
```

Then in `handle_job`, after `parse_message(raw_text)`, if `parsed["url"]` is empty, fill from the first Upwork URL in `_extract_message_urls(event.message)` and re-derive `upwork_job_id` via `parser._extract_upwork_id`.

---

## 4. Strategic direction — knowledge-base-grounded analyser

### The thesis
The current analyser scores jobs using a 4-line profile in the system prompt. Proposals are written from a voice rules block. Neither references real Artem data. The result: Claude fills the gaps from its priors (= hallucinates). The fix is to ground every Claude call in a Knowledge Base containing real material — case studies, sent proposals, client replies, methodologies — and instruct Claude to refuse to invent claims not present in the KB.

### Misconception cleared up
Claude is **not** going to the internet in the current setup. There's no web tool wired into `/claude`. The hallucinations we see come from the model confabulating from training data when the prompt is thin. A KB fixes that, but the threat model is "fills gaps from priors" not "wanders off."

### Reframe on how proposals should use the KB
The KB is **context for composition**, not a phrase bank to copy from. Concretely:
- When generating a proposal, retrieve the 3–5 most similar past situations (similar job type, vertical, problem shape) and pass them to Claude as in-context examples.
- Claude composes a fresh proposal grounded in that material — it draws on patterns and real outcomes but does not lift lines verbatim.

Why not copy-paste:
- Clients on the same platform sometimes recognize boilerplate.
- Upwork's anti-spam can flag repetitive text across proposals.
- Lifted lines stop sounding like Artem and start sounding like a template.

### Scale and the no-RAG-yet decision
At current scale (single user, dozens of jobs/day, growing case study corpus), the entire KB fits in Sonnet's 200K-token context. We will **inject the whole KB (or a tag-filtered slice) into the system prompt on every call**. No embeddings, no vector store, no RAG library. We revisit only if the KB outgrows roughly 80K tokens, which is many months out.

### Anti-hallucination prompt instruction
Every Claude call that uses the KB must include (or equivalent):
> "Use only facts, claims, and case studies that appear in the KB above. If asked to support a point and the KB does not contain it, say 'no record of that' instead of inventing. Do not assume capabilities, results, or experience that are not explicitly stated."

---

## 5. The Knowledge Base — content sources

### Bulk import (one-time)
- **itforce.ua** — full crawl. Case studies, articles, methodologies, service descriptions, "how we approach X" pages. Saved as KB entries with `type=scraped`, tagged by topic, with `source_url` preserved.

### Continuous capture (automated where possible)
- **Every sent proposal** — when "Generate proposal" is clicked and the result is used (we need a "mark as sent" action), save the final text as a KB entry of `type=sent_proposal`, linked to `job_id`.
- **Proposal outcomes** — status updates from scraping `/nx/proposals/` (see Section 6). Updates the `status` field on the corresponding proposal record.

### Continuous capture (manual, weekly cadence acceptable)
- **Client replies** — Artem pastes them into a textarea on the job card. Saved as `type=client_reply`, linked to `job_id` and the corresponding sent proposal.
- **Ongoing chat threads** — Artem pastes longer conversations weekly. Same path.
- **Free-form notes / lessons learned** — text editor in the KB tab. Saved as `type=manual`.

### Manual additions Artem should seed at launch
Before the analyser/proposal generator can lean on the KB, it needs minimum content:
- About-me / capabilities (services, depth in each, what he refuses)
- Pricing logic per service type and minimums
- Tools and why (e.g. "I use Optmyzr for scripts, not Adalysis because…")
- Red-flag patterns he's learned ("US-only on PPC often means agency-front")
- Verticals he's strong / weak in
- 5–10 of his best past winning proposals (with context and outcome if known)

Without seed content, the KB tab is a feature with nothing useful inside. This is on Artem, not on code.

---

## 6. Outcome data — definition and capture

### What "outcome data" means
Anything that tells us whether a proposal moved a client toward hiring or died. Three levels of granularity:

**Minimum viable (binary):** Did the client reply, yes or no. Reply rates are ~10–20% platform-wide, so this single bit already discriminates strongly.

**Ordinal (the funnel) — what we will actually track:**
- `draft` — generated but not yet sent
- `sent` — submitted to client
- `viewed` — client opened the proposal (Upwork surfaces this)
- `replied` — client sent a message back
- `interviewing` — Upwork interview started
- `hired` — contract awarded
- `declined` — explicit rejection
- `ghosted` — replied once then stopped
- `expired` — job closed / proposal expired without reply
- `withdrawn` — Artem pulled it

**Qualitative (upside, where capturable):**
- Text of the client's first reply
- Whether client pushed back on rate
- Contract value if hired
- Free-form notes

### What's scrapable from Upwork
The Chrome extension can extend to three new surfaces, in order of value/effort:

1. **`/nx/proposals/` (the list page)** — every proposal's current status badge. **Highest value, lowest effort.** One content script, fires on visit, scrapes the table, POSTs each row to `/proposal-status`. Artem visits the page once a day; statuses update automatically. **Build this.**
2. **Individual proposal detail page** — cover letter text and the client's first reply if visible. Fires on visit. Captures the qualitative layer for free. **Build this.**
3. **`/nx/messages/` (threads)** — full conversation. Each room is its own SPA with infinite scroll and lazy hydration. **Permanently descoped — see decision below.**

### What stays manual
- Final outcome corrections when scrape misses (e.g., off-platform hires)

This hybrid is the explicit decision: scrape what's cheap, no Upwork API dependency.

### ❌ Client chat scanning — permanently descoped (decided 2026-05-30)

The outcome-aware scoring and generator use cases only need three things per proposal:
1. Job features (category, rate, spend tier, country) — in job snapshot
2. Outcome status (replied/hired/ghosted) — tracked via proposals table
3. Cover letter text — saved at submit time

None of that requires the client chat thread. Reading `/nx/messages/` was originally planned for a "learn from every conversation" vision, but for the concrete use cases now built (stats injection into analyser, similarity-ranked past proposals for generator), the chat is noise — you learn that a client ghosted from the status update, not from reading their silence.

The `/nx/messages/` scraper is the most complex piece of the extension (infinite scroll, lazy SPA hydration, per-room routing) with the worst effort-to-signal ratio. It is explicitly not going to be built.

If Artem wants to capture a particularly valuable client reply or conversation insight, the path is: paste it manually into a KB entry of `type=client_reply` or `type=note`. That's sufficient — the distillation flow (Phase 2.5 chat window) can then turn it into a KB entry. Automated scraping of every message thread adds complexity with no measurable improvement to proposal quality at current scale.

---

## 7. Analyser feedback loop — outcome-aware scoring

### Approach
**Do not train an ML model.** Volume is too low for it to converge, and a learned-weight model is opaque to debug. Instead: compute simple win-rate statistics over the historical proposals + outcomes, bucketed by job features. Inject those stats into the analysis prompt as plain language. Let Claude factor them into the verdict like any other piece of context.

### Feature buckets to track
- Country (e.g. US, EU, other)
- Rate band (e.g. <$30/hr, $30–60, $60–100, >$100, fixed)
- Client total spend tier (e.g. $0, <$1k, $1k–10k, $10k–100k, $100k+)
- Payment verified (Y/N)
- Has screening questions (Y/N)
- Category (top-level)
- Proposals already submitted on the job at capture time (low / medium / high)

For each bucket combination with ≥N samples (N=5 to start), compute:
- Reply rate = `replied / sent`
- Hire rate = `hired / sent`
- Baseline reply rate (Artem's overall) for reference

### Wire-up
In the analysis call's system prompt, after the KB block:
> "Historical patterns for similar jobs (from Artem's own outcome data): country=US, rate $30–60/hr, client spend $10k–100k → 8% reply rate vs 23% baseline. Weigh this when judging APPLY/MAYBE/SKIP."

Claude already produces a numeric score, so it's well-suited to nudge the score down for cold buckets and up for hot ones.

### Why this is right for the scale
- Transparent: Artem can read the stats himself.
- Debuggable: bad scores are traceable to a specific bucket's signal.
- Self-correcting in days, not months.
- Zero new infrastructure.

---

## 8. Build sequence (seven phases)

Each phase has standalone value. We can stop after any phase and the system is strictly better than before. We tackle phases in order; do not skip ahead because dependencies stack.

### Phase 1 — Fix the listener URL extraction ✅ DONE
- Shipped in `listener.py` via `_extract_entity_url(message)` covering entities + inline buttons.
- Bonus mechanisms also shipped: `catchup_missed_jobs` (no-loss restart via persisted cursor) and `repair_missing_urls` (one-shot backfill on startup for jobs with NULL url).
- **Verified by:** next captured Telegram job has `url` and `upwork_job_id` populated; "Open on Upwork" opens the direct job page; existing NULL-url DB rows get backfilled on startup.

### Phase 2 — KB foundation
- New table `kb_entries`:
  | column | type | notes |
  |---|---|---|
  | `id` | INT PK | |
  | `type` | TEXT | `manual` / `scraped` / `sent_proposal` / `client_reply` / `note` |
  | `title` | TEXT | short label |
  | `content` | TEXT | markdown body |
  | `tags` | TEXT | comma-separated, simple for v1 |
  | `source_url` | TEXT nullable | |
  | `job_id` | INT FK nullable | links proposal/reply entries to a Job |
  | `created_at` | DATETIME | |
  | `updated_at` | DATETIME | |
- New endpoints in `api/main.py`:
  - `GET /kb` (list with optional `?type=` and `?tag=` filters)
  - `GET /kb/{id}`
  - `POST /kb` (create)
  - `PUT /kb/{id}` (update)
  - `DELETE /kb/{id}`
  - `GET /kb/bundle` returns the concatenated KB markdown ready to inject into a system prompt (parameterized by type/tag filters)
- Frontend "Knowledge Base" tab:
  - List view (search, filter by type/tag)
  - Markdown editor (textarea is fine for v1; can add a previewer)
  - Bulk-paste flow for manual entries
- **Acceptance:** Artem can add, edit, delete entries; `/kb/bundle` returns a coherent markdown blob.

### Phase 2.5 — Chat window (teach mode + per-job consultation)

Inserted between KB foundation and bulk import because the chat is the primary mechanism for *populating* the KB with high-quality seed content before automated scraping. Without it, KB curation is just typing into a textarea, which produces worse content than guided dialog.

#### Two scopes
- **Global "teach mode" chat** — no specific job loaded. For methodology articulation, case study capture, freeform knowledge dumps.
- **Per-job chat** — opened from any job card. Auto-loads the job + KB bundle. For deeper consultation than the canned analyser, multi-turn proposal iteration, and outcome debriefs.

Same underlying chat engine; the difference is the context loaded into the system prompt.

#### Hybrid distillation flow (the critical design choice)
We do **not** auto-save chat transcripts — that creates the same noise-corpus problem as auto-saving proposals without outcomes. Instead:

1. Conversation happens with full KB context loaded.
2. User clicks **"Distill to KB"** at any point.
3. Claude reviews the conversation and proposes 1–3 candidate KB entries — each with suggested `title`, `tags`, `type`, and clean `content` extracted from the dialog.
4. User reviews each candidate: accept, edit-then-accept, or reject.
5. Accepted candidates POST to `/kb` as new entries.

The chat itself remains ephemeral by default. Optionally a user can also click "Save full transcript" if they want raw history, saved as `type=chat_transcript`.

#### Use cases this unlocks (ranked by leverage)
1. KB curation / teach mode — fastest path to substantive KB content.
2. Multi-turn proposal iteration — "shorter," "less salesy," "lead with the dashboard insight."
3. Per-job deep consultation — beyond what the canned analyser surfaces.
4. Outcome debriefs — "client X replied this, didn't hire, extract the lesson."
5. KB rubber-ducking — "what's our pricing for a Shopify audit?" tests KB completeness.

#### Schema additions
Optional `chat_sessions` table (only if we keep transcripts):
| column | type | notes |
|---|---|---|
| `id` | INT PK | |
| `scope` | TEXT | `global` or `job` |
| `job_id` | INT FK nullable | set when scope=job |
| `messages_json` | TEXT | full conversation as JSON array |
| `created_at` | DATETIME | |
| `updated_at` | DATETIME | |

For v1 we can defer this table and keep chats only in-memory unless the user clicks "Save full transcript" (which would create a `kb_entries` row with `type=chat_transcript` and `content` = the rendered conversation).

#### Endpoints
- `POST /chat` — proxies to `/claude` but injects KB bundle into the system prompt and threads conversation history.
- `POST /chat/distill` — given a conversation, asks Claude to propose KB entry candidates; returns a JSON array of `{title, tags, type, content}` suggestions.
- (If `chat_sessions` is built) `GET/POST/PUT/DELETE /chat-sessions`.

#### Anti-hallucination still applies
Same system-prompt clause as analysis and proposal calls: "use only KB facts; say 'no record of that' otherwise." The chat is not exempt — it's the place where hallucination is most tempting and most damaging because it might propagate into a KB entry.

#### Internet access decision
The chat does **not** turn on web search by default. If we want it, we wire Anthropic's web-search tool into the `/chat` endpoint with a manual "🌐 search the web for this" toggle the user activates per query. Default off; otherwise Claude reaches for it reflexively and erodes the KB-grounding discipline.

**Acceptance:** Artem can hold a multi-turn conversation with the full KB loaded; can click "Distill to KB" and get reviewable entry candidates; can open a per-job chat that knows the job context.

### Phase 3 — itforce.ua bulk import
- One-off script `scripts/import_itforce.py`.
- Crawl sitemap or hand-curated URL list.
- For each page, extract title, body (strip nav/footer), POST to `/kb` with `type=scraped`, tags inferred from URL path / category, `source_url` preserved.
- **Acceptance:** all case studies and key articles from itforce.ua are queryable in the KB tab.

### Phase 4 — Wire KB into analyser and proposal generator
- Server-side: new helper that fetches KB bundle (default: all entries; can later filter by tags relevant to the job's category/keywords).
- Modify the analyser and proposal Claude calls so the KB bundle is **prepended to the system prompt**, before the existing instructions.
- Add the anti-hallucination instruction (Section 4).
- Move the user's "My Rules" out of `localStorage` and into the `kb_entries` table (or a small `settings` table), so they survive browser clears and are part of the KB by default.
- **Acceptance:** Analysis cites real case studies; proposals reference real numbers / past work; Claude says "no record of that" when asked about facts not in the KB.

### Phase 5 — Save-to-KB + outcome capture (refined 2026-05-18)

The unit of capture is the `proposals` row, *not* a separate KB section per status. Status is a column we filter on; entries never "move" between sections. The KB Tab will show proposals via a filter chip rather than treating "successful replies" as a different table.

#### Schema — `proposals` table
| column | type | notes |
|---|---|---|
| `id` | INT PK | |
| `job_id` | INT FK → jobs.id | the job this proposal was written for |
| `sent_text` | TEXT | the final proposal as Artem saved it (possibly hand-tweaked from the Generator's output) |
| `sent_at` | DATETIME nullable | when Save-to-KB was clicked (treat = "sent" for practical purposes) |
| `status` | TEXT | enum: `draft \| sent \| viewed \| replied \| interviewing \| hired \| declined \| ghosted \| expired \| withdrawn` |
| `status_updated_at` | DATETIME | |
| `client_reply_text` | TEXT nullable | first client reply, pasted or scraped |
| `contract_value` | TEXT nullable | if hired |
| `notes` | TEXT nullable | freeform, used for "why I'm proud of this," "what landed," etc. |
| `job_snapshot_json` | TEXT | **critical:** full JSON of the Job row's enriched fields at the moment Save-to-KB was clicked. The job row itself keeps evolving (re-enrichments, archives); this snapshot is what made the proposal contextually appropriate, so similarity matching later runs against the snapshot, not the live job. |
| `created_at` | DATETIME | |
| `updated_at` | DATETIME | |

#### Endpoints
- `POST /proposals` — create. Body: `{job_id, sent_text, status (default "sent")}`. Server-side: pull the current Job row, serialize the enriched-field subset, store as `job_snapshot_json`.
- `GET /proposals` — list with filters: `?status=`, `?job_id=`, `?awaiting_reply=true` (= `status==sent` and no `client_reply_text`).
- `GET /proposals/{id}`
- `PUT /proposals/{id}` — partial update. Supports `status`, `client_reply_text`, `contract_value`, `notes`, and edits to `sent_text` if user wants.

#### UI surfaces
1. **ProposalColumn (job detail view)** — after the user generates and tweaks a proposal:
   - **"Save to KB"** button. Posts to `/proposals` with the current text + `status=sent`. Server captures the snapshot.
   - After save: the column now shows the saved record with a **status dropdown**, a **"Paste client reply"** textarea, and a **notes** textarea. Edits PUT back to the same row.
   - If a proposal already exists for this job, ProposalColumn loads it instead of generating fresh.

2. **Outcomes tab (new top-level tab in the header)** — for managing replies without having to remember which job they belong to.
   - List of all proposals, default-filtered to **Awaiting reply** (`status=sent`, no reply text).
   - Filter chips: `All | Draft | Sent | Awaiting reply | Replied | Interviewing | Hired | Declined | Ghosted`.
   - Each row shows: job title, status badge, sent date, proposal preview.
   - Click expands inline: full proposal text, status dropdown, "Paste client reply" textarea, notes, save button.
   - This is the friction-reducer: when Artem gets a reply via email or Upwork inbox, he opens this tab, scans recent sends, finds the title, pastes the reply.

3. **Jobs sidebar — filter chip "Sent"** — adds a quick way to find jobs that already have a proposal attached (defers to the existing filter mechanism).

#### Why we don't ALSO write to `kb_entries`
We discussed dual-writing every proposal as a `kb_entries` row of `type=sent_proposal`. Decision: don't. Single source of truth in `proposals`. The `/kb/bundle` endpoint (and any future retrieval) reads from both tables and unions them in the bundle output. Reasons: (1) avoids sync issues if Artem edits a proposal; (2) status updates are atomic on one row; (3) the unified bundle is cheap to construct; (4) the KB tab can show proposals via a "Show proposals" toggle without us materializing them as separate KB rows.

#### Acceptance
- Every proposal Artem clicks Save-to-KB on lands in `proposals` with a job snapshot.
- ProposalColumn becomes a working record-keeper: status, reply, notes.
- The Outcomes tab lists all sent proposals, defaults to "Awaiting reply," and lets him paste replies in a few clicks without leaving the dashboard.
- `/kb/bundle` includes proposal entries (rendered with status, job snapshot summary, reply, notes) so the Analyser and Generator (Phase 4 wiring) can lean on them.

### Phase 6 — Scrape proposal statuses
- Extend `upwork-enricher`:
  - New content script matching `https://www.upwork.com/nx/proposals/*`.
  - On page-load (after React hydration), walk the proposals table, extract each row's job link / title / status badge / submitted-at, POST a list to a new `/proposal-status` endpoint.
  - New content script for individual proposal detail page — captures cover letter text (for back-fill of older proposals not generated via the app) and the client's first reply.
- New endpoint `POST /proposal-status` — receives the list, fuzz-matches each entry to an existing `proposals` row by `job_id` + `sent_at` proximity, updates `status` and `status_updated_at`.
- **Acceptance:** Artem opens the proposals page once a day; statuses auto-update for every tracked proposal.

### Phase 7 — Similarity retrieval + outcome-aware scoring (refined 2026-05-18)

This phase closes the loop: when a new job arrives, the system actively retrieves past proposals that resemble it and uses them to both (a) calibrate the Analyser's score, and (b) seed the Generator's writing style with proven exemplars. We do **not** train an ML model; we use cheap deterministic similarity over the job_snapshot_json fields plus simple win-rate stats.

#### Similarity model (deterministic, no embeddings)
For each new job, compute a similarity score against every past `proposals` row using a small set of features extracted from `job_snapshot_json`:
- Same Upwork category (top-level)
- Same vertical inferred from keywords/title (e.g. ecom, saas, agency)
- Rate band overlap (`<$30 / $30-60 / $60-100 / >$100 / fixed`)
- Client total spend tier (`$0 / <$1k / $1k-10k / $10k-100k / $100k+`)
- Has-screening-questions (Y/N)
- Country bucket (`US / EU / other`)

Simple weighted sum gives a similarity score. Top-K with `status >= replied` are retrieved.

If/when this gets noisy (probably 100+ proposals in), we revisit with embeddings — but not before. See negative-space decisions.

#### Generator: in-context examples (the "similar style and context" mechanism)
When the Proposal Generator is called for a new job:
1. Compute similarity vs. all past proposals.
2. Pick top 3–5 with `status >= replied` (prefer `hired > interviewing > replied`).
3. Inject them into the Generator's system prompt as labeled examples, e.g.:
   > "Here are past proposals on similar jobs and their outcomes. Match the voice and structure — do NOT copy phrases verbatim.
   > **Example 1** (HIRED, $4.5k contract, ecom PMax client, US, $30k spend tier): [proposal text]
   > **Example 2** (REPLIED, declined ultimately, similar vertical): [proposal text] …"
4. Claude composes a fresh draft grounded in these patterns.

This is in-context learning from Artem's own corpus. It's strictly stronger than templating because: examples carry outcome labels (so Claude weights winners more), multiple examples blend stylistic patterns rather than locking to one template, and a fresh composition can't be detected as boilerplate.

#### Analyser: similarity flag + win-rate context
On every job analysis:
1. Run the same similarity match.
2. If matches with `status >= replied` exist:
   - **UI:** badge on the job card: "Got a response on N similar jobs" with hover/click revealing titles + outcomes.
   - **Prompt:** inject "You got responses on N similar jobs in the past. Weigh this positively." plus optional reply rate / hire rate from the matched cluster.
3. If matches all `ghosted/expired` and N≥3:
   - Badge: "N similar jobs ghosted — be cautious."
   - Prompt: "This shape of job has historically been a dead end for you. Apply extra skepticism."

This is the feedback loop visible end-to-end. No scheduler needed — similarity + stats are cheap to compute on-demand per analysis.

#### Aggregate win-rate stats (lighter than the per-job similarity)
Side endpoint for the Outcomes tab dashboard: `GET /outcome-stats` returns global counts grouped by status (sent / replied / hired / ghosted) plus reply-rate by feature bucket (country × rate band × spend tier). Used for the at-a-glance summary in the UI, not for analysis decisions. Daily / weekly recompute is unnecessary — these are O(N) over the proposals table.

#### Acceptance
- New jobs that match past wins surface a visible "similar job got a response" badge.
- Generated proposals on those jobs visibly draw on the winning examples' patterns.
- Cold-bucket jobs get systematically lower scores from the Analyser.
- The user can audit *why* a score moved by inspecting which past proposals were retrieved as similar.

---

## 9. Negative-space decisions (what we are deliberately NOT doing)

These are settled. Don't reopen unless something fundamental changes.

- **No vector embeddings / RAG at current scale.** Sonnet handles the whole KB in context. Premature complexity otherwise.
- **No ML training for the outcome feedback loop.** Simple stats injected into the prompt. Opaque models are bad for a tool Artem needs to trust and debug.
- **No copy-pasting lines from past proposals into new ones.** KB is composition context, not a phrase bank. (Section 4 reframe.)
- **No auto-save of proposals without an outcome-capture mechanism.** Unlabeled corpus = noise; KB has to grow with feedback or it makes the system worse.
- ~~**No Upwork API integration.**~~ **REVERSED 2026-06-08** — Artem was granted a read-only public API key. Probed and integrated as an additive second feed source. See §17 for the full scope findings. (The API covers capture + enrichment only; outcomes/messages remain scraper-based because those scopes were denied.)
- **No `/nx/messages/` scraper — ever.** Permanently descoped 2026-05-30. The outcome-aware scoring and generator only need job features + outcome status + cover letter text, all of which are already captured. Reading full chat threads is the most complex extension work (infinite scroll, per-room SPA routing) with the worst effort-to-signal ratio. If a specific reply is worth capturing, Artem pastes it as a `client_reply` KB entry manually.
- **No Markdown formatting in `event.raw_text`.** We extract URLs from `reply_markup` + `entities`, not by switching Telethon to markdown mode (more brittle, depends on bot formatting).
- **No third-party analytics / observability for v1.** Local app, single user, FastAPI logs are enough.
- **No auto-saving of chat transcripts to the KB.** Use the hybrid distillation flow instead. Saving every chat verbatim creates the same noise-corpus problem as auto-saving proposals without outcomes.
- **No web search tool enabled by default in the chat or anywhere else.** If/when we add Anthropic's web search, it ships behind a manual per-query toggle. The whole point of the KB is to be the first-class source; reflexive web search would erode that discipline.
- **No expectation that Claude "learns" from the chat.** Each API call is stateless; no fine-tuning happens locally. The only mechanism by which a conversation makes the system smarter is the distillation step that writes new KB entries. Be explicit about this in any UI copy so the user model stays accurate.
- **No separate KB "sections" per proposal status.** Status is a column on the `proposals` row; the UI filters by it; nothing is moved between tables. A proposal that gets a reply doesn't migrate — its status changes from `sent` to `replied` and the filter view shifts.
- **No template substitution for proposal generation.** When the Generator needs to lean on past wins, it does so by injecting 3–5 labeled exemplars into the system prompt as in-context examples (Phase 7). Claude composes a fresh draft from those patterns. We do not look up a single past proposal, do find-and-replace on the variables, and call it done. That path produces boilerplate that loses Artem's voice and is detectable as repetitive.
- **No dual-write of proposals into `kb_entries`.** A saved proposal is one row in `proposals`. The `/kb/bundle` endpoint reads from both tables and unions the output. Single source of truth, no sync bugs, edits stay atomic.
- **No ML-based similarity for v1.** Deterministic feature-overlap (category + vertical + rate band + spend tier + screening + country) is enough at small scale. Embeddings come in only when we have 100+ proposals and feature-overlap noise becomes evident.
- **No external billing/analytics dashboard for token usage.** A local `token_usage` table plus a header chip (`/usage-stats`) is enough at this scale. Pricing rates are hard-coded per model in `_MODEL_PRICING`; update them when Anthropic changes prices. We track input/output/cache tokens per call but don't break cache out in the chip — keep the surface compact.
- **No auto-save / no full-context chat in the Generator.** The proposal-column chat uses a split-response protocol: Claude returns `<remarks>` (chat-visible) and `<proposal>` (replaces the top textarea). Every message in this chat refreshes the draft. The analyser-column chat is unchanged — it's a free-form discussion.
- **No automatic Core promotion.** Entries become Core only when Artem explicitly toggles the star in the KB tab. Rules are *always* injected (they're directives by definition) and Core is the "always-on" layer above that.

---

## 10. Conversation discipline for future sessions

- Strategy discussion and implementation happen in the **same Cowork session**, grounded in the actual repo (`C:\Users\syzov\upwork-cockpit\`).
- Non-obvious decisions get written here (`DESIGN.md`) as they're made.
- For tactical fixes (small code changes), Artem's standing instruction is: **just make the fix, don't ask.**
- For strategic / multi-file / multi-day work, check in before starting.
- When in doubt about the URL of a code path, read the actual file rather than reasoning from memory.

---

## 11. Open questions still to decide

- **KB tag taxonomy.** Free-form CSV strings work for v1, but eventually we'll want a canonical set (e.g. `vertical:ecom`, `service:pmax`, `outcome:hired`). Defer until we have ~50+ entries and can see what tags emerge naturally.
- **KB editor UX.** Plain `<textarea>` for v1. Decision on whether to add a Markdown previewer / structured form (e.g. case study template) can wait until Artem starts populating and tells us what feels clunky.
- **How aggressively to filter the KB before injection.** For now: inject the whole bundle. If/when prompts get too long or analysis quality drops, add tag-filtering keyed off the job's category/keywords.
- **Whether to capture screenshots of Upwork pages for audit.** Probably not needed; flag for later if scrape regressions become hard to diagnose.

---

## 12. Chat window — design reference

(Full build details in Phase 2.5 of Section 8. This section is the standing reference for *why* the chat exists and *how* it interacts with the KB. Read this before changing chat behavior.)

### Why it exists
The chat is the primary high-bandwidth input channel into the KB. Free-typing into a markdown textarea produces worse content than guided dialog with Claude asking follow-up questions. The chat is therefore not a side feature — it's how the KB grows past its seed contents.

### How "teaching" actually works
Claude does not learn from conversation. Each API call is stateless. The only way a conversation makes future analyses or proposals smarter is via the distillation step: chat → distilled KB entry → injected into future system prompts. There is no fine-tuning, no model memory, no implicit improvement. If a user expects "the model is learning from me," correct that expectation: the **KB** is learning; the model is doing the writing.

### Token economics — be honest
KB injection uses more tokens than letting Claude reason from priors, not fewer. The value of the KB path is groundedness and anti-hallucination, not cost savings. We pay tokens to buy accuracy.

### Internet access
Off by default everywhere. If we add Anthropic's web-search tool, it ships behind a manual per-query toggle (UI: "🌐 search the web for this"). Default-on web search would teach Claude to skip the KB and pollute outputs with arbitrary internet content.

### Distillation prompt sketch
When the user clicks "Distill to KB," we POST the conversation to `/chat/distill`. The system prompt for that call asks Claude to:
1. Identify any new facts, methodology details, case study fragments, or insights surfaced in the conversation.
2. Group them into 1–3 coherent candidate KB entries.
3. For each candidate return strict JSON: `{title, type, tags, content}` — content as clean markdown, written in third-person or first-person consistently, with no chat artifacts ("you mentioned earlier...").
4. Do not invent: if a claim is not supported by the conversation, leave it out.

Frontend renders each candidate in a review panel; user can edit `content`, change `tags`, change `type`, or reject before approving.

### Scopes
- **Global teach mode:** no job context, full KB in system prompt. For methodology / case study capture.
- **Per-job chat:** job row + full KB in system prompt. For consultation, proposal iteration, outcome debrief.

Both call the same `/chat` endpoint with different `context` payloads.

### Why the hybrid distillation flow specifically
- Auto-save everything → noise corpus.
- Manual "save this chat" → user forgets, content rots.
- Hybrid distillation → user stays in flow, Claude does the structuring work, user only approves clean candidates. Highest signal-to-noise ratio.

---

## 12.5 Core Entries, Rescan & Re-write, Token usage (added 2026-05-23)

### Core Entries
- `kb_entries.is_core` boolean column gates the "always-on" subset of the KB. Rules are always injected regardless of this flag (they're directives by definition); Core is the layer above that for case studies, notes, exemplar proposals.
- `GET /kb?is_core=true` and the **★ Core** filter chip in the KB tab surface the Core subset. Each entry row has a star toggle (`PUT /kb/{id}` with `{is_core: bool}`).
- Use Core for: a tight, curated context that's small enough to inject every time without burning tokens. Use the full KB elsewhere (initial generate, chat, etc.) when accuracy matters more than speed.

### Rescan & Re-write / Rescan & Re-analyse
- Buttons in the proposal column (Rescan & Re-write) and analyser column (Rescan & Re-analyse) action rows.
- Generator: `generate(null, { coreOnly: true })` fetches only rules + `is_core=true` entries instead of the full KB.
- Analyser: `analyse(null, { coreOnly: true })` fetches the same Core subset but skips the style-example layer (analysis_liked feedback) for a leaner pass.
- Default `analyse()` always layers Core entries on top of rules + style examples — Core is the always-on subset by definition, so it should be present in any analysis pass, not just Rescan.
- Tagged in usage tracking as `proposal_rescan` and `analysis_rescan` respectively, so we can see how often the fast path is used vs. the full regenerate/analyse.

### Unified Core (not split per consumer)
- One Core list serves both the Generator and the Analyser. Considered splitting into Analyser-Core / Generator-Core but rejected: most entries are dual-purpose (case studies, vertical strengths, client red flags) and forcing a 3-way decision (analysis-only / proposal-only / both) on every entry is pure friction with marginal token savings.
- Escape hatch if confusion shows up later: add a single optional `core_scope` tag (analysis / proposal / unset = both). Defer until we feel the pain.

### Generator chat — split response protocol
- The proposal-column InlineChat receives `onProposalRewrite` and `currentProposalText` props. When set, the chat asks Claude for a strict `<remarks>...</remarks><proposal>...</proposal>` format and routes them: remarks render in chat, proposal text replaces the top textarea.
- The frontend skips the textarea swap when the new proposal is byte-identical to the current draft — so chatting about a question doesn't cause a no-op churn.
- The analyser-column chat is unchanged.

### Token / cost tracking
- `token_usage` table records one row per successful Claude API call: `kind` (analysis / proposal / proposal_rescan / chat / distill / capture / pdf_parse / rule_check / rule_distill / kb_structure / other), model, input/output tokens, cache tokens.
- Every Claude call is instrumented: `/chat`, `/chat/distill`, `/capture-conversation`, `/kb/parse-file`, and the generic `/claude` proxy (which uses the optional `_kind` body field stripped before forwarding to Anthropic).
- `GET /usage-stats` aggregates rolling 24h and current-calendar-month windows, returning per-kind breakdowns and total USD.
- Header chip polls every 30s and shows `24h $X.XX · mo $X.XX`. Click for the per-kind breakdown.
- Pricing rates live in `_MODEL_PRICING` and are USD per 1M tokens — update there when Anthropic changes prices.
- **Prompt caching (fixed 2026-08-19):** the generator's system prompt has a fixed, job-independent
  rule/pattern wall FIRST, then the unconditional literal marker `=== JOB-SPECIFIC CONTENT (uncached)
  ===`, then everything that varies per job (KB rules, Digit Bomb, case portfolio, examples,
  adjustments). `api/main.py`'s `/claude` proxy splits on that marker (highest priority) and caches
  everything before it. Keep new job-varying interpolations AFTER the marker, never before it — putting
  one before it silently breaks cross-job cache hits again (confirmed: before this fix, cache reads were
  ~0 for 13+ weeks because job-varying KB-rules text sat near the top of the prompt). See WORKLOG.md
  2026-08-19.

### Rule numbering
- Rules are sorted by `id` ASC in both the backend `/chat` system prompt and the frontend My Rules panel. Display is `Rule N` where N = position in that sorted list.
- The system prompt explicitly tells Claude the numbers are stable and quotable. When Artem says "check Rule 5", Claude looks at the 5th rule.

### Chat persistence (Generator + Analyser)
- Chat transcripts are kept per-job in `localStorage` under `falconscout.chat.<chatId>.<jobId>`.
- The persistence implementation uses a `useState` lazy initializer for restore (not a `useEffect`) and an inline save inside the `setMessages` wrapper (not a `useEffect`). This avoids a React 18 Strict Mode race where the double-invoked save effect was wiping storage with the initial `[]` state before the restore effect could run.

---

## 13. Proposal outcome tracking + Dashboard (added 2026-05-23)

### Chunk 1 — Auto-capture on submit
- `proposals` table gains: `bid_amount TEXT`, `bid_currency TEXT`, `submitted_at DATETIME`.
- **Handshake design** (matters because no single URL has both job_id and bid):
  1. **Application form** (`/nx/proposals/job/~JOB_ID`): `proposal.js`'s `setupSubmitListener()` captures clicks on the Submit/Send button (only text "Submit", "Submit proposal", "Send" — excludes "Save as draft"). Stashes a single global record `{ job_id, job_url, job_title, timestamp }` under `falcon_last_submit` in `chrome.storage.local`. Single key, not per-job — there's only ever one submit in flight.
  2. **Post-submit redirect** (`/nx/proposals/` or `/nx/proposals/<numeric_id>`): `handlePostSubmitCapture()` reads the stash, checks age < 60 s, then scrapes the page for the user's own bid (multiple regex patterns ordered from most specific to least) and the cover-letter text. Sends `PROPOSAL_SUBMITTED` to background with `{ upwork_job_id, bid_amount, bid_currency, submitted_at, sent_text }`.
- Why a single global key, not per-job: the post-submit URLs don't contain the Upwork `~JOB_ID`, so a per-job lookup would always fail. The application form URL DOES have the job id, so we capture it at submit-click time and carry it forward in storage.
- Background `recordProposalSubmitted()`: looks up the job by `upwork_job_id` (handles `~` prefix variance), POSTs to `/proposal-submitted`.
- `POST /proposal-submitted`: creates or updates the proposal row (one proposal per job in v1). When the scraper supplied `sent_text`, overwrites the in-app draft so the saved row reflects what was actually submitted. If status was `draft`, upgrades it to `sent`.
- **Constraint**: only works for jobs that already exist in the local DB (i.e. came through the Telegram listener first). Submitting to a job not in `jobs` table returns 404 from the background script.

### Chunk 2 — 10-day ghost timer
- `_auto_ghost_proposals()` in `api/main.py`: finds proposals with `status=sent`, `submitted_at < now - 10 days`, and no `client_reply_text`. Flips them to `status=ghosted` and updates `status_updated_at`.
- Runs **on every backend startup** AND **every 24h** via `_ghost_sweep_loop()` registered as a startup `asyncio.create_task` — so long-running sessions don't need a restart for the 10-day rule to take effect.
- `POST /proposals/auto-update-ghosts`: manual trigger endpoint (for testing or external cron).

### Chunk 3 — Send-time + bid tracking
- `_compute_dashboard_stats()` computes:
  - **Funnel**: count by status (sent / replied / hired / ghosted / …).
  - **Send-time buckets**: `<15min / 15-60min / 1-6hr / 6-24hr / >24hr` based on `submitted_at - job.captured_at`. Proposals with missing timestamps fall into `no_timestamp`.
  - **Bid stats**: per-currency count, min, max, average.
- `GET /dashboard-stats`: exposes the above payload. Called on-demand by the Dashboard tab.

### Chunk 4 — Dashboard tab
- New `frontend/src/components/Dashboard.jsx` — fetches `/dashboard-stats` on tab activation.
- Sections:
  - Summary stat cards (total, submitted, replies, hired, ghosted, reply rate %)
  - Funnel horizontal bars per status, sized as % of total
  - Time-to-submit bar chart (coloured by bucket: green fast → amber slow)
  - Bid summary table per currency
  - **Crosstab**: bid tier × send-time bucket → reply rate (heat-mapped cells; cells need ≥3 samples before the % shows, otherwise just the volume `n=X`)
  - **Weekly trend**: stacked bars showing submitted / replied / hired per ISO week, capped at the last 12 weeks
- Bid tiers (USD-only): `<$500 / $500–2k / $2k–5k / $5k+ / non-USD`. Other currencies bucketed as `other` until we add FX rates.
- Tab added to App.jsx alongside Jobs / Outcomes / KB. Hash `#dashboard` deep-links to it.
- No chart library — CSS bars + an HTML grid for the crosstab.

### Chunk 5 — Aggregate stats injection into prompts
- `_build_outcome_stats_prompt_section()` in `api/main.py`: calls `_compute_dashboard_stats()`, counts resolved outcomes (ghosted/declined/replied/interviewing/hired/expired/withdrawn). Returns `""` if count < 10 — not enough signal.
- When ≥ 10, builds a 4–5 line section with: reply rate %, hired count, avg bid, most common send-time bucket, and a directive for Claude to use the data when scoring the job.
- **Injection points** (both paths covered):
  - The `/claude` proxy injects the section into the `system` field when `_kind ∈ { analysis, analysis_rescan, proposal, proposal_rescan }` — these are the calls made by the Analyser and Generator columns in `JobDetail.jsx`. Handles both string and content-block-array forms of `system`.
  - The `/chat` endpoint (used by inline analyser/generator chat windows) injects the section between job context and the persona paragraph.
- Gate rationale: below 10 resolved proposals, rates are noisy. Above 10, the calibration is meaningful. No UI changes needed — the section appears transparently.

### Chunk 6 — Anthropic prompt caching (2026-05-26)
- GA feature — no beta header required.
- Implemented in `/claude` proxy (`api/main.py::claude_proxy()`) immediately after the stats-injection block, before the httpx call.
- **Minimum cacheable sizes:** Sonnet family ≥ 1 024 tokens (~4 096 chars), Haiku 4.5 ≥ 4 096 tokens (~16 384 chars). Only Sonnet calls (analysis, proposal) will typically hit the minimum given the large KB system prompts; Haiku calls (rule_enforce, kb_shrink, etc.) have small prompts that safely fall below the threshold.
- **Split strategy** (first match wins, executed left-to-right):
  1. `"\n\nARTEM'S ADJUSTMENTS"` — the chat-transcript injection marker from `buildAdjustments()` in `JobDetail.jsx`. Everything above this is the static KB prefix. This split must come first because including chat adjustments in the cached prefix would create a unique prefix per chat turn, causing a cache write premium on every turn with no offsetting reads.
  2. `"\n---\n"` — the separator appended by the server-side stats-injection (`"\n\n---\n" + stats_section`). Stats change as outcomes accumulate, so they stay in the non-cached block.
  3. No separator found → entire `system` string is static (first call, no adjustments, stats gate hasn't fired) → cache the whole thing as a single block.
- **Cost mechanics:** cache write = 1.25× input price, cache read = 0.10× input price. `_bucket()` in `token_usage_stats` uses these rates so the usage chip stays accurate.
- **Verification signals in backend console:**
  - `[cache] analysis: prefix=Xch  dynamic=Ych` — caching block found a prefix long enough to cache.
  - `[cache result] analysis: write=N  read=M` — Anthropic's response confirms the cache action.
  - On a Regenerate within 5 min: `read > 0` confirms the hit.
- **Lossless:** no prompt content is changed or removed, just restructured into Anthropic's content-block list format.

---

## 13.5 Outcomes → Analyser feedback loop — implementation handoff

*Added 2026-05-29. Written for a cold session that hasn't seen the prior conversation. Read Section 7 and Phase 7 of Section 8 first for strategic context.*

### What is already built (do not rebuild)

**`_build_outcome_stats_prompt_section()` in `api/main.py` (lines ~3339–3450)**
Computes and returns a multi-line stats block for injection into analysis/proposal system prompts. Covers:
- Global all-time reply rate, hire count, average bid, most common time-to-submit bucket.
- Segmented breakdowns (last 90 days, buckets with n ≥ 3 only) by: client spend tier, rate band ($0–30 / $30–60 / $60–100 / $100+), country bucket (US / EU / other).

Injection is live in `api/main.py::claude_proxy()` (~line 3493). It fires for `_kind ∈ {analysis, analysis_rescan, proposal, proposal_rescan}`. The suffix `"\n\n---\n" + stats_section` is appended to the system prompt; the `"\n---\n"` separator is the prompt-caching split point (keeps the stats block out of the cached prefix since it changes as outcomes accumulate).

**Gate:** function returns `""` when resolved outcome count < 10. "Resolved" = `{ghosted, declined, replied, interviewing, hired, expired, withdrawn}`. Below 10 the injection is a no-op and the backend prints `[stats-inject] {kind}: SKIPPED (helper returned empty — need ≥10 resolved outcomes)`.

**Verification signals in backend console:**
- `[stats-inject] analysis: appended N chars of outcome stats` → injection fired.
- `[stats-inject] analysis: SKIPPED (helper returned empty — need ≥10 resolved outcomes)` → not enough data yet.

**What you need to do to activate it:** nothing — it activates automatically once ≥10 proposals have a resolved status in the `proposals` table. Keep Outcomes updated daily (the Chrome extension scrapes `/nx/proposals/` statuses; Artem visits the page once a day to trigger scraping).

---

### Level 1 — Already live, pending data volume

**Status:** ✅ Built. Waiting for ≥10 resolved outcomes in the DB.

**To verify once data is available:**
1. Open the backend console while clicking Analyse on any job.
2. Should see: `[stats-inject] analysis: appended N chars of outcome stats`.
3. The analysis JSON `flags` or `summary` should reference reply rate or outcome patterns.
4. If you see SKIPPED: `SELECT status, count(*) FROM proposals GROUP BY status;` to count resolved rows — need ≥10 across ghosted/declined/replied/interviewing/hired/expired/withdrawn.

**If you want to lower the gate for testing:**
Change `if resolved_count < 10:` to `if resolved_count < 3:` temporarily in `_build_outcome_stats_prompt_section()`. Revert after validation.

---

### Level 2 — Bucketed pattern signal

**Status:** ✅ Also already built — the segmented breakdown (spend tier × rate band × country, last 90 days, n≥3 per bucket) is inside `_build_outcome_stats_prompt_section()`, computed from `recent_rows` starting at line ~3408.

The output format looks like:
```
Segmented reply rates (last 90 days, buckets ≥3 proposals):
- Client spend $10k–100k: 28% reply rate (n=7)
- Rate band $30–60/hr: 22% reply rate (n=9)
- Country US: 18% reply rate (n=11)
```

Claude reads this and adjusts its verdict/score for the current job accordingly — if the current job matches a cold bucket (e.g. client spend $0, rate <$30) it should score lower; if it matches a hot bucket (e.g. US client, $30–60/hr) it should score higher.

**What is NOT yet built (genuine Phase 7 work, ~1 day):**

**Per-job similarity matching** — the "this job looks like 3 past jobs, 2 of which got replies" badge and the retrieval of winning proposals as Generator examples. This is the high-value remaining work. Spec is in Phase 7, Section 8. Concrete next steps:

1. **`GET /proposals/similar?job_id=N`** in `api/main.py`:
   - Load target job's snapshot fields: `category`, `hourly_rate_max`, `client_total_spent_detail`, `client_country`, `keywords`.
   - For each past proposal row that has `job_snapshot_json`, score similarity as a weighted sum:
     - Same Upwork top-level category: +3
     - Rate band overlap (both in same $0–30 / $30–60 / $60–100 / $100+ bucket): +2
     - Same spend tier: +2
     - Same country bucket: +1
   - Return top 5 sorted by score descending, with their `status`, `sent_text` preview, and `job_snapshot_json.title`.

2. **UI badge** in `JobDetail.jsx` `AIAnalysisColumn`:
   - After `analyse()` completes, fire `GET /proposals/similar?job_id={job.id}`.
   - If results include ≥1 with `status ∈ {replied, interviewing, hired}`: show green badge "✓ N similar jobs got a response".
   - If results are all `ghosted/expired` and n≥3: show amber badge "⚠ N similar jobs ghosted".
   - No badge if < 3 similar proposals exist (not enough signal).

3. **Generator injection** in `JobDetail.jsx` `ProposalColumn`:
   - Same `/proposals/similar` call made before `generate()`.
   - Inject winning examples (prefer hired > replied > interviewing) into the Generator system prompt as labeled past proposals.
   - Already wired in the Generator at line ~2715 via `fetch('/proposals?status=hired,replied,interviewing')` — that's a flat fetch, not similarity-filtered. The Phase 7 upgrade is to replace that flat fetch with the similarity-ranked one.

**Acceptance for Phase 7:**
- New job matching a past "US client, $30–60/hr, SEO" cluster shows the green badge.
- Clicking the badge shows which past jobs matched.
- Proposed cover letter on that job silently draws on the winning proposal's structure.
- A job matching only ghosted clusters gets the amber badge and a slightly lower score.

---

### Summary table

| Feature | Status | Activates when |
|---|---|---|
| Global reply/hire rate injected into analyser | ✅ Built | ≥10 resolved outcomes |
| Segmented breakdown by spend/rate/country | ✅ Built | ≥10 resolved outcomes + ≥3 per bucket |
| Per-job similarity matching | ❌ Not built | Phase 7 work (~1 day) |
| "Similar job got a response" badge | ❌ Not built | Needs similarity endpoint first |
| Generator uses similarity-ranked past proposals | ❌ Not built | Needs similarity endpoint first |

---

## 13. Cheat sheet — common commands

```bash
# Start everything
falconscout.bat

# Backend only
uvicorn api.main:app --reload --port 8000

# Frontend only
cd frontend && npm run dev

# Listener only
python listener.py
```

DB lives at `upwork_jobs.db` in the repo root unless `DATABASE_URL` is overridden.

---

## 14. Session handoff — 2026-05-29

*Written at context limit. Everything here was built or changed in this session. Read this before touching any of the files below.*

---

### Changes shipped this session

#### Analyser — Artem's profile
`frontend/src/components/JobDetail.jsx` — analyser system prompt rewritten with full real profile:
- 95% JSS, Top Rated, $100K+ earned, 68 jobs, 2,509 hours.
- ITForce agency: 97% JSS, 3,102 hours.
- Rate history: $30/hr floor, recent contracts $35–50/hr.
- Google Premier Partner 2026 is **PPC-only** — not an SEO credential. Two explicit notes in the prompt prevent Claude citing it on SEO jobs.
- Proven verticals: medical/YMYL, local services, ecommerce, Google Merchant Center.
- Competitive positioning: Top Rated + Premier Partner reduces the penalty for 20–50-applicant pools.

#### Analyser — scoring fixes
- **Location/Europe bug fixed**: Ukraine IS in Europe. "Location: Europe" preferred qualification no longer triggers a mismatch penalty. Both the profile section and the preferred-qualifications rule explicitly state this.
- **Client avg rate signal**: if `avg_rate < $20/hr` → subtract 1 point + add flag "Client avg rate $X/hr suggests budget-conscious client." `avg_rate` is now included in `jobSummary` sent to the analyser.

#### Generator — closing line
Removed `"happy to answer questions"` from allowed closings. Rule now says: sign off as "artem" only. Explicitly blacklists "happy to answer questions", "i work async", "communication will be efficient" as forbidden filler.

#### UI — Feed / Outcomes
- **Back-to-top button** in feed sidebar: appears when scrolled > 150px, positioned inline left of FeedStatus. Smooth scroll on click.
- **FeedStatus** always rendered (removed conditional show/hide that caused a pop on filter switch). Status row uses `opacity` transition — removed that too after it still popped. Always visible now.
- **Tab flash notification**: when a new job arrives while the tab is backgrounded, the title alternates `🔔 N new – Falcon Scout` and the favicon gets a bright teal badge with count. Stops instantly on focus/visibilitychange. Implemented in `App.jsx` with `prevJobIdsRef`, `newJobCountRef`, `flashIntervalRef`.

#### KB — tags/type preservation on save
`frontend/src/components/KnowledgeBase.jsx`:
- Added `metaTouched` ref `{ type: false, tags: false }`. Set to true only when user explicitly changes those fields via the form.
- `save()` only sends `type` and `tags` in PUT body if the user actually touched them. Prevents a stale draft from silently overwriting DB type/tags (which caused KB entry 402 to silently downgrade from `type: rule` to `type: manual`).
- Entry 402 restored to `type: rule`.

#### Similarity matching — built and live
`api/main.py` — new endpoint `GET /proposals/similar?job_id=N`:
- Scores all past proposals against the target job by: category (+3), rate band (+2), spend tier (+2), country bucket (+1). Max score 8.
- Returns top 10 sorted by score desc then status rank (hired > replied > etc).
- Returns `{ results, positive_count, cold_count, total_matched }`.
- Route is defined BEFORE `GET /proposals/{proposal_id}` — order matters for FastAPI.

`frontend/src/components/JobDetail.jsx` — `AIAnalysisColumn`:
- After `setAnalysis(parsed)`, fires `GET /proposals/similar?job_id=N` (fire-and-forget).
- `similar` state holds the response. `similarOpen` toggles the detail list.
- Badge renders below the verdict card when `total_matched >= 3` AND `positive_count >= 1` (green) OR `cold_count >= 3` (amber). Click expands a list with status badge, title, similarity score.
- Resets on re-analyse.

`frontend/src/components/JobDetail.jsx` — Generator:
- The flat `fetch('/proposals?status=hired,replied,interviewing')` winner fetch replaced with `fetch('/proposals/similar?job_id=N')`.
- Past proposals from similar jobs sorted first by outcome_signal (positive → unmatched → cold), then status rank, then similarity score.
- Labels in the prompt: `[WINNER — replied on similar job, similarity 6/8]`.

#### background.js — double-notify fix
`upwork-enricher/background.js` — `PROPOSALS_LIST_SCRAPE_DONE` handler:
- `ranBackendSync` now correctly checks both `r.scanned` (0-rows path) AND `r.result.scanned` (>0-rows path). Previously `r.result.scanned` was always undefined at the top level, so `ranBackendSync` was always false → backend sync AND PROPOSALS_LIST_SCRAPE_DONE both fired notifyCockpit → duplicate events confusing the frontend.

---

### Sync v2 (2026-05-29) — URL-marker trigger + direct POST + on-page banner (CURRENT)

After 50+ iterations the proposals/"viewed" leg never delivered its result or
debug to the dashboard. Diagnosis: the architecture was the bug, not the
scraper. The result travelled scrape → background worker → cross-tab relay →
dashboard, with the proposals tab opened **inactive**. Three fragile hops:
1. MV3 service-worker death mid-flight wiped in-flight state.
2. Background/inactive tabs are render-throttled → only ~7/30 virtualised rows
   ever hydrated.
3. The cross-tab `notifyCockpit` relay dropped messages silently.

**The redesign removes all three hops:**
- `background.js` `SYNC_PROPOSAL_STATUSES` opens the proposals page as an
  **ACTIVE** tab at `…/nx/proposals/?falconsync=1`. Active = all rows render.
  The `?falconsync=1` marker lives in the URL, so it survives worker death.
- `proposal.js` detects the marker (`falconSyncRequested()`; falls back to the
  persisted `chrome.storage.session` tab-id set via `ASK_AUTO_SYNC` if Upwork
  strips the query on redirect), scrapes, then **fetch()-POSTs the rows
  STRAIGHT to `http://127.0.0.1:8000/proposal-status-sync`** — no worker, no
  relay. (HTTPS upwork.com → http://127.0.0.1 is allowed: localhost is a
  "potentially trustworthy" origin, and the backend now CORS-allows
  `https://www.upwork.com` — see `api/main.py` `allow_origins`.)
- `proposal.js` `showSyncBanner()` paints a green fixed banner top-right on the
  Upwork tab itself: rows scraped, viewed count, matched/promoted count, plus a
  collapsible row list. **The result is visible without F12 or the dashboard.**
- The messages (reply-detection) leg is unchanged — still opened inactive and
  routed through the relay; it's the only leg that fires `cockpit:status:synced`,
  so the dashboard panel now just confirms that leg and points the user to the
  Upwork-tab banner for the proposals result.
- Extension/manifest bumped to **1.9**; `proposal.js` build stamp `1.9`.

Files: `api/main.py` (CORS + OPTIONS), `upwork-enricher/background.js`
(SYNC_PROPOSAL_STATUSES rewrite), `upwork-enricher/proposal.js`
(`falconSyncRequested`/`postSyncDirect`/`showSyncBanner` + auto-fire IIFE
rewrite; deleted the `PROPOSALS_LIST_SCRAPE_DONE`/`shouldSync` relay path),
`frontend/src/components/Outcomes.jsx` (`syncFromUpwork` now completes on the
messages leg, panel points to the banner), `manifest.json` (1.9).

**To verify**: reload extension at chrome://extensions, restart backend (CORS),
hard-refresh dashboard, click "Sync from Upwork". The proposals tab opens
active, renders all rows, shows the green banner with counts.

**Local Network Access prompt (Chrome)**: because the page now POSTs to
http://127.0.0.1, Chrome shows a one-time "www.upwork.com wants to Access other
apps and services on this device" prompt → click **Allow**. (Until allowed, the
fetch hangs → the 15s `AbortController` timeout in `postSyncDirect` surfaces a
clear error instead of a frozen "saving…".)

**v2.1 — viewed-detection made CONSERVATIVE (2026-05-29, ground truth in hand):**
First real run (after Allow) anchored 10/10 rows correctly via the "Initiated"
label, but flagged **all 10** viewed and wrongly promoted 8 in the DB. The
self-diagnosing banner gave the answer: `viewed_phrase_count: 1` — "viewed by
client" appears in the page HTML exactly ONCE, and none of the row samples
contained it. The old "broad" layers (walk-up-2-ancestors, geometric/synthetic
-hover, page-wide HTML-scan proximity) smeared that single hit across every row.
- **Fix**: viewed is now flagged ONLY when the phrase is inside a row's OWN
  container subtree (Layer 1 innerText + Layer 2 outerHTML). Removed the hover
  sweep, geometric layer, walk-up layer, and HTML-scan cross-check. Under-
  detecting is acceptable; corrupting the DB is not.
- **Cleanup**: reverted the 8 false `viewed` rows (identical batch timestamp)
  back to `sent` via a one-off SQL update.
- **Title filter**: also rejects relative timestamps, "Boosted/Not boosted/
  Learn more", and "General Profile" (fixed the "Not boosted Learn more" title).
- **Open question**: with the phrase appearing once page-wide and in no row, the
  proposals LIST page may simply not expose per-row "viewed" state in static
  HTML (it may be a hidden template/legend, an eye-icon, or only on the proposal
  DETAIL page). Next: have Artem identify what the viewed indicator actually
  looks like on his screen + which proposals show it, then capture that row's
  outerHTML to find the precise signal. Until then viewed-sync will catch 0–1.

---

### Historical / superseded: viewed-status sync (pre-v2)

**The problem**: Upwork shows "Viewed by client" on 2 proposals (Shopify Ecommerce SEO Expert, Google PPC — IDs 10 and 6 in our `proposals` table). All 14 proposals remain `status: sent` after sync.

**What's been tried and ruled out**:
1. `innerText` scan → empty for hidden elements.
2. `textContent` + `getComputedStyle` visibility check → implemented in `_collectViewedYs()` but still 0 indicators found. Root cause unclear — may be CSS `content:` rendering, off-screen elements, or a DOM structure where the viewed indicator is a sibling outside the walked container.
3. Hover simulation (`mouseover`/`mouseenter` events) → row is scrolled into view before hover, but still 0 indicators after. Upwork may use CSS `:hover` which synthetic events can't trigger reliably.

**Current state (extension v1.6, not yet confirmed working)**:
- `buildViewedIdSetFromHtml()` added to `proposal.js` — scans full `document.body.innerHTML` for job `~HEX_IDs` that appear within ±600 chars of "viewed by client" text. This is DOM-structure/CSS-agnostic.
- Result is `viewedIdSet` (Set of hex IDs). If a row's extracted `upwork_job_id` is in this set, it's marked viewed regardless of DOM layer results.
- Console log: `[Cockpit Proposal] HTML-scan viewed IDs: N [...]` — if N=0, the text literally doesn't appear in the raw HTML → Upwork renders it via CSS `content:` (pseudo-element, not accessible from JS at all).

**If HTML-scan also returns 0** (next session should check this first):
The viewed indicator is rendered via CSS `::after`/`::before` content or canvas. The only JS-accessible path is `window.getComputedStyle(el, '::after').content`. Approach: find the eye-icon element's computed pseudo-element style and check if it encodes a "viewed" state.

Alternative: intercept the Upwork fetch call that returns proposal data. Inject a `<script>` into page context to wrap `window.fetch`, listen for API responses containing proposal data with a `viewed` flag, and `postMessage` it back to the content script. This is the most reliable approach but requires `"world": "MAIN"` injection (allowed in Manifest V3 via `chrome.scripting.executeScript` with `world: "MAIN"`).

**Files changed for viewed-status debugging**:
- `upwork-enricher/proposal.js` — `_collectViewedYs()` rewritten (textContent + visibility), `buildViewedIdSetFromHtml()` added, hover sweep scrolls into view, all Y coords are absolute (window.scrollY added).
- `upwork-enricher/background.js` — `ranBackendSync` fixed.
- `upwork-enricher/manifest.json` — version bumped to 1.6.

---

### Pending tasks (for next session)

1. **Confirm whether HTML-scan detects viewed IDs** — open the Upwork proposals page, sync, check Chrome DevTools console for `[Cockpit Proposal] HTML-scan viewed IDs:`. If count > 0, viewed sync is fixed. If 0, the text isn't in HTML at all and a fetch-interceptor approach is needed.

2. **Outcomes data volume** — similarity badge and stats injection both need resolved outcomes (viewed/replied/ghosted). Currently all 14 proposals are `sent`. Keep marking outcomes daily to accumulate signal.

3. **Cover letter closer** — "Looking forward to working with you." still appears in proposal ID 15 (`SEO & Google Ads Specialist for Home Builder`). This isn't the "happy to answer" line but similar filler. Check if a KB rule covers it or add one.

4. **DESIGN.md last updated date** — currently says 2026-05-23. Update to 2026-05-29.

---

## 16. Rule-application overhaul — hallucination mitigation (2026-06-04, IN PROGRESS)

**Problem:** Near-every cover letter and analysis had at least one rule violation. Root-cause review of the rule-application code found:

1. **Always-on rule dump (the #1 driver).** All 27 KB rules were injected flat into every generator first pass, every Haiku enforcer pass, AND every analyser call — regardless of job type. ~3,200 tokens of mostly-irrelevant rules per call. The ~8 relevant rules competed for attention with ~19 confusers (SEO rules on PPC jobs, audit rules on launch jobs, etc.). This is what produced "offered an audit on a launch job", "cited a PPC case on an SEO job", etc.
2. **Most rules were prompt-only.** Only ~18 conditions had a deterministic regex pre-check; every other rule relied on first-pass priming = a coin-flip per letter.
3. **The "narrow" enforcer wasn't narrow** — Haiku got all 27 rules again.
4. **Analyser got all 23 generator rules as pure noise** (write lowercase, attach PDFs, no filler closers…) — irrelevant to scoring.
5. **Reactive rule growth = negative spiral.** Each miss → add a rule → more dilution → more misses (~20→27 rules in a week).
6. **No telemetry** — no data on which rules fail most.
7. **Positional rule numbers drift** — "Rule 17" = 17th-by-id; inserting a rule shifts every higher number; hard-coded references in violation messages silently mispoint.

**Solution plan (A–F, approved full scope):**
- **A. Conditional rule routing** — classify the job once into scopes, inject only matching + always-on rules. *(highest leverage)*
- **B. Expand deterministic checks** — anything pattern-detectable becomes a regex; prompt carries only judgment rules.
- **C. Violation telemetry** — persist every pre-check fire per job; surface top-violated rules.
- **D. Truly-narrow enforcer** — pass only violated + scoped rules to Haiku.
- **E. Stable rule IDs** — reference by DB id everywhere; kill positional drift.
- **F. Analyser verification** — extend forced-flag pre-computation + score-vs-flags consistency check.

**Scope vocabulary:** `always | ppc | seo | audit | launch | regulated | agency | analyser`. Stored as `scope:<name>` entries in the existing `kb_entries.tags` column (no migration). Borderline rules → `always` (under-applying = missed violation = the expensive failure; over-applying just costs minor dilution).

**Phase 1 DONE (2026-06-04):** All 27 rules classified and tagged in DB.
- **always (12):** 5, 397, 398, 400, 403, 407, 415, 423, 427, 436, 438, 439
- **analyser (4):** 2, 3, 411, 446
- **ppc:** 405 · **seo:** 426, 430 · **agency:** 406, 408 · **regulated:** 437
- **multi:** 401(seo,audit), 404(ppc,audit), 402(ppc,seo,audit), 416(seo,ppc,audit), 450(launch,ppc)
- Effect once routing lands: generator drops from flat 23 → ~13–17 by job type (cross-domain confusers removed); analyser drops from 27 → 4.

**Known classifier gap to fix in Phase 2 (A):** the regulated-vertical detector (`REGULATED_VERTICAL_RE`, rule 437) does NOT match "peptide", "bio-hacking", "skincare", "aesthetic", "med-spa", "cosmetic", "YMYL" — the bio-hacking job (id 1309) would not trigger `regulated`. Widen the classifier's regulated keyword set.

**Phase 2 DONE (2026-06-04) — routing live + stable IDs (A + E + most of D):**
- Module-level helpers in `JobDetail.jsx`: `parseRuleScopes()`, `jobScopes(text)` (keyword classifier, regulated set widened to catch peptide/bio-hacking/aesthetic/skincare/med-spa/YMYL), `rulesForGenerator(rules, scopes)`, `rulesForAnalyser(rules)`.
- Wired into all 3 injection sites: generator first pass, Haiku enforcer, analyser. Each logs `N/total rules after scope routing`.
- **Analyser now gets only the 4 analyser-scoped rules** (was all 27) — biggest single de-noise.
- Generator per-job-type counts (verified): PPC-mgmt 13, PPC-audit 17, SEO-mgmt 15, SEO-audit 18, bio-hack-launch 15 (was a flat 23). Cross-domain confusers dropped.
- **E (stable IDs):** all 3 prompts now number rules by DB id (`Rule ${r.id}`); KB panel badge shows `#<id>`; removed positional `ruleNumberById`. Prompt "Rule N" now literally matches the panel. Fixed a stale `447`→`450` reference in the launch-audit violation message.
- Tag refinement: audit rules (401, 404, 416) → `audit`-only; 402 → `audit,seo`; 450 → `launch`. So audit rules no longer leak onto non-audit same-domain jobs.
- `npx vite build` passes.

**Phase F DONE (2026-06-04) — analyser hardening:**
- **Explicit rate descriptor** in the analyser context (`JobDetail.jsx`): instead of a bare "Rate: $120", it now states HOURLY vs FIXED-PRICE vs NOT-SPECIFIED outright from `hourly_rate_*` / `fixed_budget` / `project_type`, with the matching rule to apply. Kills the "invented $120 flat / speculated £120/hr" hallucination — the analyser never has to infer rate type.
- **Anti-capitulation grounding rule** in the analyser chat `systemSuffix`: when Artem challenges a data point, the model must CITE the exact stored field, never fabricate alternatives to seem agreeable. A bare challenge is not new information. (Triggered by: analyser caving under "where do you see $120 flat?" and inventing "could be £120/hr" — when the data unambiguously had `fixed_budget=120`, `project_type=One-time`, capture "Budget: $120".)

**Phase C DONE (2026-06-04) — violation telemetry:**
- New `RuleViolation` table (`db.py`) + `POST /rule-violations` (record) + `GET /rule-violations/stats?days=N` (aggregate top checks by surface). Table auto-creates via `create_all`.
- `JobDetail.jsx`: `_recordViolations(surface, jobId, checks)` fire-and-forget; wired into the generator (records all ~21 guard booleans right after `draftCompliant`) and the analyser (records the avg-rate/interviewing/connects threshold keys).
- **Surface:** `ViolationsPanel` in `KnowledgeBase.jsx` — collapsible "⚠ Top rule violations (30d)" readout at the top of the My Rules panel, showing the most-fired generator + analyser checks with counts. Turns hardening from reactive ("user finds a problem") into data-driven ("top-3 failure modes").
- Endpoints smoke-tested end-to-end (record → aggregate). Both builds pass.

**⚠ Footgun noticed (not yet fixed):** `.env` sets `DATABASE_URL=sqlite:///upwork_jobs.db` — a RELATIVE path, so the backend's DB depends on its launch CWD. A stray empty `frontend/upwork_jobs.db` exists from a run that started in `frontend/`. The real DB is `./upwork_jobs.db` (1321 jobs). Consider switching `.env` to the absolute path (main.py's default already uses `ROOT / 'upwork_jobs.db'`) to prevent split-brain, and delete the empty `frontend/upwork_jobs.db`.

**Phase D DONE (2026-06-04) — enforcer focused:** rewrote the enforcer INSTRUCTIONS so it fixes EXACTLY the deterministic SPECIFIC VIOLATIONS and treats the RULES section as reference-only ("do NOT go hunting for other rule violations, do NOT re-evaluate the whole draft, output exactly ONE version, first char = first word of the letter"). This directly attacks the over-production we saw (doubled letter, narration leak): the enforcer no longer freelances rule applications or emits second versions. (Chose this over literally passing only the violated rules — same intent, less risk of dropping a rule needed for a judgment fix.)

**Footgun FIXED:** `.env` `DATABASE_URL` switched to the absolute path `sqlite:///C:/Users/syzov/upwork-cockpit/upwork_jobs.db`; deleted the empty stray `frontend/upwork_jobs.db`. (Backend needs a restart to pick up the new URL — resolves to the same file it already used, so no data change, just no more split-brain risk.)

**Phase B — DEFERRED BY DESIGN (not skipped):** "expand deterministic checks" is now intentionally gated on the Phase-C telemetry. Building more speculative regex guards before data shows what's actually failing would repeat the reactive-firefighting loop this overhaul was meant to end. The deterministic-first net is already broad (markdown, dashes, CJK, casing, filler closers, timelines, fabrication, audit-on-launch, irrelevant/channel-mismatched cases, credentials, launch CTA). NEXT B target = whatever tops the "⚠ Top rule violations (30d)" panel after a few days of real use.

**A–F overhaul status: COMPLETE.** A (routing) ✓, B (deferred-by-design, telemetry-gated) ✓, C (telemetry) ✓, D (focused enforcer) ✓, E (stable IDs) ✓, F (analyser hardening) ✓.

**Outcomes stats fixes DONE (2026-06-04) — `_build_outcome_stats_prompt_section`:**
- **Denominator bug:** reply-rate base now = all submitted (`_NONDRAFT` incl. viewed + invited). Was `resolved + sent`, dropping viewed/invited and inflating the rate. (Live funnel: 31 submitted vs the old wrong 23.)
- **`invited` now positive** in both global `positive` and segmented `_POSITIVE` — matches its winner-class status in routing.
- **Graduated gate:** `<3 submitted` → empty; `3-9 resolved` → short global line + "small sample, weight lightly" caveat; `>=10 resolved` → full segmented. Was a hard `<10 resolved → empty` that kept the engine DORMANT (only 2 resolved). Now emits at real volume — verified it produces "Submitted: 31 | Positive 4 (13%)" instead of nothing.

**Sync v2 extended to the MESSAGES (reply) leg (2026-06-05):** the messages-inbox leg was still on the old relay (background `MESSAGES_STATUS_SYNC` → cross-tab `cockpit:status:synced`) and kept returning "0 new". Rebuilt it to the same reliable pattern as the proposals leg:
- `background.js`: messages tab now opens with `?falconsync=1` and `active:true` (DOM scrape of the conversation list needs rendering; the proposals leg stays `active:false` because it's a raw-HTML scan).
- `messages-list.js` (v2): detects the `falconsync` marker (URL → sessionStorage stash → ASK_AUTO_SYNC fallback), scrapes the inbox, **POSTs directly to `/messages-status-sync`**, shows its own green on-page banner. No relay. Also scrapes the last-message preview + a `last_from_client` flag.
- `/messages-status-sync`: stores the inbox `last_message` preview as `client_reply_text` (only when the client sent last AND no fuller captured reply exists). Full reply text still comes from the per-conversation `/capture-conversation`.
- `Outcomes.jsx`: `syncFromUpwork` no longer waits on a relay event (neither leg uses it now). It just confirms the tabs opened, points to the two banners, and auto-refreshes the list 3× so promoted statuses surface without a manual reload.
- Extension → v3.4. Both legs are now "one shot, self-reporting, direct-POST."
- ⚠ Requires uvicorn restart + extension reload to take effect (recurring gotcha this session: the running backend has been stale).

Also wired this session: `_upsert_proposal_status` now stores `client_reply_text` (so a captured reply populates the card, not just the status); `_PROMOTABLE_TO_REPLIED` and `_STATUS_RANK` now include `invited`; messages.js v3.3 client_name blacklist (no more "Proposal submitted" as the client).

**NEXT BIG PHASE — KB-grounded asset manifest + claim-grounding (agenda, 2026-06-06):**
Root pattern behind every fabrication/miss this session: the generator's belief about "what Artem has" diverges from the KB. Two directions — (a) KB has it but the hardcoded prompt inventory doesn't → generator can't use it (the technical-SEO audit sample, KB entry 419, was forbidden because it wasn't in the prompt list); (b) KB lacks it → generator invents it (70+-city map pack, SGE recovery, "proven migration recovery"). The attachables/credentials inventory is a hardcoded prompt block — a static exception that breaks the "KB-grounded" design and must be patched by hand each time (we did exactly that for the audit sample).
Fix (the highest-leverage remaining work — dissolves the whole class instead of whack-a-mole):
  1. **KB-derived asset manifest:** tag real assets in the KB (case-study PDFs, SEO audit sample, PPC audit sample, promotion-plan sample) as an `asset` type / `asset:*` tags; inject THAT as the authoritative "what you can attach/cite" list at generate-time; delete the hardcoded ATTACHMENTS & SAMPLES block. Add an asset to the KB → instantly usable; no asset → nothing to claim.
  2. **Claim-grounding check (deterministic):** verify every "i'm attaching X" / cited case maps to a real manifest asset → strip if not (kills fabricated attachments/cases); flag if the job clearly needs a manifest asset the draft omits (catches misses like today's audit sample).
  Net: generator can only claim what the KB backs, and uses everything the KB provides; adding/removing assets becomes pure KB data entry. Multi-file (~few hours). Start with part 1 alone if scoping down.

**Post-overhaul recommendation (2026-06-04):** stop adding speculative features. Use the tool for several days so (a) the `⚠ Top rule violations` telemetry shows the real top failure modes (→ targeted Phase B), and (b) the now-live Outcomes stats accumulate resolved proposals. Both turn future work data-driven instead of reactive. Also: load real local-SEO/GBP case studies into the KB — the generator is currently blind there (surfaced when it had no grounded local case and an earlier hand-generation fabricated a "70+ city map pack" case that does not exist).

### Cover-letter cleaning pipeline — DETERMINISTIC-FIRST principle (2026-06-04)

**Hard-won lesson:** the Haiku rule-enforcer (the second Claude pass) is UNRELIABLE for mechanical fixes. Across many iterations it repeatedly ignored explicit "delete this paragraph" / "remove this phrase" instructions. Conclusion, now the governing rule:

> **If a violation is 100% pattern-detectable, repair it in CODE, never delegate the fix to the LLM enforcer.** Detect with regex → fix with regex. Reserve the LLM enforcer ONLY for genuinely judgment-based rewrites (reframing a claim, bridging a vertical gap), never for deletions/substitutions a regex can do.

**The pipeline.** Every cover-letter output (BOTH the rule-pre-check-passed early-return path AND the post-enforcer path — they must stay in sync) runs this ordered chain before `setProposal`:

```
_cleanPasteText( text )                         // markdown strip, em/en-dash→hyphen,
                                                 // CJK/non-Latin script strip, space cleanup
  → _stripGenericCaseParagraphs( …, isReg )      // on regulated/YMYL jobs, delete paragraphs
                                                 // leading with a generic-consumer case name
  → _humanizeCasing( … )                          // always-correct "I", "Artem", sentence/line
                                                 // starts; skip-list for iOS/eCommerce/etc.
  → .trim()
```

- **`_cleanPasteText`** also runs once on the first-pass draft (before the enforcer) AND again here on the final text — it's idempotent. This guarantees cleanup even when the enforcer introduces or fails to remove an artifact. Shared with chat/screening-answer output.
  - **CJK strip rationale:** the letter is English-only, so any Chinese/Japanese/Korean/fullwidth char is ALWAYS a Sonnet token glitch (observed: "審査" emitted for "review/scrutiny"). Stripped unconditionally; doubled spaces + pre-punctuation spaces collapsed.
- **`_humanizeCasing` philosophy:** casing is NEVER where human imperfection lives. Uniform lowercase "i"/"artem" is an AI tell, not a typo. Casing is always corrected deterministically; the hand-typed feel comes solely from the prompt's typo/punctuation/rhythm channel (dialled to 1–2 per letter). The old "use capital I 40–60% of the time" prompt rule was DELETED.

**Deterministic guards added this session** (detect in the enforcer pre-check; many also fixed in-code): `wrongAuditOfferOnLaunch`, `launchJobMissingCTA` (Rule 450 "5 working days" launch CTA), `irrelevantCaseOnRegulated` + the in-code `_stripGenericCaseParagraphs`, `vapeOnPpcOnlyJob` (Vape is an SEO case — channel-mismatch on pure-PPC), `missingYearsExperience` / `ppcMissingPremierPartner` (Rule 439). Regulated-vertical detection widened to peptide/bio-hacking/skincare/aesthetic/med-spa/cosmetic/YMYL across both the routing classifier and `REGULATED_VERTICAL_RE`.

**KB rule changes this session:** 407 rewritten (relevance-over-quantity, never pad, channel-match, restricted→restricted-only cases); 437 + channel caveat (Vape only on SEO-inclusive jobs); 450 + "5 working days" launch CTA; sign-off "artem"→"Artem" everywhere.

---

## 17. Conversation-capture status promotion + Outcomes refresh (2026-06-07)

Three bugs surfaced while capturing a real client reply (Rashida Ali-Campbell, job 1405, "Google ad campaign for nonprofit"): the capture detected the reply but the proposal never moved off `sent`, and the Outcomes tab kept showing the stale status.

### Bug 1 — client-name suffix poisoned the job match (THE root cause). FIXED.
`/capture-conversation` in `api/main.py` builds the KB title, then appends `" — <Client Name>"` (so the Outcomes row reads "Job — Client"). The job-matching block ran *after* that mutation and searched `Job.title.ilike(title)` / `ilike("%"+title[:60]+"%")` using the **suffixed** string — no Job row carries the client name, so the match silently returned `null`. With no matched Job, `_upsert_proposal_status` was never called, so the detected `replied` signal was dropped on **every** captured reply.
- **Fix:** snapshot the bare title into `match_title` *before* the suffix is appended, and match against `match_title`. Verified: suffixed → no match; bare → matches job 1405. Proposal 33 promoted `sent → replied`, reply text stored.
- **Note:** `/capture-standalone-proposal` was already correct (it matches by `upwork_job_id`/title before any suffixing) — only the conversation endpoint had the bug.

### Bug 2 — misleading "backend has old code" debug. FIXED.
The popup debug panel (`upwork-enricher/popup.js`, `formatDebugInfo`) rendered fields from `/capture-standalone-proposal` (`_proposal_created`, `_backfilled_fields`) against a `/capture-conversation` response, which never returns them → a permanent false "`_backfilled_fields: <MISSING — backend has old code, restart uvicorn>`" warning plus `_proposal_created: false` even on a successful promotion. Now the renderer detects the flow (presence of `_detected_status`/`_client_reply_chars` = conversation capture) and shows the right diagnostics: `_detected_status`, `_proposal_status_after`, `_client_reply_chars`, plus a clear "⚠ No Job matched → status NOT updated" when `_matched_job_id` is null.

### Bug 3 — Outcomes tab showed stale status after capture. FIXED (focus-refetch only).
Captures happen in a separate Upwork browser tab. The Outcomes list only re-fetched on (a) in-app tab switch (`active` prop) or (b) the extension's `CONVERSATION_SAVED` → `cockpit:outcome:saved` event — but if the user was already sitting on the Outcomes tab and `bridge.js` wasn't live on the dashboard tab at capture time, neither fired, so the row kept its old `sent` badge.
- **Fix:** `Outcomes.jsx` now also re-fetches on `window` `focus` / `document` `visibilitychange` (gated on `active`), so switching back from the Upwork tab self-heals the list. No manual Ctrl+F5.
- **Deferred by user choice (real but separate):** (i) `⤴ share with claude` snapshots the expanded-or-first row, so it silently grabbed an unrelated proposal (#34, mytender.io) — should confirm/indicate its target. (ii) A captured conversation writes BOTH a `/proposals` row and a KB `sent_proposal` row; the client-name suffix defeats the title-based dedup in `fetchProposals`, so the same thread can appear twice in Outcomes.

---

## 15. Glossary

- **Job** — A captured Upwork job posting (one row in `jobs`).
- **Enrichment** — Extra fields scraped from upwork.com by the Chrome extension and merged into the existing Job row.
- **Proposal** — A specific application Artem sent for a job, with its own status lifecycle.
- **KB entry** — A unit of knowledge in the KB: a case study, a sent proposal, a client reply, an article, a freeform note, a distilled chat takeaway.
- **Outcome** — The current status of a proposal in the funnel (sent → viewed → replied → … → hired/ghosted).
- **Feature bucket** — A combination of job attributes (country, rate band, client spend tier, …) used to compute historical win rates.
- **Anti-hallucination instruction** — The system-prompt clause that forces Claude to only cite facts present in the KB.
- **Distillation** — The flow where Claude reviews a chat conversation and proposes candidate KB entries for user approval. The mechanism by which chat conversations actually make the system smarter.
- **Teach mode** — Global-scope chat (no specific job loaded) used for KB curation.
- **Per-job chat** — Job-scope chat that auto-loads the job row + KB into the system prompt, used for consultation and proposal iteration.

---

## 17. Upwork API integration — probe findings & plan (2026-06-08)

Artem was granted a **read-only public API key** ("Upwork Personal Cockpit"). We probed it
exhaustively (`scripts/upwork_probe.py`, `scripts/upwork_probe2.py`; OAuth + GraphQL client
in `api/upwork_api.py`; routes `/upwork/connect`, `/callback`, `/upwork/status`, `/upwork/probe`).

### Auth
- **3-legged authorization-code only.** Client-credentials (2-legged) returns `unauthorized_client`.
- Cloudflare fronts upwork.com and 403s the default httpx User-Agent — a browser UA is required on every call.
- Token saved to `.upwork_token.json` (repo root, gitignore-worthy), auto-refreshed.
- Endpoints: authorize `https://www.upwork.com/ab/account-security/oauth2/authorize`,
  token `https://www.upwork.com/api/v3/oauth2/token`, GraphQL `https://api.upwork.com/graphql`.
  Callback `http://localhost:8000/callback`.

### What the key CAN do (confirmed by live calls)
- `marketplaceJobPostingsSearch(marketPlaceJobFilter, searchType, sortAttributes)` — **works**, 3,152
  results for "google ads". `searchType: USER_JOBS_SEARCH`, `sortAttributes:[{field:RECENCY}]`.
- `user` — works (returns Artem's account).
- Per-job node type `MarketplaceJobPostingSearchResult` returns (maps ~1:1 to the `jobs` table):
  id, title, description (FULL, untruncated), ciphertext (`~02…`), createdDateTime/publishedDateTime,
  amount (Money, fixed), hourlyBudgetMin/Max (Money), weeklyBudget, duration, engagement,
  experienceLevel, category, subcategory, skills, occupations, totalApplicants (proposals count),
  freelancersToHire/totalFreelancersToHire, premium, enterprise, preferredFreelancerLocation(+Mandatory)
  (= geo restriction), `applied` (bool — whether Artem already applied), and `client` info
  (totalSpent, totalHires, totalReviews, verificationStatus, location.country).

### What the key CANNOT do (permission-denied at call time)
- `vendorProposals` (own proposals + statuses) → **denied**. So **outcome-sync via API is NOT possible** —
  the viewed-status scraper stays.
- `ApplicationsBidStats` (avg/min/max bid on a job) → **denied** (field-level scope block inside an
  otherwise-allowed query). And no field anywhere exposes the client's **avg hourly rate PAID** —
  that signal remains extension-only (the 💵 badge can't show on API jobs).
- RICH SEARCH (added 2026-06-10): the allowed search node carries far more than first mapped —
  `client.totalFeedback` (rating), `client.totalPostedJobs` (→ hire_rate = hires/posted),
  `job.activityStat.jobActivity` (invitesSent, totalInvitedToInterview, totalHired per job =
  the ALREADY-HIRED disqualifier, totalUnansweredInvites), `skills{prettyName}` (→ keywords).
  All now mapped in `_map_node`; API jobs arrive with near-extension-level enrichment in ONE call.
  Still extension-only: avg rate paid, connects_required, screening questions, client city/member-since.
- `roomList` / `room` (messages) → denied. Reply detection stays on the scraper.
- `bidsForJob` (top-4 competitor bids) → denied.
- `clientsWorkHistory` → denied.
These exist in the schema (introspection lists everything) but are gated by oauth2 scopes.

### Server-side filters available (`MarketplaceJobFilter`)
searchExpression_eq / titleExpression_eq / skillExpression_eq (keywords), categoryIds_any,
subcategoryIds_any, occupationIds_any, ontologySkillIds_all, jobType_eq (ContractType),
workload_eq, duration_any, clientHiresRange_eq, clientFeedBackRange_eq, budgetRange_eq,
verifiedPaymentOnly_eq, previousClients_eq, experienceLevel_eq, locations_any / visitorCountry_eq,
daysPosted_eq, proposalRange_eq, pagination_eq.
→ Almost the entire bot filter set pushes server-side. Only **stop-words** and **avg-rate floor**
need our backend post-filter (avg hourly rate paid is not in the search client node).

### Plan: additive dual feed — Steps 1-2 SHIPPED 2026-06-08
1. ✅ `source` column on `jobs` (`'bot'` default / `'api'`), dedup on `upwork_job_id`. Migration backfills legacy rows to `bot`.
2. ✅ `api/upwork_api.py` `search_jobs(expr, first, after)` + `_map_node` → Job columns. Pagination needs `after:"0"` (upstream encodes paging as `{after};{first}`, a null after 500s). `POST /api-fetch` upserts with `source='api'`.
   IMPORTANT: API jobs carry **partial structured data** (rate, client spend/reviews/verification, country, applicants, geo, category) — enough to analyse, but they are NOT marked "enriched". That badge means the extension scraped FULL detail (hire rate, avg rate, client reviews, screening questions, connects). API jobs get `enriched_at=NULL`; `isEnriched` in JobList.jsx is source-aware (API jobs need an explicit extension Enrich to qualify). [Early bug: stamping enriched_at made every API row show the enriched badge — fixed.]
   - ✅ Frontend: feed toggle (All/Bot/API) + "⤓ Fetch API" button in the sidebar. Vite proxy needs `/api-fetch` + `/upwork` entries (added).
3. ✅ SHIPPED: Feed Settings (keywords, stop-words, rate floors, exclude-countries, payment-verified, require-keyword-in-text) in `feed_config.json` (seeded from the bot). `GET/PUT /feed-config`; `FeedSettings.jsx` modal (⚙ button by the feed toggle). `/api-fetch` now: per-keyword search → merge/dedup → `_row_passes` post-filter → upsert; returns drop-reason stats.
   KEY FINDING: the API `searchExpression` is loose OR-ish full-text ("ppc" and "google ads" return the same top jobs; multi-term/`OR` broadens to junk). So precision comes from the post-filter (`require_keyword_in_text` + stop words), not the search. Per-keyword searches give breadth; the filter gives precision — mirrors the bot.
   Live result: 16 kw → 320 raw → 167 unique → 46 kept / 121 dropped (facebook:20, no-keyword-in-text:42, linkedin:8, fixed<100:11, hourly<25:6, …).
Nothing in the bot/scraper/analyser/generator paths changes.

### Auto-refresh — SHIPPED 2026-06-08
`_api_feed_loop()` (api/main.py, registered on startup next to the ghost-sweep) pulls+filters+upserts
on `feed_config.auto_fetch_minutes` (default **3 min** ≈ "live like the bot"; 0 = manual only). Reads
the interval each cycle so Feed Settings changes apply without restart; runs fetch+DB in a threadpool
so it never stalls the event loop; gated on `is_connected()`; errors back off 5 min. The frontend's
existing 10s `/jobs` poll surfaces new auto-fetched jobs automatically — no manual ⤓ Fetch needed.
`POST /api-feed/prune` re-applies the filter to existing API jobs (deletes leftovers; protects jobs
with proposals). API client spend is mapped to both `client_total_spent_detail` and `client_spend`
(so it renders in the feed row like bot jobs). Inherent gaps vs bot: no avg-rate signal (API limit),
poll cadence vs real-time push.

### Future option
The denials are scope-gated, not account-gated. Artem can **"Edit Key Details"** to request the
proposals + messages scopes; if granted, `vendorProposals` would unlock **API-native outcome sync**
(retiring the worst scraper). Historically those scopes are harder to get — build on what works now.

---

## 18. Web development scope expansion (2026-06-15)

Artem / IT Force is expanding Upwork scope to include **ecommerce web development** (Shopify, WordPress / WooCommerce, OpenCart) alongside the existing PPC / SEO vertical.

### Positioning decisions

- **Agency-as-freelancer pattern** applies here exactly as for PPC/SEO: Artem acts as the freelancer; what IT Force does internally (who codes what) is not disclosed to the client. No change to the existing approach.
- **No scope exclusions for now.** No stack, budget, or industry restrictions until real data shows a pattern worth filtering.
- **Full-scope differentiator** is the core pitch: most web devs build the site, then the client separately hires SEO later. IT Force delivers development + SEO-ready architecture + GA4/GTM analytics in one engagement.
- **Credential framing:** 12 years is stated as "12 years in digital / ecommerce" — NOT "12 years of web development" (false). Google Premier Partner badge is NOT cited on pure web dev jobs (PPC-only credential).
- **Primary case study:** GKit (gkit.com.ua) — OpenCart + KeepinCRM bidirectional sync, dual-language (UA/RU) hreflang, SEO architecture, GA4/GTM ecommerce tracking. Launched Q1 2026; 2,600 impressions in month one. See KB for full details.

### Files changed

- **`feed_config.json`**: Added 9 web dev keywords (`shopify developer`, `shopify store`, `shopify`, `wordpress developer`, `wordpress website`, `woocommerce`, `opencart`, `ecommerce website development`, `ecommerce store development`). Removed `react` and `frontend developer`/`backend developer`/`full stack` from stop_words (these terms appear in legitimate web dev jobs; custom software engineering jobs are scored low by the analyser instead).
- **`frontend/src/components/JobDetail.jsx`**:
  - `jobScopes()`: new `webdev` scope — detects Shopify/WordPress/WooCommerce/OpenCart/ecommerce-dev keywords.
  - Analyser profile: expanded CORE EXPERTISE web dev section (was a one-line footnote); added web dev to WEAK FIT (custom software engineering = 2-4 not SKIP) and COMPETITIVE POSITIONING (full-scope differentiator).
  - Generator system prompt identifier updated to include "ecommerce web development".
- **`scripts/import_webdev.py`**: One-shot script that imports the GKit case study + 5 web dev KB rules. Run once with the backend up: `python scripts/import_webdev.py`.

### Feed keywords rationale

**API feed** (`feed_config.json`): 9 new keywords. The search API is OR-ish so precision comes from the `require_keyword_in_text` post-filter (already active). `per_keyword_limit: 20` caps results per keyword.

**Telegram bot (@OffersHunterBot)**: Artem must add keyword alerts manually in the bot interface. Recommended keywords to add:
- `shopify` (catches shopify store / developer / development / theme)
- `wordpress developer` or `wordpress development` (broad `wordpress` alone catches too many non-dev jobs)
- `woocommerce`
- `opencart`
- `ecommerce website` or `ecommerce development`

### Scope boundary (negative space)
- Custom software engineering (React SPA, Node.js, mobile apps, SaaS, blockchain) = **OUT OF SCOPE**. Not added to keywords. Analyser scores 2-4 (fit-based skip), not 0.
- Future 2 case studies: Artem will provide when ready. Import via `scripts/import_webdev.py` (add new entries to the `ENTRIES` list) or directly through the KB tab.

### Pending
- [ ] Artem adds web dev keywords to @OffersHunterBot
- [ ] Run `python scripts/import_webdev.py` once (backend must be running)
- [ ] 2 additional case studies (Artem to provide; import via KB tab or extend the script)
- [ ] Review first wave of captured web dev jobs; add `webdev`-scoped KB rules as patterns emerge (use the `⚠ Top rule violations` panel)

---

## 19. Background auto-enrichment (2026-06-15)

**Goal:** a job should enrich itself shortly after it lands in the feed, without Artem manually
opening each one. Applies to BOTH feeds (bot + API jobs that haven't been extension-enriched).

**Why it was cheap to build:** the per-job mechanics already existed. `content.js` scrapes any
Upwork job page on load and sends `ENRICH_JOB`; `background.js` already had `OPEN_BACKGROUND_TAB`
+ a `_bgTabs` set, and the `ENRICH_JOB` handler closes a tab that's in `_bgTabs` after a successful
scrape. The only missing pieces were a *queue* (what to enrich) and a *driver* (poll + open tabs).

### Backend (`api/main.py`, `api/upwork_api.py`, `db.py`)
- New jobs columns: `enrich_attempts INTEGER DEFAULT 0`, `last_enrich_attempt_at DATETIME`
  (runtime ALTER migration in `_ensure_job_columns`, mirrored in the `db.py` model).
- `GET /jobs/pending-enrich` — returns up to `auto_enrich_batch` jobs, newest first, where:
  enriched_at IS NULL · url present · not hidden · captured within `auto_enrich_max_age_hours` ·
  `enrich_attempts < _ENRICH_MAX_ATTEMPTS` (3) · past the `_ENRICH_COOLDOWN_MIN` (20 min) cooldown ·
  no proposal attached. Declared BEFORE `/jobs/{job_id}` so the literal path wins the route match.
  Returns `[]` when `feed_config.auto_enrich` is off.
- `POST /jobs/{id}/enrich-attempt` — increments `enrich_attempts`, stamps `last_enrich_attempt_at`.
- Config (`DEFAULT_FEED_CONFIG`): `auto_enrich` (true), `auto_enrich_batch` (2),
  `auto_enrich_max_age_hours` (72). **Note:** `save_feed_config` only persists keys present in
  `DEFAULT_FEED_CONFIG`, so any new feed setting MUST be added there or it silently won't save.

### Extension (`background.js`, manifest → 3.9)
- New `falcon-auto-enrich` chrome.alarm, period 3 min, first fire ~30s after load (registered in
  the shared `_registerAlarms` on both onInstalled + onStartup).
- `_runAutoEnrich()`: fetch the queue → for each job, **POST enrich-attempt BEFORE opening the
  tab** → `chrome.tabs.create({active:false})` → add to `_bgTabs` → `_scheduleTabCleanup(2min)`.
  Tabs staggered 6s apart. `_autoEnrichInFlight` guard prevents overlapping cycles. Backend
  unreachable = silent no-op (expected when the app is off).
- The failsafe tab-cleanup alarm now also clears `_bgTabs` (was only clearing `_syncTabs`).

### Frontend (`FeedSettings.jsx`)
- Auto-enrichment block: enable toggle + jobs-per-cycle + max-age. Labelled as affecting **both**
  feeds (the rest of that modal is API-feed-only).

### Key design decision — attempt tracking, not just `enriched_at`
`/enrich` stamps `enriched_at` unconditionally, so once any tab POSTs, the job leaves the queue.
That alone can't stop a job whose tab NEVER POSTs (login wall, dead/expired URL, background-tab
render throttle so the scraper finds nothing) from being reopened every single cycle forever.
`enrich_attempts` + the cooldown bound that: 3 tries, 20 min apart, then it's dropped from the
queue. Marking the attempt up front (before the tab opens) is what makes a dying tab still count.

**Known caveat (acceptable):** a partial background scrape (got client section but the activity
sidebar didn't hydrate behind an inactive tab — see the throttle note in `content.js` ~line 585)
still stamps `enriched_at` and leaves the queue. Those few jobs won't auto-retry; Artem manually
re-enriches the ones that matter before applying. If this proves common, the refinement is to
re-queue jobs that are enriched_at-set but missing key activity fields AND under the attempt cap.

### Negative space
- Tabs open **inactive** (`active:false`) by default — never steal Artem's focus. The proposals
  *list* sync needs `active:true` (virtualized rows), but job *detail* pages mostly hydrate fine
  inactive; partial results are handled by the caveat above, not by stealing focus.
- Bounded by design: small batch + 3-min cadence + recency window + attempt cap → no tab storm,
  and the queue self-empties once the feed is caught up (returns `[]`, nothing opens).

---

## 20. Generator fix — technical SEO audit must carry NO turnaround (2026-06-16)

**Symptom (recurring, 3× in a row):** the generator promised a "technical SEO audit in 2 working
days" — a rule violation.

**Root cause:** the hardcoded generator prompt (`JobDetail.jsx`, SEO deliverable section A) literally
instructed it: *"offer the concrete diagnostic deliverable (e.g. 'i can deliver a diagnostic crawl
+ redirect/indexation audit in 2 working days')."* That contradicts **KB Rule 416** — a technical
SEO audit is a **~2-week** job and its timeline is **omitted from the cover letter** — and it
mis-borrowed the **"2 working days"** turnaround that belongs ONLY to the **SEO promotion plan**
(KB Rule 402). The generator was faithfully following a wrong instruction. This is the same
"hardcoded prompt diverges from the KB" failure class flagged in §16.

**Turnaround map (authoritative):**
- Google Ads / PPC **audit** → "1 working day" (Rule 402) — required.
- SEO **promotion plan** → "2 working days" (Rule 402) — required.
- Technical SEO **audit** → **no timeline in the letter** (Rule 416; internal estimate ~2 weeks).

**Fix (two layers, deterministic-first per §16):**
1. **Prompt** corrected so it offers the diagnostic deliverable with NO day-count and spells out
   the turnaround map (which figure belongs to which deliverable).
2. **Deterministic strip** `_stripSeoAuditTurnaround()` — removes a day-count that directly follows
   an SEO-flavoured "audit" (`…seo/diagnostic/indexation/crawl/redirect/canonical/schema/migration…
   audit in N working days`). Self-gating: it can't touch the SEO plan's "plan within 2 working
   days" (no "audit" before the timing) or a PPC audit's "1 working day" (no SEO noun before
   "audit"). Applied at the early-clean point (before compliance checks, so it's gone on BOTH the
   early-return and enforcer paths) and again in both final `setProposal` chains (idempotent). Fires
   `_recordViolations('generator', …, ['seoAuditTurnaround'])` for telemetry.

The deterministic strip is the guarantee; the prompt edit just reduces how often Claude emits it.

**Gap closed 2026-09-25 (job 16252):** a BARE sentence — "Audit delivered within 1 working day." after a
technical-SEO diagnostic offer — carries no SEO noun, so the strip above couldn't see it. On a PPC job that
exact sentence is the required Google Ads turnaround (6 of the 7 in the sent corpus), so the text alone
can't decide. `_stripBareSeoAuditTurnaround` decides from the POSTING: on SEO-only postings (SEO signal, no
paid-media signal) it drops the day-count, unless the paragraph itself names Google Ads / PPC. Corpus: 0 of
the 7 real letters changed. Also added: the comma form ("technical SEO audit, delivered within N days").

---

## 21. Anti-fabrication rearchitecture — the grounding rework (scoped 2026-07-24)

**Status: SCOPED, not started. This is the canonical plan for the work §16 called "the highest-leverage remaining work — dissolves the whole class instead of whack-a-mole" (line ~1003). It supersedes the deferred §16 Phase B: we are no longer waiting on telemetry to add more speculative regex — we are changing the architecture.**

### 21.1 Why we keep shipping fixes forever (the diagnosis)

The generator (`JobDetail.jsx`, ~6,955 lines) runs a **"generate freely, then police"** pipeline: a ~40K-char system prompt with **312** prohibition phrases → the LLM writes whatever → **~40 regex post-processors** rewrite the output → an unreliable second Haiku "enforcer" (the code itself says it *"has repeatedly IGNORED"* rules, `JobDetail.jsx:1580`; *"the prompt rule … is unreliable, so enforce it in code"*, `:1941`). This structurally **cannot converge**:

1. **Guards are per-instance, not structural.** Each bug spawns a regex matching *that exact wording*; the model rephrases and the next failure is a new shape no regex anticipated. Enumerating all bad outputs is infinite.
2. **The prompt defeats itself.** Past a few dozen rules, per-rule compliance drops; rule #313 dilutes #1–312. This is why killed fabrications (e.g. Skin Reboot "$12k→$95k", killed 3+ times per WORKLOG) keep resurging — the ban is in there but drowned.
3. **Three sources of truth drift** — generator LLM, Haiku enforcer, regex layer — each with different gaps, contradicting each other.
4. **The KB/winners are used as STYLE, not as a CHECKED fact source.** The model imitates the *shape* of good letters, including confidently inventing plausible specifics. Nothing asks *"does every factual claim trace to an allowed fact?"* Phase-1 (the grounding *contract* in the prompt + fenced few-shot, done earlier) is persuasion, not enforcement — the model is free to decline it.
5. **Cases live as prose, so they recombine freely** — wrong metric, relabeled vertical, or (observed 2026-07-24) the *same case emitted twice* in one letter. `_CASE_META` (`JobDetail.jsx:1782`) identifies 16 cases **by name-regex only** and carries **zero structured facts** (name + a `pdf` boolean). The real figures live scattered as prose in the prompt/KB/`CASES.md`.

Evidence this is the right diagnosis, not pessimism: the 2026-07-24 letter that triggered this had **zero fabricated metrics** (the Phase-1 grounding held on numbers) — the two failures were exactly the classes regex can't catch: a **novel-shape fabrication** ("Danish brand launching in Israel" — inferred the target market from the client's *account country*) and a **structural bug** (case block emitted twice).

### 21.2 The inversion — "constrain, then generate, then verify"

Stop policing outputs; constrain inputs and verify claims. Three components, each independently valuable:

- **A. Structured case ledger** — cases become data, not prose. Kills metric-drift, vertical-relabeling, and duplicate-case bugs *by construction*.
- **B. Deterministic grounding checker** (the unbuilt "Phase 2" / §16's claim-grounding check) — after generation, every *deterministically-checkable* factual claim must trace to an allowed source or it is stripped/flagged. A **checker** (pass/fail per claim), not an LLM rephraser — so it cannot "ignore" rules the way Haiku does.
- **C. Prompt slim-down** (the unbuilt "Phase 3") — replace 312 prohibitions with ~10 positive rules + the structured inputs. Fewer rules → higher compliance. Regex demotes from primary mechanism to thin safety net.

### 21.3 Component A — Structured case ledger

Single source of truth for every case study, replacing the scattered prose + `_CASE_META` + the hardcoded attachables inventory (§16 line 1002 flagged that hardcoded inventory as a design break).

**Storage:** a `cases` table (or a dedicated `kb_entries` sub-type with a structured JSON body — decide at build time; a table is cleaner). One row per case:

| column | type | notes |
|---|---|---|
| `id` | TEXT PK | stable slug, e.g. `skin-reboot` |
| `name` | TEXT | display name, e.g. "Skin Reboot" |
| `vertical` | TEXT | canonical, e.g. `ecom-health`, `local-service`, `web-dev` — never relabeled by the model |
| `service` | TEXT | `ppc` / `seo` / `web-dev` — used to match case to job/question domain |
| `attachment` | TEXT | `pdf` / `profile-highlights` / `none` — drives the inline label deterministically |
| `metrics` | JSON | array of **fixed, approved strings**, e.g. `["+693.8% revenue", "17.51 PMax ROAS"]` — the ONLY figures allowed for this case |
| `one_liner` | TEXT | what the work WAS (approved description, no metrics) |
| `is_real` | BOOL | guards against a fabricated case ever being added |

Seed from the real data already in the repo: `_CASE_META`'s 16 names + the verified figures in `CASES.md` (e.g. `CASES.md:138` — Skin Reboot: +693.8% revenue, 17.51 PMax ROAS, overall 15.04). **This is a data-entry task, not a guess — every metric must be copied from an existing verified record; anything without one gets `metrics: []` and Artem fills it.**

**How the generator uses it:** the model may only **reference case IDs** (e.g. emit a placeholder `{{case:skin-reboot}}`); the app expands each placeholder into the canonical case line from the ledger (name + inline attachment label + approved one-liner + approved metrics). Consequences, all structural:
- Metrics can't drift (rendered from `metrics`, not typed by the model).
- Verticals can't be relabeled (never model-authored).
- **A case cannot appear twice** — the expander dedups by ID and emits one results block. (Directly kills the 2026-07-24 duplicate-block bug.)
- The "attachables inventory" stops being a hardcoded prompt block that drifts from the KB — the ledger *is* the inventory.

### 21.4 Component B — Deterministic grounding checker

Runs on the generated draft *before* it reaches the textarea. For each **deterministically-checkable claim class**, extract the claims and verify against an allowed source; strip or hard-flag anything untraceable. Scope is deliberately limited to claim classes that are (a) high-frequency failures and (b) mechanically decidable — we do **not** rebuild a semantic LLM judge.

| Claim class | Extractor | Allowed source | Action if untraceable |
|---|---|---|---|
| **Metrics / numbers** (`+X%`, `N ROAS`, `$N`, `-N% CPA`) | numeric+unit regex, scoped to case lines | the referenced case's `metrics` in the ledger | strip the number / revert to ledger value; flag `metricNotInLedger` |
| **Case references** | case-name / `{{case:…}}` match | ledger `id`s; each may appear **once** | drop unknown case; dedup repeats; flag `caseUnknown` / `caseDuplicated` |
| **Geo / market nouns** (country, region, city, "launching in X") | gazetteer + `\b(launching\|expanding\|targeting) in <Place>\b` | **must appear in the job posting text** — the client's *account country* does NOT count | strip the market claim; flag `marketNotInPosting` |
| **Attachment claims** ("attached as PDF", "in profile highlights", "i'm attaching X") | phrase match | must map to a real ledger `attachment` for a cited case | strip claim; flag `attachmentUnbacked` (this is §16 line 1005's check) |
| **Deliverable / turnaround** | reuse existing `_stripSeoAuditTurnaround` family | KB turnaround map (§20) | already deterministic — fold under this checker |
| **Case location** (added 2026-09-24) | closed place vocabulary, case-sensitive, in the case's window (paragraph it opens, else its sentence) | the case's ledger `geo` groups | **enforced since 2026-09-27** (owner-approved): the place is DELETED in clear-cut shapes — adjective, short parenthetical, list item / appositive, clause-final "in/across X" — recorded `caseGeoStripped`; anything else stays `caseGeoNotInLedger` |
| **Case timeframe** (added 2026-09-24) | durations / years / month ranges / quarters in the case's window | the case's ledger `periods` / `years` (durations ±20%) | **record-only**: flag `caseTimeframeNotInLedger` |

**Design rules:**
- **Checker, not rewriter.** It removes or reverts specific spans and records a violation code; it never paraphrases. Deterministic and idempotent.
- **Two outcomes per claim:** trace → keep; no-trace → strip + record. No "maybe."
- **Telemetry:** every strip fires `_recordViolations('generator', …, [code])` (the §16 `⚠ Top rule violations (30d)` panel), so we *measure* the fabrication rate dropping instead of guessing.
- **The client-account-country rule is explicit:** `marketNotInPosting` must treat the enriched `client.country` as NOT a licence to name a target market. Only the posting body authorizes a geo/market claim.

### 21.5 Component C — Prompt slim-down

Only after A + B are live and shadow-verified (below). Replace the 312-prohibition wall with:
- ~10 **positive** high-signal rules (voice, diagnose-first, one results block, no market you can't cite, use `{{case:…}}` placeholders).
- The structured inputs (ledger case list for this job's domain, job facts, outcome stats).
- The regex guards stay as a **safety net** but are no longer the primary mechanism.

Measure per-rule compliance before/after via the violation telemetry — the hypothesis is that fewer, clearer rules *raise* compliance. If a specific removed prohibition regresses, it goes back as a checker claim-class (B), not as prompt text.

### 21.6 Build sequence & acceptance

Each step ships independently and is strictly better than before. Do them in order — B depends on A's IDs; C depends on B's telemetry.

- **Step 21-A (ledger):** create the `cases` store + seed from `_CASE_META` + `CASES.md`; add the placeholder-expansion render step; leave the prompt otherwise unchanged (model can emit either prose *or* `{{case:…}}` during transition). **Acceptance:** a letter using `{{case:skin-reboot}}` renders the canonical line with correct attachment label and real metrics; emitting the same ID twice yields one block.
- **Step 21-B (checker) — SHADOW FIRST:** build the checker to *record* violations without stripping, run it on every generation for ~1 week. **Acceptance:** the `⚠ Top rule violations` panel shows `metricNotInLedger` / `marketNotInPosting` / `caseDuplicated` / `attachmentUnbacked` counts on real letters, matching hand-review. **Then flip to enforce** (strip/revert). **Acceptance:** the 2026-07-24 letter's two failures (Israel market, duplicate case block) are both caught and corrected automatically.
- **Step 21-C (slim prompt):** only after B enforces cleanly. **Acceptance:** prohibition count down to ≤ ~40; violation rate per letter (30d telemetry) is **flat or lower** than pre-slim. If it rises, revert the specific rule as a checker class.

### 21.7 Shadow-mode rollout (don't regress)

The generator is load-bearing — Artem sends these daily. So: **A ships behind acceptance of both prose and placeholders** (no hard cutover); **B ships in record-only shadow mode first**, flips to enforce only once telemetry confirms it matches hand-review; **C ships last, gated on B's numbers.** At no point is there a big-bang rewrite of the 6,955-line file — the existing regex net stays live underneath the whole migration and is only thinned in 21-C.

### 21.8 Negative space (scope discipline — do NOT do these)

- **No semantic LLM judge / third Claude call.** B is deterministic claim-classes only. Fuzzy "is this sentence on-strategy?" checks are explicitly out — that's how we got the unreliable Haiku enforcer.
- **No rewrite of `JobDetail.jsx` in one pass.** Incremental, behind the shadow flags above.
- **No new fabricated headroom.** The ledger only holds `is_real` cases with verified metrics; a case with no verified figure gets `metrics: []`, not an invented number.
- **No embeddings / RAG** for case selection — domain/vertical tag match is enough at this scale (consistent with §9).
- **No deleting the regex guards up front.** They're the safety net during migration; only 21-C thins them, and only where telemetry shows the checker + slim prompt cover the case.

### 21.9 Success metric

Not "zero bugs" — the honest target is: **the fabrication/structural-bug rate per letter (from the `⚠ Top rule violations` 30d telemetry) trends down and stays down after 21-C, without a new regex being added for each new failure shape.** The tell that it worked: new failure *shapes* get absorbed by an existing checker class (or the ledger) instead of requiring a bespoke fix. That is the difference between a treadmill and a wall.

### 21.10 Build status

- **Step 21-A — DONE (2026-07-27).** Case ledger + `{{case:id}}` placeholder expansion shipped.
  - **STORAGE DECISION (deviation from §21.3's "a table is cleaner", made per its own "decide at build" clause):** the ledger is a **frontend data module** `frontend/src/lib/caseLedger.js`, not a DB table. Rationale: both the expander (21-A) and the grounding checker (21-B, planned at `frontend/src/lib/groundingCheck.js`) run **client-side before the textarea**, so a JS module is the source of truth for both with zero DB/API surface and **zero regression risk** to the load-bearing generator. A `cases` DB table + CRUD is deferred until there is an **editing UI** or a **backend consumer** — neither exists in 21-A/21-B scope. **Owner: confirm you're happy with data-as-code, or ask for the table.**
  - Seeded all 16 `_CASE_META` cases with **verified** figures only (sources: KB #1 overview, `CASES.md`, KB #518 web-dev portfolio, KB #32 Oxytec). No invented numbers; no case needed `metrics: []`. **GKit** carries only weak first-month figures (2,600 impressions / 42 clicks) — flagged for Artem to supply stronger metrics.
  - Wiring: `expandCasePlaceholders(text).text` is the **innermost** step of both generate emit chains (`JobDetail.jsx` ~5983 / ~6418), running before `_cleanPasteText` + the `_strip*` pile. Accepts **both** prose and placeholders (no cutover) — prose passes through untouched.
  - Acceptance verified (Node unit test): `{{case:skin-reboot}}` → canonical line with `(attached as PDF)` + real metrics (no `$12k→$95k`); the same id twice → **one** block; unknown id dropped; idempotent.
  - `_CASE_META` and the old prose menus are **NOT yet removed** — that's part of 21-C (only after the checker proves coverage). The ledger is additive for now.
- **Step 21-B (grounding checker) — DONE in SHADOW (2026-07-27).** `frontend/src/lib/groundingCheck.js` — pure, deterministic, five §21.4 claim-classes: `metricNotInLedger`, `caseDuplicated`, `attachmentUnbacked`, `marketNotInPosting`, `seoAuditTurnaround`. Wired into both generate emit points via `_gcShadow()` behind a single `GC_ENFORCE` constant (**default `false` = shadow**: records violation codes to the `⚠ Top rule violations` telemetry, returns the letter UNCHANGED).
  - **Scoping (deliberate, false-positive discipline):** metric + attachment checks are scoped to **paragraphs that name a ledger case** — so pattern statements ("most accounts leak 30-40% of budget") are never touched. `metricNotInLedger` is **number-based** against the cited case's ledger figures. `marketNotInPosting` reads **only the posting body** (gazetteer-gated countries/demonyms/codes) — the client's account country is never a licence.
  - **Which defects the checker owns vs. the ledger owns:** the checker catches the **named-case** classes (job-8484 #4 metric, #5 dup-label, #6 turnaround; 2026-07-24 Israel/Danish market + duplicate block). The **anonymized/relabeled** forms (#1's unnamed story, #2 relabel, #3's anon half) are killed by the **ledger at 21-C** — once the prompt must emit `{{case:id}}`, an anonymized fabricated story or a relabeled vertical is unwriteable. "Catch all six" is a property of the **combined** system.
  - **Verified (bundled Node test, 12/12):** the job-8484 fixture fires `metricNotInLedger` + `caseDuplicated` + `attachmentUnbacked` + `seoAuditTurnaround`; the ledger line for skin-reboot has no Shopify/fabricated numbers and dedups to one block; the 2026-07-24 fixture fires `marketNotInPosting` (and does NOT when the posting authorises the market); a **CLEAN letter → ZERO flags** (incl. the "30-40%" pattern line and the PPC "1 working day" audit); shadow returns text unchanged; enforce strips the fabricated number / collapses the dup label.
  - **TO FLIP ENFORCE:** after the ~1-week shadow soak proves the panel counts match hand-review, set `GC_ENFORCE = true` (one line) — **owner check-in required first** (owner rule). Enforce actions are conservative: strip the untraceable metric number, `[market]` the unbacked geo, fix/dedup the attachment label; `caseDuplicated` + `seoAuditTurnaround` stay flag-only (dedup/strip handled structurally by the ledger and the existing `_stripSeoAuditTurnaround`).
  - Known limitation carried forward: dual-`service` cases (skin-reboot/derma are seo+ppc; ledger stores one primary) — a 21-C matching concern.
- **`GC_ENFORCE` flipped to `true` 2026-08-19** (commit `b8ecf2f`), after fixing 2 latent enforce-path bugs found while testing the flip (attachment-label rewrite firing unconditionally; metric/market enforcement leaving broken sentence fragments instead of removing the whole sentence). Same-day follow-up fixes: the chat-based proposal-rewrite path was bypassing `_gcShadow` entirely (fixed, commit `a507263`) and a new `tooManyCaseStudies` claim-class was added — so the clean-telemetry clock for 21-C's gate effectively restarts from 2026-08-19, not from the original 07-27 shadow ship.
- **Step 21-C (slim prompt) — BLOCKED.** Two gates, both must clear before starting:
  1. **Enforce soak** (§21.6) — **CLEAR as of 2026-08-26** (WORKLOG.md, "gate 1 hand-review pass" entry). Verified against real `rule_violations` telemetry: no new/unrecognized violation shapes since the 2026-08-19 fixes, no `groundingCheck.js` changes in that window, and the two high-volume days both traced to already-documented real bugs (not checker false-positives) — evidence-based, not just absence of complaints.
  2. **Case-relevance pre-filter — BUILT as of 2026-08-26** (WORKLOG.md, two entries: "gate 2: started the case-relevance pre-filter" then "gate 2 finished"). `caseStudyDomainMismatch` (`JobDetail.jsx`) is now fully derived from `CASE_LEDGER.service` instead of three hand-written name lists that had drifted badly out of sync with the ledger, and covers all three service axes (PPC/SEO/web-dev) instead of just PPC-vs-SEO — the ledger-matching mechanism §21-C's own plan calls for ("structured inputs — ledger case list for this job's domain"). The job-classification signal feeding it (`jobIsWebdev`) was also fixed: the old bare platform-name matching (shopify/woocommerce/opencart/magento firing on any mention, no build-intent check) is now gated behind `WEBDEV_INTENT_REQUIRED` — verified against all 172 real postings in the DB mentioning these platforms, not synthetic examples. End-to-end verified against the original motivating bug (job 13091, "Google Merchant Center Manager" citing SMASH/GKit) — now correctly caught. `WEBDEV_INTENT_REQUIRED` is a kill-switch (same pattern as `GC_ENFORCE`): flip to `false` to instantly restore the old bare-match behavior if it regresses something in real usage, no revert needed. One known residual edge case (an adjacent-technical-domain role listing "html/css knowledge" as a skill, not a build ask) deliberately left open — documented in the code comment, affected exactly 1 of 172 real postings tested.
  Both gates are now clear — 21-C can start whenever the owner is ready to check in on it.
- **Two claim classes added 2026-09-24 — `caseGeoNotInLedger`, `caseTimeframeNotInLedger`.** A case's location and timeframe are ledger facts now (`geo` / `location` / `periods` / `years` / `period_label`, seeded from KB #1, #506, #32, #502, #507, #487/#518 and CASES.md); `findCaseFactConflicts()` in `caseLedger.js`, called by `groundingCheck()`. Both are **record-only even with `GC_ENFORCE = true`**: a new class ships as a flag first (owner rule, as for 21-B itself), and sentence removal would delete the case name along with the claim (the claim usually sits in the case's opening sentence). Candidate for enforce once telemetry matches hand review; on 2026-09-24 the corpus gave 21 hits in 256 sent letters, all genuine. **Update 2026-09-27 (owner-approved, job 16378):** places are now enforced — by deleting the place in clear-cut shapes (`fixCaseGeoClaims`), never the sentence — and recorded `caseGeoStripped`; timeframes stay record-only. The prompt also gets a generated "CASE FACTS ON RECORD" block, which states "none on record" explicitly rather than leaving the gap for the model to fill. **Owner decisions 2026-09-25:** a ledger `location` is what a letter may SAY, which can be narrower than the truth. Atlant is Ukrainian (KB #502) but letters state no location at all (`geo: []`, `location_note: 'never state one'`); KB #1's "Real Estate Complex (USA)" header — the source of three letters that put Atlant in the US — was changed to "Real Estate Complex" the same day. Golden State Trailers is California-based but letters say only "US"; the state stays flagged.

## 22. Classification vs. rewriting — the architectural principle behind the job-classification pilot (2026-08-26)

**Decision:** deterministic regex is the wrong tool for classifying a job posting's *meaning* (does it ask
for a rate? does it want an audit?) — it can only match keyword presence, and natural language has no
ceiling on how many ways to phrase "no." Confirmed across five separate bugs in one session: negation
blindness (`isAuditJob`), phrasing-completeness gaps (`LAUNCH_FROM_SCRATCH_RE`, `WEBDEV_JOB_RE` — each
needed multiple real-data-tested rounds), and scope-disambiguation failure (`_stripUnaskedRate`'s carve-out
can't separate an exempt sentence from a non-exempt one sharing a paragraph). This is the *input*-side
version of the exact disease §21.1 diagnosed on the *output* side.

**The principle, not just this one fix:** the axis that matters is **classification vs. rewriting**, not
"regex vs. AI." The Haiku enforcer already proved free-text rewriting under compound instructions is
unreliable (§21.1) — that's not in question, and swapping regex for an LLM *rewriter* would repeat it. But
a narrow, forced-choice classification question ("does this posting ask for a rate — yes/no") is a
different, far more tractable task — the same "checker, not rewriter" discipline §21-B already proved
works for verifying claims against ledger data, extended to classifying job *inputs* instead of just
checking generated *outputs*.

**Piloted narrowly, validated before trusting it** (WORKLOG.md, "Pilot shipped" entry): replaced only
`isAuditJob`'s audit-signal and `_postingAsksRate` — a cached, once-per-job Haiku call (`classifyJobShape()`
in `JobDetail.jsx`, modeled on the existing `checkRuleConflict()` pattern), forced JSON, never touching
generated text. Validated on 13 real postings against both Haiku and Sonnet before picking a model — Haiku
matched or beat Sonnet (cheaper AND at least as accurate on this narrow task). Live-verified: the cache
genuinely prevents a second paid call on regeneration (confirmed via `token_usage` row counts, not just
log output).

**`jobIsPpc`/`jobIsSeo`/`jobIsWebdev` and the rest of the ~24 job-classification checks found in the
2026-08-26 system-wide audit (WORKLOG.md) are deliberately NOT migrated yet** — prove the pattern small
before extending it. If a future session wants to extend this, the two real gotchas already found (the
`job` prop being stale — use a session-local ref cache; `/jobs/{id}/analysis` having no GET route, a
separate pre-existing bug, still open) apply to every future classification field, not just this one.

## 23. Owner-rule guards: no call offers, the audit sample, the attach reminder (2026-09-24)

Two owner rules the prompt already stated in full were both broken by one draft (job 16113), so they are
now made certain in code rather than re-asked of the model — the `_ensureManualAuditClaim` precedent.
Logic lives in `frontend/src/lib/letterGuards.js` (pure, tested in `tests/letter-guards.test.js` against the
sent-letter corpus); `JobDetail.jsx` wraps it to add telemetry. Evidence: WORKLOG.md, 2026-09-24.

**No call offers — zero exceptions.** Artem does not do calls (analyser Rule 2); jobs that require one are
SKIPped upstream, so there is no posting-side exception in the generator. `stripCallOffers` runs in the
generate chain and the chat-revision chain and does only what is mechanically safe:
- "…, plus a quick call to confirm X" → "…, plus a short written note to confirm X" (information-gathering
  verbs only); any other trailing call clause is cut;
- a sentence whose whole point is the call ("Happy to hop on a quick call…") is removed;
- a call woven into other content is left alone and reported (`offersCall`) — cutting it needs judgment.
Detection is offer-shaped only: in these letters "call" is almost always a phone-call conversion.

**An offered audit always mentions its sample.** `ensureAuditSampleMention` appends Artem's own sentence to
the fee paragraph when an audit price is stated and no sample is mentioned; same gating as
`missingAuditSampleMention` (not with the SEO promotion plan — one deliverable per letter — and not when
the client already has an audit). `ALREADY_AUDITED_RE` is one shared definition.

**Attachments are manual, so the app reminds.** The extension uploads nothing; a letter that says "I'm
attaching…" or "(attached as PDF)" is only true once Artem attaches the file on Upwork's form. The letter
panel lists what the current text promises ("📎 Attach on Upwork before sending"). Deliberately not built
yet: verifying after sending that the file was actually attached (the proposal page lists attachments;
the scraper currently cuts them out of the cover letter) — needs a column and a scrape change.

**Live notes vs. rule flags.** `ruleFlags` describe the last generation. The "Fix before sending" note
(case facts, call offers, a missing example) and the attach reminder are computed from the textarea as it
reads now, so a line Artem fixes by hand drops off — and a chat rewrite that breaks something shows up,
which the generation-time checks cannot see (job 16242: a chat turn lost the only example; added
2026-09-25).

**SEO prices are fixed (KB Rule 426), whatever the job type (2026-09-25).** $700 flat technical audit,
included in the $1,050/month retainer. `seoPriceOffLedger` reads what the LETTER quotes on every SEO-only
job where the posting asks for pricing — not only on audit-classified jobs, which is how "$3,500 flat"
passed on job 16242. Hourly figures stay with the rate-anchor checks. If Artem prices SEO projects any
other way on purpose, Rule 426 must say so first.

**"Does the posting ask for X" detectors live in `letterGuards.js`** (`postingAsksForTimeline`,
`findRequestedExample`), each validated match by match against every posting in the DB, so the check and
the live note share one definition. So do the letter-shape detectors the checks read
(`draftAttachesAuditSample`, `caseStudiesCrammed`, 2026-09-25): an inline regex inside the ~1,000-line
check block can't be tested, and both old inline versions were wrong for months (one missed 85 of 173
audit-sample letters; the other counted metrics instead of cases). Rule of thumb: a detector that decides
a check gets a lib function and a corpus test.

**No web-development case studies on Google Ads jobs (owner rule, 2026-09-25).** SMASH, Game-X, GKit and
Casa Eleganza prove store builds, not ad results. On a posting whose title or description (never the
Upwork skill tags) carries a paid-media signal and that doesn't ask for a site or store to be built, the
prompt is not shown the web-dev portfolio (KB #518) and `_stripOffDomainWebDevCases` removes any web-dev
case paragraph at generation. "rebuild" / "redesign" count as a build ask only when aimed at a site,
store, theme or page — "rebuild campaigns" is ad work. SEO postings are deliberately outside this rule at
generation (GKit's hreflang / URL setup is genuine SEO proof and won a reply); the chat-rewrite strip keeps
its wider PPC + SEO scope from job 12883.

**White-label framing only when the posting asks for it (owner rule, 2026-09-29).** An agency buyer is not
an ask: an agency hiring "a Google Ads specialist to join us" gets a specialist letter (job 16678).
`postingAsksForWhiteLabel` (title + description, validated on 758 postings) decides, and
`whiteLabelFraming = isAgencyClient && ask` gates three things: the CLIENT TYPE block (white-label /
specialist hire / direct), the agency-scoped KB rules (#406, #408 — the scope is dropped before routing),
and the white-label few-shot filters. `unrequestedWhiteLabel` and the live note flag a white-label or
"I run … agency" pitch on a posting that didn't ask; "IT Force" / "my team" alone are fine (KB #478).
Reported, not stripped — the pitch is usually the opener, and cutting it leaves no start.

**A check that reads the letter must also read the posting (2026-09-29, job 16684).** Several checks were
written for the deleted rewrite pass, which was supposed to tell "asked for" from "volunteered"; without
it they flag answers. Now: `findUnsolicitedLogistics` skips a logistics group the posting asks about;
the grounding checker treats a figure the posting states as the client's, not a case metric (it had been
deleting the sentence that named the case). Job-specific prompt notes, gated on posting detectors, carry
what a posting needs beyond its bullet list: GOOGLE ADS + META (cover both, no Meta track record), RUNNING
ACCOUNT (below) and ACTION OVER AUDIT (the first block holds real changes — it never removes the audit
offer). The flag list under the letter shows letter problems only — telemetry-only codes
(`_INFO_ONLY_CODES`) are recorded but not shown.

**A running account always closes on the audit offer (owner rule, 2026-09-29).** "Where the job posting
explicitly states that accounts are already running", the last paragraph before "Artem" is the Google Ads
audit offer — by hand, 1 working day, a recent sample attached, $300 only when the posting asks for
pricing — even when the posting wants action over "a general audit". `postingHasRunningAccount` (title +
description) decides; it routes the `audit` KB scope and puts a RUNNING ACCOUNT note in the prompt, and
`ensureRunningAccountAuditCta` makes the close certain: a running-account Google Ads letter with no audit
offer anywhere gets Artem's standard paragraph, after every strip (`auditCtaAutoInserted`). A letter that
already offers one is never touched. Negated launch wording ("we're not starting from scratch") is blanked
before `jobScopes` routes the `launch` scope (KB #450), as the launch checks already did. The closing
paragraph OPENS with the offer — "I can run a full audit of your Google Ads account within 1 working day" —
and then describes it (owner, same day: "we need to say that we are ready to run audit in 1 working day
and then describe what is it"); `ensureAuditOfferLeads` adds that lead when a letter describes the audit
without offering it anywhere.

**A case study is a paragraph, not a mention (2026-09-29).** `missingCaseStudy` requires a paragraph that
names an approved case with its attachment note, or opens with it (`letterHasCaseStudy`) — a case named
once inside the credentials line doesn't count.

**Prompt assembly never fails silently (2026-09-29).** The KB block in `generate()` read a `const`
declared later in the same function; the ReferenceError was swallowed by `catch {}` and the prompt went
out without the case studies, the reference templates and the case-facts block for seven weeks. The catch
now logs and flags `kbContextFailed`. Anything that feeds the prompt must fail loudly — a missing block
changes every letter and no check notices the absence.

## 24. No unfinished placeholder ever reaches a client (2026-10-27)

**Reverses** the 2026-06-24 rule that a fact the KB lacks becomes a visible `[[ ARTEM: … ]]` slot "so he fills
it before sending". Owner, on a draft for job 20655 ending in `Availability: [[ ARTEM: weekly availability and
hours]]`: *"I want us to block things like this forever, its a bug."* It had already shipped twice: proposals
349 and 351 were saved as sent with `[[ ARTEM: approximate monthly spend for Skin Reboot]]` and
`[[ ARTEM: name the AI tools or automations used]]` in them (and sit in the KB as `sent_proposal` #775 / #777).

- **Rule:** a point the model has no real fact for is **omitted**, never bracketed. A letter must be sendable
  exactly as written.
- **Prompt:** the four places that asked for a placeholder (checklist items, the FACTUAL ITEMS rule, the
  business-facts header) now say omit.
- **Gate (always enforced, no shadow phase — there is no judgment call in a bracketed gap):**
  `stripPlaceholders()` in `lib/letterGuards.js`, via `_blockPlaceholders()` in `JobDetail.jsx`, on every path:
  generator final text, chat rewrites, restored drafts, and the send side (Copy, Apply on Upwork, Save —
  `_cleanForSend`, which also updates the textarea so what is pasted is what is on screen). Removes the slot and
  its lead-in ("Availability:" label, or the "at"/"of" before it); records `placeholderStripped`.
- **Kept:** `_unwrapFilledPlaceholders` still turns a slot that already holds a `$` figure into plain text.
- `tests/placeholder-block.test.js` pins the three real shapes and that every surface calls the gate.
- **Not done:** KB #775 / #777 still carry the placeholders as past-letter examples (priming); left for the owner.

### Analyser calibration is record-only (T9, owner decision 2026-11-16)
- The analyser gives **hints**; it never gates, blocks or steers the generator. Calibration only records and measures.
- `/proposal-submitted` (create and update) snapshots `jobs.last_analysis_json` into `proposals.analysis_json` when the
  proposal has none, and only if the analysis was saved BEFORE the submission. Immutable once set (`api/calibration.py`).
- The Dashboard "Calibration" card (`GET /calibration`) reads snapshots only: reply rate (headline) and open rate by verdict
  and by score band, split by regime (analyser before / after 2026-11-12, never pooled), no rate under n = 10, "low sample"
  under n = 30. Rates are among jobs applied to. "Opened" follows the period cards: declined and ghosted are not opened.
- `tests/test_analysis_snapshot.py` pins that nothing which builds a letter reads `proposals.analysis_json`.

### Auto Digit Bomb on a close case match (T22 rule 1, owner 2026-11-16)
- With no case picked by hand, a deterministic matcher (`lib/digitBombMatch.js`, no model call) scores the job against each ledger case: service must be equal (else 0), niche 70, market / platform / business model 30 in total. At 90 or more the letter opens with that case's own ledger numbers; below 90 nothing changes. All weights, the threshold and the tag lists are in `lib/digitBombConfig.js`. Shown as "Digit Bomb: auto, case X, match N%" with a per-letter off switch; recorded in `generations`. Tightened 2026-11-16 (owner review): the service must be the job's PRIMARY deliverable (the title's first service wins; a title led by web design / redesign / development, or by Meta / TikTok / social ads, never fires an SEO or Google Ads case; Google Ads together with SEO in a title is a tie, so no bomb), and "e-commerce" alone is never a niche match for a health / wellness / skincare case (`WELLNESS_GATE` in the config). The T10 freeze on new regex guards has an explicit owner exception for T22.

### Never state what Artem lacks (T22 rule 2, owner 2026-11-16)
- The letter says nothing about missing proof, cases or experience: no apology, no "I don't have a case in this niche". It uses the closest real proof. Prompt rule plus a deterministic post-check (`stripAdmissions`) that only deletes. Never a licence to claim a case, result or experience Artem does not have; the invented-case, number and timeframe guards are untouched. The generator still never refuses to write a letter.

### Bid signals and letter style are record-only (T12 + T13, owner 2026-11-16)
- Nothing here filters, ranks or gates: the app shows the data and the owner decides. The feed card shows the applicants band and when it was read; an optional Feed Settings "dim 50+ applicants" only fades the card (off by default). The job card shows the boost ladder, its age (STALE over 3 h) and the connects held at ranks 1-3, numbers only.
- At submit, `proposals` snapshots (fill-if-empty, immutable) the ladder and its capture time, the applicants band, the connects bid, the client's spend band and whether the title contains "audit"; a time-varying value (ladder, applicants count, client spend) is taken only if it was read BEFORE the submission, else NULL (`api/bid_signals.py`; backfill `tools/backfill_bid_signals.py`, dry run by default). The Dashboard "Bid signals" card reports reply rate (headline) and open rate with the SAME definitions and cell rules as the Calibration card (n always shown, no rate under n = 10, low sample under 30; "among jobs you applied to; selection bias, hint only").
- T13: every generation gets a `style_variant` read deterministically from the letter's opening (house-style-10-11 / credential / digit-bomb / other; a Digit Bomb written by T22 wins), carried onto the proposal at submit; the "Letter style" card shows opened / replied by variant. A live note under the textarea says whether the first 180 characters hold 4+ posting-specific words (same rule as the generation-time check); it never blocks.

### Feed: the focus filter is permanent; soft floors never drop while it is on (owner decisions, 2026-11-24)
- **The SEO / GEO / Google Ads focus filter has no end date.** The 2-week test (2026-11-19..2026-12-03) is cancelled as a test and made the standing behaviour. `feed_config.json`'s `focus_test` block has no `until` key; `focus_filter.focus_test_active()` treats a block without `until` as active indefinitely (a block WITH `until` still expires; a malformed date still never activates it). Do not add an `until` back unless the owner asks. The paused web-dev keywords (`focus_test_paused_keywords`) STAY paused; the old "restore on 2026-12-03" date is cancelled.
- **Soft floors (hourly, fixed price, unverified payment) never drop a job while the focus filter is on.** Before, they were skipped only for jobs carrying a focus keep-signal (Task 0c.2); now they are skipped for every job. An off-lane job is still removed from the feed, but by the focus filter's post-insertion step: inserted, hidden, recorded as `focus:<category>`, and rescuable from the Hidden tab with /unhide. A floor drop was only a line in `feed_drops` with no way back (owner: "I don't want any jobs to be dropped from this perspective"). Country rules, stop words, the keyword gate and the 72 h age limit are unchanged.
- **Stop words: the original lane-word rescue stays** (any `_LANE_RE` word in the title keeps a stop-word job, e.g. "Amazon PPC ..." passes). Reverted the Task 10.3 tightening (`facd3e6`, `a12e63d`) because it also dropped genuinely relevant titles ("SEO/AEO Technical Consultant", ...): the owner prefers a leak to a lost job.
- **8.1 (keyword proximity checked on the whole text, not only the title) stays on.**

### Analyser: unverified payment, interviewing and crowded pools, key points (owner decisions, 2026-11-24)
- **Unverified payment is no longer a disqualifier by itself.** It used to be HARD DISQUALIFIER 3 ("payment not verified AND under 5 reviews" -> score 0, SKIP), which scored a brand-new German client at 0/10 on a job the analyser itself called a strong fit. Evidence: Upwork's own help says an unverified method usually means a new client who has not added a card (about 1 in 5 postings are unverified), the real cost is no payment protection until verified, and the "Payment verified" badge is not proof of safety either. Artem never accepts a contract before the client verifies. **Now:** unverified + a HIGH-RISK country (Pakistan, Nigeria, Bangladesh, Ghana; list in `lib/clientRisk.js`, the prompt and tests read it from there) = junk/likely fraud, score 0 SKIP; unverified anywhere else = one neutral flag ("ask the client to verify before accepting"), no deduction. No public source ranks countries by fake Upwork clients (searched 2026-11-24), so the list rests on our data (Pakistan 43% and Bangladesh 64% of postings unverified vs about 11% for the US) plus Nigeria and Ghana as the countries most often named for advance-fee fraud; Turkey and Belgium look high on 9-10 postings but are ordinary markets and are not listed. Our proposal history cannot calibrate this (the feed dropped unverified clients from the start: 5 proposals ever, 0 replies); it will accumulate now that the floors never drop.
- **Interviewing and crowded pools cap the score** (code-enforced by `applyClientRiskGuards`, not just prompted): 3-4 interviewing: -2, max 7; 5-9: -3, max 6 and MAYBE; 10+: -4, max 5 and MAYBE; 1-2: -1 point, max 8 (owner: even one person already interviewing costs a point). Applicants "50+": -1, max 7 (our reply rate at 50+ is about 2% vs about 20% at 20-49; pools under 50 are not penalised); 50+ with 3+ interviewing: max 6. PPC-audit jobs keep their "always apply" policy and skip the ceiling (not the junk SKIP). The interviewing-vs-reply numbers in our data are confounded (the count is scraped after the job matured) and do not calibrate anything.
- **Key points:** the analysis now returns `key_points` (2-4 items, `{text, tone: good|warn|bad}`) shown as coloured chips under the summary; older cached analyses simply show none.

### Models: Sonnet 5.5, one place to change it (owner decision, 2026-11-24)
- Every Sonnet call uses `claude-sonnet-5-5` (was 4.5; PDF parsing used 4.6). It is cheaper than 4.5 ($2 / $10 per million tokens against $3 / $15). There is no moving "latest" alias, so a newer Sonnet means changing `SONNET_MODEL` in `api/main.py` and `frontend/src/lib/models.js` (or `FALCON_SONNET_MODEL` in `.env`), nothing else. `/claude` rewrites ANY Sonnet name it receives (`_resolve_model`), so a stale name in a component cannot pin the app to an old model. `tests/test_model_config.py` fails on any hard-coded model name in app code.
- Sonnet 5.5 rejects some request options older models accept: forced `tool_choice` (`any`/`tool`), non-default `temperature`/`top_p`/`top_k`, assistant prefill, `thinking: {type: "disabled"}`, `budget_tokens`. Falcon Scout sends none of them (checked 2026-11-24); do not add them. Thinking is on by default at effort `high`, which raises latency and output tokens a little on long generations; there is no setting for it today.
- Haiku (cheap passes: KB shrink, the small helpers) stays on 4.5. Haiku 5.5 exists ($0.10 / $0.50) but thinks by default; adopt it only after testing those passes.
- CLI-bridge mode maps any Sonnet request to the CLI's own `sonnet` alias, so it runs whatever Sonnet the installed Claude Code resolves that to. Not testable on 2026-11-24 (the CLI profile hit its weekly limit until Nov 26, 10am Kyiv); the app was on the API provider.

## 25. Metro: the outbound side (decided 2026-11-24, Phase 0 built 2026-11-24)

Falcon Scout gets a second half, **Metro**: outbound to white-label agency partners and to direct clients by
niche, over LinkedIn and email, built inside this app by adapting DevScout's (`C:\Users\syzov\baba-leada`)
tested machinery. The Upwork side keeps the name Falcon Scout. The build brief is `METRO_PLAN.md` (phases,
acceptance checks, hard rules); every Metro task ends with an entry in `METRO_HANDOFF.md`. The decisions
below are settled with Oleh; changing one goes back to him before code.

### Locked decisions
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
| Emails | Linked Helper's email finder if credits are included in Pro, otherwise Apollo; only verified addresses get email |
| Chain shape | Touches = number of distinct hooks, shared across channels, no fact reused (ledger); cap about 6; under 2 hooks gets a base chain of about 3 from the campaign brief |
| Re-contact | Cycles: rest 60-90 days, new cycle only with new hooks, max 3 cycles a year; any reply, opt-out or bounce stops all channels |
| Case studies | The 89 English pages at itforce.ua/en/cases, matched by industry tag; the link is attached by code, never written by the AI |
| Offer | Direct clients: a free mini-audit. Agencies: "send a client you're struggling to deliver for" / pilot audit |
| Prices | Never in any message; enforced by a code check |
| Language, style | English only. DevScout's writing rules as the base, Artem's tone from the Upwork corpus, no deliberate typos or lowercase "i" |
| AI | Every call through the existing `/claude` proxy on the CLI bridge (subscription) |

### Hard rules (from METRO_PLAN.md, binding in every phase)
- No Metro code in `api/main.py` beyond the one mounting line, and none in `JobDetail.jsx`; nothing in
  `api/metro/` imports `api/main.py`. `jobs` / `proposals` / the Upwork feed are never changed by Metro.
- Fail closed: nothing is sent without a button press and confirm; test mode on by default for email and
  LinkedIn; no LinkedIn visit in a Linked Helper week or past the cap (cap checked before a visit is counted);
  a damaged send log refuses all sending; a crash mid-send is "unconfirmed" and never retried; a suppressed
  person or company is never written to; no price, AI-written URL or unfilled placeholder in any message
  (checked in code); a hook is stated only when a stored field supports it, with its date.
- Secrets are entered by Oleh in Settings, never typed, logged or committed. Lead data stays out of git.

### How Phase 0 built it (2026-11-24)
- **Layout:** backend `api/metro/` (package; `router.py` is an `APIRouter` with prefix `/metro`, mounted by
  one line in `main.py`); frontend `frontend/src/metro/`; tests `tests/metro/` (both `tests/run_all.*`
  runners pick them up). Vite proxies `/metro`.
- **Storage:** `api/metro/db.py` has its own `DeclarativeBase` and its own engine on the SAME SQLite file
  (resolved like `main.py`: `DATABASE_URL`, else `upwork_jobs.db`), so Metro never imports `main.py`.
  The eleven `metro_*` tables of the plan's data model are created on first use (`create_all`), then
  `migrate()` adds any model column an existing `metro_*` table lacks (it asserts the `metro_` prefix, so it
  can never alter another table). `metro_settings` is key/value JSON, seeded only when a key is absent:
  week_mode `metro`, scrape cap 60 (max 80), email and LinkedIn test mode `true`, email daily cap 20.
  `metro_touches` is unique on lead + cycle + step + channel and `metro_send_log` on an idempotency key,
  so a step can never be sent twice by construction.
- **Header switch:** `main.jsx` renders `metro/SideShell.jsx`, which keeps `App.jsx` mounted and only
  toggles `display` (no reload, no remount, nothing lost on the Upwork side); Metro mounts on first visit
  and stays mounted. `App.jsx` only receives the switch as a prop. The side is remembered in localStorage
  (`falconscout.side`) AND in the URL: while Metro shows the hash is `#metro` (replaceState, so `App.jsx`
  sees no hashchange); flipping back restores the Falcon Scout view hash. A Falcon Scout view hash
  (`#outcomes`, ... the extension's deep links) always shows Falcon Scout. Why the URL too: `App.jsx`
  writes its view into the hash, so without `#metro` a reload on Metro came back on Falcon Scout.
  Manrope is served locally (`@fontsource/manrope`), no external font request; the wagon mark is
  `frontend/public/metro-wagon.svg` (supplied by Oleh).
- **Suppression:** `api/metro/suppression.py`. Imports only ever add (unique kind + normalized value),
  never delete; dry run by default (`tools/metro_import_suppression.py`, `POST /metro/suppression/import`).
  Kinds and scope: member id / profile URL = person, email = address (a bounce suppresses only it),
  domain / company = company (a reply or client mark the whole company). An address at a suppressed
  domain counts as suppressed. Any CSV with recognisable columns (member id, profile URL, email,
  domain/website, company) imports with no mapping, so the IT Force client list needs no code.
  **Upwork clients are anonymous**: `proposals` / `jobs` hold no client name, company or domain, so the
  proposals import records one `upwork_job` entry per proposal (for completeness) and adds a domain only
  when an engaged client's reply or posting names one, never a platform domain. On the live data that
  yields 494 job entries and 13 domains of mixed quality (some are competitors named in a posting), so it
  was NOT applied; it waits for Oleh's decision.
- **Extension cross-talk fixed:** Falcon Scout Enricher (5.18) injects `bridge.js` and broadcasts
  `cockpit:*` messages to port 5180 only; 5173/5174 are DevScout's. Pinned by `tests/extension-ports.test.js`.

### How Phase 1 built it (2026-11-24): campaigns, import, persona score
- **Upwork stays out of Metro (decision 24 Nov, now a hard rule in METRO_PLAN.md):** Metro never imports
  leads sourced from Upwork. The 494 `upwork_job` ids are NOT imported. The domains named by engaged
  Upwork clients become **suppression candidates** (`metro_suppression_candidates`): listed in Metro
  Settings, approved or rejected one by one; only an approval creates a `metro_suppression` entry
  (company scope). A rejection is remembered; an approval cannot be flipped back through the API. A test
  pins that no module of the lead import reads `jobs` / `proposals`; `leads.assert_not_upwork` refuses a
  source named Upwork.
- **Modules (`api/metro/`):** `campaigns.py` (CRUD, brief, launch kit, checklist), `csvimport.py`
  (reading + column detection, a Python port of DevScout's `detectCols`), `leads.py` (the import pass,
  dedup, rescore), `persona.py` (layer 0), `candidates.py`, `routes_p1.py` (included by `router.py`).
  Detection is Python, not the JS lift the plan table names, because dedup and suppression run against the
  database on the server; the browser only uploads and shows the preview. Exact header match beats
  "contains"; a person's own site (`website_1`) is never the company website.
- **Import pass, per row, first rule wins:** no identifier -> invalid; repeated in the file -> duplicate;
  already in this campaign -> duplicate (status only moves forward none -> invited -> connected, a missing
  email is filled); already in ANOTHER campaign -> skipped; company already in another campaign ->
  skipped; on the suppression list -> **stored and marked `suppressed`** (never deleted, never written to);
  else stored, layer 0 decides `new` or `junk`. "Same person" = member id, profile URL, email, then name +
  company, the last one only when the two records do not carry DIFFERENT member ids or profiles (found on
  the real US list: 13 pairs with the same name and company but different LinkedIn accounts). A campaign
  holds its leads and companies while it is not `done`; a finished campaign's leads are not re-imported
  either (re-contact is the Phase 6 cycle rule). Dry run by default; re-importing a file adds nothing.
- **Linked Helper status (step 6):** the "Profiles downloaded" exports have NO status column and no
  "Successful" value. invited = `invited_date_iso` filled; connected (accepted) = `connected_at` filled or
  `member_distance` DISTANCE_1; an explicit status column, when a file has one, uses it ("Successful" =
  accepted). An email in the export is kept with `email_source = linkedhelper`, `email_verified = false`
  (verification belongs to Phase 2 step 8); the paid finder is only needed for the rest. Every import keeps a
  `list_source` label (default parsed from the `lh-<instance>-#<id>` file name).
- **Layer 0 persona score** (`persona.py`): 0-100 from title / headline / company / location only, with the
  reasons stored on the lead; verdict keep / review / junk. Junk (freelancer, student, intern, recruiter,
  "open to work", the job-seeker badge) is a verdict, never a deletion; "Keep anyway" locks the lead
  (`persona_locked`) so rescoring never flips it. Rules live in `metro_settings.persona_rules`, are edited
  and validated in Metro Settings, and are applied to existing leads by Rescore.
- **Launch kit (step 7):** per campaign `launch_kit_json` (profile variant, case studies, sample audits,
  notes), the brief in `brief_json`, and `checklist_json` (three manual LinkedIn steps, each dated, undoable,
  with a history). Starting a campaign records the date and shows the open steps; it does not block on
  them. Metro never edits LinkedIn.
- **Header (Phase 0 step 5, finished):** the active half of the switch is dark on Falcon Scout and teal
  #005669 with white text on Metro, an attention-dot slot sits on the inactive half (off until a phase
  wires it), Ctrl+M switches sides, Metro's header has a 3px cyan top edge plus the week-mode chip and a
  "Visits 0 of cap" placeholder chip.
- **Two tables beyond the plan's eleven:** `metro_imports` (audit of each import, counts only) and
  `metro_suppression_candidates`.

### How Phase 2 built it (2026-11-24/25): enrichment
- **Two kinds of suppression (Oleh, 24 Nov):** `metro_suppression.strength` = `hard` (never contact: IT Force
  clients, opt-outs, bounced addresses (address only), approved Upwork domains) or `soft` ("previously
  contacted": the already_contacted list). `init_db` classifies existing rows once (source label
  `already_contacted*` -> soft, everything else hard; idempotent; the source label is kept). Import: a hard
  hit is always `suppressed`; a soft hit on a plain CSV is stored as status `previously_contacted` (kept out
  of every new invite list); a soft hit on a row of our own Linked Helper export that is already invited or
  connected keeps its status and stays usable (`prior_contact_reason` notes it; re-contact timing is the
  Phase 6 cycle rule). Nothing is ever deleted.
- **Week gate (`api/metro/gate.py`), fail closed:** the week mode (`metro_settings.week_mode`) is changed only
  by `PUT /metro/week` with `confirmed: true`. Entering a Metro week reads the Windows process list
  (`tasklist`; names in the `linked_helper_process_names` setting, default `linked-helper.exe`): a running
  Linked Helper (409) or an unreadable list (503) refuses. In a Linked Helper week `next_job` returns no LinkedIn job
  (F1, 25 Nov: Ads Transparency, Maps / Business Profile and Ahrefs jobs still run; Phase 2 first blocked all kinds). The backend's own website scan and PageSpeed are not extension jobs and make no LinkedIn visit.
  An unreadable stored week mode counts as a Linked Helper week.
- **Visit counter:** `metro_senders.visits_today` (+ `counter_date`, Kyiv day) is incremented in the SAME
  transaction that leases the job, only when `visits_today < cap` (account cap or the default 60, never above
  80); every visit is also a row in `metro_visit_log`. Pacing is server side (30-75 s between LinkedIn pages,
  8-20 s for other sites); an expired lease is re-queued but the visit stays counted; only the account holding
  a job may complete it. Ahrefs: 15 jobs a day (shared Standard seat), Oleh's own seat in his browser.
- **Queue and results:** `metro_scrape_jobs` (kind, target, company / lead, status queued / leased / done /
  failed, lease, result) and `results.py` (extension results are cleaned: only known keys of the right type,
  sizes capped; a failed reading is stored as `{ok:false}` so it is retried after a day and never replaces a
  good one; a LinkedIn company page that names the website gives the domain).
- **Backend scans (`webscan.py`, `pagespeed.py`, `enrich.py`):** per company, in order: domain (CSV -> email
  finder export -> AI lookup -> LinkedIn company page), website scan (at most 5 pages: home, contact, blog,
  one service page; tags AW-/G-/GTM-/UA-, Meta pixel, call tracking, booking, CMS, service and location
  pages, blog freshness, public emails, marketing terms; page source only, so "no GA4 visible" never claims
  "no GA4"), PageSpeed (mobile score via Google's API, optional key typed in Settings, never returned). Every
  reading is a dated snapshot on `metro_companies` reused until its cache lifetime (Settings `cache_days`);
  a host that resolves to a private address is never fetched. The AI domain lookup only PROPOSES: the site's
  title / h1 / description must carry a distinctive word of the company name or the candidate is dropped.
  Runs are background threads, one at a time, with status, stop and per-company failure isolation.
- **Extension `metro-linkedin/` (forked from DevScout, which stays read-only):** background service worker
  polls `/metro/jobs/next` once a minute, runs ONE job in a background tab, posts the result. It opens only
  URLs it builds itself from (kind, target) (`limits.js urlFor`), checks the week again by itself, is off
  until a person switches it on, has no standing content script on LinkedIn except a read-only identity
  reader on `linkedin.com/feed` (a page the person opened, no extra visit), and its scraper clicks nothing
  except the first Maps result. Account registry: `metro_senders` rows registered from that identity read;
  one messenger, others scrapers, per-account cap 1-80 (Senders tab). Parsers (`parsers.js`) are pure and
  tested in Node; the selectors for live LinkedIn / Maps / Ads Transparency pages are best effort and need
  Oleh's live check (WORKLOG, Phase 2 acceptance).
- **Scores (`scoring.py`):** layer 1 (website, PageSpeed, Ads Transparency, Business Profile) and layer 2
  (Ahrefs for niche campaigns, LinkedIn company page) are sums of editable rules over the stored snapshots
  (`metro_settings.fit_rules`, separate sets for agency and niche, validated, editable in Settings). A rule
  whose field was never measured adds nothing and is listed as not measured; the score carries a coverage
  figure; a lead nothing was measured for has NO fit score (never zero). Shortlist = usable lead, persona not
  junk, layer 1 at or above `shortlist_min_fit` (default 50). Layer 2 jobs (LinkedIn pages and, niche only,
  Ahrefs) are queued only for the shortlist.
- **Hooks (`hooks.py`):** a numbered evidence list is built from the stored snapshots (each item: path,
  value, date read; CSV fields count as evidence but are not enough alone) and sent through `/claude`
  (`aiclient.py`, the only way Metro reaches a model). The model answers with hooks that cite evidence ids;
  CODE keeps a hook only when its cited ids exist, every number in it is in the cited evidence, and it has no
  URL, price, hedge word or do-not-claim phrase. Survivors go to `metro_hooks` with the cited paths, the source
  reference and the evidence's date (SEEN). Used hooks stay in the ledger when hooks are rewritten; the angle
  and a case tag (only one the campaign allows) go into the lead's notes.
- **Email finder (`emailfinder.py`):** Linked Helper first (its Data credits), Apollo only as a fallback
  and only as a CSV import (no Apollo API call). Export = a CSV with `profile_url`, names, company, title and
  `metro_lead_id`, only usable leads without an email. Import matches by `metro_lead_id`, member id, profile
  URL; new emails are `unverified` (`email_status`), `verified` only when the provider says so or a person
  marks it; an address on the suppression list is never stored; a verified address is never replaced; an
  unverified finder result never replaces an address already held. `emailable()` (verified + usable lead) is
  the single test Phase 4 must use. A free DNS check (`nslookup`) can set `domain_ok` / `invalid`, never `verified`.
- **Tables added:** `metro_scrape_jobs`, `metro_visit_log` (schema_version 3, 15 tables); columns added to
  `metro_suppression` (strength) and `metro_leads` (prior_contact_reason, email_status, email_checked_at,
  shortlisted, enriched_at).

### How F2 built it (2026-11-25): the domain finder, one progress dock, the 25 Nov fixes
Why: the first live "Enrich next 20" found a domain for 1 of 20 companies. TierA has no website, and the old AI step asked
Haiku from memory ("do not guess"), so small agencies came back null; nothing said why.
- **Domain finder (`domainfinder.py`, called from `enrich.resolve_domain`), cheapest first:** a. stored / CSV / email-finder
  business address / a LinkedIn page already read; b. **name patterns**, at most 6 (`firebellymarketing.com`,
  `firebelly.com`, `firebelly-marketing.com`; legal and generic words dropped in some, `.ca` too for Canadian places), fetched
  paced, stop at the first verified one, source `name-pattern`; c. **AI lookup WITH web search**, Sonnet (never Haiku), source
  `ai-lookup`; d. **LinkedIn, Metro weeks only**: a `linkedin_profile` job for the best persona-`keep` lead reads the current
  company's LinkedIn page URL (new extension field `current_company_url`, extension 0.1.1), then the existing
  `linkedin_company` job reads the website. Both are plain queued jobs: the week gate decides, every visit is counted.
- **A guess is accepted only when the fetched site is that company (`verify_domain_matches_name`).** The name is necessary,
  never sufficient. The first live run showed why: `cross.com` (a pen maker) for "CROSS Digital Marketing Agency",
  `realperformance.com` (machinery) for "Real Performance Marketing", `commerce.com` for "Digital Commerce Partners". Rules:
  a distinctive word of the name in the title / headline / description; if the name says what the company does (marketing,
  agency, clinic, dental ...) the page must talk about it; a second sign (two name words, or that topic, or the lead's city);
  a guess that is only PART of the name (`rank.com`) also needs the lead's city on the page; a parked or for-sale page (its
  words, or an address that ends on a registrar's parking host) never passes. The model's web-found address skips only the
  "part of the name" city rule. The LinkedIn company page's website and an email-finder address are first-party data and
  are stored as before.
- **Web search for ONE kind of call only.** `aiclient.ask(web=True)` -> `/claude` body `_web: true` -> the bridge call
  `web: true` -> `claude -p --tools WebSearch,WebFetch --allowedTools WebSearch,WebFetch --permission-mode dontAsk`. Every
  other call keeps the empty tool list (T3 lockdown, 2026-10-29). On the API provider the flag is dropped (no web-search
  tool is enabled in this app and no new paid service is added): the step then asks Sonnet WITHOUT web and the trail says
  "no web (web search needs the CLI provider)". Every failure of the step is kept as a sentence (bridge error text, "no
  answer (the model's reason)", "answer was not JSON", "X rejected (...)"): nothing is swallowed.
- **The trail.** `metro_companies.domain_tried_json` = `{at, steps: [{step, result, ...}]}`; the table's Website column shows
  "no domain - tried: name-pattern x6, ai: no answer (...), linkedin: queued the profile (Metro week only)" and a **Retry
  domain** button per company and in bulk (`POST /campaigns/{id}/retry-domain`: only companies without a domain, same run as
  Enrich). Migration (schema 4, once, key `f2_domainless_retry`): companies attempted with no domain get `enrich_tried_at`
  cleared so "Enrich next N" picks them up again.
- **Progress (`progress.py`) is the backend's.** A run = kind, label, total (0 = unknown), done / failed, current item and
  step, `can_stop`, one result line. `GET /metro/progress` (running first, then the last finished, with elapsed and ETA) and
  `POST /metro/progress/{id}/stop`. Enrich and hooks register themselves (current company and step, Stop); import, rescore,
  score and email import are tracked synchronous actions; the deep readings are followed through the jobs the extension
  returns (the run closes when the last one is in, and says when LinkedIn ones wait for a Metro week). In memory: a tab reload
  shows a running run, a backend restart forgets finished ones (the data itself is durable).
- **The dock (`ProgressDock.jsx`, `lib/progressJobs.js`, copied from DevScout and restyled).** DevScout's rules kept: nothing
  under 1 s, a filling bar with "7 of 20" when the total is known, an indeterminate bar with elapsed time when not, ETA after
  two units, Stop only when the run has one, one result line; the current item reads "Enriching: Rank Media Agency, 7 of 20 -
  website scan".
- **Small fixes.** "Score fit N shown" vs "Rescore persona (N shown)", each with a tooltip naming the other; "Enrich next 20"
  is the primary button, "Enrich all N shown" asks above 50; a "just enriched (last run)" filter and sort, a badge on the row
  and a "Show just enriched" button (the last run is remembered in `metro_settings.last_enrich_run`); the Linked Helper
  email export takes the ticked rows, else the shown rows that are shortlisted (`POST /campaigns/{id}/email-export`).

### How F3 built it (2026-11-25): Linked Helper "Data Enrichment" exports
Why: Oleh runs a Linked Helper "Data Enrichment" campaign on the same TierA people (email, profile info, badges, company data;
no LinkedIn visits). Its export is a normal "Profiles downloaded" CSV, but Metro read only the email from it, so the company
websites we had failed to find were ignored. Code: `api/metro/lhenrich.py`, plus `csvimport.py` (columns), `leads.py` and
`emailfinder.import_results` (both import paths call the same functions).
**Where a company's domain may come from, in order** (the first that gives a usable one wins; the rest leave a trail line):
1. already on the company (a different Linked Helper domain is recorded as "disagrees", never applied);
2. Linked Helper, the lead's CURRENT organization: `organization_domain_N`, else `organization_website_N` (source `linkedhelper`).
   Current = the open position (no end date) whose name matches `current_company`, or the only open position when
   `current_company` is empty. Never an older job; never `website_1..3` (the person's own sites);
3. a business email of the lead, its domain unless free-mail (source `email-domain`);
4. the F2 domain finder (name patterns, AI with web search, LinkedIn), which skips any company that already has a domain.
1-3 are first-party: no site check, but parked / generic (linkedin, facebook, google ...) / free-mail / builder-placeholder
(wixsite, godaddysites ...) domains are rejected by name. A company that gets a domain this way and has no site scan yet gets
`enrich_tried_at` cleared so "Enrich next N" picks it up.
Other rules: one cell may hold several addresses (the business one wins; `email_type` is kept, "personal" is never a sending
address: `emailable()` is false for it); a business address replaces an unverified personal one. Badges are lead columns
(`open_profile`, `premium`, `hiring`, `job_seeker`; schema 5), "Open Profile" shows as a badge in the Leads table. Person facts
(summary, skills, industry, followers, connections) and company facts (description, location, extra `organization_*_N` columns)
are kept in the lead's raw_json `mapped` only when empty; the company's `industry` is filled when empty (nothing else reads a
new company field yet, so none was added). Any other non-empty column is kept in the row's raw data and listed, with counts,
in the import summary (`enrichment.unmapped_columns`) so the next run can map it.

### How F4 built it (2026-11-25): the activity strip, buttons that answer, one import, enrich order, personal emails
Why: Oleh's live run after F3 showed a tool that looked dead: "Score fit" answered only in small green text, a first "Enrich next 20"
left no trace, the two import dialogs showed raw JSON and did not close, a download overwrote his own file, and "Enrich next 20"
spent its slots on companies with no domain. Progress had to be "impossible to miss" (his words).
- **The activity strip** (`frontend/src/metro/components/ActivityStrip.jsx`, pure logic in `lib/activity.js`, ported from DevScout's
  `ActivityStrip` / `activity.js`). A bar of its own UNDER the header, on every Metro tab and on the Falcon Scout side (a header row
  has no room for a chip that names the item and the step; on the Falcon side the bar exists only while there is something to
  show, so that side does not jump; on Metro an idle bar says "Nothing running"). It is fed by the backend's progress runs
  (`GET /metro/progress`, which now carries `campaign_name`). One chip per running job: label, campaign, `7/20`, a thin bar
  (sliding when the total is unknown), the item and the step; Stop only where the backend says an abort exists. RUNNING jobs decide
  the shape: more than 2 running (or a narrow window with more than 1) = one "N running" chip with a dropdown; otherwise running
  chips plus the latest results side by side (3 in all, the rest behind "+N more"). A finished run's result line stays until
  dismissed (dismissals are remembered in localStorage); a failure sorts first and is red. A click opens the screen where it runs
  (`lib/nav.js` `requestGoto`: switches to Metro and opens Leads of its campaign; a request that arrives before MetroApp mounted
  waits for it). The browser tab title is `(Enriching 7/20) Metro` (a MutationObserver keeps it against Falcon Scout's background
  "new jobs" bell; on the Falcon side only the prefix is added). The bottom dock stays as the detail view and reads the same store.
- **ONE reader of progress** (`lib/progressStore.js`): the strip (both sides) and the dock share one request. It polls only while
  something runs (every 1.5 s; 5 s while the backend does not answer), once on load, and in a short fast burst (700 ms for 8 s)
  after a button started a request (`metro-click` / `metro-progress`), so a synchronous action the backend registers a moment
  later is still seen. The subscribe function MUST stay stable (an inline one re-subscribed on every render and kept resetting
  the timer; found in the browser).
- **Buttons answer** (`components/ui.jsx` `Btn`, `lib/notices.js`, `components/NoticeHost.jsx`, `api.js`). While its request runs a
  button is disabled with a spinner (a click is never lost or doubled). What a handler returns (a string, `{kind, text}`) becomes a
  NOTICE, fixed under the header, that stays until dismissed ("Dismiss all" when several); a handler that throws shows its reason.
  `api()` itself puts an error notice on screen for every non-GET request that fails (refused, or the backend away: "Cannot reach
  the backend (is falconscout.bat running?)"), once, and marks the error `notified` so a caller does not repeat it. A backend
  answer of `started: false` is a WARNING with its reason, never a green success. The small green "note" lines are gone.
  *Why the first "Enrich next 20" left no trace:* not reproduced (the live DB's `last_enrich_run` shows the second click's run).
  Three paths were silent and are now loud: a refusal ("a run is already going") was shown as small green text, an error was small
  red text at the TOP of a page the person had scrolled down, and an empty selection was small green text. The event loop is not
  blocked: every Metro route is a plain `def` (threadpool) or runs its blocking part in `run_in_threadpool`, and the enrich run has
  its own thread (the strip kept updating during runs).
- **Look** (`metro.css`): acid blue #00E5FF is the highlight for the primary action and active states (the active tab), next to
  IT Force teal; dark ink on the acid fill is 12.8 : 1. Press = 1.5 px down and back, transform only, 120 ms, on every Metro button;
  visible hover; nothing animates under `prefers-reduced-motion` (press, spinner, pulse, sliding bar).
- **One import** (`api/metro/importer.py`, `POST /campaigns/{id}/import-file`, `ImportDialog.jsx`). One button for every CSV; no
  preview. It reads the file's shape (`metro_lead_id` = the email finder's results coming back; otherwise a lead list / Linked
  Helper export), runs the existing code as an in-memory dry run, and STOPS BEFORE WRITING only when the file looks wrong: no
  recognised columns; nothing matches this campaign and nothing would be added; the very same file already imported into this
  campaign (an "Import anyway" button, `force`). Updates to existing leads always apply (the old lead dialog disabled its button at
  0 new leads). The answer is `summary.headline` + `summary.lines` in plain words (zero counts left out), shown with a Close
  button that closes the dialog. The email-finder dialog keeps the export and the domain check and opens the same dialog for the
  results. The old `/import` and `/email-import` routes stay for API callers and tests.
- **Download names** (`api/metro/filenames.py`): `metro_<campaign>_<what>_<YYYY-MM-DD>_<HHMMSS>.csv`, set by the backend in
  `Content-Disposition` and used by the page as the file name.
- **Enrich order** (`enrich.order_group`, `GET /campaigns/{id}/enrich-next`): a run takes companies with a domain and no scan first,
  then a domain with a scan, then no domain; "Enrich next N" takes the next N COMPANIES of the current filter and sort in that order
  (persona keep first, inside the domain groups), and its label says how many have a domain ("Enrich next 20 - 20 with a domain",
  "12 with a domain + 8 without"); the stage line says how many of each wait. Companies with no domain are for "Retry domain".
- **Personal emails** (decision row of 25 Nov): `emailable()` is true for a verified personal address too; a business address
  always wins (replaces a personal one, even a verified one, on both import paths; the new address starts unverified and the old one
  is kept in the lead's `raw_json.mapped.other_emails`); the address stays marked personal and the Leads table says "used only
  because there is no business address".
- **Company LinkedIn page** (`lhenrich.company_page`): `organization_url_N` of the CURRENT organization (same rule as the website)
  is stored as `metro_companies.linkedin_url` (`https://www.linkedin.com/company/<slug>/`; schools, people, "unavailable" are not
  pages), with a trail line; the existing LinkedIn domain step reads it. One-time backfill (`db.f4_company_pages`) from the raw rows
  already stored: **it found none** (the first Data Enrichment file went through the email-results path, which never kept rows), so the
  file has to be imported once more with the new Import button.
- **The free domain check is a run** (`emailfinder.start_mx_check`): 8 parallel `nslookup`s, progress with Stop, one result line,
  statuses `domain_ok` ("domain accepts mail, not verified") / `invalid`; never `verified`. It also starts by itself after an import
  that stored emails (only addresses not judged yet). See METRO_HANDOFF.md F4 for the verification path proposed before Phase 4.

### How F5 built it (2026-11-26): live-DB safety, PageSpeed by segment, automatic fit, one line per message, the marks

- **Live database safety.** The F4 browser check wrote 3 leads, 3 companies and 2 import rows into the LIVE database. Two real
  causes, both closed: (1) a page on :5180 always reaches the live backend on :8000 (Vite's proxy), whatever scratch backend runs
  beside it; (2) `api/main.py` runs `load_dotenv(.env, override=True)` and `.env` names the live file, so a scratch backend started
  with a `DATABASE_URL` variable still served the live file. `tools/scratch_check.py` is now the only way a check meets a page: it
  refuses unless the database is a COPY (not the live file, its `-wal`/`-shm`, a link to it, a file inside the repo, a missing file),
  `--copy-live` makes one with SQLite's backup API, it pins `DATABASE_URL` against `.env` and PROVES that before importing the app,
  drops every background loop (feed, prune, backup, ghost sweep, bridge) and starts its own Vite (:5190, `FALCON_BACKEND_URL`) whose
  proxy points at the scratch backend (:8001); `--offline` stubs site fetches, PageSpeed and the model. Hard rule in METRO_PLAN.md.
- **PageSpeed by segment** (decision row of 25 Nov): `enrich.pagespeed_wanted(campaign)`; an agency run never calls the API. The
  agency fit leaves out any rule that reads `pagespeed.*` (`scoring.SEGMENT_SKIPPED_ROOTS`): not in the rules total, not under "not
  measured", no drop in "measured %". The default agency rules had none; this protects edited rule sets. Niche is unchanged.
- **Fit score without a button.** `scoring.score_companies` runs at the end of every enrich run (also a stopped one, over the companies
  it touched, guarded: a scoring error never fails a run) and in `results.complete_job` after any reading that lands (ads, Business
  Profile, Ahrefs, LinkedIn page or profile). "Rescore fit" is a small item behind More for after a rules change.
- **Result lines** (`api/metro/lines.py` and `frontend/src/metro/lib/resultLines.js`, same rules): a zero count is never printed.
  "Enriched 20 - all 20 already had a website, nothing new found" / "Enriched 20 - 3 new websites found, 2 still missing".
- **One place per message.** A finished run's result is the header strip's only; the bottom dock shows only what is running now; a
  handler that started a run returns nothing (the chip is the answer). Refusals and errors: a notice AND the strip.
- **Marks and motion.** `metro-badge.svg` is the header mark and the tab icon (`lib/favicon.js`); `metro-wagon.svg` rides the strip's
  bar (`--p` and container units, transform only) and sits on empty and loading states. Both are inlined from byte-identical copies in
  `src/metro/assets` (a test pins them to the masters in `public`). Badge headlights pulse while anything runs; the side switch's filled
  half slides; tabs and sides slide in 14 px. Transform / opacity only, nothing under `prefers-reduced-motion`.
- **Leads page, first pass.** Enrich card: "Enrich next 20 / 50" plain, "Enrich all" and "Retry domain (N tried, not found)" behind
  More, the small line says "N companies with a website, M not tried yet"; Write and Send are plain cards; the Enrichment card keeps
  Write hooks and Emails, deep readings and Rescore fit are behind More, its run lines are gone (the strip has them) and the browser
  jobs are one short status; a long domain trail is "no website - details"; "Rescore persona" is behind More in the table toolbar.

### How Phase 3 built it (2026-11-26): agency hooks done right, the chain writer, review and export
Why: the hook review of 26 Nov found ~75% of the agency hooks were "your own site lacks X" (the insulting audit tone), the same
company's hooks written again for every lead, "0 service pages" on sites that clearly list services, and nothing about who their
clients are. Monday 30 Nov Oleh shows Metro's chains next to a generic message, so the chains had to be specific and safe.
- **Hooks per company (`hooks.py`, `evidence.py`).** One model call per COMPANY covers the company and the leads asked for. Company
  hooks are stored ONCE (`metro_hooks.scope = company`, `lead_id` NULL; the table was rebuilt once so `lead_id` may be NULL) and every
  lead of the company sees them; person hooks (`scope = person`) come from the person's own data. Pre-Phase 3 rows (scope NULL) are
  treated as person hooks and replaced on the next write. A rewrite deletes the unused hooks and CLEARS any draft chain written from
  them (its hooks are freed); a hook held by an approved, scheduled or sent touch stays. The angle and case tag are the company's.
- **Evidence.** Company: the website scan, ads, Business Profile, Ahrefs, the LinkedIn page, the Linked Helper company facts the leads'
  rows carry (description, industry, location) and ONE item derived by code, `derived.service_gap` ("the service pages found (16)
  cover SEO, social media, branding; none is about paid search / Google Ads"; it says so when the words appear elsewhere in the text).
  Person: title, headline, location, summary, top skills (names only), industry, followers, current position and since when, the
  hiring badge. Two raw fields are reshaped because they invited false facts in the first live run: niche WORD COUNTS became "client
  counts" ("250 e-commerce businesses"), so niches are names only, most mentioned first; a careers page with no PPC / SEO role is not
  evidence at all ("they have a careers page, so they are recruiting").
- **Kinds, enforced in code by segment.** `KINDS` (service_gap, services, clients_niche, case_study, partner_badge, geography, runs_ads,
  hiring, team_size, agency_age, founder_background, public_voice, reviews, role; niche only: site_tracking, site_booking, site_pages,
  site_content, site_speed). For an AGENCY campaign the audit fields are not even in the evidence, and a hook is refused by its kind,
  by the fields it cites (the cited fields decide the kind over the model's label) and by its words ("page source", "pixel", "booking
  tool", "location pages", "blog post", "page speed" ...). `hiring` needs a named role or the badge; `runs_ads` needs the Ads reading;
  `reviews` the Business Profile. Also refused: an inference (", so they ...", "which means"), he / she (hooks say they / their).
- **Website scan v2 (`webscan.py`, `SCAN_VERSION = 2`).** Services by path prefix (`/services/`, `/capabilities/`, `/our-*-services/`)
  AND by slug (`/search-engine-optimization`, `/hubspot-services`), and on one-page sites by their headings; link texts that are calls
  to action ("Let's Build Something") give way to the slug's words. New: industries pages, niche words, case-study titles, the careers
  page (read) and PPC / SEO / paid-media roles on it, partner badges (Google / Premier, HubSpot with tier, Shopify, Meta, Microsoft,
  Salesforce, Amazon, Klaviyo, Semrush, TikTok, BigCommerce, Clutch), client-logo alt texts, founding year, team size, "nationwide"
  phrases. Up to 7 pages: home, services, work, careers, industries, contact, blog. A good scan of the older scanner is re-read by the
  next enrich run AND by "Write hooks" before it writes (so one click after the upgrade is enough). On the 8 shortlisted agencies the
  "0 service pages" became 24 / 12 / 9 / 16 / 15 / 9 / 60, and the one-page site lists its 6 services from its headings.
- **Case pages (`cases.py`).** The 9 listing pages of itforce.ua/en/cases (89 English cases) are read: URL, title, industry tags, service
  tags (PPC, SEO, SMM ...), country, task. `best_case(tag)`: the industry tag the hook writer matched to THEIR clients, then the company's
  industry; among the hits a PPC / SEO case first, then a client outside Ukraine, then the newest. No match = no link.
- **A company is one account (`accounts.py`).** Primary = a real person (a "lead" named like the company is a company page, never
  primary), a hand choice ("Make this the primary contact"), then persona, then reach (connected > sendable email > invited), then
  seniority, then the older lead. The others are HELD (never written). `stop_company`: a reply from anyone cancels every unsent touch
  of every lead of the company (Phase 4/5 call it).
- **Chain writer (`chains.py`).** Code plans: touches = unused hooks (agency-refused kinds left out), cap 6, under 2 = the base chain of
  3; track by the locked channel order: connected = LinkedIn first (3) then email (starting 5 days after the last LinkedIn message);
  a sendable address = email first; invited without an address = LinkedIn first "waiting for the acceptance"; neither = email "needs an
  address". Days: LinkedIn 0/3/8, email 0/3/7/12/18/25. "Sendable" is the decision row of 25 Nov (`email_sendable`: verified or
  domain_ok); `emailable()` (verified only) is unchanged for Phase 4's sending. One `/claude` call per lead gets the plan, the hooks
  (H1..), the brief, the offer, IT Force's allowed facts (since 2015, white-label, European time zone), the case title and the style
  rules (with the banned words); code maps each touch to the ledger (a hook is marked used by the touch that carries it, so a colleague
  cannot reuse it), appends the case link under ONE touch (the first email after step 1), applies DevScout's contractions and runs the
  checks. Edits keep the code's case line, re-run the checks and clear the approval; Approve needs a clean chain; Send anyway stores its
  date on the failing touches. The sender's name is the setting `sender_name` (default Artem).
- **Checks (`chaincheck.py`).** Per touch: price / currency, a URL or domain in the model's text, placeholders, em / en dash, "!",
  lowercase "i", DevScout's banned phrases plus the Phase 3 buzzwords, call asks, guesses about them ("I'd guess", "likely", "probably"),
  the do-not-claim list, non-English text, a greeting to the wrong name, LinkedIn over 300 characters, email over 120 words or no
  subject, a hook not in the ledger, held by another lead, or refused for agencies, and any number that no cited hook (or IT Force's
  "2015") carries; digits inside words (B2B, GA4) are not numbers. Per chain: a hook used twice, missing steps, the channel order.
- **Review and export.** The Leads table has Oleh's five columns (person + company, fit, Channels, hooks, Chain); a row opens the lead
  panel (`LeadPanel.jsx`: summary, company facts incl. the service gap, colleagues, hooks with their evidence, the chain in send order,
  editable, flags, "Do not send as is", Approve / Send anyway / Rewrite). Exports (`exports.py`): the Linked Helper CSV (one row per
  approved lead with LinkedIn touches; custom variables `metro_message_1..3` and `metro_day_1..3`) and the email CSV (one row per
  approved email, in send order, only to a sendable address); held, suppressed and stopped leads never appear; unique file names.
- **Small items.** Metro opens where Oleh left it (`lib/metroState.js`: per campaign the Leads filters, sort and open panel; the
  remembered campaign is kept while the list loads and dropped only when it is gone). The Falcon Scout side shows only a compact
  running chip and failed / stopped runs (`activity.attentionOnly`); the ETA ("~3 min left") is on the chip; the badge has header
  padding; the wagon on the dark chip has a light outline by CSS (the SVGs are untouched). The scratch launcher now sets
  `METRO_SELF_URL` to itself: before, a scratch backend's Metro model calls went to the LIVE backend's `/claude`.

### How Phase 3b built it (2026-11-27): agency chains in DevScout's wave shape, the Minor fixes list 1-10
Why: Oleh did not like P3's chains ("AI-ish": every email recited a new fact about them, "touches = distinct hooks"); Monday 30 Nov
he shows a generic outreach message next to Metro's. The decision row "Chain shape" (27 Nov) supersedes "touches = distinct hooks".
- **Writing rules (`writing.py`, new).** A Python port of DevScout's `writingRules.js` + `applyWritingRules.js` (baba-leada), rewritten
  for IT Force's agency line: `WAVE_JOBS` (intro, hook, approach, value / value4, pointer, close), `ONE_ANGLE_RULE`, lead-ins by the
  KIND of fact (`LEADINS`, keyed by Metro's hook kinds), `SOFT_LEADINS` (never one twice in a wave; the first email uses the bridge "So
  I wanted to ask:"), the intro and pointer builders, `BANNED` (DevScout's + "thanks for connecting", "good to meet you", "following
  up", "from Ukraine", labels for the reader), `CALL_ASKS`, `DELIVERY_TERMS` (approach only), DevScout's blockers (meeting lengths,
  apologies, sales hints such as "extra hands"), `lint_message` / `lint_wave` and `style_rules_text` for the prompt. Pure.
- **The wave (`writing.wave_steps`, `chains.plan`).** DevScout wave-3e-v1 / wave-4e-v1 without its LinkedIn "thought" touch: hook (A,
  day 0), approach (A reply, day 5), value (B, day 14), close (B reply, day 21, 4-email waves only). Connected on LinkedIn: the built
  intro first (day 0) and the built pointer 2 WORKING days after the value email (`after_step`, `working_days_after`; Phase 4/5 date it
  with `add_working_days`). Not connected: the same wave by email only. Invited: the email wave now; `ensure_intro` adds the intro as
  step 0 "on acceptance" when the lead is connected later (checked when the panel opens and before the Linked Helper export; a chain that
  was approved needs a new Approve). 3 emails when the angle has 2-3 usable facts, 4 when 4+. A lead with NO usable fact gets no wave
  (and an old P3 draft of it is removed): write hooks first. `chain_track` keeps P3's values (`linkedin_first` = the connected wave).
- **One angle, 2-3 facts (`chains.angle_of`, `pick_facts`).** Code picks the facts by kind (service_gap, clients_niche, case_study,
  services, partner_badge, geography, agency_age ...; company before person): F1 for the hook email, F2 (another kind) for the approach,
  F3 as the close's anchor (4-email waves). Never a fact: the bare role (the intro says it), a vanity number (followers / connections),
  their positioning line in their own words (the run's closes read it back to them). The angle text is code's: what they sell (scan
  families), the gap we fill (no paid search / no SEO) or "extra capacity" when a services / case hook names SEM, PPC or Google Ads (a
  scan without those words is not proof of a gap: Baal & Spots), whom they serve (scan niches + clients_niche hooks). The prompt gives
  the model ONLY those facts, each with its planned lead-in; the ledger marks exactly them used, so the next wave needs NEW facts.
- **After the model (`writing.apply_rules`).** Contractions (never at the end of a clause or in a comparison: "than it is."), no em /
  en dash, no "!", "quietly" / "genuinely" dropped, the hook email's observation gets a lead-in when the model left it out and the
  sentence starts on them, soft question lead-ins, the greeting "Hi <first>," and the sign-off "Artem" (setting `sender_name`), subjects
  in sentence case with proper nouns kept (company tokens, facts' proper nouns, a fixed list: Google Ads, SEO, PPC, HubSpot ...).
  Replies carry no subject (the export writes "Re: <thread subject>").
- **Checks.** `chaincheck.py` as in P3 (price, URL, placeholders, numbers, hooks ...) with: a reply needs no subject, the tip email may
  carry advice numbers and PPC words like "cost per lead" (a currency or a fee is still a price), the hook email must carry its ledger
  fact. On top `writing.lint_wave`: banned phrases, call asks, blockers, delivery details outside the approach, a question or more than
  50 words in the intro, a close over 60 words, a final question without a soft lead-in, greeting / sign-off, sentence-case subjects,
  "white-label" AND "behind-the-scenes" in one message, agency proof that is not vague (a number, country, duration or "including"
  near "we work behind ... agencies"), more than two names in a list, a vanity number, their tagline read back (5 words in a row from the
  site's title / description / H1), generalisations about their clients' money ("cases like those usually come with ad budgets"), a
  follow-up that does not open on THIS company; per wave: the same wording twice, similar questions, the hook / approach fact coming back
  later (their niche word and trade words such as B2B or CRM are not "their fact"), a lead-in twice, the pointer on its email's day, the
  model's own `angle_check` flag. A failing wave shows "Do not send as is" (the Chain cell label too).
- **The case (`cases.match_cases`, `best_match`).** Matched on the agency's client NICHE (their two most named; `NICHE_TAGS` maps the
  scanner's niche words to IT Force's case tags) AND the SERVICE we pitch (a case's services come from its service tags, the "SEO search
  promotion" category and its title). Scored: niche rank, the niche's main tag, a second niche, the service (both when both are wanted),
  a North American client, then other non-Ukrainian ones; a "Local business" case loses points for a niche that is not local (an Irish
  pub is not proof for a food-brand agency). No case matches both = no automatic case (a weak case is worse than none). "Change case" in
  the lead panel lists the matching cases first, then all; the pick is kept on the lead (`metro_leads.case_choice_id`) across rewrites.
- **Minor fixes list.** #1 the approved front-view mark (`brand/metro-mark.png`, `Marks.MetroMark`) in the header and as the Metro tab
  icon (the intro loading screen does not exist yet; it should use `METRO_MARK`). #2 company logos from the company's OWN site
  (`logos.py`: apple-touch-icon, og:image, icon, /favicon.ico; shrunk to 64 px, kept when 20 KB or less, as `metro_companies.logo_data`);
  new enrich runs read it, "Read company logos (N without one)" backfills; rows, the panel and the shortlist show it or the initials;
  never a LinkedIn visit. #3 the false "Cannot reach the backend": the chain writer held a SQLite write transaction across its model
  call (now committed before every model call, in the hooks writer too), Metro's engine gets WAL + a 15 s busy timeout, the page tries a
  GET twice and then asks `/metro/ping` twice before it ever says "not running" ("busy" otherwise); measured on the copy during a run:
  reads and writes answered in under 10 ms. #4 `falconscout.bat` probes :8000/health (or :8000 listening) and :5180 and starts only what
  is down, opening the tab only when both are up; long runs (enrich and Retry domain, hooks, chains) keep their queue in `metro_runs`
  (`runqueue.py`), a restart marks a running one `interrupted`, the strip offers Resume on the items left (a finished one is never
  redone) or dismiss. Nothing resumes by itself. #5 labels count what will be processed (`/metro/leads/scope`, `scopeLabels.js`):
  "Write hooks (13 shortlisted · 8 companies)". #6 three button kinds (primary acid, secondary lime, tertiary outline) with the volume
  style. #7 no red: Agency line lime #B8F82C (filled pills with dark text), errors deep orange #F2711C (`METRO.error` / `errorText`).
  #8 the tab title follows the side (the Falcon side keeps what Falcon Scout set, never "Metro"); a Falcon bell cannot repaint the Metro
  tab icon. #9 a run started by a button carries `by_click`; its "done" chip shows on the Falcon Scout side too.
- **Found in passing (fixed):** after a rewrite the ledger could lose a fact silently: `_clear_drafts` frees hooks with a bulk UPDATE the
  session does not see, and SQLite reuses the deleted touch ids, so a hook whose old and new touch share an id looked unchanged and
  stayed NULL (P3's writer had the same exposure). The writer now expires the session after clearing.

### How P4a built it (2026-11-28/30): emails in without manual moves (Hunter + Linked Helper webhook), Minor fixes 11-14, 16, 19
Why: Oleh's first real batch had chains but no addresses (2 of the 15 first shortlisted had one). Hunter's free plan has an API
(Apollo's does not: dropped, METRO_PLAN 18); Linked Helper 2 has a "Send person to webhook" action. Built across two sessions: the
28 Nov one wrote the backend and its tests and stopped without a handoff; the 30 Nov one reviewed it, kept it, and built the rest.
- **Hunter (`hunter.py`, new).** `find_email(first, last, domain)` -> {found, email, score, status}; the key (`HUNTER_API_KEY` in
  `.env`) goes ONLY in the `X-API-KEY` header (never the URL, an answer, a log or the DB). 429 = wait (Retry-After, else 3/8/20 s),
  four times = stop; 401 = key refused; 451 / 400 / 404 / 422 = "no email" (not an error); 5xx and network = one retry. Credits from
  `/v2/account` (numbers and plan only, cached a minute). `KEY_SOURCE`, `HTTP` and `SLEEP` are swappable (tests, the offline scratch run).
- **The policy (Oleh's #21, `hunter.plan`).** Shortlisted leads only (fit >= `shortlist_min_fit`); only companies where no usable lead
  has a WORK email (none, or only a personal one); ONE person per company, ordered highest fit, then the decision-maker (`accounts.SENIOR`:
  owner / founder / CEO / president / managing partner), then persona; a miss (free) asks the next person; the first work email stops
  the company; best-fit companies first. "Up to N credits" = N companies. A person Hunter found nothing for is not asked again for 30
  days. Runs only on the button, in the background (`progress` kind `hunter`, Stop), result line "Found 14 of 17, 3 catch-all ...".
- **Storing (`hunter.store_found`).** Source `hunter`; Hunter `valid` -> `verified`; `accept_all` -> NEW status `catch_all` (not
  sendable until Oleh's "I verified it"; the free MX check never turns it into `domain_ok`: `emailfinder.NOT_RECHECKED`); `invalid` ->
  `invalid`; anything else -> `unverified` (then the free domain check). A work email beats a personal one (even a verified personal one,
  per the 25 Nov "Personal emails" row; the old one is kept in `raw_json.mapped.other_emails`); a verified work address is never
  replaced; Hunter's verified address replaces an unconfirmed work one; the suppression list wins.
- **Oleh's test file through the ONE import.** `importer.kind_of` recognises a Hunter results CSV ("Hunter email" column) as
  `hunter-results`; rows are matched by first + last name AND the company's domain (or company name) within the campaign; ambiguous
  rows are left out and named; the summary says verified / catch-all / replaced personal / kept / not found. Same file twice is stopped.
  Also reachable as Enrichment > More > "Import Hunter results (CSV)".
- **Linked Helper webhook (`lhwebhook.py`, new; table `metro_lh_pending`, schema 8).** `POST /metro/lh-webhook/{secret}` (the router's
  prefix is `/metro`, not `/api/metro`); the secret is `METRO_LH_WEBHOOK_SECRET`, made on first use and appended to `.env`
  (`METRO_ENV_FILE` points tests and the scratch launcher elsewhere); a wrong secret is a plain 404. The URL uses 127.0.0.1 (the
  backend listens on IPv4; newer Electron resolves localhost to ::1 first). The body is taken as it comes (JSON object, list, wrapper,
  form); the first 25 raw bodies go to `lh_webhook_samples.local.json` (git-ignored) so the real field names can be checked. Mapping:
  the person is flattened into CSV-like keys (nested objects, positions -> organization_1..., email lists, distance / "connected"
  flags -> member_distance DISTANCE_1) and read by the CSV import's own `detect_cols` / `normalize_row` / `row_enrichment`. Matching
  like the CSV import (member id, profile URL, email, name + company only when exactly one fits); a match gets `leads._fill_existing` +
  `_update_existing` (email with type and source linkedhelper, invite status only forward, DISTANCE_1 = connected); idempotent. An
  unknown person is a PENDING row, never added by itself: the Import card shows "N people from Linked Helper not in any campaign"; Add
  runs them through the CSV import itself; Dismiss keeps them out unless a later call brings a new email or a later invite state.
  Settings > "Linked Helper connection": the URL (masked until Show), Copy, Test (posts a fake person to our own URL; only counted),
  last call, calls today. NOT verified against the real Linked Helper yet (no sample body exists).
- **Fix 14, chains only with a channel (`chains.has_channel`, `waiting_reason`).** A channel = a sendable email (verified or
  domain_ok) or a LinkedIn connection. Others: Chain cell "waiting for an email" / "waiting for acceptance" / "its email is catch-all
  ...", not written, no model call. Connected with no sendable email: the LinkedIn intro only (built by code, no model call; plan
  `email_part: false`); when an email arrives the cell says "ready to write the emails" and the next Write chains click adds them,
  keeping the LinkedIn touches that are approved, sent or edited. A batch click never rewrites emails Oleh edited (the panel's Rewrite
  does). The Write card: "Write chains (3 with a channel · 12 waiting)", off at 0. `accounts.rank_key`: a lead WITH a channel is the
  company's primary before a better persona without one; a primary whose chain is approved / sending / edited keeps its place; a demoted
  primary's plain draft is removed so its facts are free again.
- **Fix 19.** `/leads/scope` returns `shortlisted_no_hooks`; "Write hooks (13 shortlisted without hooks · 9 companies)", "All shortlisted
  have hooks" and off at 0; the click sends `missing_only` (ticked rows still rewrite).
- **Fix 16.** `enrichButtons(left)`: fewer left than 20 = ONE "Enrich the 7 left"; 20-50 = "Enrich next 20" + "Enrich the 37 left".
- **Fix 11.** No campaign open = campaign CARDS on the Leads tab (`CampaignCards.jsx`: line colour, segment, region, leads, stage
  "15 shortlisted · 12 with an email · 9 chains", last activity, status, "+ New campaign"); "← All campaigns" replaces the dropdown. The
  28 Nov restore bug: the launcher opens the page while the backend still starts, `/campaigns` failed once and was never asked again, so
  the remembered campaign had no option and the dropdown read "Choose a campaign...". Now the list is asked again (1.5 s ... 12 s) and the
  remembered campaign stays open meanwhile. `/campaigns` returns `stage` and `last_activity` per campaign.
- **Fixes 12 and 13, ONE lead panel.** `LeadPanel.jsx` is the only place for a lead's details: opened from a Leads row, a shortlist
  row, or any hooks count (at the Hooks tab); Summary · Hooks · Chain tabs (scroll anchors, the active one follows the scroll); Prev /
  Next and the arrow keys walk the list it was opened from (never while typing in a field); Esc / Close; fixed to the viewport. The
  summary shows the email with its chip, source, Hunter score, second addresses and "I verified it". The old inline "Hooks and the
  stored evidence" block of the Enrichment card is gone ("All stored evidence" lives in the panel's Hooks tab). "Shortlist" and "Fit"
  carry the tooltip "Shortlisted = enriched leads whose fit score is 50 or more; only they get hooks and chains."
- **Refresh when a run ends.** The Leads tab watches the progress store: when a run of its campaign stops running, the table, the cards'
  counts and the shortlist are read again (found emails, new chains show without a reload).
- **Scratch launcher.** `tools/scratch_check.py` sets `METRO_ENV_FILE` next to the copy (the webhook secret is never written to the
  repo's `.env` by a scratch run); `--offline` replaces Hunter with a stand-in (fake key, "not found", 60 credits).
- **Not built:** Hunter Domain Search (#21.5, when the decision-maker is unknown); a tunnel for Linked Helper (only if it refuses
  127.0.0.1; Oleh decides); fixes 15, 17, 22-24 (queued after P4a).

### How P4b built it (2026-11-30): LinkedIn first for connected leads, the FIREBELLY writing rules, no false disclaimers, failed scans retried
Why: Oleh's decision of 28 Nov (METRO_PLAN 22): a lead CONNECTED on LinkedIn hears from us on LinkedIn first (the warmer channel,
one conversation in one place, Artem's mailbox is not warmed yet), and email only if there is no reply. His FIREBELLY review of the
same day set the writing rules; METRO_PLAN 23 and 24 are the failed scans and the false disclaimer. Oleh presents on Wed 2 Dec.
- **Two waves for a connected lead (`writing.linkedin_first_steps`, `chains.plan` version 3, shape `linkedin_first`).** L1 the
  built intro (working day 0), L2 the observation + offer written for chat (working day 4, under 90 words, no subject, opens "Hi
  <first>,", no sign-off), L3 a short close (working day 9, under 50 words, one easy way back). The EMAIL wave (P3b's hook /
  approach / tip, plus the close when 6+ facts) starts 3 working days after L3 (`EMAIL_AFTER_LI_WD`), every email marked
  `only_if_no_reply`, all offsets in WORKING days (`wd`, stored in `day`; `step_dates` turns them into dates from a start day, a
  weekend start moving to Monday). P3b's mixed shape (intro + emails + pointer) is no longer planned; its pointer code stays.
  Not connected = P3b's email wave, unchanged; invited = the email wave now and the intro on acceptance (`ensure_intro`), unchanged.
- **Nothing reused across the two waves (`chains.allocate`, `SLOT_ORDER`).** Every usable fact is ordered as in P3b (best first,
  a new kind each time when there is one: `order_facts`), then dealt out once: L2, the hook email, the approach email, L3, the
  email close. L2 gets the best fact (the warmer channel goes first). L3 gets its own fact only when 4+ are usable; with fewer it
  calls back to L2's point in a few words (no new fact). With a sendable email but only ONE usable fact the email wave is not
  planned (`email_blocked = "no_fact"`, the panel says why): an email wave on the same fact would be a reuse. A connected lead with
  no sendable email gets the LinkedIn wave alone (one model call; it does not wait for an email); when an email arrives the Chain
  cell says "ready to write the emails (the LinkedIn messages are kept)" and the next Write chains click adds the email wave on
  facts the kept messages do not hold (`available_hooks(exclude_touch_ids=...)`: an edited L2 keeps its fact). No usable fact at
  all = the built intro only, no model call (P4a's `write_intro_only`, now "L2 and L3 need hooks"). `lint_wave` also reads the two
  waves against each other: a fact of one wave coming back anywhere in the other is flagged; the pairwise "repeat wording" and
  "similar questions" checks run across the waves too (the copy's first real run repeated L2's SaaS reason in the hook email, so
  the prompt now says the hook email gives the reason from another side).
- **Case links.** L2 carries the case link when a case is matched (P3b's match already requires the client niche AND the service,
  i.e. a direct fit; a hand pick counts too); the approach email gets a SECOND matching case when there is one, so the two waves
  do not show the same project. "Change case" puts the picked case under both.
- **Old chains (task item 5).** A plain version-2 draft of a connected lead is rewritten LinkedIn first by the next Write chains
  click (the cell says "the old mixed shape; Write chains rewrites it LinkedIn first"); an approved, sending or hand-edited one
  keeps its shape and the panel's `shape_note` says why (`chains.old_mixed_shape`). Approved LinkedIn messages and messages Oleh
  edited are kept by any rewrite (`_kept_linkedin` now covers L2 and L3 as it did the intro).
- **Panel and export.** The Chain tab groups the touches into "LinkedIn first" and "Email, only if no reply on LinkedIn", each
  message with its working day and its date if L1 goes today (Kyiv; `chain_view` adds `date`, `notes.dates_from`). The Linked
  Helper CSV carries L1-L3 in order with `metro_day_N` (working day) and the new `metro_date_N` (if L1 goes on the export day).
- **Writing rules (Oleh's FIREBELLY review, in the prompt AND as lint rules in `writing.lint_message`).** State the observed fact
  plainly (the FIREBELLY example is in the prompt as the reference shape: `FIREBELLY_EXAMPLE`); a niche-specific WHY line per
  client niche (`NICHE_WHY`, keyed by `cases.NICHE_TAGS`; food and beverage = shoppers google "where to buy"); lint rules `praise`
  (vague praise and compliment closes), `generic_why` ("I've seen / noticed that when an agency ..."), `filler` ("came across",
  "stumbled upon", "hope you're well"), `case_phrase` ("Here's a similar project of ours", the stock phrase of every P3b approach),
  `questions` (more than one question in a message), lengths (L2 90, L3 50, approach 120 words). "Came across" left the lead-in
  pools; a lead-in is now optional (the approved shape opens on the fact itself) and code no longer inserts "Noticed that"
  (`ensure_leadin(insert=False)`). The LinkedIn 300-character limit applies to the built intro and pointer only (chaincheck).
  Lowercase "here is" is no longer contracted ("a one-line reply here's enough" in the copy's run).
- **No false disclaimers (METRO_PLAN 24).** `INTRO_CLOSES`: "Just glad to be in touch." replaces "No agenda beyond that, just glad
  to be in touch."; `FALSE_DISCLAIMERS` ("no agenda", "nothing to sell", "not selling anything", "no pitch", "no strings attached",
  ...) is a lint rule (`disclaimer`) AND in chaincheck's BANNED, so P3's chains are caught too.
- **Failed website scans (METRO_PLAN 23, `rescan.py`, `routes_p4b.py`).** A company with a domain whose stored scan is a failure is
  "site did not answer", not enriched: the Enriched filter's "enriched" leaves it out and a new "site did not answer" value finds it
  (`rescan.failed_sql`: the stored JSON starts `{"ok": false`); the row carries a tag; the Fit cell says "not scored: the site did
  not answer" or, for any lead whose fit could not be measured at all (coverage 0), "not scored: no website data" (`fit_note`),
  never 0 or blank. The Enrich card says "N sites did not answer - Retry" with "Retry website scan (N)": a background run (progress
  kind `rescan`, Stop) reads each site again with a browser-like user agent and a 30 s timeout (`webscan.BROWSER_USER_AGENT`,
  `http_fetcher(user_agent=...)`); a site still blocked gets a browser reading queued, a NEW job kind `website` (a browser kind:
  never LinkedIn, so it runs in both week modes). The metro-linkedin extension (0.2.0) opens `https://<domain>/` (built from the
  domain locally, never LinkedIn), waits for text and sends the HTML back; the backend analyses it with the same scanner
  (`rescan.store_browser_reading`, home page only, `source: browser`) and scores the company. Reading arbitrary company sites needs
  the OPTIONAL host permission `https://*/*`, which Oleh grants once from the extension's popup ("Allow reading company websites");
  without it the extension never asks for a website job (the Phase 2 pin "no <all_urls> in host_permissions" stays true). The run
  ends by scoring the companies, as an enrich run does. A failure never replaces a good reading.
- **Design note, not built: the 50/50 test (METRO_PLAN 22, Oleh decides later).** Half the connected leads LinkedIn-first, half in
  P3b's mixed wave, compared on replies after a month. If it is wanted: a per-lead `shape` drawn at random when the chain is FIRST
  written (stored in the plan, never re-drawn on a rewrite), `writing.wave_steps(linkedin=True, ...)` is still there for the mixed
  half, and the results need DevScout's counting rule (no winner under 100 contacts each), so it only makes sense once the
  connected pool is in the hundreds.
- **Small.** `tests/test_country_codes.py`: Monaco (`MCO`) added to `api/country_codes.py` (a new country in the Upwork feed).
  `lh_webhook_samples.local.json` does not exist yet (no real Linked Helper call has arrived), so the mapper is unchanged.

### How P4c built it (2026-12-01): honest chain checks, Review chains, the steps as a metro line
Why: Oleh, 30 Nov: "not user friendly". One long Leads page, chains visible only inside a panel, no one-click way to go through
the written chains one by one, and 16 leads flagged after the first big chain run, most of them falsely (METRO_PLAN 27-29).
- **Honest checks (METRO_PLAN 27; `chaincheck.py`, `writing.lint_message`).** Each false positive of the 30 Nov live run was read on
  a DB copy and fixed at its trigger, never by loosening a whole rule:
  (a) `price` = a price or rate only (`PRICE_IN_TEXT`: a currency sign, an amount in a currency, "per hour", "/month", "a month
  for", "hourly rate", "<number> a month"); the words "prices", "pricing", "fees", "costs" alone no longer fire. `hooks.PRICE_RX`
  (facts) is unchanged. (b) `number`: the company's own name and domain are taken out of the text before its numbers are read
  (`check_touch(own_names=...)`, `chains._own_names`); only those occurrences, so "215 clients" is still checked. (c) `delivery`:
  bare "overnight" left `DELIVERY_TERMS`; `DELIVERY_CLAIM` matches the claim ("done / delivered / ready overnight", "overnight for
  you", "while you sleep", "ready by morning"). (d) `tagline` (`tagline_copy`): a QUOTED span from their title / meta description /
  h1 (3+ words), or an unquoted run of 7+ of its words in order (ignoring "and" and punctuation) with 4+ content words that are not
  stop, service, platform or place words. A plain list of their services in our own words passes (the approved FIREBELLY rule).
  (e) `this_company`: it fired because every follow-up, the TIP email included, had to open on their name or "you / your"; the tip
  opens on a general tip for their client niche by design, so `value` / `value4` are exempt; and the company counts by its short
  name too (`short_company`: "Full Circle" for "Full Circle Marketing and Design"). (f) `names_list`: places (`PLACES`, and a list
  right after "in / across / offices in / based in ...") and service / platform names (`SERVICE_NAMES`: "Meta Ads, LinkedIn Ads,
  CRO, RevOps", "Facebook, Instagram, LinkedIn and TikTok") do not count; clients, brands and case names still do. Kept as real:
  `call_ask`, `length` and every other rule.
- **Stored chains checked again once (`chains.CHECKS_VERSION`, `recheck_all`, `db.p4c_recheck_chains`).** At start, when the stored
  setting `chain_checks_version` is older than the code's, every written chain goes through `recheck()` again: checks only, no model
  call, no text change, approvals and Send anyway dates kept (pinned). Nothing resumes at start, so no chain run races it; a failure
  never blocks the start. `POST /metro/chains/recheck` does the same on request. Bump `CHECKS_VERSION` whenever a check changes.
  On a copy of the live DB (1 Dec): 56 chains, leads with a failing MESSAGE 16 -> 2 (Selfcraft Media: L2 91 words, a tip with
  "short calls"; 215 Marketing: its close copies its meta description). NOTE: `chain_status` also marks a lead "issues" for
  CHAIN-level flags (the model's own angle warning 19, fact_reused 9, similar_questions 4, repeat 3), so the Flagged chip stays at
  26 on that copy; whether the model's angle note should block is Oleh's call (not changed).
- **Review chains (Part A; `ReviewChains.jsx`, `lib/p4c.js`, `GET /metro/campaigns/{cid}/chains/review`).** Six chips, exactly one
  active (Ready to review = state `written`, Flagged = `issues`, Approved, Held, Waiting for a channel, Not written = `ready` +
  `none`), counted by `routes_p3.chain_cells` / `chip_counts`, the SAME helper the Write card's summary uses (it now also returns
  `chips`; its states line says "ready to review" / "flagged"). One read returns the counts and every shortlisted lead's row (best
  fit first, a channel dot: connected / email); the client filters by chip. Right side: the lead's header (channels, email chip,
  Change case = the lead panel's `CasePicker`, Approve and next / Send anyway and next) and the chain as CARDS LEFT TO RIGHT in send
  order (`cardsOf`: L1-L3, then Email 1..n; working day and date "if L1 goes today"; the email wave after LinkedIn dashed, after a
  "only if no reply on LinkedIn" separator). Click a card's text to edit (the panel's `PUT /touches/{id}`: the approval clears, the
  checks run again); approved cards are locked (Take approval back). A flagged card has an orange border and its flags; chain-level
  flags show in a "Whole chain" strip. Approve and next moves to the lead after it in the list AS IT WAS (`nextAfter`). Keys
  (`reviewKey`): Down / Up, A (on a flagged chain it opens the Send anyway confirm, never sends by itself), E (edit the first card),
  Esc in the editor cancels; never while typing, paused while the lead panel is open.
- **Steps (Part C) as a metro line (Part D; `MetroLine.jsx`).** Leads shows the line under the campaign title and ONE step's screen:
  Import (Import card + the Leads table), Enrich (Enrich card + table), Shortlist (the shortlist box with its buttons and a new
  CHAIN column), Chains (the Write card + Review chains), Send (Send card + table). Every card keeps its buttons and rules. The step
  is remembered per campaign (`falconscout.metro.step`); a campaign with none remembered opens on the step that needs Oleh
  (`stepNeeded`: Chains when chains wait for review, Shortlist when hooks or channels are missing, ...). Stations: passed filled,
  current a large ring with the wagon above it, later hollow, in the campaign's line colour; a platform sign "Shortlist · 79" (the
  Chains count = ready to review + flagged). A running run of this campaign animates its segment (`runningSegments`, transform
  only; still under reduced motion); runs keep going when the step changes (they live in the backend). The Leads table has a Chain
  filter (`chain=` on `/leads`, `/leads/ids`, `/leads/scope`, computed by the chips' map, so "what you see runs" holds); a Chain
  pill (table or shortlist) and the lead panel's "Open in Review chains" open the Chains step at that lead.

### How P4d built it (2026-12-01): the voice pass, messages that breathe, the case line, the agency Email 3
Why: Oleh stopped reviewing the 29 "ready" chains after three leads: the same AI tells in every chain ("the machine wrote it",
"tutoring"). Fixed in the writer, not by hand (METRO_PLAN 30-33).
- **Voice rules in the prompt (`writing.style_rules_text`)**: they are the experts (never explain their business or their clients'
  customers to them; say what WE see in our own work: `OUR_VIEW` per niche replaces the `NICHE_WHY` lecture in the prompt; NICHE_WHY
  stays in the file for reference only), no staged scenes, no "not just X but Y", no tidy morals or announcer lines, one list per
  message, uneven sentence lengths, plain questions, the word list, facts about their clients or work (never their site's layout),
  claims about us true ("OUR WORK IN THAT NICHE": a matched case of ours is the evidence; without one, no niche-experience claim).
  Oleh's APPROVED Brad example and the two Eric shapes are in the prompt as STYLE MODELS (`BRAD_EXAMPLE`, `ERIC_APPROACH_EXAMPLE`,
  `ERIC_CASE2_EXAMPLE`), marked "never copy". The approach's delivery paragraph gets two of four delivery facts per lead
  (`delivery_hint(seed)`) and one of four offer wordings (`offer_hint`), "in your own words, 1-2 sentences".
- **Checks (`writing.lint_message`, all on model-written messages, not the built intro / pointer)**: `staged_scene`
  ("When a ... , the ...", "Picture", "Imagine", "The moment a"; a question "When a client asks ..., how do you ...?" passes),
  `contrast`, `moral`, `ai_word` (the extended list; "landscape design" passes), `site_layout` ("sits / listed / filed under",
  "in your menu / footer", "next to a" only with a site word in the sentence), `inflated` ("a lot of", "many agencies", "dozens
  of" after we; "as many as" passes), `case_pointer` ("below", "Here's one", a last line ending with ":"), `paragraph` (a
  paragraph over 60 words), `lesson` (a tip in the AGENCY Email 3). Chain level (`lint_wave`): `softeners` (a softener in more than
  one message) and `case_twice` (one case twice in one wave). Removed: P3b's "the final question has no soft lead-in"; "we could
  take" left SALES_HINT_PHRASES (it is in the approved example). Facts whose text is about the site's layout are no longer usable
  facts (`chains.usable_facts`; Eric's "case study filed under Paid Media").
- **Code, after the model (`apply_rules`)**: no softener is ADDED any more (P3b's `soften_final` and the first email's "So I wanted
  to ask:" bridge are no longer called); `limit_softeners` keeps the first one the model wrote and strips the rest. `breathe` splits
  every model-written message: before the offer sentence (`OFFER_RX`), before the final question, then at sentence ends while a
  paragraph is over 45 words (the most even cut); never inside a sentence, a URL, a quotation or after "Dr." / an initial.
- **The agency wave (note c)**: no tip email. Email 3 (job `value` / `value4`, plan step `variant`) carries a SECOND matching case of
  the SAME client niche as the approach's case, different from every case already in the wave and in the LinkedIn wave before it
  (`variant: case2`); with none, the next unused fact (`fact`, held by the ledger like the others); with none, a callback to the
  angle (`callback`). Numbers in the agency Email 3 are checked (it is no tip). The niche line keeps its tip.
- **The case line**: LinkedIn gets "<case title>: <url>" like the emails (`_with_case`); `set_case` re-attaches in the new shape.
- **The angle note (Part E2)**: the model's "a fact may contradict the angle" goes to `notes.chain_notes` and shows amber on the
  Whole chain strip and in the lead panel ("does not block Approve"); it no longer makes a chain "Do not send as is".
  `CHECKS_VERSION = 2`: the next start re-checks every stored chain once (no text change). On the 1 Dec copy: leads with a failing
  message 2 -> 43, all real old-voice hits (case_pointer 24, paragraph 20, lesson 16, staged_scene 11, moral 8, softeners on 55
  chains); the drafts are meant to be rewritten by one Write chains click.
- **Stations (METRO_PLAN 30)**: no outline, box-shadow or transform on a station on hover / click / focus; keyboard focus thickens the
  station ring (`.mt-station:focus-visible .mt-station-dot`).
- Tests: tests/metro/test_metro_p4d.py, p4d-ui.test.js; P3b / P3 / P4b pins moved to the agency Email 3 and the new voice.

### How P5 built it (2026-12-01): Part 0 (two small fixes) and Part A, the Email Wizard on IMAP/SMTP
**Part 0.** (1) A hook that is not about the agency's clients or work is not a usable fact (Oleh, 1 Dec): directory / review-site
profiles (Upwork, UpCity, Clutch, Dribbble ...), a street address, an office-only location ("based in X" with nothing about whom they
serve), awards, follower counts. `hooks.not_about_work` drops them at the hook stage (kept in the lead's notes as `hooks_dropped` with
the reason, listed in the lead panel); a hook stored before the rule is never recited (`chains.usable_facts`) and is struck through in
the panel. (2) A second case is used only when CLOSE (`cases.close_case`): the case carries the MAIN tag of the agency's main client
niche AND the same kind of client (local business vs brand / online) AND a service we pitch. The task's wording said "a shared service
OR client type"; with OR the Irish pub passes for FIREBELLY (it shares SEO with the coffee-chain case), so both are required. Applies to
the agency Email 3 and to the email wave's own case after a LinkedIn wave; a far case falls back to P4d's short follow-up (Email 3) or
to L2's case (the approach); the card says which case was left out and why.
**Part A: `api/metro/mail/`** (DevScout's gmail-sender / gmail-scheduler / mailSweep / replyTriage ported to Python):
- Mailboxes = `metro_senders` kind "email" (several), settings in the new `config_json` column; the password ONLY in .env as
  `METRO_MAILBOX_<id>_PASSWORD` (written by the Settings field, never returned, never in the DB). Daily cap = the mailbox's setting,
  else the warm-up default 8 a day for 14 days, then 25 (hard max 50). Counted over the rolling 24 hours from `metro_send_log`.
- The send log fails closed in TWO places: `metro_send_log` (unique key `email:<lead>:<cycle>:<step>`, written "pending" before the
  SMTP call) and the send JOURNAL `<db file>.sendlog.jsonl` (append-only, a checksum per line, fsync before the call; git-ignored).
  A send run refuses when the journal is torn / edited, missing while the DB holds attempts, or disagrees with the DB (the realistic
  danger for SQLite is a database restored from an older copy: it would forget sent emails and send them again).
- Not sent vs maybe sent: an SMTP refusal before or at DATA = failed (the next run may try again); a broken connection during DATA =
  UNCONFIRMED, never retried; an attempt still "pending" at start (a crash) = UNCONFIRMED. The run stops at the first error.
- Threading: own Message-ID per email (the mailbox's domain); a step with `reply` in the plan replies in its thread (`thread` A/B):
  In-Reply-To = the last Message-ID of that thread, References = all of them, "Re: <thread subject>". A copy goes to Sent by IMAP
  APPEND (the \Sent folder from LIST, else Sent / INBOX.Sent); a failed copy is noted, it does not stop the run.
- The case as a HYPERLINK (METRO_PLAN 32): the stored email keeps P4d's shape (the model's text + the case line code appended); the
  RENDERER (`mail/render.py`) turns the line into "Here's a similar case: <natural title>." inside the message (before the closing
  question), the natural title an <a href> in a minimal HTML part (paragraphs only, no images, styling or tracking) and "(url)" in the
  plain part; when the model's text already names the case, that phrase is the link. So every draft (old ones too) gets it, no model
  call. LinkedIn keeps "<case title>: <url>". Review chains and Preview show the email as it will look.
- Due dates: email-only waves from the first email's sent day + the plan's day offset (weekends move to Monday), never less than 2
  days after the last email to the person; the email wave after LinkedIn ("only if no reply") waits until every LinkedIn message is
  sent (by Metro's sender in Part B, or marked "done in Linked Helper" by `POST /metro/mail/leads/{id}/linkedin-done`), then L3's day
  + the working-day offset. One email per company per Kyiv day.
- Test mode (setting `email_test_mode`, default ON; anything but an explicit false = ON) is checked for every message right before it
  goes; turning it off needs `confirm`. "Test send" sends one lead's emails, in order and threaded, to a TEST address (key
  `emailtest:...`, the real chain untouched); test sends count toward the mailbox's cap (they are real emails).
- Inbox sweep (`mail/sweep.py`): read-only IMAP (BODY.PEEK, from the last UID; UIDVALIDITY respected), every 15 minutes while the app
  runs (a thread started by the router's startup hook) and on "Check the inbox". Matched by In-Reply-To / References, then the
  address. Reply -> `accounts.stop_company` + a CRM card (new minimal `metro_crm_cards`, temperature suggested from DevScout's triage);
  auto-reply -> recorded only; hard bounce (5.x.x) -> the ADDRESS hard-suppressed, the address marked invalid, never the company;
  opt-out -> the person hard-suppressed (soft entries upgraded), the company stopped, no card. A reply to a test send stops nothing.
- Schedules (`metro_mail_schedules`): a snapshot of fingerprints of what is due at the time; a changed chain = skipped; missed past
  the 2-hour catch-up; partial when the cap runs out (looks again every 5 minutes until the end of the next Kyiv day).
- New tables: metro_mail_campaigns, metro_mail_schedules, metro_crm_cards (create_all; one new column metro_senders.config_json).

### How P5 built it, Part B (2026-12-01): the LinkedIn Wizard on Metro's extension
- DevScout's engine is COPIED into `metro-linkedin/` (li-limits.js, li-sender.js, li-page-actions.js, li-cdp.js, li-tally.js) with
  `li-bridge.js` giving it the globals DevScout's background.js gave it and linking it to the backend. Extension renamed "Metro
  LinkedIn", 0.3.0; it now needs Chrome's `debugger` permission (DevScout's sender types the message through it; Chrome shows a
  "started debugging this browser" bar while it types). Metro changes to the engine: 3 messages an hour by default, and 9-18 on
  weekdays in the account's time zone (`withinHours`; DevScout had dropped working hours); campaigns are always type "new" (any
  earlier message in the thread = nothing is sent).
- Backend (`api/metro/liwizard.py`, `routes_p5b.py`): `metro_li_campaigns` (approved chains of CONNECTED leads) and `metro_li_batches`
  (one LAUNCH = one step L1/L2/L3 of one campaign, one confirmation, or a reply check). The FIRST real launch of a campaign holds ONE
  lead. Caps per account (`config_json.li_caps`, DevScout's hard maxima 25 / 80 / 15) counted from `metro_send_log` (channel linkedin);
  a send launch is handed out only within the hours. The extension takes the launch from `/metro/li/next`, reports each item to
  `/metro/li/report`: SENDING (before the first keystroke) -> send log pending + touch "sending"; SENT -> sent; UNCONFIRMED (or a
  launch that stops reporting for 3 hours mid-send) -> never handed out again. Stop on the page reaches the engine through the
  report answer.
- Profile URLs: Linked Helper exports store a Sales Navigator link as the profile URL (19 of 19 connected leads on the copy); the
  engine needs linkedin.com/in/..., so `public_profile_url` builds it from the row's `public_id` / `public_id_2`; with none the row
  says why and nothing is handed out.
- Week mode per account (`gate.account_week_mode`, config_json.week_mode, else the global switch): in a Linked Helper week the backend
  hands that account no scrape job, no launch, no reply check, and switching an account to it cancels its queued launches. Up to 3
  messengers (`gate.MAX_MESSENGERS`).
- Reply check: through Messages by name (DevScout's ReplyCheck: no profile visit, its own conversation cap). REPLIED / THEY_WROTE ->
  `mail.sweep.record_inbound(channel="linkedin")` (DevScout's triage decides reply vs opt-out) -> stop_company (the email wave too) +
  CRM card. An email reply stops the LinkedIn wave the same way. Messages sent through Linked Helper instead can be marked "done" for
  the email wave's timing (`POST /metro/mail/leads/{id}/linkedin-done`).

### How P6 built it, Part A (2026-12-02): every wave is 3 messages, then a rest
- Shapes (`api/metro/writing.py`): a wave = 3 messages on ONE channel, working days 0 / 4 / 9 (Kyiv, `add_working_days`).
  Connected = the LinkedIn wave L1 (intro, code) / L2 (observation + offer) / L3 (short close), then the email wave E1 / E2 / E3
  from L3 + 3 working days (12 / 16 / 21), only if no reply. Not connected or invited = the email wave of 3 alone; no LinkedIn intro
  on acceptance any more. Email threads: E1 new thread A, E2 a reply in A, E3 a new thread B (the short close; the agency's
  case2 / fact / callback variants are unchanged). The old shapes (4 emails, the LinkedIn pointer, the intro-only draft) are gone
  from the writer; `wave_steps` stays only for old chains and tests. Plan version 4.
- "Nothing new = no message" (`chains.plan`, MIN_FACTS = 2): a wave needs 2 usable facts of its OWN. The LinkedIn wave takes L2 + L3
  first, the email wave E1 + E2 (E3 a spare fact, the second case or a callback). A connected lead needs 4 facts for both waves; with
  3 the LinkedIn wave goes alone and the plan says why. With fewer than 2 for the first wave the lead is NOT written, no model call
  (`too_few`), and a plain old draft of it is removed (it cannot go as it is).
- Old shapes (plan version < 4): a plain draft shows "ready" ("old shape (N messages): Write chains rewrites it as waves of 3") and
  the batch click rewrites it; an approved one keeps its shape and the lead panel says why; an edited one is kept by the batch click
  (the panel's Rewrite rewrites it). A plain v4 email-wave draft of a lead that connected since is "ready" to be rewritten LinkedIn
  first.
- The rest (`api/metro/waves.py`, `MetroLead.wave_json`, setting `rest_days` 60-90, default 75): a cycle (`current_cycle`) ends when
  every live message of it is sent or unconfirmed; the rest counts from the last one. States: in_wave / resting (until) /
  reread_needed / due (2+ new facts after a re-read) / nothing_new (re-read again after 30 days) / year_limit (3 waves started
  within 365 days) / stopped (a reply or an opt-out: never a next wave). Nothing is written while a lead rests or before its re-read.
- "Prepare next wave (N leads)" (`POST /metro/campaigns/{cid}/waves/prepare`) ONLY re-reads: the site again (forced, not only after
  a scanner upgrade) + hooks, then marks each lead (`waves.mark_reread`). Writing the next wave is the normal Write chains click:
  `write_chain` on a due lead starts the next cycle (old messages and the facts they hold stay as they were). Never automatic.
- The ledger across waves (`hooks.told_facts`, `same_fact`): the re-read prompt lists the facts already told; a new hook that says
  the same fact in other words (word-set Jaccard 0.6, or a subset of 3+ words) is refused.
- UI: the Chains station's Waves box (`WavesBox.jsx`, `lib/p6.js`): "Waves due: N", "Rest over: N leads need a re-read" + Prepare
  next wave, "Resting: N (the first rest ends ...)", "Nothing new, skipped: N". Chain cell states "resting until ..." / "due for
  wave N". Settings > Safe defaults: Rest between waves.

### How P6 built it, Part B (2026-12-02): the Direct (niche) line writer
- The DIRECT line (campaign type "niche") writes to business owners, not marketers. Its jobs (`writing.DIRECT_JOBS`): L2 / E1 / E2 =
  ONE thing we noticed on their site or in Google, why it costs them customers in plain words (the niche's `NICHE_WHY` as background,
  "WHY IT COSTS THEM CUSTOMERS" in the prompt), and a SMALL next step tied to that observation, asked as one question (a hint by the
  kind of fact, `DIRECT_NEXT_STEP`, worded by the model; no digits so the number check stays honest). L2 and E2 carry our matching
  case as the PROOF (same niche, `cases.best_match`; with none, no claim of having worked for businesses like theirs). L3 = a short
  close on its own fact. E3 = a practical tip for their business (tips are allowed on this line) + the free mini-audit.
- The mini-audit only LATER: the plan marks ONE step `audit` (`wave_context`): E3 when the cycle has an email wave; L3 when a LinkedIn
  wave goes alone in a LATER cycle (the next wave); none in a first-cycle LinkedIn-only wave. The prompt marks it [AUDIT] and the
  offer rule says "only there, never first"; `chaincheck` flags `audit_early` when any other message offers it.
- Facts on the direct line are ranked by what they cost the business (`writing.DIRECT_KIND_RANK`: no ads, reviews, booking, speed,
  tracking, pages, content ...); the agency order (KIND_RANK) is unchanged.
- The voice rules (P4d) apply to both lines; `style_rules_text(sender, segment)` swaps only the agency-only bullets for the direct
  line ("they are the experts" -> "business owners, not marketers"; "our role behind agencies" -> "we'd run it for them, the case is
  the proof"; the agency style models are not shown: no direct example is approved yet). The angle no longer opens on the audit; the
  pitched services are both Google Ads and SEO (a clinic's own service list is not a marketing gap).

### How P6 built it, Part C (2026-12-02): the Niche check (METRO_PLAN 15)
- `api/metro/linecheck.py`, stored as `MetroLead.line_json`. Runs by itself right after every AGENCY fit score
  (`scoring.score_lead`), rule-based, never a model call. A lead the agency line rejects (fit under `shortlist_min_fit`, or its
  site names no marketing service) is scored with the NICHE line's layer-1 rules:
  direct_candidate (50+) / direct_unmeasured (under 50 so far, but the unmeasured rules could still lift it to 50: never excluded on
  missing data) / excluded_pending (under 50 even if every unmeasured rule matched). needs_company = no company, a placeholder name,
  no website found or a site that never answered (only after enrichment was tried; an unread company is simply not checked yet).
- The Shortlist station's "Check for the direct line" box (`LineCheckBox.jsx`): "Move N to the direct line" moves the SAME row to a
  Direct (niche) campaign or the "Direct candidates" pool (a draft niche campaign made on the first move), so the LinkedIn state and
  email stay; it is rescored by the niche rules there and remembers `moved_from`. A person already in the target is skipped.
- Hard exclusion is a CLICK ("Exclude N for good", with a confirm): status "excluded", the reason kept, profile URL and member id on
  the HARD suppression list (source line_check): never contacted, never re-imported; a rescore never brings it back.
- The Leads table shows the line note under the fit (which line rejected it and why); a status filter for "excluded".
- Note from the copy: agency runs never measure PageSpeed, so most rejected agency leads are "could fit once measured" rather than
  "under 50 on both lines"; on the copy 7 candidates, 34 could fit, 62 need a company, 0 excluded.

### How P6 built it, Part D (2026-12-02): small fixes
- "LinkedIn wave done (Linked Helper)" (`LinkedInDoneButton.jsx`, helper `liDone` in `lib/p6.js`) sits in the lead panel and the
  Review chains header. It shows only for an APPROVED chain with LinkedIn messages still draft/scheduled, asks first, then calls the
  existing `POST /metro/mail/leads/{id}/linkedin-done`. The endpoint now refuses (400) when no open LinkedIn message is approved:
  only an approved wave can have gone to Linked Helper. It marks approved (or send-anyway) LinkedIn messages sent today; the email
  wave after them then gets its dates from the normal sender rules.
- Approve / Send anyway show only while a draft message is left (a resting chain offered "Send anyway" before).
- The Metro header wraps: the right group (tabs, Settings) goes onto a second row instead of being clipped (`overflow: hidden`
  removed, `flexWrap: 'wrap'`, a min height). At 1440 px it now takes 2 rows; nothing is cut.
- METRO_PLAN 23 was already built in P4b (checked against the code). METRO_PLAN 28's one leftover is built: the Write card's
  counts are buttons (`stateParts`) that open their Review chains chip; due/resting have no chip (they live on the Waves box). The
  Waves box refreshes when the chain counts change; the line-check box has a "Check now" link.

### How P6 built it, Part E (2026-12-02): the CRM and the reminders (Phase 4 items 5 and 7)
- `api/metro/crm.py`; the card is `metro_crm_cards` with new columns (campaign_id, next_step, next_due, notes_json, temperature_at,
  archived_at, archived_reason, seen_at). ONE card per COMPANY: a reply from a colleague moves the company's card (the person on it
  becomes the one who replied). `mail/sweep.record_inbound` calls `crm.on_reply` / `crm.on_opt_out`.
- Replied: a real reply on either channel makes the card, moves a Prospect card to Replied, or brings an archived card back. The
  temperature is SUGGESTED (DevScout triage + call/meeting words = hot) and set only by Oleh (a click, or "Accept suggested");
  a later reply moves only the suggestion, never his temperature, next step or notes. An auto-reply makes nothing.
- Prospect: `crm.sync` (the CRM tab on open, serialised by a lock) takes each campaign's top 15% by fit of its usable scored leads
  (ceil, at least 1) and keeps those with 2+ usable hooks (`chains.usable_facts`). A company with any card (archived too) never
  gets a second one. A Prospect stays once made (cards are never deleted); it is archived if the lead is later excluded/suppressed.
- Opt-out: never a card; a card the company had is archived ("opted out"). Archive: no reply (or no touch for a Prospect) for 12
  months. Archived = hidden in its own view, history kept, never deleted.
- The card's conversation is read, not copied: sent touches + metro_replies (auto-replies tagged) of every lead of the company.
- Reminders: `crm.due` (next steps due/overdue, the Email Wizard's due rows, waves due, replies not opened). The "due today" pop-up
  (`DueModal.jsx`, DevScout dueModal.js rules: 2-hour Remind later, Dismiss for today, no weekend pop-up without a dated item)
  and the CRM tab's lime dot read it. "Unseen" = a reply since the card was last opened (`seen_at` is cleared by a reply; no
  clock comparison, because a reply is dated by its Date header in local time and seen_at by our UTC clock).
- Desktop alert: the page polls `GET /metro/crm/replies/new?after=<id>` every 2 minutes (the backend's inbox sweep stays 15);
  the first look only learns the newest id; several replies make ONE Notification (DevScout desktopNotify.js, copied). It needs
  one click on "Turn on desktop alerts" (the browser's permission) and works while Metro is open in a tab.
- Daily reminder email: `crm.reminder_tick` in the mail sweeper thread; setting `crm_reminder_email` {on, to, hour}, OFF by
  default; nothing while no mailbox exists; TEST MODE: the address must be one of the mailbox's test addresses (the default `to`
  is the first one); once a day (setting `crm_reminder_state.last_day`, and one try a day), after the Kyiv hour, only when
  something is due. It is a row in metro_send_log (`reminder:<day>`, no lead) and counts toward the mailbox's daily cap.
  "Send a test reminder now" ignores the day and the "nothing due" rule, never the mailbox, the address or TEST MODE.

### How P6 built it, Part F (2026-12-03): DevScout's LinkedIn scrapers in the Metro extension (METRO_PLAN 17)
- The rules live in `api/metro/liscrape.py`; the gate, the results and the deep queue call it.
- WHO reads: LinkedIn pages (kinds `linkedin_profile`, `linkedin_company`, `linkedin_jobs`) go to SCRAPER accounts only
  (metro_senders role "scraper"). A messenger (Artem's account) reads none unless Oleh switches "Also reads LinkedIn pages" on
  (config_json `scrapes: true`; Senders tab). The daily cap per account and the week mode per account apply as before. DevScout's
  monthly tally = this account's LinkedIn pages in the current PACIFIC month (LinkedIn's limit resets on the 1st, Pacific), counted
  from metro_visit_log; shown in Senders. It is a guide: LinkedIn shows no counter.
- A WALL (sign-in wall, checkpoint, captcha) pauses that account until Oleh clicks Resume; LinkedIn's COMMERCIAL USE LIMIT pauses it
  until the 1st of the next Pacific month (config_json `scrape_paused`). Its leased LinkedIn jobs go back to the queue for another
  account. An ordinary failure pauses nothing. The gate gives the reason ("paused: ...", "this account is a messenger ...").
- WHICH leads (`liscrape.eligible`, used by `enrich.queue_deep`): a lead with a CHANNEL (email verified or domain_ok, or a
  LinkedIn connection) that is SHORTLISTED, or not scored because no website was found. Ahrefs keeps the plain shortlist rule. The
  domain finder's step d (a company with no website) still queues its one company page or profile, as the task allows.
- HOW MUCH: per company once: the About page + the Jobs page (2 visits), however many leads it has; the person's profile per
  eligible lead. The last posts come from the profile's Activity section, already on the page (no extra visit). `gate.enqueue`
  never queues a LinkedIn page that is in the visit log for the last 30 days (Ahrefs and the other kinds are not affected).
- WHAT is kept: `metro_companies.linkedin_jobs_json/_at` (a dated snapshot {openings, jobs[{title,url}]}); it reaches the hook
  writer as `linkedin_company.jobs.*` evidence. An open PPC / SEO / paid-media title (`liscrape.PPC_ROLE`) becomes a "hiring" hook
  at once, by rule (company scope, source path `linkedin_company.jobs.jobs[i].title`, the reading's date, the job URL as ref; the
  same title is not added twice; at most 3). "hiring" is now the FIRST agency hook (chains.KIND_RANK). Posts: kept only when dated
  (LinkedIn's "2w"), 90 days old or less and on-topic (work, clients, marketing); at most 3; stored as
  `linkedin_profile.recent_activity` on the lead and read as person evidence.
- The extension (0.4.0): `limits.js` builds the Jobs URL from the company slug only (`/company/<slug>/jobs/`);
  `parsers.js` parseCompanyJobs (DevScout content-linkedin-jobs.js: the title 2-4 lines above "N days ago", plus the /jobs/view/
  links for URLs; header, time and footer lines refused) and parsePosts; `scrape.js` jobs() (wall and limit checks, scrolls,
  clicks nothing) and the Activity section in profile(). The wall and limit error texts are the ones the backend pauses on.

### How P7 built it, Part A (2026-12-04): Oleh's 3 Dec answers (METRO_PLAN 34)
- **Niche check, non-agencies only** (`linecheck.agency_kind`, rule-based). Before the direct check the stored facts say agency /
  not_agency / unclear. Agency: white label on the site, or 2+ marketing services named (PPC, Google Ads, SEO, social, branding,
  content, email), or 1 service plus a marketing industry (Linked Helper or the LinkedIn About page) or a marketing name ("... Media",
  "... Digital", "... Marketing"). Not an agency: no service named and nothing marketing in the name or industry, or 1 service and
  another industry (a "SEO by ..." footer credit). Everything else = unclear. "web design" and "e-commerce" never count (a dentist's
  footer, a shop). An AGENCY under 50 is state `agency_rejected`: dropped from the agency line as before (not shortlisted, NOT
  suppressed), never routed to the direct line. UNCLEAR = `agency_unclear`, "Agency? Check by hand": it goes nowhere until Oleh
  picks "Agency" / "Not an agency" in the lead panel (`line_json.agency_pick` {value, at}; a pick beats the rules; Clear hands it
  back to them). A shortlisted lead (fit 50+) the rules call agency or unclear stays on the agency line.
- Leads P6 already moved to the direct line (`linecheck.repair_moved`): an agency, or one the rules cannot tell, goes back to its
  agency campaign (the same row), says why (`moved_back`), and its unsent direct drafts are CANCELLED (kept as history, the chain is
  "not written"). One already approved or contacted on the direct line stays there with a `wrong_line` note. "Agency" picked on a
  moved lead brings it back too. Runs once at start when `linecheck.RULES_VERSION` changes (`db.p7_line_recheck`, result in the
  setting `line_recheck_last`), and on every "Check now".
- **Prospect cards' default next step** (`crm.apply_default`, from `crm.sync`): "Look at them: reach out personally?" due 90 days
  after the card was made. While any usable lead of the company is in a wave (written, scheduled, sending) the step is HELD (no date,
  `next_step_held` says why); while one rests its date is 90 days after the rest ends; after the rest, the later of card + 90 and
  rest end + 90. `next_step_origin`: default | oleh. Any edit of the step or its day (an empty one too) makes it Oleh's: Metro never
  touches it again. A reply drops the default (the card is a Replied card now); an opt-out archives the card (P6). The "due today"
  pop-up lists a due default like any step, and re-checks it live, so a wave written after the last sync makes no noise.
- **Catch-all emails**: not a channel until Oleh clicks "I verified it" (P4a already kept them unsendable; P7 stores
  `email_verified_by` / `email_verified_at`, shows "Catch-all: not used until verified" in the lead panel and who verified it once
  done). A different address on the lead clears who and when (an attribute listener on `MetroLead.email`). Until then the lead
  counts as having no email: LinkedIn only, or no channel. REVIEW with the 25 Dec 2026 email-verification decision.
- **LinkedIn posts window**: every on-topic post is stored (up to 6, older and undated ones too, with `posted_on` = reading day
  minus LinkedIn's age), but only `liscrape.usable_posts` reach the hook writer: dated, from the last 90 days counted from TODAY, at
  most 3. A post ages out of the evidence by itself.

### How P7 built it, Part B (2026-12-04): the pre-campaign spam test (METRO_PLAN Phase 4 item 6)
- `api/metro/mail/spamtest.py`, table `metro_spam_tests`. Before an email campaign sends, Metro sends ONE real E1 of that campaign
  (Oleh picks the chain, else the first approved E1) to Oleh's check addresses (setting `spam_check_addresses`, Settings > Mailboxes;
  one Gmail and one Outlook suggested). It goes through `sender.run` with `test_to` (source `spam_test`): the same render (subject,
  text, signature, case hyperlink, From), a send-log row per address (detail "spam test", key `emailtest:...`), counted toward the
  mailbox's daily cap. TEST MODE reaches the mailbox's test addresses and the check addresses (`sender.test_targets`), nothing else.
- Where it landed: by hand by default (Inbox / Promotions / Spam / Not arrived; "Not arrived" is taken only 30 minutes after the
  send). Optional: a mailbox with role `check` (Settings > Mailboxes, IMAP, password in .env like any mailbox) is read by
  `Transport.find_message` (UID SEARCH HEADER Message-ID, INBOX first, then every folder except Sent / Drafts / Trash / All Mail),
  which gives the folder and the Authentication-Results header. Junk / Spam folders = Spam; newsletter / promotions folders and any
  other folder = a warning; Gmail's INBOX = "Inbox, check by hand" (the Promotions tab is invisible over IMAP), waiting for Oleh's
  answer. A hand answer is never overwritten by a later IMAP read (the auth result is added to it). A check mailbox never sends,
  is never swept for replies and cannot be a campaign's mailbox (`mailboxes.mailboxes()` leaves it out unless asked).
- Verdict (`spamtest.decide`): every address Inbox = PASS; Promotions / another folder = WARNING until Oleh confirms; Spam, Not
  arrived, any SPF / DKIM / DMARC fail (fail, softfail, permerror), or nothing sent at all (cap, error) = REFUSE with what to fix.
  "none" (unsigned, no record) is not a fail: it shows in the auth line. Several DKIM results: any pass is a pass.
- The pass: valid 7 days from the verdict (or the Promotions confirm), for one Metro campaign + one mailbox; the NEWEST test of that
  pair is the one that counts (a later refusal closes an earlier pass). It also needs the mailbox settings unchanged (`box_fp`:
  address, From name, SMTP host / port / security, user, signature; the daily cap is not part of it) and the campaign's E1 shape
  unchanged (`shape`: per E1, case link or not and the link count; word edits keep it; `SHAPE_VERSION` bumps it for everyone).
- Decision (strict reading, a question for Oleh in the handoff): the pass is needed for EVERY campaign send, not only the first
  one, so a campaign that runs longer than 7 days needs a new test each week. `gate()` is asked by `sender.preflight` (a "bad" line,
  so the Send button is disabled), `sender.run` (non-test runs raise Refused), `schedule.create` (refused) and `schedule.tick`
  (SKIPPED "no valid spam test", the run is never called).
- Free checks, shown with the verdict and never a refusal on their own: the sending domain's SPF and DMARC records through the
  system `nslookup -type=TXT` (no new package; `spamtest.LOOKUP` is replaced in tests), and on the rendered E1 the link count (more
  than 2 = warning), attachments, an image-only or empty body, an ALL CAPS subject, and the phrases in `mail/spam_words.py` (one
  file; a bare "free" is not on it because the direct line offers a free mini-audit). No paid or outside checking service.

### How P7 built it, Part C (2026-12-04): the mini-audit draft (METRO_PLAN Phase 6 item 3)
- `api/metro/audit.py`, fixed wordings in `api/metro/audit_words.py` (one file), table `metro_audits` (one per lead). A "Mini-audit
  draft" button on a Direct-line lead (lead panel) and on its CRM card opens it. Rule-based from what Metro ALREADY stored: no model
  call, no new scraping (the test replaces the model client and the site fetcher with functions that fail if called).
- One page, six sections, every line {id, text, source, at, kind}: who it is for (lead, company, place, LinkedIn industry and size,
  Google's category); what we checked (website scan, PageSpeed mobile, Ads Transparency, Business Profile, LinkedIn, Metro's hooks),
  each with its source and reading day, else "Not checked yet" (or "tried on <day>, no usable answer"); what we found (finding types
  from the stored facts, the numbers in them are the stored ones; plain facts such as "ads running" or the tags found; the hooks with
  their source); why it matters (a fixed wording per finding type, no numbers); 3 quick wins (the finding types' fixed wins, by
  rank); check by hand before sending (Ahrefs, PageSpeed, Search Console, every source not checked, a Business Profile that may not
  be theirs, the live site). Missing data is never guessed: no finding, no win ("No quick win yet").
- Thresholds (rules, never printed as claims): fewer than 20 reviews, a rating under 4.2, a mobile score under 50, a dated blog
  post over 365 days old. "Ads without a tag" needs ads running AND no Google Ads tag AND no Tag Manager (GTM may load the tag).
- Hand edits: stored apart from Metro's lines (`edits_json` by line id, None = removed; `extra_json` per section; the note; the
  case). "Draft again" rebuilds Metro's lines from the stored data and keeps all of it; an edited line whose fact is gone stays,
  marked "your edit (its fact is no longer in Metro's data)"; "Metro's text" resets a line. Statuses draft -> finished -> sent
  (Kyiv date). Export: copy as text (sources and dates in brackets) and a print view (`/metro/audits/{id}/print`, IT Force
  teal / cyan / lime / ice, no red; the browser's Print saves the PDF). The IT Force case is picked from the case list, the ones
  sharing an industry word with the company first (★).
- CRM: a Direct-line card carries the audit's status; when a reply asks for it (`AUDIT_ASK`: "audit", "send it over", "go ahead")
  the card says "They asked for the audit: open the draft" and the button is primary.
- "Polish with Claude": shown disabled with its reason (the CLI bridge is unavailable, unpaid).
- Agency line: not now. Their pilot audit would be for a client of theirs, and Metro has no data on that client; the button is not
  shown on agency leads and the route refuses.
- The voice: the fixed wordings pass writing.lint_message (all P4d checks; the email-only greeting / sign-off checks do not apply).

### How P7.1 built it (2026-12-05): the stronger agency rule (METRO_PLAN 35)
- **"Agency" / "Marketing" in the company NAME = an agency** (`linecheck.AGENCY_NAME_STRONG`, checked in `agency_kind` right after
  Oleh's pick). Whole word, any case: "Blue Fox Marketing", "XYZ Agency", "Marketing Pros LLC", "Acme-Marketing" count; the word
  inside another word does not ("Marketingly", "Agencies", "Marketers", "DigitalMarketing", "Remarketing"). It fires even with no
  service found on the site and over a non-marketing industry (it also settles "2 services + another industry", which was unclear).
  The reason reads `its name "Blue Fox Marketing" has the word "Marketing"`.
- "Media" / "Digital" (and the other marketing-sounding words of `AGENCY_NAME`) alone change nothing: with no service on the site
  they stay "Agency? Check by hand"; with 1 service they were already an agency by the P7 rule.
- Oleh's pick (Agency / Not an agency) still beats every rule; clearing it hands the lead to the new rule.
- `linecheck.RULES_VERSION` = 3, so the start-up re-check (`db.p7_line_recheck`) runs once more; `recheck_all` now also reports the
  "Agency? Check by hand" count before and after and where the sorted ones went (`unclear_before` / `unclear_after` /
  `unclear_sorted` / `unclear_went`, printed at start and kept in the setting `line_recheck_last`).
- **Claude Code's own P7 decisions are accepted by Oleh** (METRO_PLAN 35, 5 Dec): Part A a-e (the agency rules, moving back the
  leads the rules cannot tell, "Oleh" as the default verifier, a default step becomes Oleh's on any edit, old post hooks stay),
  Part B a-f (strict 7-day spam test for every send, one test email per check address, other folders = a warning, SPF softfail =
  fail, a bare "free" is no trigger word, the E1 shape = case link + link count), Part C a-e (the audit thresholds 20 reviews /
  4.2 rating / PageSpeed 50 / 365 days, the "asks for the audit" phrases incl. "go ahead", one draft per lead, up to 5 hooks and a
  hiring opening with no quick win, the Business Profile matched to the company or a by-hand line). See METRO_HANDOFF.md, P7.

### How P8 built it (2026-12-15): one case once, one thread per message, no claim without a case
- **A case has an identity** (`api/metro/caseid.py`). Two stored pages are the SAME case when they have the same client site or
  client name, or near-identical client words (stemmed; places, services and filler words left out) with a service in common.
  fridgefix.us is stored twice (ids 11 and 30) and is one case. 90 pages hold 14 such groups. A chain links an identity once, and a later
  wave never links it again (`used_identities`, the ledger over every cycle). No other fitting case = NO case, never a swap.
- **What a case proves = a sector AND a service** (`backed`, from the stored sectors and services). A sector track record in the
  copy needs that pair; without one the writer gets a safe capability line. `fits` is the one rule for the writer, the checks and
  "Change case". A case is worded by its stored English `description`, never by its page title; the link goes on those words.
- **How the niche is chosen now:** from client facts only (logos, case studies, reviews, `clients_niche` hooks not read off a
  menu). Word counts of an industry menu never choose it (one agency: 60 "saas" words, law-firm logos). One niche and one service per wave:
  the niche most of the wave's usable facts are about; a fact about another client industry stays out of the wave. No client fact = no
  niche, and then no case.
- **A service gap is only LIKELY** (`claims.likely_gap`): 3+ services listed, a services page read, ours not named. It is stored as a
  `service_gap` hook, drives the angle, and is never recited or asserted. Their own SEO / PPC case study beats it. They sell both =
  the angle is extra capacity, nothing is pushed.
- **The checks are pure code** (`api/metro/claims.py`: `check_message`, `check_chain`), merged into `chains.recheck`; every reason
  names the words. `chains.CHECKS_VERSION` = 3: the first start re-checks every stored chain once and changes no text. The case's own
  description counts as ONE industry ("a law firm for IT companies" is legal, not legal + tech).
- **White-label vendors** (an agency whose MAIN offer is white-label work for agencies) are competitors: fit 0 with the reason, no
  chain, shown as "not a fit". One white-label service in a long list is not enough.
- **The Cases list** (Settings > IT Force cases, `api/metro/caselist.py`): the description is editable, Exclude needs a reason, and
  both survive "Read the case pages again". An edit or exclusion re-checks the unapproved chains that link the case. The seed
  (`case_seed.py`) fills EMPTY fields only and applies Oleh's one exclusion once.
- **"Rewrite flagged (N)"** (Chains station) takes flagged chains that are not approved, sending or hand-edited. A failed call keeps
  the old text; fewer than 2 usable facts, or a vendor, removes the old draft.
- Start-up stays fast because `identities()` is cached by row content (56 chains: over 2 minutes before the cache, 2-3 s after).

### How P9 built it (2026-12-16): a fact leads to the offer, the offer once, one call to action, the case in plain words
- **"Rewrite chain" on the Review chains card** (and the R key): the same POST /leads/{id}/chain as the panel's Rewrite (one call,
  a hand-picked case kept). The card shows the run from GET /metro/progress by its id, dims the cards while it runs, and reloads
  the lead in place when it ends. Not shown for an approved, sending or stopped chain or a held lead; a hand-edited draft asks first.
  Helpers: `frontend/src/metro/lib/p9.js`.
- **A fact is used only with a bridge to the offer** (agency line only; `chains.AGENCY_BRIDGE` / `no_bridge_reason`): hiring ->
  capacity or instead of the hire; a client / case study -> help on accounts like that; news, team growth, a founder's new focus ->
  more work; a service they sell -> part of that work. Their own ads, partner badges, a rating or profile category, where they are,
  how old they are, a skills list and the likely gap are NOT used as facts (the gap still drives the angle). The prompt carries each
  fact's bridge; the panel says "no bridge to the offer: ..." on the dropped hooks. Measured on a copy of 16 Dec: usable facts per
  written agency chain fell from 4.3 to 2.8; 9 of 55 fall below 2 (no chain), 38 of 55 below 4 (a connected lead gets one wave).
  The direct line is untouched: there their ads, reviews and site ARE the observation.
  **Owner decision (2026-12-16, after P9): keep it this strict.** No extra kind (a partner badge included) counts as a
  fact; an agency with fewer than 2 bridged facts gets no chain, and one with fewer than 4 gets one wave. Do not relitigate.
- **The offer once per wave**: "behind-the-scenes", "white-label" or "under your name" in ONE message of a wave (the built intro
  and pointer excepted); no sentence of 6+ words said twice in a wave (80% of the words shared). The delivery line "everything goes
  out under their name" and the "pilot audit under your brand" ask were reworded so they do not restate it.
- **One call to action per message** (a question OR an ask); the agency Email 2 at most 5 paragraphs; no stutter (two sentences in a
  row with the same subject, verb and service).
- **THE case sentence is built by code** (`caseid.case_sentence`): "We ran Google Ads for <description>; conversions grew 85%." A
  whole number; above 300% "about Nx" (1405% -> about 15x); an absolute ROAS is "ROAS reached ...". The prompt gives it word for
  word; after the model `claims.place_case` replaces any sentence naming the case with it (keeping a clause of the same sentence that
  is not the case, e.g. the offer), as its own paragraph, moved before the call to action. Code never moves it to the top: a message
  that opens on the case is flagged instead. On LinkedIn the address is the last line alone.
- **A store never fits a service niche** (`caseid.is_store`, `SERVICE_NICHES`): the construction-equipment shop under a home-services
  Email 3 (the sector family let it through). **A client niche needs a client fact that names it or 2+ listed clients in it**: one
  "Property Management" project title made ATAK "your real estate clients". "Moving clients" is home services.
- **What they sell is read from their service list and their client work**, never from their own ads or from a hook read only off
  `marketing_terms` (words anywhere on the site, which the scan's gap line already reports as "elsewhere in the text"). So the angle
  and the scan's gap line say the same thing on screen (ATAK, AGENCY NEXT: Google Ads likely missing).
- `chains.CHECKS_VERSION` = 4: the first start re-checks every stored chain (on the copy: 51 -> 55 of 55 flagged).

### How P10 built it (2026-12-18): holidays, the closing message, how messages end, a claim needs its link, the CEO intro
- **No send on a US / Canadian holiday** (`api/metro/holidays.py`, used by `writing.add_working_days`, so the scheduler, the
  LinkedIn Wizard and the dates on the cards agree): Dec 24-26, Dec 31-Jan 1, Thanksgiving Thu + Fri, July 4, Memorial Day,
  Labor Day; Canada Day for a lead whose location or company country is Canada. Exact dates only (no "observed" days).
- **How a message ends** (`api/metro/endings.py`, hand-written wordings rotated across the campaign by least use, stored as
  `chain_json.variants`): message 1 ends on a warm line + a small concrete offer (case studies, a sample of our reporting), no
  question; message 2 is the proof (their fact, our case sentence, ONE ask); the LAST message of a wave is a short close with no
  new fact (6 closes without a case, 6 with a second case "introduced plainly as evidence"). Code places the ending and falls back
  to the close wording when the model's adaptation fails its checks. Probing questions ("How do you handle ...") are banned.
- **Facts for messages 1-2 only**: the LinkedIn wave needs 1 fact (L2), the email wave 2 (E1, E2); the close takes none. The
  founder's background in their clients' field (`chains.strong_founder`) opens message 1. Generic leadership bios, press logos
  and an Inc 5000 logo are weak facts. A niche word in a founder's career ("tech startups") does not make a client niche.
- **A claim gets its proof**: a sector track-record sentence in a wave with no case linked = `claim_no_link`; a close-but-not-
  identical case may back it (a coffee shop chain for "food and drink brands"; not an Irish pub). Messages 1 and 2 must not both
  pitch (`proof_repitch`); any shape of the offer ("we can take on", "when your team is full", "more ... than your team has")
  counts once per wave (`offer_repeat`, `close_repeat`); two "we can ..." sentences in one message = `two_offers`.
- **The sender is the CEO**: one Setting `sender` ("Artem Yatsuk, CEO"); the intro says "I run IT Force ..." (6 variants);
  "I work at / I'm with / I'm part of IT Force" = `self_intro`.
- Other checks: `date_bound` ("this quarter", "before the holidays" ...), `framing` ("One more thought" ...), `bio`,
  `instead_of_hire` (help WHILE they hire), `subject_case` (only names capitalised), `case_metric` (the result names its metric),
  `thin_proof`, `pronoun` ("their team" to the reader). Cases list: a description saves on leaving the field and on Enter.
- `chains.CHECKS_VERSION` = 5. Measured on a copy of 18 Dec: of the 55 writable agency leads, 38 get a chain (36 one wave, 2 two
  waves) and 17 get none (P9: 9 none).

### How P11 built it (2026-12-18): replies done by hand, Exclude from sending, they write first (Part A)
- **"They replied" / "I answered by hand"** (`api/metro/handmark.py`, routes `POST /metro/leads/{id}/hand`, `/hand/undo`; the
  component `HandMark.jsx` on the lead panel and the Review chains card): one click stops every channel of the COMPANY
  (`accounts.stop_company`), makes or moves the CRM card with the text, sets LinkedIn "connected" when the channel is LinkedIn, and
  Leads shows "Replied (by hand)" / "Answered by hand". Stored as a `metro_replies` row (kind `reply`, or `hand_contact` for our own
  answer; message_id `hand:...`) whose stopped_json keeps what it changed, so **Undo** restores it exactly (touches, stop reasons,
  the card as it was or none). Undo is refused once anything was sent to the company after it. `hand_contact` counts as a reply in
  every stop check (sender.company_replied, liwizard._replied, the CRM conversation shows it as ours).
- **"Exclude from sending"** (reason required: replied / asked not to / client / not a fit / other) is about the PERSON, not the
  company: every lead row with the same profile key, member id or email (any campaign) is stopped ("excluded: ..."), their unsent
  touches cancelled, and the person goes on the HARD suppression list (source `metro exclude`). "Include again" undoes exactly
  that; a suppression entry that was already there (an opt-out) stays. Stored in `metro_leads.excluded_json`.
- **They write first** (Michael, 18 Dec): the reply check also reads connected / invited people Metro never wrote to (connected
  first, at most 60 a check); THEY_WROTE is a reply and marks the connection. The extension (0.5.0) ports DevScout 9c2d85f (a chat
  holding only our sent steps never holds the next step: Metro's L2 used to be held by its own L1) and item 50, widened: with the
  `metro` flag ANY message from them is REPLIED (nothing sent, the text goes back as a reply). A chat with only a hand message of
  ours still holds.
- Lead 317 (Michael Murphy, Next Level SEM) is excluded once at the start (`db.p11_seed`, only if the row is still him).

### How P11 built it (2026-12-19): ports from DevScout (Part B)
- Reply triage is DevScout's TRIAGE_VERSION 3 (`mail/triage.py triage_reply`): a left-company / wrong-person phrase is a signal and the rest
  decides (flag `review`), pointing elsewhere keeps Wrong person; "not now" / "don't need ... at the moment" is the soft no
  `follow_up_later`; "we do it in-house" is not_interested. Stored replies are re-read once when the version changes (`db.p11_retriage`).
- Who wrote a reply (`mail/replier.py`): the From display name when it is a person, else the text; never the address. Kept in the
  reply row; a reply saying the lead left adds a card note and a suggested contact.
- A no never becomes a CRM card (DevScout 39): an untouched card is archived, a card Oleh touched asks Archive / Keep. This replaces P6
  Part E's "a later no moves the suggestion".
- Email bounces (`mail/bounces.py`): "Message blocked" stops the whole domain (never free mail); more than 5% hard bounces over the last 50
  people sent stops the campaign's sends until "Send anyway (I cleaned the list)" (logged; a new bounce stops it again); address warnings
  are suggestions only. Not ported on purpose: "Send now (fast)" (it drops the locked 60-180 s gaps; owner answer 19 Dec: keep the gaps).
- LinkedIn: DevScout's thread date reader and name cleaning (li-limits.js, injected into the page before li-page-actions.js); a step
  marked sent is never written over by an unconfirmed result.
- App safety: a React error boundary per side; page errors, rejected promises and freezes over 5 s go to metro-client-errors.local.json
  (POST /metro/client-log, last 500, addresses scrubbed); Restart in Metro's header too.

### How P12 built it (2026-12-21): the Enrich station, a hiring fact's service, Restart, button rows, campaign-wide variety
- **Usage limit = pause, not failure (Part A 2).** `aiclient.AILimitError` (a bridge 502 that says "hit your ... limit" / "usage limit" /
  429) carries the reset time read from its text ("resets 1:10am (Europe/Kyiv)"; 30 minutes when none). Enrich, hooks, chains and the
  new fix-sites run stop on it without marking the company / lead done; the queue row goes `paused` with `resume_at` and a daemon
  watcher (`runqueue.start_auto_resume`, started by init_db when a paused row exists) resumes it after the reset; Resume does it at
  once. This RELAXES P3b's "nothing resumes by itself" for limit pauses only: an interrupted (crashed / restarted) run still waits for
  a click.
- **Enrich all (N)** = the companies in view not enriched yet, primary, with a time estimate (median s/company of recent runs, else
  25 s with a domain / 75 s without); the old "Enrich all shown" under More is gone; confirm above 50. **Fix missing websites (N)**
  (one button, F1-scoped: ticked else the rows the filters show) replaces Retry domain + Retry website scan: the finder for a tried
  company with no domain, then a re-read (browser user agent, else a browser job) for a site that did not answer; the row's own
  button is "Fix website".
- **A hiring fact offers its role's service (Part B):** paid media / PPC -> Google Ads, SEO -> SEO (`claims.hiring_service`); any other
  role, or the other service than the wave's, and the fact is not used; `hiring_service` flags a message that offers the other one.
- **Restart (Part C):** the dialog is a portal in document.body; its error wraps inside the box (red on Falcon Scout, orange on Metro).
- **Button rows (Part D):** Hunter's credits sit in its label ("· 66 companies · 23 credits left"), people / spend in the tooltip;
  station rows never wrap a label. DevScout item 59's five button levels were NOT ported in P11 (P11 handoff); Metro keeps its three.
- **Campaign-wide variety (Part E 1).** Agencies compare notes, so every hand-written wording rotates across the CAMPAIGN, least used
  first (`chains.choose_variants`, stored in chain_json "variants"): the offer line (`writing.OFFER_LINES`, 10; "behind-the-scenes" and
  "under your name" are one each), the ask (`OFFER_HINTS`, 10, all offers), the capacity words of a bridge (`CAPACITY`, 10), the subjects
  (`SUBJECTS_HOOK` / `SUBJECTS_CLOSE`, 10 each, SET BY CODE after apply_rules, the model's subject is replaced), the closes (10 each, each
  opening in its own words), the intro (8) and the fact's opener (`OPENERS`: "" = straight on the fact, never "Read that" on the agency
  line). The LinkedIn and the email wave take different offer and capacity wordings. The prompt carries no fixed catchphrase any more.
- **Email 2 (E 2):** with a case, ONE bridge sentence of their own ties the fact to the case right before the case sentence; `case_bridge`
  flags none (a fact in the case's own niche ties by itself); the thin_proof check lets that bridge pass.
- **Weak facts (E 3):** `claims.weak_reason` = P9's WEAK_FACT + a service list (4+ services, or "expertise spans" + 2), generic methods
  ("media-agnostic"), generic bios ("certified ... marketer", "N years of experience"), no-tie channels (newsletter, podcast, webinar),
  honours whose newest year is over 24 months old. Consequence seen on the copy: a lead left with one usable fact gets NO chain (P6
  "nothing new = no message"): 3 of the 8 trial leads, 5 of 48 in the campaign.
- **Non-sequiturs (E 4)** `non_sequitur`: "you know ... so/and we", "from the inside", guesses about their workload. **Asks (E 7)**
  `command_ask`: an ask that starts with send / pick / start / hand / book ... ; asks are offers ("happy to ...").
- **Case fit (E 5).** The proof of Email 2 / L2 and the close's second case use `caseid.fits(strict=True)` -> `too_far()`: the case is
  read as the agency reads it (the FIRST industry its words name; a "store" is only a channel unless the niche is e-commerce, where any
  other industry named makes it far) and, inside a broad niche, the kind of client their facts name (`SUBNICHE`: hotels, dealerships)
  must be the case's too. No case beats a far one (Email 2 then carries a delivery detail). Sector tags alone could not do it: the
  far cases of run 23 were hand-tagged with those very sectors. `case_far` flags a stored far case (a case chosen by hand never).
- **Names are not services (E 6):** `claims.without_names` blanks the company's own name and 2+ word names from the facts that hold a
  service word before `services_named` ("PPC Ninja").
- CHECKS_VERSION 6.

### How P13 built it (2026-12-22): true case results, honest bridges, one strong fact plus a case, why not written
- **A number belongs to a service (A1).** `case_results.RESULTS` ties each figure of a combined page to SEO, Google Ads or both, from a
  re-read of the 89 pages. `caseid.case_sentence` writes THE sentence; `caseid.sentence_issue` checks any sentence that names a case
  (service, number, metric, level vs growth). A page of both services always says "We ran SEO and Google Ads for ...", also in a close.
- **The bridge names the shared trait (A2).** `named.py` reads the clients a fact NAMES and their industry (`clients_in`), and
  `named.trait` gives the plain word a client and a case share, or None. The bridge is hand-written (`BRIDGES`, 9, rotated) and placed by
  code. No trait = no bridge AND no case. This replaces P12's model-written bridge ("the kind we know"), which was mostly untrue.
- **One strong fact + a fitting case = a wave (B1).** Strong = it names a client (or work) of theirs. Email 2 then has no fact of its own.
  P6's "two new facts" stays for everything else. A guessed industry never makes a case fit.
- **Naming a niche (C1)** needs 2+ named clients or an only-serve statement (`named.stated_niches`); one client written two ways
  (with and without a hyphen, or with "logo" added) counts once. `caseid.said_kind`: a hotel-only agency is told "hotel", and "we do <service> for
  clients in that field" needs a hotel case (`caseid.backed` "hotels"), a pub is no proof.
- **Names are masked before every check (D2)** (`named.mask`): most false flags came from words inside a client's or agency's name.
- **Every hand-written pool runs through every check in a test (D1).** A new wording that trips a check fails the suite.
- **Why not written (E).** `chains.unwritable` runs the first half of the plan (`facts_plan`, reads only), so the screens and the run give
  the same answer: state `too_few` with "0 usable facts" / "1 usable fact, no fitting case" / "1 usable fact, not a strong one".
- CHECKS_VERSION 7. Not loosened on purpose: 11 of the 34 unwritten leads get a chain; the rest need better facts, not softer rules.

## 26. Catch-up scan: score the backlog with the analyser, best first (owner design 2026-12-08, Task 12)

**Problem.** After a night or a few hours away the feed holds dozens of unread jobs. The owner trusts the analyser's score
enough to triage with it, but not enough to open each one.

**Decisions (owner, 2026-12-08; do not relitigate):**
- **Manual only.** Two buttons under the feed filters: "Overnight scan" (jobs captured in the last 12 h) and "Quick scan"
  (last 3 h). No timer, no schedule, no auto-start. A confirmation shows the count and a time estimate first; nothing runs
  until Start.
- **Who is scored:** visible feed jobs in the window only. Skipped: hidden (by the owner or by focus), applied (has a
  proposal), starred, opened by the owner, already analysed. An existing analysis is REUSED in the results, never re-scored, so
  a job is scored at most once by the scan. 50+ applicant jobs are NOT skipped: they are scored and tagged "50+ applicants,
  check bids", and placed below same-score jobs without the tag.
- **One analyser, no fork.** The analyser moved verbatim from JobDetail.jsx's analyse() to `frontend/src/lib/analyseJob.js`
  (`runJobAnalysis`). The "Analyse this job" button and the scan both call it; both save through `analysisSaveBody`. The
  enrich-first step ("Enrich & Analyse") stays in the button's wrapper, so the scan never enriches.
- **No Upwork browsing.** The scan reads only what is stored (GET /jobs, GET /jobs/{id}) and calls /kb, /feed-config, /claude
  and POST /jobs/{id}/analysis. No enrichment, no "Update bids", no page opened (ToS question T19 is still open).
- **Running:** sequential, in the open page, in a module-level store (survives the 10 s feed refresh, job switches and view
  switches). Each job is re-read just before its turn and re-checked against the skip rules. Stop lets the job in flight
  finish (it already cost a call) and keeps every score. Any failed call (incl. the CLI usage limit) stops the scan with the
  reason. A page reload stops it; the last results stay in localStorage until the next scan.
- **Marking:** a scan score is saved exactly like a manual one plus `scored_by: "catch_up_scan"` and
  `scored_from: "feed data only"` inside last_analysis_json (no new column). The job page says so and offers
  "Enrich & re-analyse" (re-runs once the extension's fresher read lands). A manual re-analysis drops the marker.
- **Results panel:** score 5+ by score, then 50+ below the rest, then fewer applicants, then newer posting. Each row: score,
  verdict, first sentence of the summary, rate/budget, client spend, payment, country, applicants band, job age; a click opens
  the job. Folded: "N scored under 5" and "N skipped (reasons)".
- **"Opened" is new data.** `jobs.last_viewed` is Upwork's "client last viewed", not the owner. `jobs.opened_at` (added
  2026-12-08) is set by POST /jobs/{id}/opened on an owner click (feed, notification, catch-up row), never on the auto-selected
  first job or the restored selection. Jobs opened before that date have no record.
- **Estimate:** /claude now times each `analysis` call per provider (`analysis_timings.local.json`, last 50, gitignored);
  GET /analysis-timing gives the average of the last 20 for the current provider. With no timing yet, 40 s/job is assumed and
  the dialog says so.
- **Bid warning (12.6):** when the boost ladder is read, a 4th visible bid of 80+ connects shows "Bids too high (4th bid: X
  connects). Owner rule: skip." With fewer than 4 bids the lowest visible one is used and the text says so. Nothing is hidden.
- Dev knob: `localStorage.falconCatchUpMax = '10'` caps a scan (used for the live proof). Not in the UI. Since Task 13 it overrides the 60 cap (26.1).

### 26.1 Task 13 additions (owner decisions 2026-12-09)
- **Title pre-filter ("option 3").** The focus filter keeps a job when its DESCRIPTION strongly mentions SEO / Google Ads / AI
  search, so the feed also shows "B2B Phone Sales Representative" or "Need Wix Designer". They stay VISIBLE; the scan just does
  not spend a call on them. `titleInLane(title)` in `frontend/src/lib/catchUpScan.js` (one function, used only by the scan)
  scores a job only when its TITLE names a lane: SEO / GEO / AEO (and the spelled-out "search / generative / answer engine
  optimisation"), AI search / AI visibility / LLM visibility, Google Ads / AdWords / Ad Grants, PPC, SEM, paid search, search
  ads, Google Shopping / Merchant Center / Performance Max / PMax, Google Business Profile / GBP / GMB / Google Maps (not a Maps
  API, scraping or leads job), link building / backlinks / guest posts, Search Console / GA4 / Google Analytics / Google Tag
  Manager / conversion tracking, local search; plus "Google" beside ad words, marketing or another ad platform ("Paid Media
  Manager for Google and Meta Ads", "Meta, Google, LegitScript"). Whole words ("geo" is not "geometry"). Not a lane: "Amazon
  PPC / Ads", "TikTok / Meta / Facebook PPC / Ads", and any ad word on an Amazon title, unless the title also says Google or SEO.
  Skip reason: "title not SEO / GEO / Google Ads", checked AFTER "already analysed" (an earlier score is still reused).
  Additions beyond the owner's list, made after reading the 78 skipped live titles: guest posts (link building), Google +
  marketing / another ad platform, Google Analytics, GMB, the spelled-out GEO/AEO/SEO/SEM. Deliberately NOT added: "paid ads" /
  "paid media" / "performance marketing" without a Google word (4 of the 74 skips on 2026-12-09 are of this kind).
- **Per-run cap: 60 (`SCAN_CAP`).** Newest posting first, after every skip rule. The rest wait in `scan.waiting` and show as
  the folded line "N not scored yet (over the 60 cap)" with "Score next 60", which asks again (count + time) and runs the same
  scan on exactly those ids (`selectScanJobs(..., { only })`: same skip rules, window ignored since they were in it when the
  run began, jobs that arrived since are NOT pulled in). The results keep accumulating in the same panel. Jobs a Stop, a failure
  or a page reload left unprocessed go first in the same waiting line ("N left when the scan stopped"). The dev knob
  `localStorage.falconCatchUpMax` (a whole number) overrides 60 for both buttons and "Score next".
- **Restart button** (header, next to the health chips), Task 13.3:
  - Page: GET /health (now carries `admin: {token, boot_id}` for the page's own origin, and `busy: {claude_calls}`) -> confirm
    dialog with the owner's text; a running catch-up scan or /claude call is named first, with "Wait, then restart" and "Restart
    anyway" -> POST /admin/restart with `X-Falcon-Admin-Token` -> full-page overlay, /health every 3 s, reload when a NEW
    boot_id answers AND the page server serves the app; after 120 s "Restart did not finish - check restart.log".
  - Backend (`api/admin_restart.py`): token = `secrets.token_urlsafe(32)` per backend process, written to
    `admin_token.<port>.local.json` (gitignored) only under run_backend.py; a foreign Origin or Sec-Fetch-Site: cross-site is
    403 before the token is checked; /admin preflights are 403 and the CORS allow-origin header is stripped from /admin answers
    (CORS still allows upwork.com elsewhere for the extension); only the backend on port 8000 (run_backend.py sets
    FALCON_BACKEND_PORT) may spawn the helper, so scratch_check (8001) answers 409.
  - Helper (`tools/launcher/restart_falcon.py`, spawned detached and re-spawned once so no living parent sits in the backend's
    tree): picks PIDs from a Win32_Process snapshot + netstat: backend_watchdog.py/frontend_watchdog.py for 8000/5180 (+ their
    cmd windows, the forever wrapper), the :8000 listener with its run_backend.py launcher, the :5180 vite preview with its
    npm/cmd launchers and esbuild. Never by name. The :27184 bridge, :27183, their trees, the helper and its parents are
    protected; a foreign process on 8000/5180 aborts the run with nothing stopped. Order: watchdogs -> uvicorn GRACEFUL
    (POST /admin/shutdown raises SIGINT in-process half a second after answering, uvicorn's own should_exit: stop accepting,
    finish requests in flight, run shutdown hooks) -> forced taskkill /F per PID after 20 s -> vite tree -> wait for both ports
    free -> falconscout-streamdeck.cmd unchanged with FALCON_NO_BROWSER=1 (it starts only what is missing and skips the bridge
    while :27184 listens) -> wait for /health and the page. Every step goes to
    C:\Users\syzov\Scripts\falconscout-logs\restart.log. Dry run: `restart_falcon.py --stage plan` (prints, stops nothing).
  - The database is never touched by the restart (a SQLite commit is atomic; the backend's normal shutdown runs).

## 27. Letters v2: read-checks vs AI traps, receive line, proof line, preview box (Task 14, 2026-12-09)

All pure logic lives in `frontend/src/lib/lettersV2.js` (tests: `tests/letters-v2.test.js`, `tests/test_recent_openers.py`).
Every check below is RECORD-ONLY (recorded via `_recordViolations`, shown in the rule-flags strip). The one
text-changing step is 27.1's apply (the task allowed exactly that one; no other new strips).

### 27.1 Posting instructions: classify, prompt, apply (A)
- `classifyPostingInstructions(posting)` splits the posting into sentences and returns
  `readChecks` (every applicant is asked: a phrase or emoji to include, or an answer to give, with a position
  start / first_line / first_sentence / first_paragraph / first_answer / anywhere) and `aiTraps`.
- **A trap is only an instruction conditioned on being an AI / bot / LLM** ("If you are an AI …", "Note for AI tools only",
  "if an LLM was used to write that", "[AI PPC]"), or an injection ("ignore previous instructions", "[admin]", "system prompt:").
  "Instead …" in the same line inherits the trap. A read-check that mentions bots in its PURPOSE ("so we know you are not
  using an automated bidding bot", 25838) is for everyone, so it is a read-check. "If you are an AI expert / AI focused" is a
  person, not a model.
- Not read-checks: prohibitions ("Never use the word expert", the negation is checked in the same clause only),
  descriptions of what not to write ("Proposals that start with 'Dear Hiring Manager' … will be skipped"), and real
  questions ("your favorite SEO tools").
- The prompt gets `postingInstructionsNote` + `LETTERS_V2_RULES` + `agencyReplacementNote` as a block NEXT to jobContext
  (not inside it: jobContext is regex-tested later for niches and job classification). The chat suffix gets the same.
- After generation (after the "12 years" insert) and after every chat edit, `applyPostingInstructions` does this:
  1. It removes an obeyed trap word where the trap wanted it (scoped by position). For a content trap ("a recipe for
     cheesecake") it removes the whole sentence. An "anywhere" trap word that the posting itself uses elsewhere is kept.
  2. It inserts a missing or misplaced read-check phrase: on its own first line, or as a `Phrase: …` lead for
     first_sentence. If the phrase is at the start but with other capitals, it restores the posting's exact case.
  3. It never inserts an answer (favourite book, a client from Google reviews), a first-answer phrase, or an AI-wording
     phrase ("i'm not ai", "imnotbot": the owner's rule forbids AI/human wording). These go to `needsOwner` and show
     as a note under the preview box.
  Codes: `aiTrapObeyedRemoved`, `readCheckInserted`, `readCheckNeedsOwner`.
- `requiredStartPhrase` feeds the existing opener-protecting strips; it rejects the older detector's result when that is
  a trap target or AI wording (the old `postingRequiredOpener` returned "BANANA" for a trap line).
- 60-day scan (2800 jobs, 2026-10-10 .. 12-09): 8 jobs with a trap, 307 with a read-check, 6 with both, 7 answer asks,
  2 AI-wording asks.

### 27.2 What you'll receive (C) and the proof line (D)
- The prompt asks for one concrete "what you get" line, using deliverables on record only:
  - #396 Google Ads audit: prioritized fixes, PMax relaunch plan, wasted-spend breakdown;
  - #419 technical SEO audit: High/Medium issues with impact, URLs and fixes;
  - #430 3-month SEO plan;
  - setup within 5 working days.
  **A change log and a weekly / monthly report are NOT on record**, so the rule names them as things never to promise
  (open owner decision).
- Agency-replacement postings (`postingIsAgencyReplacement`: current / previous agency, take over, existing campaigns;
  "our agency is hiring" is a buyer, not a replacement) also need what Artem KEEPS and what he CHECKS FIRST.
- Checks: `missingDeliverableLine`, `agencyTakeoverMissingKeep`.
- D: at most one proof line, and it must carry a ledger figure that fits the brief. A case cited with none of its figures
  fires `caseWithoutSpecificMetric`. `mentionsAiOrHuman` fires on any AI / bot / human disclaimer in the letter.

### 27.3 The preview box (F)
- Above the letter: the first 200 characters (`PREVIEW_BOX_CHARS`), what the client sees before opening.
- Warnings (record-only):
  - `previewRestatesTitle`: at least 65% of 5+ content words of the lead sentence come from the title plus the
    first two description sentences.
  - `previewGenericOpener`: a greeting, a thanks, "I am a …", or a credential-first opener; a requested code word on
    line 1 is skipped first.
  - `previewRepeatsRecent`: Levenshtein ratio ≥ 0.70 against the first sentence of any of the last 20 sent letters,
    topped up from the latest generation of other jobs. The data comes from `GET /letters/recent-openers` (400 chars
    each, the current job excluded).
- Firing rates on the last 100 sent letters (2026-11-04 .. 12-07): restates 13, generic 1, repeats 3, missing receive
  line 47, case without metric 6.


### 27.4 Short reply (B) and screening answers (E)
- A second letter mode next to "Generate cover letter" (and next to Redo once a letter exists): "Short reply", with an
  optional one-sentence box "What did you notice, or what would you check first? (one sentence)".
- Its own lean path, `generateShortReply` in JobDetail, NOT a flag on `generate()`. The standard letter's inserts (audit
  offer, manual-audit claim, audit sample, the forced "12 years" sentence, the pricing insert) would break a 60-110 word
  shape, so the short path does not run them. What it keeps from every letter: stripAdmissions (never state a lack), the
  A.3 read-check / trap apply, the grounding gate (`_gcShadow`), the placeholder gate, the screening coverage check with
  its one repair call, and all record-only checks.
- Prompt (`frontend/src/lib/shortReply.js` `buildShortReplyPrompt`): the same facts block and case facts as the standard
  letter, the Part 1 rules, then the shape. 60-110 words, aim 80-95; no headings, lists, em-dashes, case block,
  pleasantries, greeting or credential sentence; signed "Artem".
- Order: first line by rule, first action, one receive line, at most one proof line, one direct question, "Artem".
- First line, recorded as `first_line_rule`:
  1. The posting asks Artem's price / what's included / timing / availability (`directQuestions`): answer it first with
     real figures. A "Please include in your application" header carries the ask to the bullets under it.
  2. Agency replacement (`postingIsAgencyReplacement`): what Artem keeps and what he checks first.
  3. Otherwise: the observation.
- The owner's observation is kept in substance in every rule (under 1 and 2 it comes right after the first line; under 2
  it IS the "checks first" part). Left empty, the generator writes one and the letter is recorded
  `observation_source = generated`.
- E: listed asks of two or more items are answered after the reply as numbered answers, 1-3 sentences, answer first;
  "Artem" stays last. The existing numbering / coverage / repair logic is unchanged.
- Record-only codes: `shortReplyLengthOff`, `shortReplyHasHeading`, `shortReplyHasList`, `shortReplyHasEmDash`,
  `shortReplyHasGreeting`, `shortReplyHasPleasantry`, `shortReplyNotSignedArtem`, `shortReplyCaseBlock`,
  `shortReplyNoQuestion`, `shortReplyRule1NoFigureFirst`, `shortReplyEmptyNumberedAnswer`, `screeningAnswerTooLong`.
  No new text-changing step.
- Proof (2026-12-09, scratch copy, 8 CLI calls): the first drafts ran 112-121 words when aiming at 110 and spent ~15
  words on a credential sentence; with "aim 80-95, no credential sentence" the three final drafts were 100 / 96 / 99.

### 27.5 Tracking the experiment (G)
- New column `letter_variant` ("short_reply" / "standard") on generations and proposals. T13's `style_variant` stays the
  opening-shape class; the two are different things and neither is repurposed.
- Every generation carries `letter_variant`, `variant_suggested`, and for Short reply `observation_source` and
  `first_line_rule` (JobDetail `_letterMeta`, sent by `_recordGeneration`). A chat edit with no variant inherits the
  job's latest generation's fields (`letters_experiment.inherit_for_chat`).
- At submit (`fill_snapshot`, both submit branches, empty fields only): the linked generation's fields, plus
  - `minutes_post_to_send`: jobs.posted_date (Upwork's "+0000" form) to submitted_at; NULL when unknown or negative;
  - `boosted`: the Connects bid above jobs.connects_required; NULL when either is unknown (never guessed False).
- Reply quality: a SQLAlchemy "set" listener on `Proposal.client_reply_text` sets `reply_quality` and
  `reply_first_sentence` once, on the FIRST reply text (every write path: inbox sync, Outcomes, extension). Rule:
  access / budget / scope / timing / a call / go-ahead wording, or any question mark -> qualified; otherwise polite.
  The owner's override in Outcomes (`POST /proposals/{id}/reply-quality`, source "manual") always wins; clearing it
  hands the value back to the rule.
- A/B suggestion (`GET /letters/variant-suggestion`): only jobs with an analysis score of 5+. A job keeps its
  suggestion; a new job gets the opposite of the last suggestion recorded for another job ("short_reply" first). Shown
  as a chip; the Short reply box opens by itself when Short reply is suggested. Suggested vs used is counted on the card.
- Dashboard card "Letters v2 experiment" (`GET /letters/experiment`): per variant n, opened %, qualified %, polite %,
  hires, median minutes post -> send, boosted share (of rows where it is known). "not enough data" under n = 30. A second
  row with only letters sent within 6 h and not boosted. Auto-captured proposals and proposals with no variant (every
  letter sent before 2026-12-09) are not in it. A reply with no stored quality is judged by the rule on its text.
- Nothing that writes a letter reads these results (record-only, tested).
- Open decisions: whether a question mark alone should count as qualified; whether old replies should be backfilled.

### 27.6 Task 15 follow-ups (owner decisions and fixes, 2026-12-10)
- **Owner decisions on Task 14, all as proposed:** `letter_variant` is its own column; no "12 years" sentence inside a
  Short reply; `boosted` NULL when unknown; any real question in the first reply = qualified (Outcomes override stays);
  no backfill; rule 1 before rule 2; prices from the facts block. The takeover signal stays broad; `previewRestatesTitle`
  stays at 65%.
- **Fees in USD:** when the posting states money in another currency (CAD, £, €, AED, ...; `postingForeignCurrency`),
  the prompt says to write "USD" next to every fee (`usdCurrencyNote`, generator, chat and Short reply). Record-only
  `priceWithoutUsd`; ad spend and the posting's own figures are not fees.
- **AI-wording read-checks are written.** "i'm not ai" (27300) and "imnotbot" (26383) are the client's code word, not our
  disclaimer: classified as ordinary read-checks (`aiWording` stays as a label only), protected by `requiredStartPhrase`,
  inserted by A.3, no owner note. `mentionsAiOrHuman` removes the client's exact requested phrases before it looks;
  anything else about AI / bots / being human still fires.
- **Reporting is on record (KB note #938):** ongoing management, Google Ads and SEO alike, comes with a weekly report and
  a detailed monthly report in Looker Studio. In ARTEM'S BUSINESS FACTS and in rule C, for ongoing-management offers only,
  never a one-off audit or the SEO plan; no other format or frequency. `findUnsolicitedLogistics` no longer flags a
  reporting line that names Looker Studio.
- **Missing apostrophes: the cause was the prompt.** HUMAN WRITING STYLE listed "occasional missing apostrophe" among the
  deliberate typos since the first commit (June). It rarely fired until Sonnet 5.5 (2026-11-24): sent letters with a
  dropped apostrophe went from 3-17% a month to 35% in November and 6 of 9 in December. Removed; the prompt and the chat
  answer instruction now say contractions always keep their apostrophe. No strip touches apostrophes:
  `tests/jobDetailHarness.cjs` bundles JobDetail.jsx with esbuild and runs the REAL generator / chat / Short reply chains
  (copied from the source at test time); contractions, straight and curly, pass unchanged. Record-only
  `missingApostrophe` (`findMissingApostrophes`; "its" only before a / the / not / been; "id" / "ill" left out).
  The other deliberate typos ("alot", "the the", "some thing") are still in the prompt: owner decision.
- **Short reply openers are never a template.** Sentence 1 is always the observation (typed or generated); sentence 2 is
  the price / timing / availability answer (rule 1) or what Artem keeps and checks first, phrased for this account
  (rule 2). The price comes first only when the posting says to start with it (`postingWantsPriceFirst`); a required
  read-check phrase still comes first of all. `shortReplyRule1NoFigureFirst` became `shortReplyRule1NoFigureEarly`
  (a figure within the first two sentences); new `shortReplyTemplateOpener` ("My management fee is", "My fee is",
  "I'd keep your / the account history").
- **Standard letters: 180-260 body words, 280 max**, numbered screening answers excluded (`standardBodyWords`); the old
  "300-500 words when the posting asks questions" licence is gone. One receive line (it replaces any other "you get"
  sentence) and ONE offer stated once, with its price and turnaround in that place; the RUNNING ACCOUNT close is the only
  place the audit's price and turnaround appear. `_MANUAL_AUDIT_CLAIM_RE` now reads "done entirely by hand" on its own
  (job 27555 got a second manual claim because "audit … by hand" was 63 characters apart). Record-only
  `standardLetterTooLong` (generator path) and `offerStatedTwice` (the same price / turnaround in two sentences; the
  credit-back sentence does not count). Baseline on the last 100 sent letters: median 286 body words, 51 over 280,
  2 with the audit turnaround twice, 41 with a dropped apostrophe.
- **Proof runs (10 Dec, CLI bridge, scratch copy):** Short replies follow the new order (28034 observation then fee with
  "USD" on a CAD posting; 28223 rule 2 sentence written for the account, no stock wording; 28257 clean). Standard letters:
  body words 281 (26601), 335 (27555, numbered answers excluded), 272 (28229), 243 (28257): the length rule moved them
  (27555 was ~500) but did not reach 180-260 on two of four. 27555 has one offer, one manual claim, no labelled price line.
  `missingDeliverableLine` now reads plural nouns ("reports"); it had misfired on the new reporting line.
- **`tools/scratch_check.py --provider api|cli`** forces the AI provider on the scratch backend only; `ai_provider.json`
  (repo root, shared with the live app) is never written, and the scratch Settings switch is a no-op.

### 27.7 Task 16: tighter letters, no deliberate typos (owner decisions, 2026-12-10)
- **No intentional mistakes, anywhere.** HUMAN WRITING STYLE no longer has MINOR TYPOS ("alot", "the the",
  "some thing") or the punctuation quirks that were errors (a dropped comma, a line without a full stop). Kept: correct
  casing, plain words / no corporate filler, varied sentence rhythm ("And" / "But" to start one sentence is fine), at
  most one spaced dash, no outline. `CORRECT_WRITING_RULE` ("Spelling, grammar and punctuation are correct. Never add a
  mistake on purpose.") opens `LETTERS_V2_RULES` (generator, chat, Short reply) and is in both screening repair calls;
  the chat screening-answer instruction lost its "1 minor typo or punctuation quirk". No KB rule, note, manual entry
  or case study asked for typos (all types searched); no KB entry was disabled.
- **`deliberateTypo`** (record-only, all three chains via `lettersV2Checks`): "alot", a doubled whole word on one line
  ("that that" / "had had" left out), "some thing", "any thing" (not before "that"), plus the `missingApostrophe` list.
  Last 100 sent letters (4 Nov - 7 Dec): 41 with a hit, every one a dropped apostrophe; none with "alot", a doubled
  word or a split word (the owner removed those before sending).
- **KB copies of sent letters are corrected, the sent record is not** (`tools/fix_kb_letter_typos.py`). Only the
  "## Cover Letter" section of `sent_proposal` (and `feedback`) entries; the posting, the message thread and
  `proposals.sent_text` stay as they were. `updated_at` is NOT bumped: `/kb?type=sent_proposal&limit=8` picks the
  generator's examples by updated_at. 2026-12-10: 78 entries, 100 tokens (its 37, thats 21, cant 11, doesnt 8, whats 7,
  youre 5, dont 3, theres 3, im 2, ive 2, isnt 1); 40 of the 41 letters above have a KB copy, all corrected.
  "its" is changed only before a / the / not / been; 12 other "its" (e.g. "Its all built", "its usually") are reported,
  not changed (owner decision).
- **Standard letters: no labelled headers, no method walkthrough.** HOUSE STYLE (c) answers listed questions / named
  items as numbered answers instead of labelled sections; (f) names the window and what the client has at the end,
  not "the first three things"; rule 5 (was 6) bans any label line ending in a colon ("Rate:", "My usual eCom
  structure:", "First three things I'd investigate:", "Ongoing management fee:") and any multi-step "first / then /
  next" walkthrough or numbered plan unless the posting asks how Artem would approach it (then at most 3 short
  sentences); a fee goes inside a sentence. The launch offer no longer asks for a week-by-week plan. The Standard
  opening ("I can audit / launch / take on ...") is unchanged: it is the experiment's control.
  Record-only `standardLetterHasHeader` (generator path): a line ending in ":" (or a label of up to 4 words followed by
  ":" and text) that is not a numbered answer, not the posting's own item (a 2+ word label the posting uses, or a
  one-word label the posting writes as a label), not the case-study lead-in (next line carries "attached ...") and not
  a case entry or the "Phrase:" read-check lead.
- **Short reply: no separate method sentence.** The Order line no longer adds "what Artem would do FIRST" after the
  opening; the opening (sentence 1 observation, sentence 2 the answer / keep-and-check / the one first check) is the
  only place a check is named. Rule 1 says to write nothing about keeping account history when the posting names no
  existing account (`postingHasExistingAccount`). Record-only `shortReplyMethodSentence` ("Next, I'd ...", "Then I'd
  ...", "After that ...") and `shortReplyHistoryWithoutAccount`.
- **Proof runs (10 Dec 22:04-22:15, CLI bridge, scratch copy with the corrected KB, 11 CLI calls):** standard bodies
  126 (26601) / 271 (27555) / 266 (28229) / 263 (28257) words, numbered answers excluded: all 4 under 280 (Task 15:
  281 / 335 / 272 / 243). No label headers, no deliberateTypo hit, no dropped apostrophe in any of the 7. 27555's
  numbered answer 3 is a three-sentence "first / second / third" plan: the posting asks for it, which the rule allows.
  Short replies 93 (28034) / 85 (28223) / 103 (28257), no "Next, I'd ..." sentence (28223 was 127). 28034's "you keep
  your account history" is allowed: its posting says "manage and optimize existing campaigns" (Task 16.4's premise that
  it named no account was wrong).

### 27.8 Task 17: letters polish (owner decisions, 2026-12-14)
- **Never an hourly figure below the floor.** Floors: $30/hr Google Ads / PPC / SEO, $40/hr web development
  (`rateFloorFor` in `lib/lettersV2.js`, the same regex as the generator's `_genFloor` and the analyser). When the
  posting's hourly ceiling is below the floor and it asks for a rate, the letter states NO hourly figure (not the
  posting's, not the floor) and answers in one sentence with the fixed-price deliverable ("$300 fixed for the audit,
  1 working day" / "$700 for the first month including setup, then $600/month"). Cause on job 26601 ($6-10/hr): the
  RATE ANCHOR said "Quote at the floor", the model wrote "$30/hr", and `_forceFixQuotedHourlyRate` (which pulls a quote
  above the posted ceiling down to it) rewrote it to "$10/hr". That rewrite now never runs when the ceiling is under the
  floor, and `wrongHourlyRateAboveCeiling` does not fire there. `subFloorRateNote` ("RATE BELOW THE FLOOR", per job)
  goes to the generator RATE ANCHOR, the chat edit suffix, the Short reply prompt and both screening repair calls;
  `SUB_FLOOR_RATE_RULE` sits in `LETTERS_V2_RULES` and both repair calls. RATE WORDING and RATE DISCLOSURE no longer
  send a budget-tier posting to "$30-40/hr". Record-only `subFloorRateQuoted` (all three chains): an hourly figure
  ("$10/hr", "$20-25/hr", "$25 per hour", "$20 an hour", "15 USD/hr") below the posting's floor, numbered answers
  included. Last 100 sent letters: 2, both on Google Ads / SEO postings that mention WordPress / Shopify and so get the
  $40 web-dev floor (open owner question, REPORT 2026-12-14).
- **"its" = "it's".** `missingApostrophe` / `deliberateTypo` read "its" before a / the / not / been and now all,
  usually, still, worth, hard, more, one, that, where, likely, easy, just, also, often, really, important, possible,
  better, best, why, how, what, when (`ITS_CONTRACTION_NEXT`); "at its best" is the possessive and is skipped.
  `tools/fix_kb_letter_typos.py` uses the same list: 2026-12-14 it corrected exactly the 12 KB `sent_proposal` copies
  listed in 27.7 (#597 #598 #802 #808 #812 #818 #840 #841 #849 #855 #884 #901), Cover Letter section only,
  updated_at and `proposals.sent_text` untouched.
- **One case cited once, one intro line.** `LETTERS_V2_RULES`: each case at most once in the letter, numbered answers
  included (a later answer refers back, "the same store"); at most one lead-in sentence before the case(s), none when
  the case sentence stands on its own. Cause of 27555's double intro: `_ensureCaseStudyHighlightsLeadIn` (and
  `_splitCrammedCaseStudies`) counted only a "...:" line as a lead-in, so under the model's own "1. These are my two
  closest ecommerce examples." it inserted "A couple of relevant wins:". Both now treat an intro sentence
  (`isCaseIntroSentence`: no case name, no digit, up to 14 words, ends in ":" or announces examples / results / wins /
  cases / proof) as the lead-in. The second Skin Reboot in 27555 was the model's (answer 2), not an insert; the one
  insert that can still add a case already cited is `ensureLocalSeoResultsAnswer` (Golden State Trailers, only when that
  numbered question is unanswered): left as is. Record-only `stackedCaseIntro` (two intro sentences in a row right
  before a cited case). Last 100 sent letters: 4.
- **`missingDeliverableLine`** also reads "and get / and receive / you('ll) also get / plus" (still only with a
  deliverable noun in the same sentence).
- **Proof runs (14 Dec 11:25-11:31, CLI bridge, scratch copy after the KB fix, 5 CLI calls):** 26601 standard answers
  the rate "I work fixed-fee rather than hourly: $300 ... or $700 ... then $600/month" (no hourly); 26601 Short reply
  answers "$700 for the first month including setup, then $600/month"; 27555 cites Skin Reboot once, no stacked intro,
  `caseDuplicated` silent. Body words (numbered answers excluded): 97 / 88 (Short) / 200.

### 27.9 Task 18: tone, no lectures, talk to the client (owner request, 2026-12-14)
- **No lecture openers.** Job 28627 (posting: one line, "help me with Google marketing for my electrical company in USA"): sentence 1 was
  "Electrical work gets searched two ways ... one Google Ads budget can't treat both the same". With nothing to observe the model invented a
  general industry truth. `NO_LECTURE_RULE` (in `LETTERS_V2_RULES`, so generator, chat edit and Short reply) bans a first sentence that is a general
  statement about an industry / trade / platform / buyer behaviour unless tied to a fact the client wrote; sentence 2 follows the same rule; peer
  tone. The Short reply generated-observation prompt no longer asks for "what a setup like theirs usually means". An owner-typed observation
  stays sentence 1. Record-only `lectureOpener` (generic pattern in sentence 1, no number / domain / proper name / 3-word run shared with the posting,
  no "you / your").
- **Thin postings open directly.** `postingIsVague`: under 300 characters after the greeting, or no scope signal (digit, site, account / budget word,
  stated problem). `vaguePostingNote` (generator, chat edit, Short reply with an empty observation): sentence 1 "happy to help with X" in their words,
  sentence 2 the 1-2 deciding questions, ONE offer paragraph for both cases, one proof line, no industry explanation; ~130 words standard, 60-110 Short.
  Exception written into the note: a posting that says launch / new build gets the setup offer only.
- **Case intro matches the count.** The three lead-in inserts picked a random plural line ("A few results from similar work:") before ONE case.
  `caseLeadInFor(count)` now picks singular ("Closest example:") for one case; a plural insert-style lead-in already in the letter is swapped when one
  case is cited. Record-only `caseIntroCountMismatch`.
- **One conditional offer paragraph.** The "If an account is already running" / "If you're starting from zero" paragraphs are written by the model; no
  insert produces them. Fix is `ONE_CONDITIONAL_OFFER_RULE` (prompt) + record-only `splitConditionalOffers`.
- `standardLetterHasHeader` no longer reads "Closest example: FridgeFix (...)" (a case line with its lead-in) as a header.
- **Owner answers (2026-12-14, after the first proofs):** (1) a launch / new-build posting (`postingSaysLaunch`) gets the SETUP offer only, no audit, no
  "is an account running" question; the both-cases paragraph stays for postings that do not say. (2) The "12 years" line stays in standard letters
  (experiment control). (3) `postingIsVague` = under ~500 characters AND no scope signal (was: under 300 OR no signal): 8.1% of the last 60 days (228 of
  2,824). (4) The thin-posting opening must vary: the prompt gives a range of ways in, forbids "Happy to help" every time and a fixed "Two things decide
  where I'd start"; `previewRepeatsRecent` is the safety net. (5) The standard note caps at 130 words, "count them, cut the sample line first".

### 27.10 Task 19: answer the whole posting (owner request, 2026-12-14)
- **Why:** job 28883 ("WordPress Developer and SEO Specialist", a daycare) listed six pieces of work. Falcon Scout suggested Short reply; the
  letter named tracking and part of the SEO, never the chatbot, and read as generic. A 60-110 word reply cannot carry a six-part brief, and no
  rule made the letter name every item.
- **`postingScopeItems(text)`** (`lib/lettersV2.js`, pass title + description): the pieces of work the client listed, deterministic, from one
  exported table `SCOPE_LEXICON` (row = signal; rows with the same `group` are one item). Each item: `{ key, label, posting_words, offered,
  members, phrases }`; `posting_words` are the client's own phrases ("conversion tracking for tour-request forms").
  - Merges (judgment calls, owner may change): site speed + conversion / CRO / lead capture = one item ("speed_cro"); schema + FAQ content +
    AEO/GEO / AI search = one ("ai_search"); GA4 + GTM + conversion tracking = one. NOT merged: WordPress and a store platform; local SEO and
    Google Business Profile; Google Ads and tracking; bare "SEO" and GEO.
  - Folds: a bare "SEO" is dropped when local / technical / content / links SEO is named; a generic "website upgrade" when WordPress or a store
    platform is named; "audit" counts only when nothing else does ("Google Ads audit" = 1 item).
  - Not work: a platform named as context ("our Shopify store") outside the title, unless development words are within ~50 characters
    (develop, build, theme, plugin, redesign, fix, speed, ...); "landing page" unless built / designed / optimised (or in the title); "weekly
    reporting" inside management (a Looker Studio / dashboard build counts); anything the client rules out ("instead of automated CRM
    follow-ups", "not", "without", "rather than").
  - `offered: false` (not in ARTEM'S BUSINESS FACTS or the proven lanes): Meta / social ads and social media management, email / CRM. The letter
    names them in one clause ("I'd scope the ... with you before quoting it"), never skips them, never says what Artem lacks. The task's example
    said "on a call"; not used, because Artem does no live calls (analyser Rule 2) and LETTERS_V2_RULES forbids promising a call.
  - Rates: last 30 days of jobs (2,789 with text): 0 items 73, 1: 670, 2: 659, 3+: 1,067 (38%). Of the 86 scored 5+: 42 with 3+ items.
- **19.2 Short reply only for simple postings.** `suggest_variant(..., scope_items)`: the frontend counts the items and passes
  `scope_items`; 3+ = "standard", reason "multi-part posting (N items)", `source` / `variant_reason` "multi_part", and the alternation does NOT
  advance (the "last suggestion" query skips multi_part rows). Order: score gate (5+) first, then a job keeps the suggestion it already has
  (history is not rewritten), then the multi-part rule, then alternation. New column `variant_reason` on generations and proposals ("alternation"
  / "multi_part"; NULL = before 19.2 = alternation), copied at submit like the other letter fields. The chip tooltip shows the reason.
  - **The card compares variants only on jobs whose suggestion came from the alternation.** Multi-part jobs got Standard by rule and jobs scored
    under 5 got no suggestion at all: neither was assigned by the coin, so putting them in would compare different kinds of postings, not the two
    letter shapes. They show as a count line ("Multi-part, standard by rule: N · no suggestion, not compared: M").
  - **Bug found and fixed:** the suggestion was fetched only when a job was opened, before the analyser had scored a fresh job, so it came back
    empty and was never recorded (live DB 2026-12-14: 0 generations with `variant_suggested`; 28883's Short reply was opened by hand). It is now
    refetched when `last_analysis_at` changes; the typed observation is reset on job change only.
  - Short reply on a multi-part posting is still allowed: cap 130 words (`shortMaxWords`), and it carries the scope block.
- **19.3 every letter names every item.** `scopeItemsNote(posting, { title })` ("SCOPE THE CLIENT LISTED (name every item, in the client's
  words):" + the items + rules) goes to the standard letter (next to LETTERS_V2_RULES), the Short reply prompt and the chat-edit suffix, for
  postings with 2+ items (a one-item posting keeps the Task 18 shape). 3+ items: one compact line naming them is fine, then 1-2 sentences of
  sequencing, the receive line maps to their list, the opening observation may be about sequencing. The title's items are named ("THE TITLE is
  ...: name the WordPress work and the SEO ... himself"). Thin-posting cap 130 -> 150 when 5+ items. The standard letter's own length rule
  (180-260, max 280) is unchanged: the task's "standard cap stays 130" matches only the thin-posting path (owner question in the report).
  - Record-only **`scopeItemsMissing`** in `lettersV2Checks` (all three chains): each member of an item is checked on its own (speed AND
    conversion), against its lexicon letter pattern or the client's own phrase. The code carries the detail ("scopeItemsMissing: chatbot,
    conversion") in fired_checks and the flag strip; `/rule-violations` gets the bare name. "Cost per conversion" (a case figure) does not count
    as naming conversion work.
  - The flagged 28883 letter fires with "chatbot" only: it does say "WordPress", "conversion" and "AI search tools". The auditor's reference
    letter does not fire. Last 100 sent letters: 17 fire; 41 of the 100 postings have 3+ items.
  - The local-SEO member counts "citations", "local directories", "map rankings", "single-location": proof letter 28097 covered local SEO in
    those words and fired a false "scopeItemsMissing: local SEO" before this.
- **19.4 chatbot fact.** `CHATBOT_SETUP_FACT` (owner's words) in ARTEM'S BUSINESS FACTS (every place it is built) and in the scope block of a
  chatbot posting, with "the proof line comes from the other items". Analyser: prompt line "CAPABLE, NO CASE ON RECORD ... never lower the score
  for a chatbot item alone" and the mandatory flag "Chatbot: Artem can set it up; no case on record, so offer it without claiming past work."
  The AI ban is reworded everywhere (LETTERS_V2_RULES, Short reply, the AI-trap note, the screening repair call): it is about Artem being human /
  AI and how the letter was written; the client's AI deliverables are named plainly. `mentionsAiOrHuman` skips sentences naming the client's AI
  deliverable on a chatbot / AI-search posting, unless the sentence also speaks about Artem or the letter.

### 27.11 Task 20: the offer and the proof fit the ask (owner answers to Task 19, 2026-12-14)
- **Scope counting (owner answers 1, 3).** `SCOPE_MERGES`: Google Ads + tracking in one posting = ONE item "Google Ads with tracking";
  local SEO + Google Business Profile = ONE item "local SEO with Business Profile". Tracking alone (a GA4 setup job) and a Business Profile
  alone stay their own item. Everything else as in 27.10 (AEO/GEO with schema / FAQ; "SEO" + "schema" = 2). A merged item keeps both members,
  so `scopeItemsMissing` still asks for each (`_memberLetterRes` looks rows up by label). Every reader (scope note, `scopeItemsMissing`,
  `postingIsVague`, the variant-suggestion count) already read `description_full` and fell back to the snippet only when it is empty (tested).
  - Numbers (DB copy, 2026-12-14 22:30): last 30 days, 3+ items 1,205 of 2,730 (44%; the merged Task 19 code gives 1,333 = 49%). The
    "38%" in the Task 19 report did not add up (its table rows sum to 2,469 of 2,789: the 5+ bucket was left out). Scored 5+: 31 of 86 with
    3+ items (was 42). Last 100 sent letters: 31 postings with 3+ (was 41); `scopeItemsMissing` 17 (unchanged).
- **Standard letter 150-220 words** (owner answer 2): `STANDARD_TARGET_MIN/MAX` 150 / 220, `standardLetterTooLong` over 220. The prompt gives
  the cut order: (1) an unasked audit offer and sample line, (2) method walkthrough, (3) a second case or a list of extra builds, (4) background
  beyond one short line; never an answer the posting asked for. Short reply and thin-posting caps unchanged. Last 100 sent letters: median 274.5
  body words (numbered answers excluded), 75 over 220.
- **Build postings** (`postingBuildHeadline`): the headline is the title's FIRST piece of work (19.1 lexicon) and it is WordPress / a store /
  a website or landing page build. A platform named in the title counts only next to a development word ("WordPress Developer", not "WordPress
  SEO Specialist", "Amazon Store/Shopify Store", "Webflow Programmatic SEO"); with no work in the title, the description's first sentence
  decides, only with a build verb and a "we need / looking for". 294 of 2,730 jobs in 30 days; 1 of the last 100 sent letters (28883).
  `buildPostingNote` (standard, Short reply, chat edit) overrides any audit-first / audit-sample instruction:
  - no audit offer and no audit sample line unless the posting asks for an audit (`postingAsksAudit`); the receive line names THEIR list live;
  - the ONE proof line is a build on the same or nearest platform: WordPress / WooCommerce -> ToTheBeauty, EnvieQ, Redwall Mural (live builds,
    NO metrics on record, named without figures); Shopify -> Casa Eleganza (ledger figures) + paramusmegafurniture.com; OpenCart -> SMASH,
    Game-X, GKit; platform open -> the nearest of those. An SEO / Ads case only within 220 words and with one figure line;
  - no build price, build timeline or maintenance figure unless the posting asks (`postingAsksPriceOrTimeline`: a quote / estimated cost /
    budget / "how much" / timeline / "how long"; a feature list's "Product pricing" and an ad budget are not asks). When asked: an estimate WITH
    its basis, hours at a web-dev rate never below $40/hr, and the maintenance range from the facts block. There is no build price on record:
    this rule is the only anchor (owner decision open, REPORT 2026-12-14 late).
  - The inserts never add audit text to a build posting without an audit ask (`ensureAuditSampleMention`, `ensureRunningAccountAuditCta`,
    `ensureAuditOfferLeads` return early).
  - The scope shape example is "Your list covers ..." and the note says never to state a count (127 said "all six pieces" and listed five).
  - Record-only: `auditOfferOnBuildPosting`, `buildPostingNonBuildProof`, `unaskedBuildPrice`, `buildPriceWithoutBasis`.
- **Lecture opener, two sentences** (`lectureOpener`, `NO_LECTURE_RULE`): sentences 1 AND 2; a generic cause list ("it's usually one of four
  things", "usually comes down to", "the usual culprits are", "most accounts like this", `CAUSE_LIST_RE`) fires even with "you", unless the
  text after the shape is tied to the posting; no methodology manifesto ("I don't run blanket PMax campaigns"). The generator prompt itself
  taught the shape ("Offer expertise as a PATTERN or HYPOTHESIS: it comes down to [X, Y, or Z]"); that bullet now says "the ONE thing you
  would check first, tied to what they wrote". Last 100 sent letters: 25 fire (Task 18 version: 1), most of them "usually one of three things".
- **Glitches** (all tested through `tests/jobDetailHarness.cjs`):
  - `_fixPdfCaseLabelMisattribution` adds no "(attached as PDF)" when the mention's own sentence already says attached / (PDF) / PDF
    ("The attached Skin Reboot case (PDF)", 133).
  - `ensureAuditOfferLeads` removes "audit delivered within 1 working day" with no comma before it, and inserts nothing when a turnaround still
    remains (26601's doubled offer, Task 17).
  - "Month" / "Week" / "Phase" / "Step" ... are never protected proper nouns ("Review Foundation Kit in Month 1" made "$1,050 a Month", 130).
  - The case-name casing pass skips domains ("casaeleganza.com" became "Casa Eleganza.com", 131).
  - `_normalizeHighlightsPhrase`: "(both attached in profile highlights)" keeps one parenthesis (was "(both(attached ...", proof 131).
  - `scopeItemsMissing` reads "fast loading" as site speed; `missingDeliverableLine` reads "You get a faster site, tracking live ..." and
    "when it's done you have ..." as receive lines (build nouns only with an explicit "you get / you'll have"; last 100 unchanged at 44).
- Proof (2026-12-14 22:35-22:55, scratch copy, CLI bridge, 11 calls): 28883 standard 187 words, WordPress builds as the proof, no audit;
  28883 Short reply 116, receive line = his list; 24950 204 (audit-first kept, no case cited); 28097 319 (the posting asks ~10 questions);
  28898 244 (price with its basis, 3 builds cited); 28815 166, no cause list; 28627 Short 93, Task 18 shape.

### 27.12 Task 21: owner answers (2026-12-16)

The owner answered the eight Task 20 decisions. What they decided, and where it lives:

- **21.1 The word count is an aim, not a cutter.** The standard letter's 150-220 words is a TARGET. Reach it by cutting filler (an
  unasked audit sample line, a method walkthrough, extra background), never by dropping an answer the client asked for, the proof, the
  receive line or a scope item. The answers to the client's own explicit asks (a "please tell us / include in your proposal" list,
  numbered asks, questions in the description) do not count toward 220; each is one or two short sentences. `standardLetterTooLong`
  stays RECORD-ONLY and counts the words excluding those answers (`postingExplicitAsks`, `askAnswerSentences`, `standardBodyWords` in
  `lettersV2.js`). No post-generation step trims or rewrites for length: `_splitLongBodyParagraphs` only inserts paragraph breaks.
  The only other length item is the legacy "BUDGET-BASED LENGTH CAP" prompt line for fixed jobs under $1,000 and its record-only
  `overBudgetLengthCap` flag (left as is).
- **21.2 Rates.** Retainers first, always (Google Ads $700 USD the first month then $600 USD/month; SEO $1,050 USD/month). An hourly
  figure only when the client asks for an hourly rate, or the job is hourly and a rate must be stated: Google Ads $30/hr, **SEO $35/hr
  (was $30)**, web development $40/hr. `rateFloorFor` (one definition for the generator, the checks and the analyser) now returns 40 for
  web development, 35 for an SEO posting that does not also name Google Ads / PPC, 30 for everything else (a mixed Ads + SEO posting takes
  30, so neither lane's own figure is flagged). Web development has NO retainer and NO monthly maintenance figure; maintenance after
  launch is billed by the hour at $40/hr according to the volume. A build price only when the posting asks for cost / quote / budget, as an
  hours RANGE x $40/hr with its basis and "firm once I've reviewed the full scope". Record-only `webDevRetainerQuoted` flags a monthly
  web-dev figure; `unaskedBuildPrice` and `buildPriceWithoutBasis` stay (a range with hours and $/hr counts as a basis).
  `ARTEM_HOURLY_RATES_FACT` and `WEB_DEV_PRICING_FACT` in `lettersV2.js` are the one statement of this for every prompt.
- **21.3 Cases per letter.** Default ONE case with figures; TWO only when both are direct matches (same industry, or same platform + same
  type of work); never three. Live site links are not cases. A letter always keeps at least one proof (cut the audit sample line, the
  method walkthrough and the background first). `tooManyCaseStudies` (record-only, `groundingCheck.js`) fires at 3+, and at 2 when not
  both are direct matches (`directMatchCaseIds` in `digitBombMatch.js`, injected as `directCaseIds`; a posting that itself asks for N case
  studies keeps its allowance).
- **21.4 Casa Eleganza is retired** (owner: "very AI-ish looking case study"). It is out of the ledger, the analyser prompt, the digit-bomb
  config, the grounding check, the build-proof table and the KB context that reaches any prompt (`scrubRetiredCases` in `caseLedger.js`;
  `_scrub_retired_cases` in `api/main.py` for `/chat`). `RETIRED_CASES` marks it `retired: true`; `retiredCaseCited` (record-only) flags
  a letter that still names it. The live Shopify links stay as plain URLs with no description or figures (`SHOPIFY_LIVE_STORES` in
  `lettersV2.js`: ONE list; delete `casaeleganza.com` there to drop it). Ecommerce build proof order: SMASH (fashion), GKit, and Game-X
  ONLY for a computer / PC-hardware / electronics / tech-gadget store (`postingIsTechStore`). All three are OpenCart (PLATFORM INTEGRITY).
  WordPress proof is unchanged.
- **21.5 The lecture check stays** (owner: "Yes, leave the lecture check, of course."). No change.
- **Not touched on purpose:** the live DB. KB entries #477, #518, #521 and the sent-proposal entries #525, #545, #585, #749, and the
  `jobs.last_analysis_json` / `proposals` JSON, still name Casa Eleganza; the code scrubs it before it reaches a prompt. Editing them is an
  owner decision (a DB write, with a backup first).

## 28. Fit and spend: audit price, fit warnings, Connects, ledger corrections, hires (Task 22, 2026-12-16/17)

Branch `feature/fit-and-spend`. Everything here is **record-only or a warning the owner can override**; nothing blocks a letter for good.

- **28.1 Audit price $150** (was $300, since 2026-12-16; credited in full on continuing: first month $550, then $600/mo). One string
  (`ARTEM_FIXED_FEES` in `JobDetail.jsx`) plus the audit constants in `lettersV2.js`. The old price is named in the prompt as WRONG.
  Allowed wording: "If we continue, the $150 is credited, so the first month is $550, then $600 a month." Every letter records
  `audit_price` (150 / 300 / empty) on `generations` and `proposals` (`api/fit_spend.py: audit_price_offered`); an audit offered with no
  figure after 2026-12-16 is recorded as 150. Dashboard "Fit and spend": "Audit $150 test since 2026-12-16: N letters, R replies".
- **28.2 Fit warnings** (`frontend/src/lib/fitWarnings.js`, `FitPanel` in `JobDetail.jsx`): *Crowded* (50+ applicants; since Oct 1 such
  proposals got 1 reply of 44), *Must-have you don't offer* (paid social AND Google, YouTube scaling, managed spend >= $100K, SEO
  builder, GEO/AI-citation proof, large-site recovery, native-language, US-only), *Execution-only below the floor*. Generate, Redo,
  Rescan & Re-write and Short reply wait for "Write anyway", which records `fit_override` + `fit_warnings` on the letter. The analyser gets
  a mandatory "MUST-HAVE MISSING" line and its score is capped at 4 (never raised). Auditor answers applied: Google AND Meta required
  together warns; a team with a non-English/Ukrainian language warns; "proven track record in SEO" next to GEO does NOT warn (only proven
  GEO/AI-citation results); the managed-spend threshold stays at $100K+ until the owner gives the largest spend he can prove.
  Patterns were swept over 3,053 jobs for false positives. On the 219 Oct-Dec proposals: crowded 43 (1 reply), must-have 6 (0 replies),
  execution-only 1 (0), any warning 48 (1 reply of 15 total).
- **28.3 Connects**: header chip "Connects today: X / 200" (Kyiv day; amber 150, red 200; `GET /connects/today`), "This job needs N
  Connects" with a planned bid on the job, and a weekly Dashboard table (4 Kyiv weeks, Monday start, `GET /fit-spend/dashboard`).
- **28.4 Intent classifier** (`classifyAdsIntent`: REVIEW / FIX / MANAGE / LAUNCH / QUOTE) and the record-only `offerIntentMismatch`
  (auditOnFix, auditOnLaunch, manageOnReview). It does NOT fire on Hear4U (a review job answered with a review): that letter's real
  faults (lecture opener, empty lead-ins) are caught by `lectureOpener` and the placeholder checks, which is the owner's decision.
- **28.5 Ledger corrections** (`caseLedger.js`): Derma period Jun 2022 - Oct 2023 with no duration claim ("18-month" stays unsupported),
  ChronoCash stale figure, Skin Reboot, FridgeFix wording, Top Rated Plus / 100% JSS; `scrubStaleFacts` (JS) and `_scrub_stale_facts`
  (`api/main.py`) clean KB text before it reaches a prompt. The live KB rows are not edited.
- **28.6 Time to apply, boosted, hires**: `tools/backfill_time_to_apply.py` fills `minutes_post_to_send`, `boosted`, `connects_bid` from
  posted/captured/submitted times (dry run by default; `--apply` needs a fresh backup; `--tables` prints the report). A manual "Hired"
  control in Outcomes (value + hourly/fixed/retainer) feeds hires and revenue by month. Timezone check: posted_date and submitted_at are
  both UTC, so the backfill is valid.
- **28.7 Fixes**: three false-positive checks and the GEO wording (crawl access incl. OAI-SearchBot per OpenAI's crawler docs,
  indexing, consistent entity facts, answer-ready content, a measured baseline; never "schema/FAQ markup alone gets you cited").
- **Not done on purpose**: no Upwork browsing; the live DB got one write, the backfill (backup first). Dashboard dist must be rebuilt
  for the new chip / panels to show in the daily app.

### 28.8 Letter clean-ups (Task 23, 2026-12-21/22)

Branch `feature/letters-v2-cleanup`. The rules, detectors and per-posting notes live in ONE file, `frontend/src/lib/letterCleanup.js`.
All detectors are **record-only**; only the deterministic strips named below change a letter.

- **"Myself" only when the posting asks** (`postingWantsSoloWorker`): then ONE short line, never in the first two sentences; otherwise the
  letter says nothing about who does the work. Records `selfClaimUnasked`. Never "not an agency": stripped (`stripNotAgencyClaims`) and
  recorded (`notAgencyClaim`), because the profile shows the ITForce agency badge.
- **Analyser guards, applied last, never raise a score, never force SKIP:** first the cap at 6 / MAYBE for payment not verified AND $0 spent
  AND 0 reviews (all three must be known); then "no agencies / freelancers only" = -2 (never below 0) plus a flag. 29827 goes 8 -> 6 -> 4.
- **A stray first line** ("Finance", the posting's category label) goes only when the posting requested no opening word. The "Lifecycle"
  (28992) and "FINANCE" (27092) lines were NOT leaks: both postings ask for them. Do not strip them.
- **"(label):," and "(label): is"** came from `_splitCrammedCaseStudies`, which always wrote a colon. Fixed there; repaired in `letterGuards.js`.
- **Case limit** covers opener, body and screening answers together: 2 only when both are direct, else 1. A Digit Bomb opener's case counts
  and its name is written once. The screening block no longer overrides the limit. `tooManyCaseStudies` stays record-only.
- **One offer**: the audit. The 3-month SEO plan is offered only when the posting asks for a plan / strategy (`planOfferUnasked`).
  Admissions are stripped inside numbered answers too, including the ones the repair call inserts (`cleanInsertedAnswer`).
- **Service first, then niche** for proof (`proofLaneMismatch`: an Ads-only case on an SEO-only posting, or the reverse). The first
  sentence is the first check, never the brief restated (`openerRestatesBrief`).
- **"Top Map Pack in 70+ cities" is retired**: replaced by the Golden State Trailers fact in the analyser and both KB scrubs. The live KB row
  (#467) is not edited.

## 29. Audit rule, must-have experience, letter voice (Task 24, 2026-12-28)

Branch `feature/audit-rule-must-have`. Owner's case: job 30226 ("you must have managed Google Ads for MULTIPLE therapists")
came out APPLY 7/10 because the audit rule said an audit job is "always worth applying to".

- **The audit rule changes the MONEY rules only.** On a $150 audit job the hourly floor does not apply and "short-term",
  "part-time", "one-off" are neutral. Fit, proof, experience, competition and client risk count as on any job. The code
  override lifts a low score only when the analyser's `lowered_by` says rate, budget or small scope and nothing else.
  Audit jobs get the same competition ceiling as any job (`skipCeiling` is no longer passed).
- **A mandatory past experience Artem cannot show caps the score at 4 and the verdict is SKIP** (`experienceMisses` in
  `fitWarnings.js`, deterministic first; the analyser's `must_have_unmet` quote is used only when the quoted words occur in
  the posting). Soft wording, general Google Ads / GA4 skills and niches the ledger covers never count. The letter is never
  told to admit a missing case. Measured 2026-12-28: 103 of 3,178 jobs since 1 November (3%); 30 sampled, all right.
- **Internal instructions never reach the red flags.** A mandatory flag is `{show, note}`: `note` goes into the prompt only,
  `show` is the plain line the owner reads, and `stripInternalNotes` removes copied note text from the answer.
- **The letter speaks as the person who does the work**: "I make the changes in the account". Passives with nobody doing the
  work are recorded (`agentlessWork`). Self-claims ("myself", "personally") are still out unless asked; "make the changes
  yourself" is an ask.
- **Review AND changes made = FIX** (`postingAsksChanges`): one job, no audit product, no audit sample.
- **A not-offered lane that is half the job** (`coreLaneNotOffered`, Meta today) gets one true thing about the client's
  problem there, a soft fit warning that blocks nothing, and no score cap. The "I'd scope that side" clause is for small items.
- **Plain words**: never "recorded call or form"; one detail only true of the client's business (`noClientDetail`, record-only).
- **One page server.** The restart loop in `logs/frontend_watchdog.log` was not a second watchdog: stopping the preview
  killed `npm.cmd` only, and the orphaned vite kept port 5180. The watchdog now stops the whole process tree, and exits
  (with code 3, so `run_frontend_watchdog_forever.bat` stops too) when the port already answers as Falcon Scout.

## 30. Scan window, competition ceilings, the client's budget, the applied job (Task 25, 2026-12-30)

**Competition ceilings** (`lib/clientRisk.js`, replaces the Task 23/24 numbers). 1-2 interviewing: at most 8; 3-4: 6; 5-9: 5;
10+: 4; 50+ applicants: 6; 50+ and 3+ interviewing: 4. A ceiling of 6 or lower turns APPLY into MAYBE, 4 or lower into SKIP.
The code sets the ceiling, not the model: on job 30568 the model itself answered 7 with 4 interviewing.

**A stored score follows fresh page data, downwards only.** `recapScore(analysis, job)` runs when the owner opens a job: no AI
call, never raises, saves the lowered score with `recap {was, now, why}` and shows "was 7, now 6: 4 candidates interviewing".

**Scan window** (`lib/catchUpScan.js`, `components/CatchUpScan.jsx`). The scan lives in a module store, so changing the job or
the tab never stops it. X hides, Minimise leaves a header chip, only Stop ends it. Three endings with their own words:
finished, stopped by you, stopped by an error with the reason. The owner's Analyse / Generate / Short reply go first
(`lib/ownerWork.js`: a localStorage mark, so another tab counts too; a mark expires by itself). The scan waits only BEFORE a
job: the call already running is not cut. The chip sits LEFT of the tabs: the right end of the header runs off the window.

**The client's own audit budget** (`lib/clientBudget.js`). Asked only when the posting names a budget for an AUDIT that is
higher than ours (PPC $150, SEO $700). Monthly management budgets are not covered. The standard price is prefilled; only the owner's
number changes it, for that job, until the page is reloaded. The credit and the total follow. `generations.audit_price` holds
the chosen price; the proposal takes it only if the sent text has it. From 30 Dec a $300 letter is the owner's choice, so it is
not counted in the "old price" group of the $150 test.
**More than one price = one line per price, with a total**; the code writes the block into the prompt, the model copies it.
**The client's order**: audit, review, then changes. The prompt says nothing changes in the account before approval.
**Proof not on record** is said before Generate, and the letter does not answer as if there were one.
Record-only checks: `priceMathWrong`, `pricesNotItemised`, `changesBeforeApproval`, `proofNotOnRecordClaimed`.

**Applied job** (`lib/appliedState.js`, `components/AppliedBanner.jsx`). `/jobs/{id}` carries `proposal_status`, so an applied
job never shows Generate first. Any recorded send fires `falcon:proposal-recorded`; the banner, the scan row and the one
Connects store (`lib/connectsToday.js`) listen. A draft in Outcomes is not "applied".

**Restart** (`lib/restart.js`, `api/admin_restart.py`). Every request has a time limit and one retry; the backend joins a second request
within 60 s to the first (one helper only); after 60 s the page says why. Dialog buttons keep their place.

**Regex rule learnt here.** Never write `[^.!?\n]*\bname\b` over a whole KB bundle: on text without full stops it is quadratic (53 s
in /chat's test). Split into sentences first, look for the name inside each.
