"""Metro storage: its own declarative base, the eleven metro_* tables, migrations, settings.

Same SQLite file as the Upwork side (one FastAPI process, one DB, METRO_PLAN.md
"Architecture"), resolved exactly the way api/main.py resolves it, but through its own
engine so nothing here imports api/main.py (hard rule: no Metro code in main.py beyond
mounting the router).

Migrations: create_all adds missing tables; `migrate()` then adds any column a model has
and the table lacks (ALTER TABLE ADD COLUMN, nullable). It only ever touches tables whose
name starts with `metro_`; the `jobs` and `proposals` tables are never altered.

Timestamps are naive UTC, like the rest of the app.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from dotenv import load_dotenv
from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint, create_engine, event, inspect)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_VERSION = 8


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MetroBase(DeclarativeBase):
    pass


class MetroCampaign(MetroBase):
    __tablename__ = "metro_campaigns"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False, index=True)          # agency | niche
    region = Column(String, nullable=True)                       # e.g. US/CA, EU
    month = Column(String, nullable=True)                        # YYYY-MM (niche campaigns run one per month)
    status = Column(String, nullable=False, default="draft", index=True)  # draft | active | paused | done
    brief_json = Column(Text, nullable=True)                     # niche / agency brief: who, pains, case tags, do-not-claim
    offer = Column(Text, nullable=True)
    launch_kit_json = Column(Text, nullable=True)                # the "package" the campaign runs with (Phase 1, step 7)
    checklist_json = Column(Text, nullable=True)                 # manual launch steps, each with the date it was done
    started_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroCompany(MetroBase):
    __tablename__ = "metro_companies"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, index=True)
    name_key = Column(String, nullable=True, index=True)          # normalized name (companies are matched on it)
    domain = Column(String, nullable=True, unique=True)
    domain_source = Column(String, nullable=True)                # csv | email-finder | ai-lookup | linkedin | linkedhelper | email-domain | name-pattern
    linkedin_url = Column(String, nullable=True, index=True)
    industry = Column(String, nullable=True)
    country = Column(String, nullable=True)
    # Dated snapshots (each JSON blob + when it was taken). Never overwritten by an older read.
    website_scan_json = Column(Text, nullable=True)
    website_scan_at = Column(DateTime, nullable=True)
    pagespeed_json = Column(Text, nullable=True)
    pagespeed_at = Column(DateTime, nullable=True)
    ads_json = Column(Text, nullable=True)
    ads_at = Column(DateTime, nullable=True)
    gbp_json = Column(Text, nullable=True)
    gbp_at = Column(DateTime, nullable=True)
    ahrefs_json = Column(Text, nullable=True)
    ahrefs_at = Column(DateTime, nullable=True)
    linkedin_page_json = Column(Text, nullable=True)
    linkedin_page_at = Column(DateTime, nullable=True)
    linkedin_jobs_json = Column(Text, nullable=True)            # P6 Part F: the company's LinkedIn Jobs page (openings, titles)
    linkedin_jobs_at = Column(DateTime, nullable=True)
    enrich_tried_at = Column(DateTime, nullable=True)            # an enrichment pass was attempted (F1: "not enriched yet")
    logo_data = Column(Text, nullable=True)                      # P3b: a small logo thumbnail as a data: URL (<= ~20 KB), from the site
    logo_source = Column(String, nullable=True)                  # apple-touch-icon | og:image | icon | linkedin | linkedhelper
    domain_tried_json = Column(Text, nullable=True)              # F2: the domain finder's trail, {"at", "steps": [{step, result, ...}]}
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroLead(MetroBase):
    __tablename__ = "metro_leads"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(Integer, ForeignKey("metro_campaigns.id"), nullable=True, index=True)
    company_id = Column(Integer, ForeignKey("metro_companies.id"), nullable=True, index=True)
    full_name = Column(String, nullable=True)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    title = Column(String, nullable=True)
    location = Column(String, nullable=True)
    profile_url = Column(String, nullable=True, index=True)
    member_id = Column(String, nullable=True, index=True)
    email = Column(String, nullable=True, index=True)
    email_verified = Column(Boolean, nullable=False, default=False)
    email_source = Column(String, nullable=True)
    persona_score = Column(Float, nullable=True)                 # layer 0 (CSV only)
    fit_score = Column(Float, nullable=True)                     # layer 1 (business fit)
    deep_score = Column(Float, nullable=True)                    # layer 2 (Ahrefs, company page)
    score_notes_json = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="new", index=True)
    current_cycle = Column(Integer, nullable=False, default=1)
    source_file = Column(String, nullable=True)
    raw_json = Column(Text, nullable=True)                       # the imported CSV row, as read
    # Phase 1 (import, dedup, layer 0)
    company_name = Column(String, nullable=True)
    profile_key = Column(String, nullable=True, index=True)      # normalized LinkedIn profile URL
    name_company_key = Column(String, nullable=True, index=True)
    list_source = Column(String, nullable=True)                  # which Sales Navigator seat / Linked Helper instance
    import_id = Column(Integer, ForeignKey("metro_imports.id"), nullable=True, index=True)
    invite_status = Column(String, nullable=False, default="none", index=True)   # none | invited | connected
    invited_at = Column(DateTime, nullable=True)
    connected_at = Column(DateTime, nullable=True)
    email_type = Column(String, nullable=True)                   # personal | business, as Linked Helper reports it
    persona_verdict = Column(String, nullable=True)              # keep | review | junk
    persona_locked = Column(Boolean, nullable=False, default=False)   # a person's own decision, rescoring never flips it
    suppressed_reason = Column(String, nullable=True)
    # Phase 2
    prior_contact_reason = Column(String, nullable=True)         # a soft suppression hit (previously contacted)
    email_status = Column(String, nullable=True)                 # unverified | domain_ok | verified | invalid
    email_checked_at = Column(DateTime, nullable=True)
    # P7 Part A item 3: "I verified it" by hand (who and when). A catch-all address is NOT a channel until this is set (emailfinder);
    # review with the 25 Dec email-verification decision.
    email_verified_by = Column(String, nullable=True)
    email_verified_at = Column(DateTime, nullable=True)
    shortlisted = Column(Boolean, nullable=False, default=False)
    enriched_at = Column(DateTime, nullable=True)
    # F3 (Linked Helper "Data Enrichment" badges); None = the file did not say
    open_profile = Column(Boolean, nullable=True)                # an Open Profile can get a free InMail (nothing sends from this yet)
    premium = Column(Boolean, nullable=True)
    hiring = Column(Boolean, nullable=True)
    job_seeker = Column(Boolean, nullable=True)
    # Phase 3: the company is one account. One primary contact (best persona) gets the chain; the others are held as
    # "same company" until the primary's chain ends; a reply from anyone stops all of them (accounts.py).
    account_role = Column(String, nullable=True)                 # primary | held (None = not decided yet)
    primary_lead_id = Column(Integer, nullable=True)             # for a held lead: the company's primary contact
    chain_track = Column(String, nullable=True)                  # linkedin_first | email_first (chains.py)
    chain_written_at = Column(DateTime, nullable=True)
    chain_approved_at = Column(DateTime, nullable=True)          # Approve, or "Send anyway" (then send_anyway_at on the touches)
    chain_json = Column(Text, nullable=True)                     # the writer's notes: summary, plan, chain-level check flags
    stopped_reason = Column(String, nullable=True)               # a reply (from this lead or a colleague) stopped every channel
    case_choice_id = Column(Integer, nullable=True)              # P3b: the case Oleh picked with "Change case" (kept across rewrites)
    wave_json = Column(Text, nullable=True)
    # P6 Part C: the two-line check (agency, then direct) for a lead the agency line rejects (linecheck.py)
    line_json = Column(Text, nullable=True)                      # P6: the rest between waves (waves.py): re-read date, finished cycles
    # P11 Part A 2: "Exclude from sending" (handmark.py): {on, reason, note, at, undo} - the person is never written to until "Include again"
    excluded_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroHook(MetroBase):
    """The ledger: one stored fact, where it came from and when; the touch that used it.

    Phase 3: a hook is about the COMPANY (scope `company`, lead_id NULL, written once and shared by every lead of that
    company) or about one PERSON (scope `person`, lead_id set). `kind` is one of hooks.KINDS and is enforced by segment
    (agency campaigns refuse the "audit of their own site" kinds). Rows written before Phase 3 have no scope (per lead)."""
    __tablename__ = "metro_hooks"
    id = Column(Integer, primary_key=True, autoincrement=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=True, index=True)
    company_id = Column(Integer, ForeignKey("metro_companies.id"), nullable=True, index=True)
    fact = Column(Text, nullable=False)
    source_field = Column(String, nullable=False)                # the stored field that supports it
    source_ref = Column(String, nullable=True)                   # URL or snapshot it was read from
    seen_at = Column(DateTime, nullable=False)                   # the fact's date (SEEN), never assumed
    kind = Column(String, nullable=True)
    cycle = Column(Integer, nullable=False, default=1)
    used_touch_id = Column(Integer, ForeignKey("metro_touches.id"), nullable=True, index=True)
    scope = Column(String, nullable=True, index=True)            # company | person (None = written before Phase 3)
    evidence_json = Column(Text, nullable=True)                  # the cited evidence items (path, value, date) as the hook was written
    campaign_id = Column(Integer, nullable=True, index=True)     # the campaign whose brief it was written for
    created_at = Column(DateTime, default=utcnow)


class MetroTouch(MetroBase):
    __tablename__ = "metro_touches"
    __table_args__ = (UniqueConstraint("lead_id", "cycle", "step", "channel", name="uq_metro_touch_step"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=False, index=True)
    cycle = Column(Integer, nullable=False, default=1)
    step = Column(Integer, nullable=False)
    channel = Column(String, nullable=False)                     # linkedin | email
    subject = Column(String, nullable=True)
    body = Column(Text, nullable=True)
    checks_json = Column(Text, nullable=True)                    # results of the code checks
    checks_passed = Column(Boolean, nullable=True)
    send_anyway_at = Column(DateTime, nullable=True)             # "Send anyway", with its date
    status = Column(String, nullable=False, default="draft", index=True)  # draft | scheduled | sent | unconfirmed | failed | cancelled
    scheduled_at = Column(DateTime, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    message_id = Column(String, nullable=True)
    in_reply_to = Column(String, nullable=True)
    thread_ref = Column(String, nullable=True)
    # Phase 3 (chain writer)
    day = Column(Integer, nullable=True)                         # day of the chain this touch goes out (0 = the start of its track)
    hook_ids_json = Column(Text, nullable=True)                  # the ledger hooks this touch uses
    case_link_id = Column(Integer, nullable=True)                # the case page attached BY CODE (never written by the model)
    model_body = Column(Text, nullable=True)                     # what the model wrote, before any edit
    edited_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroSender(MetroBase):
    """LinkedIn accounts and mailboxes. Holds no secrets: passwords are never stored here."""
    __tablename__ = "metro_senders"
    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String, nullable=False)                        # linkedin | email
    label = Column(String, nullable=False)
    account_ref = Column(String, nullable=True)                  # profile URL or mailbox address
    role = Column(String, nullable=False, default="scraper")     # messenger | scraper
    chrome_profile = Column(String, nullable=True)
    daily_cap = Column(Integer, nullable=True)
    weekly_cap = Column(Integer, nullable=True)
    hourly_cap = Column(Integer, nullable=True)
    counter_date = Column(String, nullable=True)                 # YYYY-MM-DD (Kyiv) the counters below belong to
    sent_today = Column(Integer, nullable=False, default=0)
    visits_today = Column(Integer, nullable=False, default=0)
    active = Column(Boolean, nullable=False, default=True)
    # P5: a mailbox's settings (host, ports, security, user, test addresses, daily cap, signature, warm-up start, sweep position) or
    # a LinkedIn account's caps and tallies. Never a password: that lives in .env only (mail/mailboxes.py).
    config_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroMailCampaign(MetroBase):
    """P5: an EMAIL campaign (the Email Wizard's card): the approved chains of a Metro campaign picked on the Leads page, sent from
    one mailbox. Its rows are the email touches of these leads; nothing is copied, so an edit in Review chains is what goes out."""
    __tablename__ = "metro_mail_campaigns"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(Integer, ForeignKey("metro_campaigns.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    sender_id = Column(Integer, ForeignKey("metro_senders.id"), nullable=True)
    lead_ids_json = Column(Text, nullable=False, default="[]")
    max_per_run = Column(Integer, nullable=False, default=10)
    status = Column(String, nullable=False, default="active")    # active | archived
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroMailSchedule(MetroBase):
    """P5: "Schedule at <Kyiv time>" (DevScout's gmail-scheduler): the send done by the backend at that time, from a SNAPSHOT of what
    was due; skipped when the chain changed; never runs while the app is not running (missed past the catch-up window)."""
    __tablename__ = "metro_mail_schedules"
    id = Column(Integer, primary_key=True, autoincrement=True)
    mail_campaign_id = Column(Integer, ForeignKey("metro_mail_campaigns.id"), nullable=False, index=True)
    run_at = Column(DateTime, nullable=False)                    # UTC
    status = Column(String, nullable=False, default="pending", index=True)  # pending | running | partial | done | skipped | missed | cancelled | failed
    max_per_run = Column(Integer, nullable=False, default=10)
    keep_going = Column(Boolean, nullable=False, default=True)
    snapshot_json = Column(Text, nullable=False, default="{}")  # {touch_id: fingerprint} of what was planned
    reason = Column(Text, nullable=True)
    sent = Column(Integer, nullable=False, default=0)
    next_check_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    finished_at = Column(DateTime, nullable=True)


class MetroSpamTest(MetroBase):
    """P7 Part B: the pre-campaign spam test (METRO_PLAN Phase 4 item 6). One real E1 of the campaign, rendered exactly as it goes,
    sent to Oleh's check addresses; where it landed (by hand, or read from a check mailbox over IMAP) gives the verdict. A pass is
    valid 7 days for one Metro campaign + one mailbox, and only while the mailbox settings and the campaign's E1 shape are unchanged
    (mail/spamtest.py). The newest row of a campaign + mailbox is the one that counts."""
    __tablename__ = "metro_spam_tests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(Integer, ForeignKey("metro_campaigns.id"), nullable=False, index=True)
    mail_campaign_id = Column(Integer, ForeignKey("metro_mail_campaigns.id"), nullable=True, index=True)
    sender_id = Column(Integer, ForeignKey("metro_senders.id"), nullable=False, index=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=True)
    touch_id = Column(Integer, ForeignKey("metro_touches.id"), nullable=True)
    subject = Column(Text, nullable=True)
    shape = Column(String, nullable=True)                        # the campaign's E1 shape when the test was sent
    box = Column(String, nullable=True)                          # the mailbox settings fingerprint when the test was sent
    sent_to_json = Column(Text, nullable=False, default="[]")    # [{"to", "message_id", "sent_at", "error"}]
    results_json = Column(Text, nullable=False, default="{}")    # {address: {"folder", "how", "auth", "note", "at"}}
    checks_json = Column(Text, nullable=False, default="[]")     # the free checks: DNS and the message itself
    verdict = Column(String, nullable=False, default="sending", index=True)  # sending | pending | pass | warning | refuse
    reason = Column(Text, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)               # Promotions: Oleh confirmed and may start
    decided_at = Column(DateTime, nullable=True)
    valid_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class MetroAudit(MetroBase):
    """P7 Part C: the mini-audit draft of a Direct-line lead (METRO_PLAN Phase 6 item 3), drafted by rule from what Metro already
    stored (audit.py), finished by the team. `auto_json` is Metro's draft (redrawn on demand); the team's changes live apart
    (`edits_json` per line id, `extra_json` per section) so a redraw never loses them."""
    __tablename__ = "metro_audits"
    id = Column(Integer, primary_key=True, autoincrement=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=False, unique=True)
    company_id = Column(Integer, nullable=True, index=True)
    campaign_id = Column(Integer, nullable=True, index=True)
    status = Column(String, nullable=False, default="draft")     # draft | finished | sent
    sent_on = Column(String, nullable=True)                      # YYYY-MM-DD (Kyiv) when it went
    auto_json = Column(Text, nullable=False, default="{}")       # Metro's draft: {section: [{id, text, source, at, kind, ...}]}
    edits_json = Column(Text, nullable=False, default="{}")      # {line id: new text | null (removed)}
    extra_json = Column(Text, nullable=False, default="{}")      # {section: [text]} lines the team added
    note = Column(Text, nullable=True)                           # the team's opening note
    case_link_id = Column(Integer, ForeignKey("metro_case_links.id"), nullable=True)
    drafted_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroLiCampaign(MetroBase):
    """P5 Part B: a LinkedIn Wizard campaign: the approved chains of CONNECTED leads of a Metro campaign, sent from one messenger
    account by Metro's extension (DevScout's engine). Kept after launch (the menu on the left keeps every campaign)."""
    __tablename__ = "metro_li_campaigns"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(Integer, ForeignKey("metro_campaigns.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    sender_id = Column(Integer, ForeignKey("metro_senders.id"), nullable=True)
    lead_ids_json = Column(Text, nullable=False, default="[]")
    status = Column(String, nullable=False, default="active")    # active | archived
    created_at = Column(DateTime, default=utcnow)


class MetroLiBatch(MetroBase):
    """P5 Part B: one LAUNCH (one step, one confirmation) or one reply check, handed to the extension of the campaign's account.
    items_json: [{"id", "touch_id", "lead_id", "url", "name", "company", "text", "status", "detail"}]; the extension reports back."""
    __tablename__ = "metro_li_batches"
    id = Column(Integer, primary_key=True, autoincrement=True)
    li_campaign_id = Column(Integer, ForeignKey("metro_li_campaigns.id"), nullable=False, index=True)
    sender_id = Column(Integer, ForeignKey("metro_senders.id"), nullable=False, index=True)
    mode = Column(String, nullable=False)                        # send | dry | replies
    step = Column(Integer, nullable=True)                        # L1..L3 (send / dry)
    status = Column(String, nullable=False, default="queued", index=True)   # queued | taken | done | stopped | cancelled
    items_json = Column(Text, nullable=False, default="[]")
    report_json = Column(Text, nullable=True)                    # the extension's last run snapshot (no message text)
    created_at = Column(DateTime, default=utcnow)
    taken_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


@event.listens_for(MetroLead.email, "set", active_history=True)
def _p7_email_changed(lead, value, old, _initiator):
    """P7: "I verified it" belongs to ONE address: a different address (an import, Hunter, the webhook) clears who and when."""
    if not isinstance(old, str):                  # a new row, or no address before: nothing to clear
        return
    if old.strip().lower() != str(value or "").strip().lower():
        lead.email_verified_by = None
        lead.email_verified_at = None


class MetroCrmCard(MetroBase):
    """P5 (the minimum of METRO_PLAN's "CRM and reminders" the reply handling needs): one card per company that replied. A real reply
    on either channel creates it or moves it to Replied and suggests a temperature; an auto-reply never does; an opt-out never gets
    one (hard suppression instead). The CRM tab lists them. Prospect cards (top 15%), reminders and the 12-month archive come later."""
    __tablename__ = "metro_crm_cards"
    id = Column(Integer, primary_key=True, autoincrement=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=False, unique=True)
    company_id = Column(Integer, nullable=True, index=True)
    stage = Column(String, nullable=False, default="replied")    # prospect | replied
    temperature = Column(String, nullable=True)                  # cold | warm | hot (accepted with a click)
    temperature_suggested = Column(String, nullable=True)
    channel = Column(String, nullable=True)                      # the channel of the last reply
    last_reply_at = Column(DateTime, nullable=True)
    last_snippet = Column(Text, nullable=True)
    triage_tag = Column(String, nullable=True)                   # DevScout's triage: interested | question | not_interested | wrong_person | unclear
    archived = Column(Boolean, nullable=False, default=False)
    # P6 Part E (crm.py): the full card. One card per COMPANY (lead_id = the person the conversation is with); Prospect cards for
    # the top 15% of fit with 2+ hooks; a next step with its due day (Kyiv), dated notes, the temperature Oleh set; archived after
    # 12 months with no reply (hidden, history kept, never deleted); `seen_at` = Oleh opened it after the last reply (the CRM dot).
    campaign_id = Column(Integer, nullable=True, index=True)
    next_step = Column(Text, nullable=True)
    next_due = Column(String, nullable=True)                     # YYYY-MM-DD (Kyiv)
    notes_json = Column(Text, nullable=True)                     # [{"at": iso, "text": ...}], newest last
    temperature_at = Column(DateTime, nullable=True)
    archived_at = Column(DateTime, nullable=True)
    archived_reason = Column(String, nullable=True)
    seen_at = Column(DateTime, nullable=True)
    # P7 Part A item 2: who set the next step: "default" (the Prospect card's "Look at them: reach out personally?", Metro keeps
    # its date) | "oleh" (his own; Metro never touches it again, an empty one included) | None (none yet). `next_step_held` = why
    # the default's date waits (a wave or a rest runs for the company).
    next_step_origin = Column(String, nullable=True)
    # P11 Part B (DevScout 36d, 39): the contact a reply suggests (the person they point to, or the colleague who answered for a lead who
    # left): {"name", "email", "why"}; `no_answer_at` = a card Oleh had touched got a no ("Their answer was a no: archive?" until Archive / Keep).
    suggested_contact_json = Column(Text, nullable=True)
    no_answer_at = Column(DateTime, nullable=True)
    next_step_held = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class MetroSendLog(MetroBase):
    """Every send attempt and its outcome. Fail-closed: written BEFORE the send is tried."""
    __tablename__ = "metro_send_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    idempotency_key = Column(String, nullable=False, unique=True)  # lead + cycle + step + channel
    sender_id = Column(Integer, ForeignKey("metro_senders.id"), nullable=True, index=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=True, index=True)
    touch_id = Column(Integer, ForeignKey("metro_touches.id"), nullable=True, index=True)
    channel = Column(String, nullable=False)
    test_mode = Column(Boolean, nullable=False, default=True)
    outcome = Column(String, nullable=False, default="pending", index=True)  # pending | sent | failed | unconfirmed | refused
    detail = Column(Text, nullable=True)
    message_id = Column(String, nullable=True)
    attempted_at = Column(DateTime, default=utcnow)
    finished_at = Column(DateTime, nullable=True)


class MetroReply(MetroBase):
    __tablename__ = "metro_replies"
    id = Column(Integer, primary_key=True, autoincrement=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=True, index=True)
    touch_id = Column(Integer, ForeignKey("metro_touches.id"), nullable=True, index=True)
    channel = Column(String, nullable=False)
    kind = Column(String, nullable=False)                        # reply | auto_reply | bounce | opt_out
    received_at = Column(DateTime, nullable=True)
    message_id = Column(String, nullable=True)
    snippet = Column(Text, nullable=True)
    stopped_json = Column(Text, nullable=True)                   # what it stopped (channels, touches)
    created_at = Column(DateTime, default=utcnow)


class MetroSuppression(MetroBase):
    """Never write to these. Entries are added and marked, never deleted by an import."""
    __tablename__ = "metro_suppression"
    __table_args__ = (UniqueConstraint("kind", "value", name="uq_metro_suppression_kind_value"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String, nullable=False, index=True)            # member_id | profile_url | email | domain | company | upwork_job
    value = Column(String, nullable=False)                       # normalized (see suppression.normalize)
    scope = Column(String, nullable=False)                       # person | company | address
    reason = Column(String, nullable=True)
    source = Column(String, nullable=True)                       # file name or "proposals"
    note = Column(Text, nullable=True)
    # Phase 2: hard = never contact (IT Force clients, opt-outs, bounced addresses, approved Upwork domains);
    # soft = "previously contacted" (the already_contacted list): kept out of new invite lists, but a lead
    # imported from our own Linked Helper campaign export keeps its invited/connected status and stays usable.
    strength = Column(String, nullable=False, default="hard", index=True)
    created_at = Column(DateTime, default=utcnow)


class MetroCaseLink(MetroBase):
    """A KB case study's English URL and industry tags. The KB table itself is untouched."""
    __tablename__ = "metro_case_links"
    id = Column(Integer, primary_key=True, autoincrement=True)
    url = Column(String, nullable=False, unique=True)
    title = Column(String, nullable=True)
    industry_tags = Column(String, nullable=True)                # comma-separated
    kb_entry_id = Column(Integer, nullable=True)                 # kb_entries.id, read-only reference
    service_tags = Column(String, nullable=True)                 # Phase 3: PPC, SEO, SMM ... (the site's service categories)
    country = Column(String, nullable=True)
    task = Column(Text, nullable=True)                           # the case card's one-line task
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    # P8 (8-15 Dec): what the case PAGE says (client and results), the case identity and the writer's English wording
    client_name = Column(String, nullable=True)                  # the name the case page shows ("fridgefix"); NDA pages too
    client_domain = Column(String, nullable=True)                # the client's site from the case page ("fridgefix.us")
    client_line = Column(String, nullable=True)                  # the page's one line on the client ("Refrigerator Repair ... CA")
    results_json = Column(Text, nullable=True)                   # [{"label": "Conversions", "value": "+1405%"}] from the page
    page_read_at = Column(DateTime, nullable=True)
    description = Column(String, nullable=True)                  # SHORT English wording the writer must use ("a ... repair service")
    description_source = Column(String, nullable=True)           # "generated" (P8 seed / page read) | "edited" (Oleh)
    sectors = Column(String, nullable=True)                      # comma-separated cases.NICHE_TAGS keys this case is proof for
    excluded_at = Column(DateTime, nullable=True)                # Oleh's "Excluded": never offered, never linked
    excluded_reason = Column(String, nullable=True)


class MetroImport(MetroBase):
    """One CSV import into a campaign: what was read and what happened to each row. Holds no lead data."""
    __tablename__ = "metro_imports"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(Integer, ForeignKey("metro_campaigns.id"), nullable=False, index=True)
    filename = Column(String, nullable=True)
    file_sha256 = Column(String, nullable=True, index=True)
    list_source = Column(String, nullable=True)
    delimiter = Column(String, nullable=True)
    rows_read = Column(Integer, nullable=False, default=0)
    result_json = Column(Text, nullable=True)                    # counts per outcome + the columns used
    created_at = Column(DateTime, default=utcnow)


class MetroSuppressionCandidate(MetroBase):
    """A suppression entry PROPOSED by Upwork-derived data. Nothing is suppressed until Oleh approves it."""
    __tablename__ = "metro_suppression_candidates"
    __table_args__ = (UniqueConstraint("kind", "value", name="uq_metro_supp_cand_kind_value"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String, nullable=False)                        # domain
    value = Column(String, nullable=False)                       # normalized
    source = Column(String, nullable=True)                       # proposals
    evidence = Column(Text, nullable=True)                       # where the domain was named
    decision = Column(String, nullable=False, default="pending", index=True)   # pending | approved | rejected
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class MetroScrapeJob(MetroBase):
    """Work for a browser extension (Phase 2): a LinkedIn profile or company page, a Google Ads Transparency
    lookup, a Google Business Profile read, an Ahrefs read. The backend decides who gets what, and when."""
    __tablename__ = "metro_scrape_jobs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String, nullable=False, index=True)            # linkedin_profile | linkedin_company | linkedin_jobs | ads_transparency | gbp | ahrefs | website
    target = Column(String, nullable=False)                      # URL, or the domain / search text
    company_id = Column(Integer, ForeignKey("metro_companies.id"), nullable=True, index=True)
    lead_id = Column(Integer, ForeignKey("metro_leads.id"), nullable=True, index=True)
    campaign_id = Column(Integer, ForeignKey("metro_campaigns.id"), nullable=True, index=True)
    status = Column(String, nullable=False, default="queued", index=True)   # queued | leased | done | failed | cancelled
    sender_id = Column(Integer, ForeignKey("metro_senders.id"), nullable=True)   # the account that took it
    lease_until = Column(DateTime, nullable=True)
    result_json = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    finished_at = Column(DateTime, nullable=True)


class MetroVisitLog(MetroBase):
    """Every LinkedIn page visit the backend authorised (audit; the daily counter lives on metro_senders)."""
    __tablename__ = "metro_visit_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    sender_id = Column(Integer, ForeignKey("metro_senders.id"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("metro_scrape_jobs.id"), nullable=True)
    kind = Column(String, nullable=False)
    target = Column(String, nullable=True)
    day = Column(String, nullable=False, index=True)             # YYYY-MM-DD (Kyiv)
    week_mode = Column(String, nullable=False)
    at = Column(DateTime, default=utcnow)


class MetroLhPending(MetroBase):
    """P4a: a person Linked Helper sent to Metro's webhook who matches no lead of any campaign. Never added to a campaign by
    itself: the Import card shows "N people from Linked Helper not in any campaign" and Oleh adds or dismisses them. One row per
    person (`person_key`: member id, else profile, else email); the same person sent again updates the row."""
    __tablename__ = "metro_lh_pending"
    id = Column(Integer, primary_key=True, autoincrement=True)
    person_key = Column(String, nullable=False, unique=True)
    full_name = Column(String, nullable=True)
    title = Column(String, nullable=True)
    company_name = Column(String, nullable=True)
    email = Column(String, nullable=True)
    profile_url = Column(String, nullable=True)
    member_id = Column(String, nullable=True, index=True)
    invite_status = Column(String, nullable=True)
    row_json = Column(Text, nullable=True)                       # the flattened row, as the CSV import would read it
    calls = Column(Integer, nullable=False, default=1)
    status = Column(String, nullable=False, default="pending", index=True)   # pending | added | matched | dismissed
    lead_id = Column(Integer, nullable=True)                     # once added or matched
    first_at = Column(DateTime, default=utcnow)
    last_at = Column(DateTime, default=utcnow)


class MetroSetting(MetroBase):
    __tablename__ = "metro_settings"
    key = Column(String, primary_key=True)
    value_json = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


METRO_TABLES = sorted(MetroBase.metadata.tables)

# Safe defaults (METRO_PLAN.md locked decisions): test mode ON for both channels, Metro week,
# scraping cap 60/day (adjustable to at most 80). Seeded only when the key is absent.
DEFAULT_SETTINGS = {
    "week_mode": "metro",              # metro | linked_helper (no scraping in a Linked Helper week)
    "scrape_cap_per_day": 60,
    "scrape_cap_max": 80,
    "email_test_mode": True,
    "linkedin_test_mode": True,
    "email_daily_cap": 20,
    # P5 (Email Wizard): per-run limit (DevScout default 10, at most 50), gaps 60-180 s, the inbox sweep every 15 minutes
    "email_max_per_run": 10,
    "email_gap_seconds": [60, 180],
    "email_sweep_minutes": 15,
    "email_schedule_catchup_hours": 2,
    # Phase 2
    "linked_helper_process_names": ["linked-helper.exe"],   # a Metro week is refused while one of these runs
    "cache_days": {"website": 30, "pagespeed": 14, "ads": 14, "gbp": 30, "ahrefs": 30, "linkedin_company": 30},
    "pace_seconds": {"web": 3, "pagespeed": 2},               # minimum gap between two requests to the same kind of source
    "shortlist_min_fit": 50,
    # P6 Part A: the rest between waves (60-90 days) and the yearly limit (METRO_PLAN Phase 6)
    "rest_days": 75,
    # P10 Part G 1: who the messages come from (the intro says the sender RUNS IT Force); "<full name>, <role>", edited in Settings
    "sender": "Artem Yatsuk, CEO",
    "schema_version": SCHEMA_VERSION,
}
SECRET_SETTINGS = ("pagespeed_api_key",)                      # entered by Oleh in Settings; never returned by GET /metro/settings
# persona_rules (Phase 1, layer 0) is seeded from api/metro/persona.DEFAULT_RULES by init_db.


def _database_url() -> str:
    load_dotenv(ROOT / ".env", override=False)
    return os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'upwork_jobs.db'}")


_engine: Engine | None = None
_lock = Lock()


def _sqlite_pragmas(dbapi_conn, _rec) -> None:
    """P3b (#3): the same pragmas the Upwork side sets (db.py): WAL so a reader never waits for a writer, and a busy timeout of
    15 s instead of pysqlite's 5 s, so a short write from another thread waits instead of failing with "database is locked"."""
    cur = dbapi_conn.cursor()
    try:
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=15000")
    finally:
        cur.close()


def make_engine(url: str) -> Engine:
    eng = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
    if url.startswith("sqlite"):
        event.listen(eng, "connect", _sqlite_pragmas)
    return eng


def get_engine() -> Engine:
    """The Metro engine, created (and the schema brought up to date) on first use."""
    global _engine
    with _lock:
        if _engine is None:
            eng = make_engine(_database_url())
            init_db(eng)
            _engine = eng
        return _engine


def set_engine(eng: Engine) -> None:
    """Point Metro at another database (tests use a scratch file). Initializes it."""
    global _engine
    with _lock:
        init_db(eng)
        _engine = eng


def migrate(eng: Engine) -> list[str]:
    """Add model columns missing from existing metro_* tables. Returns the ALTERs it ran."""
    done = []
    insp = inspect(eng)
    with eng.begin() as conn:
        for name, table in MetroBase.metadata.tables.items():
            assert name.startswith("metro_"), name          # never touch another table
            if not insp.has_table(name):
                continue
            have = {c["name"] for c in insp.get_columns(name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = f'ALTER TABLE "{name}" ADD COLUMN "{col.name}" {col.type.compile(eng.dialect)}'
                conn.exec_driver_sql(ddl)
                done.append(ddl)
    return done


def classify_suppression(eng: Engine) -> int:
    """Phase 2: give every suppression entry a strength. The already_contacted list is SOFT ("previously
    contacted"); everything else is HARD. Only rows without a strength are touched (idempotent), and the
    source label is kept. Returns how many rows it classified."""
    with eng.begin() as conn:
        soft = conn.exec_driver_sql(
            "UPDATE metro_suppression SET strength='soft' WHERE strength IS NULL AND lower(coalesce(source,'')) LIKE 'already_contacted%'").rowcount
        hard = conn.exec_driver_sql("UPDATE metro_suppression SET strength='hard' WHERE strength IS NULL").rowcount
    return (soft or 0) + (hard or 0)


def f2_retry_domainless(eng: Engine) -> int:
    """F2 (25 Nov), once: companies that were attempted but ended with no domain become eligible again for "Enrich next N"
    (the first live run marked 19 of 20 as tried while the finder could only ask Haiku from memory). Idempotent through a
    settings key; returns how many companies it cleared."""
    with eng.begin() as conn:
        done = conn.exec_driver_sql("SELECT 1 FROM metro_settings WHERE key='f2_domainless_retry'").fetchone()
        if done:
            return 0
        n = conn.exec_driver_sql("UPDATE metro_companies SET enrich_tried_at=NULL WHERE domain IS NULL AND enrich_tried_at IS NOT NULL").rowcount or 0
        conn.exec_driver_sql("INSERT INTO metro_settings (key, value_json) VALUES ('f2_domainless_retry', ?)", (json.dumps({"cleared": n}),))
    return n


def f4_company_pages(eng: Engine) -> dict | None:
    """F4 (25 Nov), once: store the LinkedIn company page that the already imported Linked Helper rows name for the lead's
    current company (their raw data kept every non-empty column). Idempotent through a settings key; None when already done."""
    with eng.connect() as conn:
        if conn.exec_driver_sql("SELECT 1 FROM metro_settings WHERE key='f4_company_pages'").fetchone():
            return None
    from . import lhenrich                      # local import: lhenrich imports this module
    with Session(eng) as s:
        res = lhenrich.backfill_company_pages(s)
        put_setting(s, "f4_company_pages", res)
        s.commit()
    return res


def p3_hooks_lead_nullable(eng: Engine) -> bool:
    """Phase 3, once: `metro_hooks.lead_id` becomes nullable (a company hook belongs to no single lead). SQLite cannot drop
    a NOT NULL, so the table is rebuilt: renamed, its indexes dropped, created from the model, rows copied, old table dropped.
    Only `metro_hooks` is touched. Returns True when it rebuilt."""
    insp = inspect(eng)
    if not insp.has_table("metro_hooks"):
        return False
    cols = {c["name"]: c for c in insp.get_columns("metro_hooks")}
    if "lead_id" not in cols or cols["lead_id"].get("nullable", True):
        return False
    with eng.begin() as conn:
        conn.exec_driver_sql('ALTER TABLE "metro_hooks" RENAME TO "metro_hooks_p3old"')
        for (name,) in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='metro_hooks_p3old' "
                                            "AND name NOT LIKE 'sqlite_autoindex%'").fetchall():
            conn.exec_driver_sql(f'DROP INDEX "{name}"')
        MetroHook.__table__.create(conn)
        keep = [c.name for c in MetroHook.__table__.columns if c.name in cols]
        names = ", ".join(f'"{c}"' for c in keep)
        conn.exec_driver_sql(f'INSERT INTO "metro_hooks" ({names}) SELECT {names} FROM "metro_hooks_p3old"')
        conn.exec_driver_sql('DROP TABLE "metro_hooks_p3old"')
    return True


def init_db(eng: Engine) -> None:
    from . import runqueue                       # registers metro_runs (P3b) before create_all; it imports this module
    MetroBase.metadata.create_all(eng)
    migrate(eng)
    p3_hooks_lead_nullable(eng)
    runqueue.mark_interrupted(eng)               # a run still "running" died with the previous backend process
    try:                                         # P12 A 2: a run paused at the usage limit resumes by itself after the reset
        with Session(eng) as s0:
            if s0.query(runqueue.MetroRun).filter(runqueue.MetroRun.status == "paused").first() is not None:
                runqueue.start_auto_resume()
    except Exception:
        pass
    classify_suppression(eng)
    f2_retry_domainless(eng)
    with Session(eng) as s:
        for key, value in DEFAULT_SETTINGS.items():
            if s.get(MetroSetting, key) is None:
                s.add(MetroSetting(key=key, value_json=json.dumps(value)))
        if s.get(MetroSetting, "persona_rules") is None:
            from .persona import DEFAULT_RULES        # local import: persona.py imports nothing from here
            s.add(MetroSetting(key="persona_rules", value_json=json.dumps(DEFAULT_RULES)))
        row = s.get(MetroSetting, "schema_version")
        if json.loads(row.value_json) != SCHEMA_VERSION:
            row.value_json = json.dumps(SCHEMA_VERSION)
        s.commit()
    f4_company_pages(eng)
    p8_cases_seed(eng)
    p4c_recheck_chains(eng)
    p7_line_recheck(eng)
    p11_seed(eng)
    p11_retriage(eng)


P8_SEED_VERSION = 1


def p8_cases_seed(eng: Engine) -> dict | None:
    """P8: the stored case pages get the client and results their pages showed (15 Dec), the English description the writer uses
    and the sectors they prove (case_seed.py). A field is filled only when EMPTY (an edited description, a later page read or
    Oleh's sectors win). The case Oleh excluded on 8 Dec is excluded ONCE (the setting remembers it, so taking the exclusion
    back in Settings sticks). Never blocks the start."""
    try:
        from .case_seed import EXCLUDE, SEED       # local import: data only
        with Session(eng) as s:
            done = get_setting(s, "p8_cases_seed_version", 0)
            filled = excluded = 0
            for row in s.query(MetroCaseLink).all():
                d = SEED.get(row.url)
                if d:
                    changed = False
                    for col, val in (("client_name", d.get("client_name")), ("client_domain", d.get("client_domain")),
                                     ("client_line", d.get("client_line")), ("description", d.get("description")),
                                     ("sectors", ", ".join(d.get("sectors") or []) or None),
                                     ("results_json", json.dumps(d["results"], ensure_ascii=False) if d.get("results") else None)):
                        if val and not getattr(row, col):
                            setattr(row, col, val)
                            changed = True
                    if changed and d.get("description") and not row.description_source:
                        row.description_source = "generated"
                    filled += int(changed)
                if done < P8_SEED_VERSION and row.url in EXCLUDE and row.excluded_at is None:
                    row.excluded_at = utcnow()
                    row.excluded_reason = EXCLUDE[row.url]
                    excluded += 1
            if done < P8_SEED_VERSION:
                put_setting(s, "p8_cases_seed_version", P8_SEED_VERSION)
            s.commit()
            if filled or excluded:
                print(f"[metro] case pages: {filled} filled from the P8 seed, {excluded} excluded", flush=True)
            return {"filled": filled, "excluded": excluded}
    except Exception as e:                        # noqa: BLE001 - the app must start
        print(f"[metro] case seed skipped: {type(e).__name__}: {e}", flush=True)
        return None


def p7_line_recheck(eng: Engine) -> dict | None:
    """P7 Part A item 1: when the two-line check's rules changed (linecheck.RULES_VERSION), check every agency campaign again ONCE
    (rule-based, no model) and move back the leads P6 moved to the direct line that are agencies. Never blocks the start."""
    try:
        from . import linecheck                   # local import: linecheck imports this module
        with Session(eng) as s:
            if get_setting(s, "line_rules_version", 0) == linecheck.RULES_VERSION:
                return None
            r = linecheck.recheck_all(s)
            put_setting(s, "line_rules_version", linecheck.RULES_VERSION)
            put_setting(s, "line_recheck_last", {**r, "version": linecheck.RULES_VERSION, "at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")})
            s.commit()
            print(f"[metro] line check v{linecheck.RULES_VERSION}: {r['checked']} leads checked again, {r['moved_back']} moved back "
                  f"from the direct line, {r['left_on_direct']} left there (already contacted or approved); "
                  f"\"Agency? Check by hand\" {r.get('unclear_before', 0)} -> {r.get('unclear_after', 0)} "
                  f"({r.get('unclear_sorted', 0)} sorted: {r.get('unclear_went') or {}})", flush=True)
            return r
    except Exception as e:                        # noqa: BLE001 - the app must start
        print(f"[metro] line re-check skipped: {type(e).__name__}: {e}", flush=True)
        return None


def p11_seed(eng: Engine) -> dict | None:
    """P11 Part A 4: the first real "wrote first" case, applied ONCE at the start (handmark.apply_michael: lead 317, only if it is
    still Michael Murphy of Next Level SEM): excluded from sending, reason "replied: wrote first after connecting, 18 Dec",
    invite status connected. Never blocks the start."""
    try:
        from . import handmark                    # local import: handmark imports this module
        with Session(eng) as s:
            if get_setting(s, "p11_seed_version", 0) == handmark.P11_SEED_VERSION:
                return None
            r = handmark.apply_michael(s)
            put_setting(s, "p11_seed_version", handmark.P11_SEED_VERSION)
            s.commit()
            if r:
                print(f"[metro] P11: lead {handmark.MICHAEL['id']} excluded from sending ({r['label']})", flush=True)
            return r
    except Exception as e:                        # noqa: BLE001 - the app must start
        print(f"[metro] P11 seed skipped: {type(e).__name__}: {e}", flush=True)
        return None


def p11_retriage(eng: Engine) -> dict | None:
    """P11 Part B (DevScout 36e): when the reply rules change (mail.triage.TRIAGE_VERSION), the stored email / LinkedIn replies are read
    again ONCE: the stored tag is updated, and a CRM card whose newest reply it is gets the new tag and suggestion; a reply that is now a
    no archives an untouched card or asks on a touched one (DevScout 39). Hand marks are never re-read. Never blocks the start."""
    try:
        from .mail import triage
        with Session(eng) as s:
            if int(get_setting(s, "triage_version", 0) or 0) >= triage.TRIAGE_VERSION:
                return None
            r = retriage(s)
            put_setting(s, "triage_version", triage.TRIAGE_VERSION)
            s.commit()
            if r["changed"]:
                print(f"[metro] replies re-read with triage v{triage.TRIAGE_VERSION}: {r['changed']} changed, {r['cards']} card(s)", flush=True)
            return r
    except Exception as e:                        # noqa: BLE001 - the app must start
        print(f"[metro] re-triage skipped: {type(e).__name__}: {e}", flush=True)
        return None


def retriage(s: Session) -> dict:
    from .mail import triage
    from .mail.sweep import suggest_temperature
    from . import crm
    changed = cards = 0
    for rp in s.query(MetroReply).filter(MetroReply.kind == "reply").all():
        if (rp.message_id or "").startswith("hand:") or not rp.snippet:
            continue
        try:
            meta = json.loads(rp.stopped_json) if rp.stopped_json else {}
        except ValueError:
            meta = {}
        tr = triage.triage_reply(rp.snippet)
        if tr["tag"] == meta.get("tag"):
            continue
        meta.update({"tag": tr["tag"], "review": tr["review"], "left_company": tr["left_company"], "in_house": tr["in_house"],
                     "points_elsewhere": tr["points_elsewhere"], "triage_version": triage.TRIAGE_VERSION, "retriaged_from": meta.get("tag")})
        rp.stopped_json = json.dumps(meta, ensure_ascii=False)
        changed += 1
        lead = s.get(MetroLead, rp.lead_id) if rp.lead_id else None
        c = crm.card_for(s, lead) if lead else None
        if c is None or c.archived or c.stage != "replied" or c.last_reply_at != rp.received_at:
            continue
        cards += 1
        if crm.is_no(tr["tag"], tr["points_elsewhere"], tr["left_company"], crm.suggested_contact(c)):
            crm.on_no(s, lead, rp.received_at)
        c.triage_tag, c.temperature_suggested = tr["tag"], suggest_temperature(tr["tag"], rp.snippet)
    return {"changed": changed, "cards": cards}


def p4c_recheck_chains(eng: Engine) -> dict | None:
    """P4c: when the chain checks changed (chains.CHECKS_VERSION), check every stored chain again ONCE (checks only: no model call,
    no text change, approvals and Send anyway dates kept), so the chips are right after a restart. Nothing resumes at start
    (runqueue), so no chain run races it. Never blocks the start: a failure leaves the version unset and is tried next time."""
    try:
        from . import chains                      # local import: chains imports this module
        with Session(eng) as s:
            if get_setting(s, "chain_checks_version", 0) == chains.CHECKS_VERSION:
                return None
            r = chains.recheck_all(s)
            put_setting(s, "chain_checks_version", chains.CHECKS_VERSION)
            put_setting(s, "chain_checks_last", {**r, "version": chains.CHECKS_VERSION, "at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")})
            s.commit()
            print(f"[metro] chain checks v{chains.CHECKS_VERSION}: {r['leads']} chains checked again, "
                  f"flagged {r['flagged_before']} -> {r['flagged_after']}", flush=True)
            return r
    except Exception as e:                        # noqa: BLE001 - the app must start
        print(f"[metro] chain re-check skipped: {type(e).__name__}: {e}", flush=True)
        return None


def read_settings(s: Session, *, secrets: bool = False) -> dict:
    """All settings. Secrets (API keys) are returned as a "set / not set" flag unless `secrets=True`."""
    out = {r.key: json.loads(r.value_json) for r in s.query(MetroSetting).all()}
    if not secrets:
        for k in SECRET_SETTINGS:
            out[k] = {"set": bool(out.get(k))}
    return out


def get_setting(s: Session, key: str, default=None):
    row = s.get(MetroSetting, key)
    return json.loads(row.value_json) if row is not None else DEFAULT_SETTINGS.get(key, default)


def put_setting(s: Session, key: str, value) -> None:
    row = s.get(MetroSetting, key)
    if row is None:
        s.add(MetroSetting(key=key, value_json=json.dumps(value)))
    else:
        row.value_json = json.dumps(value)
        row.updated_at = utcnow()
