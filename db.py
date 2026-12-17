from datetime import datetime, timezone
from sqlalchemy import create_engine, event, Column, String, Float, DateTime, Text, Integer, Boolean, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"

    # ── Core ──────────────────────────────────────────────────────────────
    id = Column(Integer, primary_key=True, autoincrement=True)
    upwork_job_id = Column(String, unique=True, nullable=True, index=True)
    title = Column(String, nullable=True)
    url = Column(String, nullable=True)
    description_snippet = Column(Text, nullable=True)
    hourly_rate_min = Column(Float, nullable=True)
    hourly_rate_max = Column(Float, nullable=True)
    client_country = Column(String, nullable=True)
    client_spend = Column(String, nullable=True)
    posted_date = Column(String, nullable=True)
    category = Column(String, nullable=True)
    keywords = Column(String, nullable=True)
    raw_message = Column(Text, nullable=False)
    captured_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    avg_rate = Column(String, nullable=True)
    fixed_budget = Column(String, nullable=True)
    # Capture source: "api" (Upwork API feed — the only live feed since
    # @OffersHunterBot shut down on 2026-10-15), "bot" (the Telegram listener,
    # historical), "room" (auto-captured from an Upwork message thread),
    # "proposal" (auto-created from a proposal capture) or "extension" (browsed
    # directly and enriched).
    #
    # NO DEFAULT, deliberately. It used to default to "bot", which silently
    # filed every room/proposal/extension row as a Telegram capture — 16 of the
    # 73 "bot" jobs Artem had applied to were really his own invites, which
    # skewed the comparison that decided whether the bot was worth paying for.
    # Each creation site now says what it is (the Telegram listener, which stamped
    # "bot" through save_job(), was removed on 2026-11-09; its rows keep "bot").
    # path, and the feed filter still treats NULL as "not the API feed".
    # (Upwork GraphQL marketplace search). Lets the feed toggle between them and
    # the two be compared side by side. Dedup is still on upwork_job_id, so a job
    # seen by both keeps a single row (whichever inserted first owns `source`).
    source = Column(String, nullable=True, index=True)

    # Visible marker for postings that pass the feed filter only because their TITLE
    # is about tracking ("tracking") or a Google Business Profile ("gbp") and says
    # nothing of Google Ads / SEO / PPC (audit T18, owner decision 2026-11-09). The
    # feed shows it as a badge; it never hides or drops the row. NULL = no marker.
    feed_tag = Column(String, nullable=True)

    # ── Enrichment: job details ───────────────────────────────────────────
    experience_level = Column(String, nullable=True)
    hours_per_week   = Column(String, nullable=True)
    duration         = Column(String, nullable=True)
    project_type     = Column(String, nullable=True)

    # ── Enrichment: activity ──────────────────────────────────────────────
    connects_required = Column(Integer, nullable=True)
    available_connects = Column(Integer, nullable=True)
    proposals = Column(String, nullable=True)
    last_viewed = Column(String, nullable=True)
    interviewing = Column(Integer, nullable=True)
    invites_sent = Column(Integer, nullable=True)
    unanswered_invites = Column(Integer, nullable=True)
    bid_high    = Column(Float, nullable=True)
    bid_average = Column(Float, nullable=True)
    bid_low     = Column(Float, nullable=True)
    geo_restriction = Column(String, nullable=True)
    # Where geo_restriction came from and when it was read (audit T20). The analyser
    # only treats "United States only" as a hard disqualifier when there is evidence
    # (the matched sentence / label) AND the read is under 24 h old; otherwise the
    # location is "unverified". NULL on rows written before T20.
    geo_evidence = Column(String, nullable=True)
    geo_read_at = Column(DateTime, nullable=True)
    # "Already hired: N" — count of freelancers the client has already hired for this job.
    # >0 is a strong negative signal: the client is mostly done filling the role.
    client_already_hired = Column(Integer, nullable=True)
    # Full job description scraped from the Upwork page (the bot's Telegram message
    # frequently truncates long postings — this preserves the complete text so the
    # analyser/generator never see a half-baked posting).
    description_full = Column(Text, nullable=True)
    # "Preferred qualifications" block — Upwork's SOFT filter (e.g. "Location: India").
    # Not a hard disqualifier; freelancers who don't meet it can still apply, and the
    # client sees a banner noting the gap. Captured so the analyser can flag the
    # mismatch without dropping the job's verdict to SKIP.
    preferred_qualifications = Column(Text, nullable=True)

    # ── Enrichment: client ────────────────────────────────────────────────
    hire_rate = Column(Integer, nullable=True)
    payment_verified = Column(Boolean, nullable=True)
    phone_verified = Column(Boolean, nullable=True)
    client_rating_score = Column(Float, nullable=True)
    client_review_count = Column(Integer, nullable=True)
    client_jobs_posted = Column(Integer, nullable=True)
    client_jobs_open = Column(Integer, nullable=True)
    client_hires = Column(Integer, nullable=True)
    client_active = Column(Integer, nullable=True)
    client_total_spent_detail = Column(String, nullable=True)
    client_avg_hourly_rate = Column(Float, nullable=True)
    client_hours_billed = Column(Integer, nullable=True)
    client_member_since = Column(String, nullable=True)
    client_company_size = Column(String, nullable=True)
    client_industry = Column(String, nullable=True)
    client_city = Column(String, nullable=True)
    client_reviews = Column(Text, nullable=True)
    screening_questions = Column(Text, nullable=True)
    enriched_at = Column(DateTime, nullable=True)

    # legacy field (kept for compat)
    client_rating = Column(String, nullable=True)

    # ── User actions ──────────────────────────────────────────────────────
    # Timestamp when Artem hid this job from the feed. NULL = visible. Lets him
    # dismiss noise without permanently deleting (can be restored from a Hidden
    # filter view in the dashboard).
    hidden_at = Column(DateTime, nullable=True, index=True)

    # Timestamp when Artem marked/starred this job (green tick) to come back to it
    # later. NULL = not marked. Surfaced via the "Starred" feed filter.
    starred_at = Column(DateTime, nullable=True, index=True)

    # When the OWNER first opened this job in Falcon Scout (POST /jobs/{id}/opened, Task 12, 2026-12-08).
    # Not `last_viewed`: that is Upwork's "client last viewed", scraped by the extension. NULL = never
    # opened, or opened before this column existed (no record was kept before 2026-12-08).
    opened_at = Column(DateTime, nullable=True)

    # ── Auto-enrichment bookkeeping ───────────────────────────────────────
    # The extension's background auto-enricher opens unenriched jobs in a hidden
    # Upwork tab and scrapes them. We count attempts (so a dead/expired/geo-blocked
    # URL that never POSTs back to /enrich isn't reopened forever) and stamp the
    # last attempt time (cooldown between retries). A successful scrape sets
    # enriched_at, which removes the job from the pending-enrich queue regardless.
    enrich_attempts        = Column(Integer, nullable=False, default=0)
    last_enrich_attempt_at = Column(DateTime, nullable=True)

    # ── Boost bid competition (scraped from /nx/proposals/job/~/apply/) ──────
    # JSON array of {rank, connects, age} dicts for top bidders in the
    # "Boost your proposal" table. Captured by apply.js as a second enrichment
    # pass. NULL = never captured.
    boost_bids_json        = Column(Text, nullable=True)
    boost_bids_captured_at = Column(DateTime, nullable=True)

    # ── Client website inspection (scraped via extension) ────────────────
    # Title, headings, and body excerpt from the client's website, scraped
    # on demand via the "Inspect Website" button in the proposal panel.
    website_url         = Column(Text, nullable=True)
    website_summary     = Column(Text, nullable=True)
    website_inspected_at = Column(DateTime, nullable=True)

    # ── Ahrefs Site Explorer snapshot ────────────────────────────────────
    # Scraped on demand via "Enrich with Ahrefs" button. Captures DR, organic
    # keywords, traffic, backlinks, ref. domains for the client's website so the
    # cover letter generator can personalise based on actual SEO health.
    ahrefs_domain      = Column(Text, nullable=True)
    ahrefs_summary     = Column(Text, nullable=True)
    ahrefs_data_json   = Column(Text, nullable=True)
    ahrefs_captured_at = Column(DateTime, nullable=True)

    # ── Analysis cache ────────────────────────────────────────────────────
    # Server-side cache of the most recent analyser run for this job.
    # Updated by POST /jobs/{id}/analysis (fire-and-forget from the frontend
    # after each analyse / analysis_rescan call). Used as a fallback when
    # saving a proposal without an explicit analysis_json in the request body.
    last_analysis_json = Column(Text, nullable=True)
    last_analysis_at   = Column(DateTime, nullable=True)

    # ── Job classification cache (pilot, 2026-08-26) ─────────────────────
    # Deterministic regex classifiers (isAuditJob, _postingAsksRate, etc.)
    # match keyword presence, not meaning — proven unreliable on negation
    # ("not looking for a generic audit" still matches /\baudit\b/) and on
    # novel phrasing. This caches a narrow, forced-choice LLM classification
    # of the posting instead: {"asks_for_rate": bool, "is_audit_request": bool}.
    # One call per job (cached here), not per generation. Updated by
    # POST /jobs/{id}/classification; read via GET /jobs/{id}/classification
    # (NOT via the `job` prop — see JobDetail.jsx generate() for why).
    job_classification_json = Column(Text, nullable=True)
    job_classification_at   = Column(DateTime, nullable=True)


class KBEntry(Base):
    """
    Knowledge Base entry. Single table backs every kind of knowledge the
    analyser / proposal generator / chat draws from:
      - manual notes
      - scraped pages (itforce.ua etc.)
      - sent proposals (auto-captured)
      - client replies
      - distilled chat takeaways
      - canonical user rules

    See DESIGN.md sections 5, 8 (Phase 2), and 12 for the full design.
    """

    __tablename__ = "kb_entries"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    # one of: manual | scraped | sent_proposal | client_reply | chat_transcript | rule | note
    type        = Column(String, nullable=False, default="manual", index=True)
    title       = Column(String, nullable=False)
    content     = Column(Text, nullable=False)
    # simple comma-separated tags for v1 (e.g. "ecom,pmax,case-study")
    tags        = Column(String, nullable=True, index=True)
    source_url  = Column(String, nullable=True)
    # nullable FK so proposal/reply entries can link back to the job they came from
    job_id      = Column(Integer, ForeignKey("jobs.id"), nullable=True, index=True)
    # Core flag: entries marked "core" are the always-on subset used by the
    # Rescan & Re-write action. Lets Artem curate a tight prompt-context without
    # the full KB blob. Rules are core by definition and always injected.
    is_core     = Column(Boolean, nullable=False, default=False, index=True)
    created_at  = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at  = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class Proposal(Base):
    """
    A proposal Artem wrote and saved for a specific Upwork job, with full
    outcome tracking. See DESIGN.md sections 6 and 8 (Phase 5) for design.

    job_snapshot_json captures the enriched Job state at the moment of save;
    the live Job row will continue to evolve (re-enrichments etc.), but the
    snapshot is what made this proposal contextually appropriate, so all
    similarity matching in Phase 7 runs against the snapshot.
    """

    __tablename__ = "proposals"

    id                 = Column(Integer, primary_key=True, autoincrement=True)
    job_id             = Column(Integer, ForeignKey("jobs.id"), nullable=False, index=True)
    sent_text          = Column(Text, nullable=False)
    # one of: draft | sent | viewed | replied | interviewing | hired
    #       | declined | ghosted | expired | withdrawn
    status             = Column(String, nullable=False, default="sent", index=True)
    sent_at            = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    status_updated_at  = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    client_reply_text  = Column(Text, nullable=True)
    contract_value     = Column(String, nullable=True)
    notes              = Column(Text, nullable=True)
    # JSON-serialized snapshot of the Job's enriched fields at save time.
    # Stored as TEXT to keep SQLite-friendly; api/main.py handles parse/dump.
    job_snapshot_json  = Column(Text, nullable=True)
    # Auto-captured from Upwork submit: bid amount (e.g. "4500") and currency (e.g. "USD")
    bid_amount         = Column(String, nullable=True)
    bid_currency       = Column(String, nullable=True)
    # Upwork's own numeric proposal id (from /nx/proposals/<id> — distinct from
    # the job's ~hex id). Captured when available at submit time (the post-
    # submit redirect sometimes lands on this exact URL) and used as the
    # primary, title-drift-immune match key for /proposal-status-sync — a
    # client editing the job post title after submission broke the title
    # fallback (see WORKLOG.md, job 12755). Nullable: older proposals and any
    # submit where Upwork redirected to the bare list instead won't have it.
    upwork_proposal_id = Column(String, nullable=True, index=True)
    # Did this engagement START with the client inviting Artem?
    #
    # A FLAG, not a status, and that distinction is the whole point. "invited"
    # used to be a value of `status`, where it lost every race: _STATUS_RANK
    # ranks invited (3) BELOW replied (2), and promotion never downgrades, so
    # the moment an invited client answered, the fact that they had invited him
    # was overwritten and gone. On 2026-10-11 the dashboard read "0 invited"
    # across all 324 proposals while Artem was looking at an invite in his
    # inbox. Being invited is not a funnel stage at all — it is how the
    # engagement began, orthogonal to sent/viewed/replied/hired, and true
    # forever once true. Stored separately so nothing can erase it.
    is_invited         = Column(Boolean, nullable=False, default=False, index=True)
    # Created by the sync rather than by Artem generating a letter here — an
    # invite or a proposal submitted directly on Upwork. Those have no sent_text
    # of ours, so outcome stats can count them while letter analysis skips them.
    auto_captured      = Column(Boolean, nullable=False, default=False)
    # When proposal was submitted on Upwork (captured from submit button detection)
    submitted_at       = Column(DateTime, nullable=True, index=True)
    # When the client FIRST wrote back in this thread — the moment that counts
    # as "a reply". Owner, 2026-10-16: "we count a reply ONLY the 1st message
    # from a NEW client … if someone replied a week ago and the conversation
    # continues this week, this shouldn't count as a new reply."
    #
    # status_updated_at cannot answer that: it holds the LATEST transition, so
    # every new message in an old thread re-dates the reply. Proposal 318's
    # first reply landed on Oct 11 (week 41) and its stamp read Oct 14, which
    # moved it into week 42. Preferably the client's own message timestamp read
    # off the thread; the detection time only when the thread was never read.
    #
    # WRITTEN ONCE. Nothing may overwrite a non-NULL value — that is the whole
    # point. NULL means "we do not know when they first replied", which is NOT
    # the same as "they replied this week": such a proposal counts in all-time
    # totals and in no weekly card.
    first_reply_at     = Column(DateTime, nullable=True, index=True)
    # Point-in-time snapshot of the analyser's verdict at proposal creation.
    # Immutable once set — never overwrite on update. Schema mirrors the
    # Analyser JSON response plus model/ran_at metadata:
    #   {"verdict":"APPLY","score":8,"summary":"...","reasons":[...],"flags":[...],"model":"...","ran_at":"..."}
    # NULL for historical captures where no contemporaneous analysis ran.
    analysis_json      = Column(Text, nullable=True)
    # T12 (record-only): what the owner could see when bidding, snapshotted at submit, immutable once set.
    # A value that changes over time is only taken if it was read BEFORE the submission (else NULL).
    boost_ladder_json  = Column(Text, nullable=True)       # [{rank, connects, age}] from jobs.boost_bids_json
    boost_ladder_at    = Column(DateTime, nullable=True)   # when that ladder was captured
    applicants_band    = Column(String, nullable=True)     # "<5" .. "50+"
    connects_bid       = Column(Integer, nullable=True)    # the connects bid (bid_amount when the currency is Connects)
    client_spend_band  = Column(String, nullable=True)
    title_has_audit    = Column(Boolean, nullable=True)
    # T13 (record-only): the style variant of the generated letter this proposal was sent from (generations.style_variant)
    style_variant      = Column(String, nullable=True)
    # Task 14 G (record-only, api/letters_experiment.py): the Short reply experiment. letter_variant is NOT
    # style_variant (that is the T13 opening-shape class). Copied from the linked generation at submit.
    letter_variant       = Column(String, nullable=True)    # "short_reply" | "standard"
    variant_suggested    = Column(String, nullable=True)    # what Falcon Scout suggested (jobs scored 5+)
    variant_reason       = Column(String, nullable=True)    # Task 19.2: "alternation" | "multi_part" (NULL = before 19.2)
    observation_source   = Column(String, nullable=True)    # "owner" | "generated" (Short reply only)
    first_line_rule      = Column(Integer, nullable=True)   # 1 price/scope/timing Qs, 2 agency replacement, 3 observation
    minutes_post_to_send = Column(Integer, nullable=True)   # job posted_date -> submitted_at
    boosted              = Column(Boolean, nullable=True)   # connects_bid > jobs.connects_required
    reply_quality        = Column(String, nullable=True)    # "qualified" | "polite" | "none"
    reply_quality_source = Column(String, nullable=True)    # "auto" | "manual"
    reply_first_sentence = Column(Text, nullable=True)      # first substantive sentence of the first reply
    # Task 22 (record-only, api/fit_spend.py): the Google Ads audit price the letter offered (150 / 300), whether the
    # owner wrote it past a fit warning ("Write anyway") and which warnings showed; the owner's manual hire record
    audit_price          = Column(Integer, nullable=True)
    fit_override         = Column(Boolean, nullable=True)
    fit_warnings         = Column(String, nullable=True)    # comma-joined codes: crowded, must_have, exec_below_floor, connects_over
    contract_type        = Column(String, nullable=True)    # "hourly" | "fixed" | "retainer" (with contract_value)
    hired_at             = Column(DateTime, nullable=True)  # when the owner marked it Hired
    created_at         = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at         = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class TokenUsage(Base):
    """
    One row per successful Claude API call. Used by the header usage chip to
    surface tokens and cost over the last 24h / current month. See DESIGN.md.
    """

    __tablename__ = "token_usage"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    ts             = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    # Logical source of the call: "analysis" | "proposal" | "chat" | "distill"
    # | "capture" | "pdf_parse" | "other"
    kind           = Column(String, nullable=False, index=True)
    model          = Column(String, nullable=False)
    input_tokens   = Column(Integer, nullable=False, default=0)
    output_tokens  = Column(Integer, nullable=False, default=0)
    # Cache hits / writes — captured when Anthropic returns them, so future
    # pricing analysis can break them out separately.
    cache_creation_input_tokens = Column(Integer, nullable=True)
    cache_read_input_tokens     = Column(Integer, nullable=True)


class Generation(Base):
    """
    A letter that landed in the textarea (generate, rescan or chat rewrite), recorded so the
    owner's edits can be measured (audit 2026-10-29, T10). RECORD-ONLY: nothing that builds a
    letter reads this table. /proposal-submitted links the latest generation made before the
    submission and fills proposal_id + edit_ratio (1 - difflib ratio of generated vs sent).
    digit_bomb_case and style_variant stay NULL until T13 / T22 fill them.
    """

    __tablename__ = "generations"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    job_id          = Column(Integer, nullable=False, index=True)
    ts              = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    # "generate" | "rescan" | "chat"
    kind            = Column(String, nullable=False)
    model           = Column(String, nullable=True)
    provider        = Column(String, nullable=True)      # "api" | "cli", from the server's current setting
    text            = Column(Text, nullable=False)
    fired_checks    = Column(Text, nullable=True)        # JSON list of the rule checks that fired in that run
    digit_bomb_case = Column(String, nullable=True)      # T22: the ledger case id the letter opened with
    digit_bomb_score = Column(Integer, nullable=True)    # T22: the auto match score (NULL = armed by hand, or no bomb)
    style_variant   = Column(String, nullable=True)      # T22: "digit-bomb" when a Digit Bomb opened the letter
    # Task 14 G (record-only): the Short reply experiment, see api/letters_experiment.py
    letter_variant     = Column(String, nullable=True)   # "short_reply" | "standard"; a chat edit inherits it
    variant_suggested  = Column(String, nullable=True)
    variant_reason     = Column(String, nullable=True)   # Task 19.2: "alternation" | "multi_part"
    observation_source = Column(String, nullable=True)
    first_line_rule    = Column(Integer, nullable=True)
    audit_price        = Column(Integer, nullable=True)  # Task 22: the Google Ads audit price the letter offers (150 / 300)
    fit_override       = Column(Boolean, nullable=True)  # Task 22: written past a fit warning ("Write anyway")
    fit_warnings       = Column(String, nullable=True)   # Task 22: the warning codes the panel showed
    proposal_id     = Column(Integer, nullable=True, index=True)
    edit_ratio      = Column(Float, nullable=True)


class RuleViolation(Base):
    """
    Telemetry: one row per rule/guard that FIRED during a generation or
    analysis (DESIGN.md §16, Phase C). Lets us see which rules actually get
    violated most, so hardening is data-driven instead of reactive.
    """

    __tablename__ = "rule_violations"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    ts         = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    job_id     = Column(Integer, nullable=True, index=True)
    # "generator" | "analyser"
    surface    = Column(String, nullable=False, index=True)
    # The pre-check / guard name, e.g. "wrongAuditOfferOnLaunch",
    # "irrelevantCaseOnRegulated", "vapeOnPpcOnlyJob", or an analyser flag key.
    check_name = Column(String, nullable=False, index=True)


class FeedDrop(Base):
    """A posting the API feed fetched and then FILTERED OUT, and why (audit T18).

    Nothing recorded drops before this, so a miss could not be noticed from inside
    the app: the 2026-10-29 coverage audit had to be done by hand against Upwork's
    own search. Feed Settings now shows the last 24 h grouped by reason, each title
    linking to Upwork, so a wrongly dropped in-lane job is visible in seconds.

    One row per posting (upsert on upwork_job_id: a posting that keeps showing up
    keeps its row, with the newest reason and `fetched_at`). Kept for 7 days.
    """

    __tablename__ = "feed_drops"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    upwork_job_id = Column(String, nullable=False, unique=True, index=True)
    title         = Column(String, nullable=True)
    # e.g. "no-keyword-in-text", "stopword:meta ads", "hourly<25", "fixed<100",
    # "unverified-payment", "posted>72h", "country:india"
    reason        = Column(String, nullable=False, index=True)
    posted_date   = Column(String, nullable=True)
    fetched_at    = Column(DateTime, nullable=False, index=True,
                           default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class SyncRun(Base):
    """One row per proposal-status sync ATTEMPT, including ones that matched nothing.

    Owner audit, 2026-08-31: nothing anywhere recorded that a sync had run, so a
    sync that executed and matched zero rows was indistinguishable in this
    database from a sync that never executed at all. That is what made an
    11.6-day total blackout in view detection (2026-08-14 -> 2026-08-26, 27
    submitted proposals, 19 of them during heavy active bidding) impossible to
    notice at the time and impossible to root-cause afterwards -- and it is why
    every engagement number the tool reports is currently unfalsifiable: "no
    views" and "no measurement" look the same.

    One row per run turns that into a checkable claim. `rows_scraped` == 0 over
    consecutive runs means the scraper is broken; no rows at all for a day means
    the sync is not firing; `scroll_json` shows whether the virtualised list
    actually expanded (see loadEntireProposalsList in proposal.js) or whether the
    old rank-9 blind spot is still in play.
    """

    __tablename__ = "sync_runs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    ts           = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    # Which sync leg reported: "proposals-list", "messages", ...
    leg          = Column(String, nullable=False, index=True)
    rows_scraped = Column(Integer, nullable=False, default=0)
    matched      = Column(Integer, nullable=False, default=0)
    not_matched  = Column(Integer, nullable=False, default=0)
    newly_viewed = Column(Integer, nullable=False, default=0)
    # JSON blob of the scraper's list-load stats (startCount/endCount/passes/grew).
    scroll_json  = Column(Text, nullable=True)
    # What Upwork itself says exists: the "(94)" in "Submitted proposals (94)",
    # read by the extension (5.16+) or, for older runs, parsed out of
    # scroll_json.pager.section.headText. Audit 2026-10-29 T5: rows_scraped alone
    # cannot say whether a run read everything, and runs reading 19 of 90 looked
    # like successes. NULL for runs where the count was not available (messages
    # leg, failures, pre-T5 runs that did not record the header).
    header_count = Column(Integer, nullable=True)
    # rows_scraped / header_count, rounded to 4 places. < 0.8 means the run
    # missed more than a fifth of the list (T6 turns that into an alert).
    coverage     = Column(Float, nullable=True)


def init_db(database_url: str):
    engine = create_engine(database_url, echo=False)
    # SQLite concurrency (2026-08-27): the app has real concurrent write load
    # -- background auto-enrichment continuously saves results for many jobs
    # while the user is simultaneously interacting (Ahrefs/website-inspect
    # saves, proposal submits, etc.), all against ONE file. The default
    # rollback-journal mode ("delete") takes a broader lock for the duration
    # of a write, so a second writer arriving mid-transaction can hit
    # "database is locked" once contention outlasts the ~5s default busy
    # timeout -- confirmed reproducible (isolated test, two threads, one
    # holding a write transaction open past the timeout while a second tries
    # to write). That was the actual root cause of a "Website scrape timed
    # out" report: the scrape itself succeeded, but the save-to-DB step hit
    # exactly this, and the resulting unhandled OperationalError produced a
    # plain-text 500 the frontend couldn't parse as JSON, so it never learned
    # the save had happened -- see save_website_inspect's try/except in
    # api/main.py for the other half of this fix. WAL mode lets readers
    # proceed without blocking on a writer (and vice versa within limits),
    # which is SQLite's own recommended mode for this access pattern; it's
    # persisted in the database file itself, so re-applying on every startup
    # is a no-op once already set. busy_timeout is per-CONNECTION, not
    # persistent, so it's applied via the "connect" event below rather than
    # once here, ensuring every connection drawn from the pool gets it, not
    # just the first one.
    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=15000")
            cursor.close()
    Base.metadata.create_all(engine)
    return engine

