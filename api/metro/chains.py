"""The chain writer (METRO_PLAN.md Phase 3, rebuilt in P3b on 27 Nov 2026 in DevScout's WAVE shape): one lead per call through /claude.

CODE plans, the model writes, CODE enforces and checks (decision "Chain shape", 27 Nov, supersedes "touches = distinct hooks"):
  * the account: a company is one account; only its primary contact gets a wave (accounts.py), the others are held;
  * the ANGLE: one per agency, chosen by code from the hooks (the code-derived service gap and the client niche first) and carried
    through the whole wave; only 2-3 real facts in the WHOLE wave: F1 in the hook email, F2 in the approach, F3 as the close's
    anchor. The other messages add an argument (what it usually means, the approach, a practical tip), never a new recited fact.
    The ledger marks those 2-3 hooks used by their touches, so the next wave (60-90 days later, Phase 6) needs NEW facts;
  * the WAVE (DevScout wave-3e-v1 / wave-4e-v1, writing.wave_steps): connected on LinkedIn = LinkedIn intro + 3-4 emails + a LinkedIn
    pointer to the email; not connected = the same wave by email only; invited and not accepted = the email wave now and the
    LinkedIn intro only after the acceptance (`ensure_intro`). 3 emails when the angle has 2-3 usable facts, 4 when 4+;
  * the LinkedIn intro and the pointer are BUILT by code (writing.build_intro / build_pointer); the model writes the emails only;
  * the human voice is made true by code after the reply (writing.apply_rules), then the checks run (chaincheck.py + writing.lint_wave);
    a failing wave shows "Do not send as is";
  * the case link: matched by code on the agency's client NICHE and the SERVICE we pitch (cases.best_match), or picked by hand
    ("Change case"), and attached by code under the approach email; the model only refers to it in a few words.
English only. Nothing here sends anything: Phase 4/5 send, only after Approve (or "Send anyway", with its date).

P4a (fix 14, Oleh 28 Nov): a chain is written ONLY for a lead that has a CHANNEL now: a sendable email (verified or domain_ok) or a
LinkedIn connection. The others show "waiting for an email" / "waiting for acceptance" in the Chain column and are skipped (a draft
written before is kept). A connected lead with no sendable email gets the LinkedIn part only (the intro, built by code, no model
call); when an email appears it is "ready to write" and the next Write chains click adds the email part, keeping the LinkedIn
touches that are approved, sent or edited by hand. Nothing is ever written by itself: model calls stay a click. A batch click never
rewrites a draft Oleh edited by hand (the panel's Rewrite does, when he asks).

P4b (METRO_PLAN 22, Oleh 28 Nov): a lead CONNECTED on LinkedIn gets LinkedIn FIRST, email only if no reply (replaces P3b's mixed
wave of intro + emails + pointer). The LinkedIn wave: L1 the built intro (working day 0), L2 the observation + offer written for
chat (working day 4), L3 a short close (working day 9). The email wave is written in the same click but starts only 3 working
days after L3 and only if there is no reply, on DIFFERENT facts (`allocate`: the ledger holds every fact by its touch, so nothing
is reused across the two waves). A connected lead with no sendable email gets the LinkedIn wave alone. Not connected and invited
leads keep P3b's email wave (for invited, the intro joins on acceptance). Plans are version 3 (`WAVE_VERSION`); a version-2 chain
that is approved, sending or hand-edited keeps its shape and the panel says so; a plain version-2 draft is rewritten.

P6 Part A (Oleh, 2 Dec: "make Metro match the story"): every WAVE is exactly 3 messages on one channel, on working days 0 / 4 / 9.
Connected: the LinkedIn wave (L1 built, L2, L3), then, only if LinkedIn stays quiet, the email wave of 3 (E1 a new fact + the
offer, E2 how it works + the case, E3 a short close) from L3 + 3 working days. Not connected / invited: the email wave of 3 alone.
"Nothing new = no message": a wave needs at least 2 usable facts of its own (L2 + L3; E1 + E2; E3 = the agency's second case, a
third fact or a callback); with fewer the lead is not written and says why. Then the REST (waves.py): 60-90 days, a new wave only
after a re-read finds 2+ new facts, at most 3 waves a year. Plans are version 4; every older plan is an "old shape": a plain draft
is rewritten by the next Write chains click, an approved, sending or hand-edited one keeps its shape and says so.
"""
from __future__ import annotations

import json
import re
import threading
from typing import Callable

from sqlalchemy.orm import Session

from .mail import render as _mail_render   # P5: pure (no database, no network)
from . import accounts, aiclient, caseid, cases, chaincheck, claims, named, writing
from . import evidence as evm
from . import hooks as hk
from .db import MetroCampaign, MetroCaseLink, MetroCompany, MetroHook, MetroLead, MetroTouch, get_engine, get_setting, utcnow
from .emailfinder import email_sendable

WAVE_VERSION = 4              # P6: every wave = 3 messages on one channel (P4b LinkedIn first was 3, P3b's wave shape 2, P3's chains 1)
WAVE_SHAPES = (2, 3, 4)       # the versions the wave checks (writing.lint_wave) apply to
OLD_SHAPES = (1, 2, 3)        # P6: written before the waves of 3 (rewritten as a plain draft; kept when approved, sending or edited)
MIN_FACTS = 2                 # P6 rule 5: "nothing new = no message": a wave needs at least 2 usable facts of its own
# The order in which the slots get a fact (P6): the LinkedIn wave first (L2, then L3's anchor: the warmer channel goes first), then
# the email wave's E1 and E2. Each wave needs 2 of its own; E3 takes what is left (FACT_ORDER), else the agency's second case or a
# callback.
SLOT_ORDER = ["li_hook", "li_close", "hook", "approach"]
# P4d: the agency Email 3 with no second case left takes the next unused fact (a soft follow-up on it); it comes after every slot
FACT_ORDER = SLOT_ORDER + ["value"]
LI_SLOTS = ("li_hook", "li_close")
EMAIL_SLOTS = ("hook", "approach")
# P10 Part C 1-2 (Oleh, 18 Dec; changes P6 Part A): on the AGENCY line the LAST message of a wave (L3, Email 3) is a short close with
# NO new fact, so facts are counted for messages 1-2 only: the LinkedIn wave's one written message before the close (L2; L1 is the
# built intro) and the email wave's E1 and E2. The direct line keeps P6's slots (its L3 and Email 3 carry their own jobs).
AGENCY_SLOT_ORDER = ["li_hook", "hook", "approach"]
AGENCY_LI_SLOTS = ("li_hook",)


def slot_order(segment: str = "agency") -> list[str]:
    return AGENCY_SLOT_ORDER if segment == "agency" else SLOT_ORDER


def li_slots(segment: str = "agency") -> tuple:
    return AGENCY_LI_SLOTS if segment == "agency" else LI_SLOTS


def is_wave(notes: dict) -> bool:
    return (notes.get("plan") or {}).get("version") in WAVE_SHAPES

# What a message may say about IT Force (Oleh, 27 Nov). Its numbers are the only numbers a message may carry besides the hooks'.
ITFORCE_FACTS = ("IT Force: Google Ads, SEO and web development, working since 2015. For agencies we do Google Ads and SEO work "
                 "on their clients' accounts: the work goes out as the agency's and we never contact their client. A European time zone, so a North American agency gets the work done overnight. We already work behind "
                 "a few agencies (say only that, vaguely). Never say where the team is from.")
ITFORCE_FACTS_NICHE = ("IT Force: Google Ads, SEO and web development, working since 2015, for businesses like theirs. A free "
                       "mini-audit is the offer. Never say where the team is from.")
ITFORCE_NUMBERS = {"2015"}

# The order in which a hook kind makes a good angle fact (the service gap and the client niche first, Oleh 27 Nov). P6 Part F
# (METRO_PLAN 17): an open PPC / SEO / paid-media role is the strongest agency hook ("a behind-the-scenes team instead of a
# hire"), so "hiring" comes first; it exists only when a stored field shows the opening (hooks.KIND_NEEDS).
KIND_RANK = ["hiring", "service_gap", "clients_niche", "case_study", "services", "partner_badge", "geography", "agency_age", "team_size",
             "runs_ads", "reviews", "public_voice", "founder_background",
             "site_tracking", "site_booking", "site_pages", "site_content", "site_speed"]
NO_FACT_KINDS = {"role"}       # the intro says the role; it is not a fact to recite
# P9 Part B 1 (16 Dec, the first real P8 rewrites): "a fact is used only if one sentence can tie it to the offer (a hire ->
# capacity, a published client in X -> help on X, a launch -> more work); otherwise the fact is not used." On the AGENCY line each
# kind that has such a sentence carries its BRIDGE into the prompt; every other kind (their own ads, badges, a rating, their Google
# profile, where they are, how old they are, their own site) is not a fact a message states. The direct line is not touched: there
# their ads, reviews and site ARE the observation.
AGENCY_BRIDGE = {
    # P10 Part A 2 (18 Dec): the bridges speak to the reader ("your team"): the third-person wording ("when their team is full")
    # came back as "While that takes their hours" in a message to David about his own team. Part E 5: help WHILE they hire, never
    # instead of the hire they chose to make.
    # P12 Part E 1 / E 4: the capacity words ({cap}) rotate across the campaign ("when your team is full" was in 24 of 147
    # messages); no bridge guesses how much work will come ("more work coming", "More work tends to follow that") and none says
    # "you know ... so we" or "from the inside" (the non-sequiturs of run 23)
    "hiring": "you are hiring for this work: we can take part of it on while you hire (never \"instead of the hire\")",
    "case_study": "a client of yours in this line of work: help on {svc} for accounts like that one, {cap}",
    "clients_niche": "the clients you work for: help on {svc} for clients like those, {cap}",
    "services": "a service you sell: we carry part of the {svc} {cap}",
    "public_voice": "a launch or a new client you announced: help on {svc} for that client or that launch (never a guess about how "
                    "much work will follow)",
    "team_size": "the size or growth of your team: we take on part of the {svc}, {cap}",
    "founder_background": "your own background in the field your clients are in (tie it to the offer in the SAME or the NEXT sentence): "
                          "we do {svc} for clients in that field (never \"you know ... so we\", never \"from the inside\")",
}
NO_BRIDGE = {"runs_ads": "their own ads: it shows they run ads for themselves, not why they would need us",
             "partner_badge": "a partner badge: nothing ties it to the offer", "reviews": "a review rating or profile category: nothing ties it to the offer",
             "geography": "where they are: nothing ties it to the offer", "agency_age": "how long they have worked: nothing ties it to the offer",
             "service_gap": "a service they may lack: the angle uses it, a message never asserts it (P8)"}


def no_bridge_reason(d: dict, segment: str) -> str | None:
    """P9 Part B 1: why this fact (a _hd dict) is not used on the agency line (no sentence ties it to the offer), or None."""
    if segment != "agency":
        return None
    kind = d.get("kind") or ""
    if kind in AGENCY_BRIDGE:
        why = claims.weak_reason(claims.hook_text(d)) or claims.weak_bio(d)          # P12 Part E 3, P13 Part C 2
        return f"no bridge to the offer: a weak fact ({why})" if why else None
    return "no bridge to the offer: " + NO_BRIDGE.get(kind, f"a {kind.replace('_', ' ') or 'plain'} fact: nothing ties it to the offer")


# P13 (the full rewrite, April: "We do Google Ads for clients in that field" to a hotel agency, with no hotel case of ours): the
# founder bridge claims the field only when a stored case backs it; else it is an offer
FIELD_UNBACKED = ("your own background in the field your clients are in (tie it to the offer in the SAME or the NEXT sentence): we can take on "
                  "{svc} for clients like theirs, {cap} (an offer only: NEVER \"we do ... for clients in that field\", we have no work of ours there)")


def field_backed(ctx: dict, svc: str | None) -> bool:
    """Do our stored cases back "we do <svc> for clients in that field" for this wave's niche (both services when it names both)?"""
    n = ctx.get("said_kind")
    return bool(n) and all(caseid.is_backed(ctx.get("backed") or set(), n, x) for x in ([svc] if svc in ("ppc", "seo") else ["ppc", "seo"]))


def bridge_text(h: MetroHook, svc: str | None, cap: int = 0, *, field_backed: bool = True) -> str:
    """The BRIDGE of a fact, filled: the message's service and the campaign's least-used capacity words (P12 Part E 1)."""
    if _hd(h)["kind"] == "founder_background" and not field_backed:
        return (FIELD_UNBACKED.replace("{svc}", claims.SVC_LABEL.get(svc or "", "Google Ads and SEO"))
                .replace("{cap}", writing.CAPACITY[int(cap or 0) % len(writing.CAPACITY)]))
    return (AGENCY_BRIDGE.get(_hd(h)["kind"], "").replace("{svc}", claims.SVC_LABEL.get(svc or "", "Google Ads and SEO"))
            .replace("{cap}", writing.CAPACITY[int(cap or 0) % len(writing.CAPACITY)]))
# A hook that is their positioning line in their own words ("They position themselves as ...") is never a fact to recite: the
# scratch run of 27 Nov wrote closes that read it back to them. It still informs the angle (what they sell).
POSITIONING = re.compile(r"\bposition(?:s|ing)?\s+(?:themselves|itself)\b|\bpositioning\b|\btagline\b|\bdescribes? (?:themselves|itself)\b|"
                         r"\b(?:calls?|brands?) (?:themselves|itself)\b|'[^']{12,}'|\"[^\"]{12,}\"|“[^”]{12,}”", re.I)
# Words in a services / case hook that mean they already sell paid search (or might: "paid advertising" can be social)
SELLS_PAID_SEARCH = re.compile(r"google ads|\bppc\b|pay[- ]per[- ]click|paid search|search engine marketing|\bsem\b|performance max|\bpmax\b|"
                               r"adwords|paid advertising|digital advertising|paid media", re.I)


def has_channel(lead: MetroLead) -> bool:
    """P4a, fix 14: a sendable email (verified or domain_ok) or a LinkedIn connection."""
    return lead.invite_status == "connected" or email_sendable(lead)


def waiting_reason(lead: MetroLead) -> str | None:
    """What a lead without a channel waits for (None = it has one)."""
    if has_channel(lead):
        return None
    st = lead.email_status if lead.email else None
    if st == "catch_all":
        why = "waiting: its email is catch-all (the company's server accepts any address); check it, then mark it verified"
    elif st == "invalid":
        why = "waiting for an email (the one we have is invalid)"
    elif lead.email and st in (None, "unverified"):
        why = "waiting: its email is not checked yet (Check the domains, or mark it verified)"
    else:
        why = None
    if lead.invite_status == "invited":
        return why or "waiting for acceptance (or an email)"
    return why or "waiting for an email"


def track_of(lead: MetroLead) -> tuple[str, str | None]:
    """(track, waiting reason or None). linkedin_first = connected: the LinkedIn wave, then the email wave only if no reply (P4b);
    email_first = by email."""
    if lead.invite_status == "connected":
        if email_sendable(lead):
            return "linkedin_first", None
        return "linkedin_first", "LinkedIn goes first; an email wave (only if no reply) needs an email address"
    if email_sendable(lead):
        return "email_first", None
    if lead.invite_status == "invited":
        return "email_first", "needs an email address (none found yet); the LinkedIn intro goes after the acceptance"
    return "email_first", "needs an email address (none found yet) or a LinkedIn connection"


def too_few_text(n: int, what: str = "a wave", need: int = MIN_FACTS, why_one: str | None = None) -> str:
    """P6 rule 5, the reason a lead is not written: 'nothing new = no message'. P13 Part B 1: with one fact, why it was not enough."""
    return (f"not written: {what} needs at least {need} usable fact{'s' if need != 1 else ''} of its own and "
            f"{'none is' if n == 0 else 'only 1 is'} left (nothing new = no message)"
            + (f"; one strong fact with a fitting case would do, but here: {why_one}" if n == 1 and need > 1 and why_one else "")
            + ". Write hooks first, or Prepare next wave after the rest")


def plan(lead: MetroLead, n_facts: int, kept_jobs: set[str] | frozenset = frozenset(), segment: str = "agency", *,
         one_ok: bool = False, why_one: str | None = None) -> dict:
    """The touches (step, job, channel, day ...) of this lead's waves. Pure. P6: every wave is 3 messages on one channel, working
    days 0 / 4 / 9. Connected = the LinkedIn wave and, with a sendable email AND 2 more facts the LinkedIn wave does not use, the
    email wave (only if no reply, from L3 + 3 working days). Not connected = the email wave of 3. A wave needs MIN_FACTS facts of its
    own (`too_few` when the first wave cannot have them: the lead is not written). P13 Part B 1 (Oleh, 22 Dec: "allow"): an email
    wave may stand on ONE fact when it is strong and message 2 has a case that fits the client it names (`one_ok`, by wave_context;
    `one_fact` in the plan; `why_one` = why not). `kept_jobs`: LinkedIn messages a rewrite keeps
    (approved, sent or edited): their facts stay theirs, so they need no new fact."""
    track, waiting = track_of(lead)
    if track == "linkedin_first":
        email_ok = email_sendable(lead)
        li_need = len([j for j in li_slots(segment) if j not in kept_jobs])
        too_few = n_facts < li_need
        left_for_email = n_facts - li_need
        one = left_for_email == 1 and one_ok
        email_part = email_ok and not too_few and (left_for_email >= MIN_FACTS or one)
        blocked = "no_fact" if email_ok and not email_part and not too_few else None
        if blocked:
            left = max(0, n_facts - li_need)
            waiting = (f"the email wave needs {MIN_FACTS} facts the LinkedIn wave does not use and {'none is' if left == 0 else 'only 1 is'} "
                       "left (nothing is reused across the two): the LinkedIn wave goes alone; Write hooks again later for more facts")
        steps = writing.linkedin_first_steps(email=email_part)
        approach = next((s["step"] for s in steps if s["job"] == "approach"), None)
        li_hook = next(s["step"] for s in steps if s["job"] == "li_hook")
        return {"track": track, "waiting": too_few_text(n_facts, "the LinkedIn wave", li_need) if too_few else waiting, "four": False,
                "steps": steps, "case_step": approach, "case_steps": [li_hook] + ([approach] if approach else []),
                "version": WAVE_VERSION, "shape": "linkedin_first", "intro_on_accept": False, "email_part": email_part,
                "email_blocked": blocked, "too_few": too_few, "facts_usable": n_facts, "one_fact": bool(email_part and one)}
    one = n_facts == 1 and one_ok
    too_few = n_facts < MIN_FACTS and not one
    steps = writing.email_wave_steps()
    approach = next(s["step"] for s in steps if s["job"] == "approach")
    # P6: invited and not accepted = the email wave alone; an acceptance while it runs starts no LinkedIn wave (no intro on accept)
    return {"track": track, "waiting": too_few_text(n_facts, "the email wave", why_one=why_one) if too_few else waiting, "four": False, "steps": steps,
            "case_step": approach, "case_steps": [approach], "version": WAVE_VERSION, "shape": "email", "intro_on_accept": False,
            "email_part": True, "too_few": too_few, "facts_usable": n_facts, "one_fact": one}


def allocate(ordered: list[MetroHook], steps: list[dict], kept_jobs: set[str] | frozenset = frozenset(),
             segment: str = "agency", *, proof: list[int] | None = None, one_fact: bool = False) -> dict[str, MetroHook]:
    """P4b: {job: the fact it carries}, in SLOT_ORDER, each fact once (nothing reused across the LinkedIn and the email wave).
    P13 Parts A 2 / B 1: `proof` = the ids of the facts whose named client a case of ours fits: Email 2 (the proof) carries one of
    them when there is one; a one-fact email wave (`one_fact`) carries it in Email 1 and Email 2 has no fact of its own.
    P6: the LinkedIn wave's two slots (L2, L3) first, then the email wave's (E1, E2). P10 Part C: on the agency line L3 carries none."""
    jobs = {st["job"] for st in steps}
    out: dict[str, MetroHook] = {}
    slots = [j for j in slot_order(segment) if j in jobs and j not in kept_jobs]
    if one_fact and "approach" in slots:
        slots.remove("approach")
    goal = "hook" if one_fact else "approach"
    first_proof = next((h for i in (proof or []) for h in ordered if h.id == i), None)
    at = slots.index(goal) if goal in slots else len(ordered)
    if not one_fact and at < len(ordered) and ordered[at].id in (proof or []):
        first_proof = None                              # the usual order already puts a client our case fits into the message
    if first_proof is not None and goal in slots and len(ordered) >= len(slots):
        out[goal] = first_proof
        slots.remove(goal)
        ordered = [h for h in ordered if h.id != first_proof.id]
    it = iter(ordered)
    for j in slots:
        if j in jobs and j not in kept_jobs:
            h = next(it, None)
            if h is None:
                break
            out[j] = h
    return out


def available_hooks(s: Session, lead: MetroLead, segment: str, exclude_touch_ids: set[int] | None = None) -> list[MetroHook]:
    """The hooks this lead's wave may use: its ledger hooks not used by any touch (a touch of THIS lead's draft is freed before
    rewriting), and for agency campaigns not of a kind refused for agencies. `exclude_touch_ids` (P4b): touches a rewrite keeps
    (an edited LinkedIn message): their facts stay theirs."""
    out = []
    for h in hk.hooks_query(s, lead).order_by(MetroHook.scope.asc(), MetroHook.id).all():
        if h.used_touch_id is not None:
            if h.used_touch_id in (exclude_touch_ids or set()):
                continue
            t = s.get(MetroTouch, h.used_touch_id)
            mine_draft = t is not None and t.lead_id == lead.id and t.status == "draft" and t.approved_at is None and t.send_anyway_at is None
            if not mine_draft:
                continue
        if segment == "agency" and hk.agency_hook_refusal(h.fact, h.kind, [p.strip() for p in (h.source_field or "").split(",")]):
            continue
        out.append(h)
    return out


def usable_facts(hooks_: list[MetroHook], segment: str = "agency") -> list[MetroHook]:
    """Hooks a message may recite, best first: no vanity numbers about the person, no bare role; company facts before person facts.
    P6 Part B: on the DIRECT line, best = what costs them the most customers (writing.DIRECT_KIND_RANK)."""
    out = [h for h in hooks_ if (hk.resolve_kind(h.kind, [p.strip() for p in (h.source_field or "").split(",")]) or "") not in NO_FACT_KINDS
           and not writing.VANITY.search(h.fact or "") and not POSITIONING.search(h.fact or "")
           and not writing.SITE_LAYOUT.search(h.fact or "")      # P4d (Oleh's note a): how their site is organised is never a fact to recite
           and not hk.stored_not_usable(h)                       # P5 Part 0: directory profiles, addresses, offices, awards, followers
           and not _p8_not_a_fact(h, segment)]

    order = KIND_RANK if segment == "agency" else writing.DIRECT_KIND_RANK

    def rank(h):
        k = hk.resolve_kind(h.kind, [p.strip() for p in (h.source_field or "").split(",")]) or ""
        return (order.index(k) if k in order else len(order), 0 if (h.scope or "person") == "company" else 1, h.id)
    return sorted(out, key=rank)


def _hd(h: MetroHook) -> dict:
    paths = [p.strip() for p in (h.source_field or "").split(",") if p.strip()]
    return {"fact": h.fact or "", "kind": hk.resolve_kind(h.kind, paths) or (h.kind or ""), "paths": paths}


def _p8_not_a_fact(h: MetroHook, segment: str) -> bool:
    """P8 Part G: never the fact a message recites: their own service list or niche menu read back (G3: it may shape the angle,
    never open a message), a missing thing on the agency line (G4: it reads as criticism; the gap drives the angle only), a
    personal life fact (G5), Metro's own counting (G2)."""
    d = _hd(h)
    # P13 Part D 2: client names are masked first ("Astera Cancer Care" is no personal health fact: Healthcare Success lost its best fact)
    if claims.is_echo_fact(d) or claims.is_personal_fact(claims.hook_text(d)) or writing.METRO_COUNTING.search(d["fact"]):
        return True
    return segment == "agency" and (claims.is_absence_fact(d["fact"]) or bool(no_bridge_reason(d, segment)))


# P10 Part C 3 (Oleh, 18 Dec): the STRONGEST personal-professional fact is the founder's background in the field their clients are in
# ("a pilot who runs the agency for flight schools", "two decades building tech startups and PR firms"): it opens message 1 when it
# ties to the offer (its bridge does), never the last message. A career line that names no field (Joe: "lead programmer at
# Elevator") is not one; a generic leadership bio is a weak fact (Part H 3) and is not used at all.
FIELD_BACKGROUND = claims.FIELD_BACKGROUND          # moved to claims in P13 (the weak-bio rule reads it too)


def strong_founder(h: MetroHook) -> bool:
    d = _hd(h)
    return d["kind"] == "founder_background" and not claims.weak_bio(d)


def order_facts(hooks_: list[MetroHook], segment: str = "agency") -> list[MetroHook]:
    """Every usable fact, best first, each next one of a kind not used yet when there is one (P3b's F1, F2, F3 rule, carried on).
    P10 Part C 3: on the agency line the founder's background in their clients' field goes first (message 1 opens on it)."""
    facts = usable_facts(hooks_, segment)
    if segment == "agency":
        facts = [h for h in facts if strong_founder(h)][:1] + [h for h in facts if not strong_founder(h)] + \
                [h for h in facts if strong_founder(h)][1:]
    kind = lambda h: hk.resolve_kind(h.kind, [p.strip() for p in (h.source_field or "").split(",")]) or ""  # noqa: E731
    out: list[MetroHook] = []
    while facts:
        kinds = {kind(x) for x in out}
        nxt = next((h for h in facts if kind(h) not in kinds), facts[0])
        out.append(nxt)
        facts = [h for h in facts if h.id != nxt.id]
    return out


def pick_facts(hooks_: list[MetroHook]) -> list[MetroHook]:
    """F1, F2, F3: the angle fact, then a second fact of another kind (the client niche when F1 is the gap), then the close's anchor."""
    return order_facts(hooks_)[:3]


def _scan(company: MetroCompany | None) -> dict:
    if company is None or not company.website_scan_json:
        return {}
    try:
        d = json.loads(company.website_scan_json)
        return d if isinstance(d, dict) and d.get("ok") else {}
    except ValueError:
        return {}


def angle_of(company: MetroCompany | None, lead: MetroLead, facts: list[MetroHook], segment: str,
             all_hooks: list[MetroHook] | None = None, wave_niche: str | None = "") -> dict:
    """The ONE angle of the wave, by code: what they sell (and the gap we fill), whom they serve, what we pitch. The gap is the
    scan's (service pages and headings) unless a services / case hook names paid search or SEO (scratch run, 27 Nov: Baal & Spots
    lists "Search engine marketing" and publishes a 4x ROAS case, so "no paid search" was wrong)."""
    scan = _scan(company)
    fams = evm.service_families([str(x) for x in scan.get("services") or []])
    have_ppc, have_seo = "paid search / Google Ads" in fams, "SEO" in fams
    # P9 Part B 8 (16 Dec, ATAK): what they SELL is read from their service list and their own client work. Their OWN ads ("9 ads
    # showing") show they run ads for themselves, not that they sell Google Ads; counting them made ATAK "already sells both" while
    # its scan said none of its 30 services is Google Ads, and the screen showed both. The service list wins.
    # The same for a hook read only from `marketing_terms` (a word anywhere on the site, AGENCY NEXT: "google_ads, ppc and seo"):
    # the scan's gap already reports those words as "elsewhere in the text"; they are not a service they sell.
    sells_text = " | ".join(h.fact or "" for h in (all_hooks or facts) if (h.kind or "") in ("services", "case_study", "partner_badge")
                            and set(_hd(h)["paths"]) - {"website.marketing_terms"})
    own_ads = any((h.kind or "") == "runs_ads" for h in (all_hooks or facts))
    if SELLS_PAID_SEARCH.search(sells_text):
        have_ppc = True
    if re.search(r"\bseo\b|search engine optimi", sells_text, re.I):
        have_seo = True
    gap = evm.service_gap(scan) if scan else None
    likely = claims.likely_gap(scan)
    if segment != "agency":
        # P6 Part B: a direct client's own service list says what THEY do, not what they sell in marketing: we pitch both
        service, services = "Google Ads and SEO", {"ppc", "seo"}
    elif likely and likely["service"] == "ppc" and not have_ppc:
        service, services = "Google Ads", {"ppc"}
    elif likely and likely["service"] == "seo" and not have_seo and have_ppc:
        service, services = "SEO", {"seo"}
    else:
        # P8 Part E 6: they sell both (or the scan cannot tell): the angle is extra capacity, never a service pushed on them
        service, services = "Google Ads and SEO", {"ppc", "seo"}
    menu = list((scan.get("niches") or {}).keys()) if isinstance(scan.get("niches"), dict) else []
    niche_hooks = [h.fact for h in facts if (h.kind or "") == "clients_niche"]
    for n in cases.niches_in_text(*niche_hooks, " ".join(str(x) for x in scan.get("industries") or []), company.industry if company else ""):
        if n not in menu:
            menu.append(n)
    menu = [n for n in menu if n in cases.NICHE_TAGS]
    if segment == "agency":
        # P8 Part E 5 / G 7: THEIR clients' niche comes from client facts (logos, case studies, reviews), never from the word counts
        # of an industry menu (Baal & Spots: 60 "saas" words, law-firm logos). The menu niches stay for the case picker only.
        client = claims.client_niches({h.id: _hd(h) for h in (all_hooks or facts)}, scan)
        niche = (wave_niche if wave_niche != "" else (client[0] if client else None))
        niches = list(dict.fromkeys(([niche] if niche else []) + client + menu))
    else:
        client = []
        niches = menu
        niche = niches[0] if niches else None
    name = (company.name if company else None) or lead.company_name or "they"
    sells = writing.business_phrase(fams)
    if segment != "agency":
        # P6 Part B: the direct line's angle is what we noticed and what it costs them; the mini-audit comes later, not in the angle
        text = (f"{name}" + (f", a {niche} business," if niche else "") + " is losing customers to something we noticed on its site or "
                "in Google; we can fix that for them (Google Ads, SEO or the site). One small next step tied to it first; the free "
                "mini-audit only later.")
    else:
        if service == "Google Ads and SEO":
            text = (f"{name} already sells {sells}" + (f" to clients in {niche}" if niche else "")
                    + "; we can be extra Google Ads and SEO capacity for their clients, the work going out as theirs.")
        else:
            # P9 Part B 8: the angle says what the scan says (LIKELY missing, the evidence) so the two never contradict on screen
            n_svc = len([x for x in scan.get("services") or []])
            label = "Google Ads" if service == "Google Ads" else "SEO"
            text = (f"{name} sells {sells}; {label} is likely missing (none of the {n_svc} services listed on the pages read is {label}"
                    + ("; its own ads show it runs ads for itself, not that it sells them" if own_ads and service == "Google Ads" else "")
                    + ")" + (f" and it serves clients in {niche}" if niche else "")
                    + f"; we offer {service} for their clients, the work going out as theirs, and never assert the gap.")
    key = "ppc" if services == {"ppc"} else "seo" if services == {"seo"} else "both"
    return {"text": text, "gap": gap, "service": service, "services": sorted(services), "niche": niche, "niches": niches[:4],
            "families": fams, "sells": sells, "service_key": key, "sells_both": bool(have_ppc and have_seo),
            "client_niches": client, "likely_gap": likely}


def _brief(campaign) -> dict:
    try:
        return json.loads(campaign.brief_json) if campaign.brief_json else {}
    except ValueError:
        return {}


def _kind(h: MetroHook) -> str:
    return hk.resolve_kind(h.kind, [p.strip() for p in (h.source_field or "").split(",")]) or "services"


def _leadins(fact_for: dict[str, MetroHook], seed: int) -> dict[str, str]:
    """One optional observation lead-in per email fact, picked by the kind of fact, never the same word twice in the wave. P4b: the
    LinkedIn message L2 opens on the plain fact (the FIREBELLY shape), so it gets none; the close's anchor gets a follow-up one."""
    used, out = set(), {}
    for job in ("hook", "approach", "close"):
        h = fact_for.get(job)
        if h is None:
            continue
        pool = writing.LEADINS["followup"] if job == "close" else writing.LEADINS.get(_kind(h), writing.LEADINS["services"])
        pickd = next((x for j in range(len(pool)) for x in [writing.pick(pool, seed, j)] if x.split(" ")[0] not in used), pool[0])
        used.add(pickd.split(" ")[0])
        out[job] = pickd
    return out


PROMPT = """You write the outreach messages from {sender} to one person: {what}.

ABOUT IT FORCE (the only claims you may make about us): {itforce}
CAMPAIGN: {segment_line}
{offer_rule}: {offer}
DO NOT CLAIM: {do_not_claim}

THE PERSON: {first} ({full}), {title} at {company}.
THE ANGLE (chosen by code; carry it through every message, never a second angle): {angle}
{niche_label}: {niche}
{view_rule}: {our_view}{why_block}
OUR TRACK RECORD: {our_work}
FACTS (the ONLY facts about them you may state, each exactly once, in the message named; state it plainly, in your own words):
{facts}
{waves}THE MESSAGES (fixed by code; write exactly these, in this order; the LinkedIn intro is built by code, do not write it):
{jobs}
{case_line}

{style}

Answer with JSON only:
{{"angle_check": {{"verdict": "ok", "note": "one line: does any fact contradict the angle? (verdict ok | flag)"}},
  "touches": [{example}]}}"""

WHERE = {"li_hook": "LinkedIn message L2", "li_close": "LinkedIn close L3 (one short clause as its anchor)", "hook": "the hook email",
         "approach": "the approach email", "close": "the email close (one short clause as its anchor)",
         "value": "Email 3 (a short soft follow-up on it)"}
JOB_NAME = {"li_hook": "L2 (job \"li_hook\", LinkedIn, NO subject)", "li_close": "L3 (job \"li_close\", LinkedIn, NO subject)",
            "hook": "hook (email, NEW thread, write a subject)", "approach": "approach (email, reply in the same thread, NO subject)",
            "value": "value (email, NEW thread, write a subject)", "close": "close (email, reply in the same thread, NO subject)"}


def build_prompt(s: Session, lead: MetroLead, campaign: MetroCampaign, ctx: dict) -> str:
    brief = _brief(campaign)
    seg = ctx["segment"]
    sender = ctx["sender"]
    p = ctx["plan"]
    kept = ctx.get("kept_jobs") or set()
    li_first = p.get("shape") == "linkedin_first"
    facts_txt = []
    for i, j in enumerate([j for j in FACT_ORDER if j in ctx["fact_for"]], 1):
        h = ctx["fact_for"][j]
        lead_in = ctx["leadin_for"].get(j)
        how = f'; open on the plain fact or with "{lead_in} ..."' if lead_in else ""
        if seg == "agency" and not lead_in and j in ("hook", "approach"):
            # P12 Part E 1: this chain opens straight on the fact (the campaign's openers rotate, "" among them)
            how = '; open straight on the fact itself, with no lead-in ("Read that", "Was reading", "Noticed", "Saw that")'
        facts_txt.append(f"F{i} ({h.kind or 'fact'}): {(ctx.get('told') or {}).get(h.id) or h.fact}  ->  {WHERE[j]}{how}")
        if seg == "agency":                      # P9 Part B 1: how THIS fact leads to the offer (code picked only facts that have one)
            vv0 = ctx.get("variants") or {}
            br = bridge_text(h, (ctx.get("svc_for") or {}).get(j),
                             vv0.get("capacity" if j.startswith("li_") else "capacity_email", vv0.get("capacity", 0)),
                             field_backed=field_backed(ctx, (ctx.get("svc_for") or {}).get(j)))
            if br:
                facts_txt.append(f"     BRIDGE to the offer: {br}")
    jobs_in = {st["job"] for st in p["steps"]}
    if p.get("one_fact"):
        facts_txt.append("(Email 2 has NO fact of its own and never repeats F1: code writes its opening, our case next to the client F1 names)")
    elif "approach" in jobs_in and "approach" not in ctx["fact_for"]:
        facts_txt.append("(no fact for the approach email: it opens on the angle in new words instead, with no new fact)")
    if seg == "agency":
        facts_txt.append("(the LAST message of each wave, L3 and Email 3, is a close with NO fact: its wording is given with it)")
    elif "li_close" in jobs_in and "li_close" not in ctx["fact_for"] and "li_close" not in kept:
        facts_txt.append("(no fact of its own for L3: it calls back to L2's point in a few words, without stating it again)")
    jobs = []
    for st in p["steps"]:
        if st["job"] in ("intro", "pointer") or st["job"] in kept:
            continue
        case = ctx["case_for"].get(st["step"])
        svc = (ctx.get("svc_for") or {}).get("value" if st["job"] in ("value", "value4") else st["job"])
        case_instr = _case_instruction(case, svc)
        no_case = "No case is attached: do not mention one."
        if seg == "agency" and st["job"] in ("value", "value4", "li_close"):     # P10 Part C 1: the close
            kind = (ctx.get("close_kind") or {}).get("value" if st["job"] != "li_close" else "li_close", "close")
            job = (writing.agency_value_job(kind) if st["job"] != "li_close" else writing.WAVE_JOBS["li_close"].replace("{close_job}", writing.CLOSE_JOB))
            who = caseid.NICHE_WORDS.get(ctx.get("said_kind") or "", "")
            job = (job.replace("{close}", (ctx.get("close_for") or {}).get(st["step"], ""))
                      .replace("{niche}", who or "no industry named: keep it general")
                      .replace("{company}", writing.short_company(ctx["company"]) or "the agency"))
            if case:
                job += (f' The case\'s words "{caseid.wording(case)}" carry the link (code adds it): keep them exactly, with no result '
                        "number and no other sentence about the case.")
            case = None                          # the close names its case in its own wording (no CASE sentence)
        elif seg != "agency" and st["job"] in writing.DIRECT_JOBS:      # P6 Part B: the direct line's own jobs
            job = writing.DIRECT_JOBS[st["job"]]
            job = job.replace("{next_step}", "for example: " + ctx["next_for"].get(st["job"], writing.DIRECT_NEXT_STEP_DEFAULT[0])
                              + " (word it your own way, tied to THIS observation)")
            job = job.replace("{audit}", writing.DIRECT_AUDIT_YES if ctx.get("audit_job") == st["job"] else writing.DIRECT_AUDIT_NO)
            no_case = "No case is attached: do not mention one or claim we worked for a business like theirs."
        else:
            job = writing.WAVE_JOBS["approach_one" if st["job"] == "approach" and p.get("one_fact") else st["job"]].replace(
                "{niche}", ctx["angle"]["niche"] or "the clients they serve")
        if seg == "agency" and st["job"] == "approach" and not case:
            no_case = ("No case is attached: instead, ONE delivery detail in one sentence of your OWN words ({delivery}); never a "
                       "claim that we have done this work.")
        elif seg == "agency" and st["job"] == "approach":
            # P13 Part A 2: the bridge names THEIR client and the trait it shares with our case; hand-written, put in by code
            case_instr = ("CASE: code puts two sentences of ours here, right before the call to action (how our case is close to a client "
                          f'of theirs, then "{caseid.case_sentence(case, svc)}"). Write neither, never mention a case or our own work, and '
                          "never say such accounts are \"the kind we know\" or \"where we've done this\". No delivery detail.")
        if "{case}" in job:
            job = job.replace("{case}", case_instr if case else no_case)
        elif case:
            job += " " + case_instr
        if case and st["job"] in ("hook", "li_hook"):
            # P9 Part B 3 (Koby: "We've run Google Ads for real estate businesses. We ran Google Ads for a residential complex
            # developer ..."): with a case in the message, the case sentence IS the proof; no track-record sentence next to it
            job = job.replace("{proof}", "the CASE sentence given for this message: here it is the proof, so no other track-record "
                                         "sentence before or after it")
        if seg == "agency" and "{proof}" in job:
            # P10 Part F 1 / B 6: no track-record line in message 1: the case that proves it is linked in Email 2 (or L2), else none
            email_case = any(x["channel"] == "email" and x["job"] == "approach" and ctx["case_for"].get(x["step"]) for x in p["steps"])
            job = job.replace("{proof}", "no track-record sentence (\"we've run ...\"): Email 2 carries the case that proves it" if email_case
                              else "no track-record sentence (\"we've run ...\"): no case of ours is linked in this wave, so never say "
                                   "we have done this work")
        job = job.replace("{ending}", (ctx.get("ending_for") or {}).get(st["step"], ""))
        vv = ctx.get("variants") or {}
        # P12: the LinkedIn and the email wave state the offer in different words (the wave check compares them)
        ov = vv.get("offer" if st["channel"] == "linkedin" else "offer_email", vv.get("offer", 0))
        job = job.replace("{proof}", _proof(ctx, svc)).replace("{role}", writing.role_words(svc or ctx["angle"].get("service_key"), ov))
        job = job.replace("{anchor}", "its fact" if "li_close" in ctx["fact_for"] else "L2's point (a callback, no new fact)")
        job = job.replace("{delivery}", writing.delivery_hint(ctx["seed"])).replace("{offer_hint}", writing.offer_hint(vv.get("ask", 0)))
        if seg == "agency" and st["channel"] == "email" and not st.get("reply"):
            # P12 Part E 1: the agency subjects are hand-written and set by code (rotated across the campaign)
            job = job.replace("(write a subject)", "(the subject is set by code: give \"subject\": null)").replace(
                "(write a subject: short, sentence case, plain)", "(the subject is set by code: give \"subject\": null)")
        name = JOB_NAME["value" if st["job"] in ("value", "value4") else st["job"]]
        when = f" [working day {st['wd']}]" if st.get("wd") is not None else ""
        mark = " [AUDIT]" if seg != "agency" and ctx.get("audit_job") == st["job"] else ""
        about = ""
        if seg == "agency":
            # P8 Part E: the one client industry and the one service of this message (code checks both)
            who = caseid.NICHE_WORDS.get(ctx.get("said_kind") or "", ctx.get("said_kind") or "")
            about = (f" [their clients: {who or 'no industry (no client fact names one)'}; the one service: "
                     f"{claims.SVC_LABEL.get(svc or '', 'Google Ads and SEO as extra capacity (no other service idea)')}]")
        jobs.append(f"  {name}{when}{mark}{about}: {job}")
    case_line = ""
    if any(ctx["case_for"].values()):
        # P8 Part B 4 / F 1: a case is named ONCE, in its stored English description, with its one stored fact
        case_line = ("CASES (each attached by code to the message named above): name a case ONLY in that message, with the CASE "
                     "sentence given there, word for word (code puts the link on its words and checks the sentence). It stands before "
                     "the message's call to action and is never the first sentence. Never a second sentence about it, never a lead-in "
                     "about us, never the client's name, never another number.")
    # P12 Part E 1: no catchphrase here (the model copied "behind-the-scenes ... under their name" into 51 of 147 messages): the
    # offer's words are the ones given with message 1 ({role}), rotated across the campaign
    seg_line = ("agency: we would do Google Ads and SEO work for THEIR clients, the work going out as theirs. State the offer only in "
                "the words given with message 1. Never audit their own website." if seg == "agency" else
                "direct: a business owner (not a marketer) who could hire IT Force for their own Google Ads, SEO or website. Every "
                "message: ONE thing we noticed, why it costs them customers in plain words, and a SMALL next step tied to it. Our "
                "matching case is the proof. The free mini-audit comes only later (the message marked AUDIT), never first.")
    if seg == "agency":
        offer_rule = "THE OFFER (in the approach email only, never with a price)"
        # P8 Part G 1 (Oleh, 15 Dec): no niche tip paragraph for agencies (they know their niche; it lectures and was a template)
        view_rule = "NO NICHE TIP (agency line)"
        why_block = ""
    else:
        offer_rule = ("THE OFFER (ONLY in the message marked AUDIT below, never in the first message, never with a price)"
                      if ctx.get("audit_job") else
                      "THE OFFER (NOT in this wave: no message here offers it; the next wave will, never with a price)")
        view_rule = ("OUR VIEW (what WE see in our own work with businesses like theirs; background, in your own words or leave it "
                     "out; never \"I've seen that ...\")")
        why_block = ("\nWHY IT COSTS THEM CUSTOMERS (background for the \"why\" sentence, tied to the fact, in plain words, as what "
                     "happens to a customer, never as a lesson): " + writing.niche_why(ctx["angle"]["niche"]))
    if li_first:
        what = ("they are CONNECTED on LinkedIn, so LinkedIn goes FIRST (L2 and L3, chat messages)"
                + (", then an email wave that is sent ONLY if they do not reply on LinkedIn" if p.get("email_part") else ""))
        waves = ("TWO WAVES: the LinkedIn wave goes first (L1, the intro, is built by code). The email wave starts 3 working days after "
                 "L3 and only if there is no reply. The email wave uses DIFFERENT facts from the LinkedIn messages (the ledger: nothing "
                 "reused), never refers to them (no \"as I wrote on LinkedIn\"). OUR VIEW above belongs to L2: the hook email says "
                 "something ELSE from our own work and in other words (never L2's sentence again), and every email question asks about "
                 "something other than L2's question (code compares the wording of the two waves).\n"
                 if p.get("email_part") else "")
    else:
        what = "ONE wave of short emails"
        waves = ""
    ex = []
    for st in p["steps"]:
        if st["job"] in ("intro", "pointer") or st["job"] in kept:
            continue
        j = "value" if st["job"] in ("value", "value4") else st["job"]
        if st["channel"] == "linkedin":
            ex.append(f'{{"job": "{j}", "subject": null, "body": "Hi {ctx["first"] or "there"},\\n\\n..."}}')
        elif st.get("reply"):
            ex.append(f'{{"job": "{j}", "subject": null, "body": "..."}}')
        else:
            ex.append(f'{{"job": "{j}", "subject": "...", "body": "Hi {ctx["first"] or "there"},\\n\\n...\\n\\n{sender}"}}')
        if len(ex) >= 3:
            break
    who = ctx.get("sender_info") or sender_of(s)
    me = (f"{who['full']}, {who['role'] or 'CEO'} of IT Force (the sender RUNS IT Force: never \"I work at / I'm with / I'm part of IT "
          f"Force\"), signing as {sender}" if who.get("runs", True) else f"{who['full']}, {who['role']} at IT Force, signing as {sender}")
    return PROMPT.format(
        sender=me, what=what, itforce=brief.get("about_us") or (ITFORCE_FACTS if seg == "agency" else ITFORCE_FACTS_NICHE),
        niche_label="THEIR CLIENTS" if seg == "agency" else "THEIR BUSINESS (its niche)",
        segment_line=seg_line, offer_rule=offer_rule, view_rule=view_rule, why_block=why_block,
        # P12 Part E 1 / E 7: on the agency line the campaign's offer is background; each message's ask is the one given with it
        offer=((campaign.offer or "extra Google Ads and SEO hands for their clients; a free pilot audit on one account")
               + " (background only: the words of the ask are the ones given with each message, an offer, never a command)"
               if seg == "agency" else campaign.offer or "a free mini-audit"),
        do_not_claim="; ".join(str(x) for x in brief.get("do_not_claim") or []) or "none",
        first=ctx["first"] or "there", full=lead.full_name or "", title=lead.title or "", company=ctx["company"],
        angle=ctx["angle"]["text"],
        niche=(caseid.NICHE_WORDS.get(ctx["angle"]["niche"], ctx["angle"]["niche"]) if ctx["angle"]["niche"] else
               ("not known: no client fact of theirs (logos, case studies) names an industry, so never write \"your <industry> clients\""
                if seg == "agency" else "not known: give a tip that fits a business like theirs")),
        our_view=(writing.NO_TIP_AGENCY if seg == "agency" else
                  writing.our_view(ctx["angle"]["niche"]) or "nothing specific for this niche: leave OUR VIEW out, keep the message shorter"),
        our_work=_our_work(ctx), facts="\n".join(facts_txt) or "(none)", waves=waves, jobs="\n".join(jobs),
        case_line=case_line, style=writing.style_rules_text(sender, seg), example=", ".join(ex) + ", ...")


def _our_work(ctx: dict) -> str:
    """P4d (METRO_PLAN 33 rule 10) + P8 Part D 1: what we may truly say about our own work. A line saying we HAVE done work for a
    kind of business needs a stored case of that sector AND that service (caseid.backed); anything else is the capability only."""
    niche = ctx["angle"]["niche"]
    backed = ctx.get("backed") or set()
    mine = sorted(svc for sec, svc in backed if sec == niche) if niche else []
    who = caseid.NICHE_WORDS.get(niche or "", niche or "their clients")
    here = (f"For {who}: " + (" and ".join(f'"we\'ve run {claims.SVC_LABEL[x]} for {who}"' for x in mine) + " is backed."
                              if mine else f'no track record is stored: only the capability, "{writing.SAFE_CAPABILITY.format(svc="<the one service of the message> work", who=who)}".'))
    return ("only these sector + service pairs are backed by stored cases of ours (code checks every line that says we HAVE done "
            f"work for a kind of business): {caseid.backed_text(backed) or 'none'}. {here} Never \"Google Ads or SEO\" in one claim, "
            "never how many, never \"a lot of\".")


def _proof(ctx: dict, svc: str | None) -> str:
    """The proof sentence of an agency hook / L2 (P8 Part D 1): the backed track record for the wave's niche and the message's
    service, else the capability in fixed safe words."""
    niche = ctx.get("said_kind") or ctx.get("wave_niche")
    who = caseid.NICHE_WORDS.get(niche or "", niche or "their clients")
    svcs = [svc] if svc in ("ppc", "seo") else ["ppc", "seo"]
    ok = [x for x in svcs if niche and caseid.is_backed(ctx.get("backed") or set(), niche, x)]
    if ok:
        return f'the true track record: "we\'ve run {claims.SVC_LABEL[ok[0]]} for {who}" in your own words, that service only'
    label = claims.SVC_LABEL.get(svc or "", "Google Ads and SEO")
    return (f'NO stored case backs a track record here, so the capability only, in these words: '
            f'"{writing.SAFE_CAPABILITY.format(svc=label + " work", who=who)}"')


def _case_instruction(case: dict | None, svc: str | None) -> str:
    """P8 Part B 4 / F 1: name the case ONCE, in its stored English description (the link goes on those words), with its one
    stored fact; nothing else about it."""
    if not case:
        return ""
    # P9 Part B 4-5: THE sentence, word for word, before the call to action, never the opener (code makes both true afterwards)
    return (f'CASE for this message: write this sentence in it word for word, as its own short paragraph, BEFORE the call to '
            f'action and never as the first sentence: "{caseid.case_sentence(case, svc)}" (code puts the link on '
            f'"{caseid.wording(case)}"). No other sentence about it, no lead-in about us, never "below" or a line ending with a colon.')


def wave_niche(facts: list[MetroHook], client: list[str], *, meets: set[str] | None = None) -> str | None:
    """P8 Part F 4: the ONE client niche of a wave. P13 Part B 2: chosen "by where a named client AND a case of ours meet" (`meets` =
    the niches where they do), then by how many of their named clients are in it, then by how many usable facts are about it. The
    candidates: the niche they say is the only one they serve, their clients' niches (claims.client_niches) and the niches of the
    clients their usable facts name. None when no client of theirs shows one (a menu page is not one)."""
    hds = [_hd(h) for h in facts]
    only = named.only_serves(hds)
    if only:
        return only[0]
    per = {}
    for h in hds:
        for c in named.clients_in(h):
            if c["niche"]:
                per.setdefault(c["niche"], set()).add(c["name"].lower())
    cands = list(dict.fromkeys(list(client) + list(per)))
    if not cands:
        return None
    score = {n: sum(1 for h in facts if fact_on_niche(h, n) and caseid.family(n) in claims.families(claims.niches_named(h.fact or ""))) for n in cands}
    return max(cands, key=lambda n: (n in (meets or set()), min(len(per.get(n, ())), 3), score[n], -cands.index(n)))


def fact_on_niche(h: MetroHook, niche: str | None) -> bool:
    """A fact may stand in this wave: it names no industry, or only the wave niche's family. P13 Part B 2: a list of clients from
    several industries stays when at least one NAMED client is on the wave's niche (named.told_fact then tells only those)."""
    d = _hd(h)
    if named.on_niche(d, niche):
        return True
    if any(c["niche"] for c in named.clients_in(d)):
        return False                                    # its clients are in other industries
    fams = claims.families(claims.niches_named(h.fact or ""))
    return not fams or (niche is not None and set(fams) <= {caseid.family(niche)})


def fact_on_service(h: MetroHook, service_key: str) -> bool:
    """In a gap wave (Google Ads only / SEO only), a fact about the OTHER service waits (one service per message)."""
    if service_key not in ("ppc", "seo"):
        return True
    named = claims.services_named(h.fact or "")
    return not named or service_key in named


def hiring_fits(h: MetroHook, service_key: str) -> bool:
    """P12 Part B: a hiring fact stands in the wave only when its role is Google Ads or SEO work AND that is the wave's service
    (in a capacity wave on both, any of the two)."""
    if _hd(h)["kind"] != "hiring":
        return True
    role = claims.hiring_service(h.fact or "")
    if not role:
        return False
    return service_key not in ("ppc", "seo") or service_key in role


def msg_service(h: MetroHook | None, angle: dict) -> str | None:
    """The one service a message is about (P8 Part E 6): the angle's in a gap wave; else the service its fact is about; else
    None (capacity on both). P12 Part B: a hiring fact's message is about the role's service."""
    if angle.get("service_key") in ("ppc", "seo"):
        return angle["service_key"]
    if h is not None and _hd(h)["kind"] == "hiring":
        role = claims.hiring_service(h.fact or "")
        if len(role) == 1:
            return next(iter(role))
    named = claims.services_named(h.fact or "") if h is not None else set()
    return next(iter(named)) if len(named) == 1 else None


def case_for_fact(h: MetroHook, niche: str | None, service: str | None, rows: list[dict], ident: dict[int, str], *, taken: set[str],
                  linkedin: bool = False, stated: list[str] | None = None) -> tuple[dict, dict, str] | None:
    """P13 Part A 2: (case, client, trait) for the message that carries this fact: a case of ours that fits a client the fact NAMES
    (its own industry, not the wave's) and shares a plain trait with it; None = no bridge and no case in that message."""
    d = _hd(h)
    group = named.group_client(d, niche, stated or [])
    cs = (named.on_niche(d, niche) if niche else named.clients_in(d)) + ([group] if group else [])
    cs.sort(key=lambda c: 0 if named.says_insurance(c["name"]) else 1)          # our finance case is an insurer: the closest client first
    for c in cs:
        near = [r for r in rows if named.meets(c, r, service, h.fact or "")]
        case = caseid.pick_case(near, ident, c["niche"], service, taken=taken, linkedin=linkedin, strict=True, client_text=c["name"])
        if case is not None:
            return case, c, named.trait(c["niche"], case, c["name"])
    return None


def case_table(s: Session) -> tuple[list[dict], dict[int, str]]:
    """(every stored case, their identities), read once per DB session: a list of 100 leads asks for them 100 times. Reads only."""
    if "metro_cases" not in s.info:
        rows = caseid.all_rows(s)
        s.info["metro_cases"] = (rows, caseid.identities(rows))
    return s.info["metro_cases"]


def facts_plan(s: Session, lead: MetroLead, campaign: MetroCampaign, *, kept_jobs: set[str] | frozenset = frozenset(),
               exclude_touch_ids: set[int] | None = None, table: tuple[list[dict], dict[int, str]] | None = None) -> dict:
    """The first half of wave_context: which facts may stand in the wave, its one client niche, the plan (too few facts = no wave) and
    which message carries which fact. Reads only; the screens use it alone (unwritable: P13 Part E)."""
    seg = hk.segment_of(campaign)
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    hooks_ = available_hooks(s, lead, seg, exclude_touch_ids)
    all_h = list(hk.hooks_query(s, lead).all())
    ordered_all = order_facts(hooks_, seg)
    angle0 = angle_of(company, lead, ordered_all, seg, all_hooks=all_h)
    # P8 Part F 4 / E 1: ONE client niche per wave, from their client facts; a fact naming another industry waits for a later wave.
    # In a gap wave (one service likely missing) a fact about the other service waits too (Part E 6: one service per message).
    rows, ident = table or case_table(s)
    live = [r for r in rows if not r.get("excluded")]
    taken = set(caseid.used_identities(s, lead.id, lead.current_cycle, ident, earlier_only=True))
    for t in (s.query(MetroTouch).filter(MetroTouch.id.in_(exclude_touch_ids)).all() if exclude_touch_ids else []):
        if t.case_link_id:
            taken.add(ident.get(t.case_link_id, f"c{t.case_link_id}"))
    on_service = [h for h in ordered_all if fact_on_service(h, angle0["service_key"]) and (seg != "agency" or hiring_fits(h, angle0["service_key"]))]
    proof, why_one, one_ok = [], None, False
    if seg == "agency":
        # P13 Part B 2: the niches where a client a usable fact names and a case of ours meet
        met = {c["niche"] for h in on_service for c in named.clients_in(_hd(h)) if c["niche"] and any(
            named.meets(c, r, msg_service(h, angle0), h.fact or "") for r in live if ident.get(r["id"]) not in taken)}
        niche = wave_niche(on_service, angle0["client_niches"], meets=met)
        ordered = [h for h in on_service if fact_on_niche(h, niche)]
        got_for = {h.id: case_for_fact(h, niche, msg_service(h, angle0), live, ident, taken=taken, stated=angle0["client_niches"]) for h in ordered}
        strong = [h for h in ordered if named.strong_fact(_hd(h), angle0["service_key"])]
        # Part B 1: one fact is enough when it is strong and a case fits the client it NAMES
        named_ok = {h.id for h in strong if got_for[h.id] and got_for[h.id][1].get("how") != "group"}
        proof = sorted((i for i, g in got_for.items() if g), key=lambda i: 0 if i in named_ok else 1)
        one_ok = bool(named_ok)
        why_one = None if one_ok else "no fitting case for a client it names" if strong else "the fact is not a strong one"
    else:
        niche = angle0["niche"]
        ordered = on_service
    p = plan(lead, len(ordered), kept_jobs, seg, one_ok=one_ok, why_one=why_one)
    fact_for = allocate(ordered, p["steps"], kept_jobs, seg, proof=proof, one_fact=bool(p.get("one_fact")))
    return {"seg": seg, "company": company, "all_h": all_h, "angle0": angle0, "ident": ident, "live": live, "taken": taken, "niche": niche,
            "plan": p, "fact_for": fact_for, "hooks": hooks_, "why_one": why_one, "one_ok": one_ok, "usable": len(ordered)}


def wave_context(s: Session, lead: MetroLead, campaign: MetroCampaign, *, kept_jobs: set[str] | frozenset = frozenset(),
                 exclude_touch_ids: set[int] | None = None) -> dict:
    """Everything the wave is built from (reads only). P4b: `fact_for` = the fact each message carries (each fact once across the
    LinkedIn and the email wave); `case_for` = the case under each message (L2 and the approach; a second matching case for the
    approach when there is one, so the two waves do not show the same project)."""
    rows = caseid.all_rows(s)
    f = facts_plan(s, lead, campaign, kept_jobs=kept_jobs, exclude_touch_ids=exclude_touch_ids, table=(rows, caseid.identities(rows)))
    seg, company, all_h, angle0, ident, live, taken = (f[k] for k in ("seg", "company", "all_h", "angle0", "ident", "live", "taken"))
    niche, p, fact_for, hooks_, why_one = f["niche"], f["plan"], f["fact_for"], f["hooks"], f["why_one"]
    facts = [fact_for[j] for j in slot_order(seg) if j in fact_for]
    # P13 Part C 1: the niche a text or a subject may NAME ("your dental clients"): 2+ named clients in it, or the only one they serve
    cn = angle0["client_niches"]
    say_niche = niche if seg != "agency" or niche in cn else next((n for n in cn if any({n, niche} <= g for g, _w in named.SHARED_WORD)), None)
    kind = caseid.said_kind(say_niche, " ".join([h.fact or "" for h in all_h] + [str(x) for k in ("client_logos", "case_studies") for x in _scan(company).get(k) or []]))
    angle = angle_of(company, lead, facts, seg, all_hooks=all_h, wave_niche=say_niche if seg == "agency" else "")
    # P8 Part A: the case each message carries is picked BY CODE (caseid.pick_case): the closest stored case for the wave's client
    # niche AND the message's service, never an excluded case, never an identity this chain or an earlier wave of the lead already
    # linked, an English address on LinkedIn; none when nothing fits. A case chosen by hand goes first (unless excluded).
    svc_for = {j: msg_service(fact_for.get(j), angle) for j in ("li_hook", "li_close", "hook", "approach", "value")}
    hand = None
    if lead.case_choice_id:
        c = s.get(MetroCaseLink, lead.case_choice_id)
        hand = cases.case_dict(c) if c is not None and c.excluded_at is None else None
    if p.get("one_fact"):
        svc_for["approach"] = svc_for["hook"]          # message 2 proves the client message 1 named: the same service
    case_for: dict[int, dict] = {}
    bridge_to: dict[int, tuple[dict, str]] = {}         # P13 Part A 2: {step: (their named client, the shared trait)}
    approach_far = None
    carriers = [st for st in p["steps"] if st["job"] in ("li_hook", "approach") and st["job"] not in kept_jobs]
    if p.get("one_fact"):                               # the one-fact email wave stands on its case: it picks first
        carriers.sort(key=lambda st: 0 if st["job"] == "approach" else 1)
    for st in carriers:
        li = st["channel"] == "linkedin"
        c = None
        if hand and ident.get(hand["id"]) not in taken and (not li or hand.get("english_url")):
            c = hand
        src = fact_for.get("hook" if st["job"] == "approach" and p.get("one_fact") else st["job"])
        if c is not None and seg == "agency" and src is not None:
            hit = named.shared(c, [_hd(src)], svc_for.get(st["job"]))
            if hit:
                bridge_to[st["step"]] = hit
        elif seg == "agency":
            # P13 Part A 2: the case fits the client THIS message names, not the wave's niche, or the message has no case
            got = case_for_fact(src, niche, svc_for.get(st["job"]), live, ident, taken=taken, linkedin=li,
                                stated=angle0["client_niches"]) if src is not None else None
            if got:
                c, bridge_to[st["step"]] = got[0], (got[1], got[2])
        elif c is None:
            c = caseid.pick_case(live, ident, niche, svc_for.get(st["job"]), taken=taken, linkedin=li)
        if c is not None:
            case_for[st["step"]] = c
            taken.add(ident.get(c["id"], f"c{c['id']}"))
    case = next((case_for[x["step"]] for x in p["steps"] if x["step"] in case_for), None)
    # P4d (METRO_PLAN 32, note c) + P8 Part A 2: the AGENCY Email 3 carries a SECOND case of a DIFFERENT identity for the same
    # client niche (same industry family, different client), picked by code. P10 Part C 1: with none it is the plain close (P9's
    # "next unused fact" and the callback are gone: the last message carries no new fact). Never a duplicate.
    value_kind, case2_far = None, None
    vstep = next((x["step"] for x in p["steps"] if x["job"] in ("value", "value4")), None)
    close_kind: dict[str, str] = {}
    if seg == "agency":
        # P10 Part C 1: the last message of each wave is the close, with NO fact; it MAY carry a second case of ours (another
        # identity, the same niche, unused in the chain), named plainly as evidence. L3 needs an English case address (LinkedIn).
        for st in p["steps"]:
            if st["job"] not in ("li_close", "value", "value4") or st["job"] in kept_jobs:
                continue
            j = "value" if st["job"] in ("value", "value4") else st["job"]
            # P12 Part E 5 (the trial: an Irish pub for Onur's hotel clients, the food truck builder for Kyle's manufacturers in
            # Email 3): the close's second case reads as their niche too, or there is none
            # P13: "close to your dental work" is itself a bridge: only on a niche the text may name (Part C 1) and with a shared trait
            c2 = caseid.pick_case([r for r in live if named.trait(say_niche, r)], ident, say_niche, svc_for.get(j), taken=taken,
                                  linkedin=st["channel"] == "linkedin", strict=True, client_text=" ".join(h.fact or "" for h in all_h)) if say_niche else None
            if c2 is not None:
                case_for[st["step"]] = c2
                taken.add(ident.get(c2["id"], f"c{c2['id']}"))
            close_kind[j] = "close_case" if c2 is not None else "close"
        value_kind = close_kind.get("value")
    facts = [fact_for[j] for j in FACT_ORDER if j in fact_for]
    seed = lead.id or 0
    # P10 Parts C 1 / E 1 / G 1: the hand-written wordings (the close, how message 1 ends, the intro), the one the campaign used least
    variants = choose_variants(s, lead, seg, p, seed, fact_for=fact_for)
    company_name0 = (company.name if company else None) or lead.company_name or ""
    ending_for, close_for = {}, {}
    if seg == "agency":
        from . import endings as en
        for st in p["steps"]:
            j = "value" if st["job"] in ("value", "value4") else st["job"]
            c = case_for.get(st["step"])
            if j in ("hook", "li_hook"):
                ending_for[st["step"]] = en.ending(variants["ending" if j == "li_hook" else "ending_email"],
                                                   service=svc_for.get(j) or angle.get("service_key"), with_case=bool(c))
            elif j in ("li_close", "value"):
                close_for[st["step"]] = close_text(variants["close_li" if j == "li_close" else "close_email"], c, svc_for.get(j),
                                                   angle, kind, company_name0, st["channel"])
    bridge_for = {}
    for k, (step_, (cl, word)) in enumerate(sorted(bridge_to.items())):
        if next(x["job"] for x in p["steps"] if x["step"] == step_) == "approach":     # Email 2 ties the two; L2's case follows its own fact
            variants["bridge"] = named.bridge_index(variants.get("bridge", 0), cl.get("how") == "group")
            bridge_for[step_] = named.bridge(variants["bridge"], cl["name"], word)
    # P6 Part B: the DIRECT line offers the free mini-audit only LATER: in Email 3, or in the NEXT wave (L3 of a later cycle when no
    # email wave follows); never in the first message. Each observation gets a small next step tied to its kind of fact.
    audit_job, next_for = None, {}
    if seg != "agency":
        jobs_now = [x["job"] for x in p["steps"]]
        if "value" in jobs_now:
            audit_job = "value"
        elif "li_close" in jobs_now and (lead.current_cycle or 1) > 1:
            audit_job = "li_close"
        for x in p["steps"]:
            x["audit"] = x["job"] == audit_job
        for k, j in enumerate(("li_hook", "hook", "approach")):
            if j in fact_for:
                next_for[j] = writing.direct_next_step(_kind(fact_for[j]), seed + k)
    company_name = (company.name if company else None) or lead.company_name or ""
    first = lead.first_name or (lead.full_name or "").split(" ")[0]
    scan = _scan(company)
    taglines = [x for x in (scan.get("title"), scan.get("meta_description"), scan.get("h1")) if x]
    leadin_for = _leadins(fact_for, seed)
    if seg == "agency":
        # P12 Part E 1: the agency openers rotate across the campaign ("" = straight on the fact)
        for j in ("hook", "approach"):
            if f"leadin_{j}" in variants:
                leadin_for[j] = writing.OPENERS[variants[f"leadin_{j}"]] or None
        leadin_for = {k: v for k, v in leadin_for.items() if v}
    return {"segment": seg, "company_obj": company, "company": company_name, "first": first, "hooks": hooks_, "facts": facts,
            "fact_for": fact_for, "leadin_for": leadin_for, "leadins": list(leadin_for.values()), "plan": p, "angle": angle,
            "case": case, "case_for": case_for, "seed": seed, "taglines": taglines, "kept_jobs": set(kept_jobs), "value_kind": value_kind, "case2_far": case2_far, "approach_far": approach_far,
            "audit_job": audit_job, "next_for": next_for, "ident": ident, "backed": caseid.backed(rows), "svc_for": svc_for,
            "said_kind": kind if seg == "agency" else niche, "wave_niche": say_niche if seg == "agency" else niche, "case_niche": niche, "bridge_for": bridge_for, "bridge_to": bridge_to,
            "told": {h.id: (named.told_fact(_hd(h), niche) if seg == "agency" else h.fact) for h in facts}, "why_one": why_one, "sender": sender_of(s)["first"], "sender_info": sender_of(s), "close_kind": close_kind,
            "variants": variants, "ending_for": ending_for, "close_for": close_for}


def close_service(case: dict | None, svc: str | None, angle: dict) -> str | None:
    """The one service a close names: with a case, the case's own (the message's when the case proves it); else the message's or
    the angle's single service; None = both (Google Ads and SEO)."""
    want = svc if svc in ("ppc", "seo") else angle.get("service_key") if angle.get("service_key") in ("ppc", "seo") else None
    if case:
        own = cases.case_services(case) & {"ppc", "seo"}
        if len(own) == 2:
            return None                                 # P13 Part A 1: a page of both services says "Google Ads and SEO"
        return want if want in own else (sorted(own)[0] if own else want)
    return want


def close_text(i: int, case: dict | None, svc: str | None, angle: dict, niche: str | None, company: str, channel: str = "email") -> str:
    """P10 Part C 1: the hand-written close, filled for this wave (the model may adapt a few words; code falls back to this)."""
    from . import endings as en
    return en.close(i, service=close_service(case, svc, angle), niche=niche, company=writing.short_company(company) if company else "",
                    case_words=caseid.wording(case) if case else None, channel=channel)


def sender_of(s: Session) -> dict:
    """P10 Part G 1: the sender's name and role, from ONE setting ("Artem Yatsuk, CEO"): the sign-off is the first name."""
    from .endings import DEFAULT_SENDER, sender_parts
    return sender_parts(str(get_setting(s, "sender", DEFAULT_SENDER) or DEFAULT_SENDER))


VARIANT_KEYS = {"intro": None, "ending": None, "close_li": None, "close_email": None}


def variant_counts(s: Session, lead: MetroLead) -> dict[str, dict[int, int]]:
    """How often each hand-written wording is used by the OTHER chains of the lead's campaign (chain_json "variants")."""
    out: dict[str, dict[int, int]] = {}
    q = s.query(MetroLead.chain_json).filter(MetroLead.id != lead.id, MetroLead.chain_json.isnot(None))
    if lead.campaign_id is not None:
        q = q.filter(MetroLead.campaign_id == lead.campaign_id)
    for (cj,) in q.all():
        try:
            v = (json.loads(cj or "{}") or {}).get("variants") or {}
        except ValueError:
            continue
        for k, i in v.items():
            if isinstance(i, int):
                out.setdefault(k, {})
                out[k][i] = out[k].get(i, 0) + 1
    return out


def choose_variants(s: Session, lead: MetroLead, segment: str, p: dict, seed: int, *, fact_for: dict | None = None) -> dict[str, int]:
    """P10: the least-used wording of each kind in the campaign (ties by the lead); the LinkedIn and the email close differ.
    P12 Part E 1: also the offer line, the ask, the capacity words of the bridge, the two subjects and the openers of the facts
    (one count for both openers: "Read that" in Email 1 of one chain and Email 2 of another is the same sameness)."""
    from . import endings as en
    c = variant_counts(s, lead)
    out = {"intro": en.least_used(c.get("intro", {}), len(writing.INTRO_AGENCY if segment == "agency" else writing.INTRO_DIRECT), seed)}
    if segment == "agency":
        out["ending"] = en.least_used(c.get("ending", {}), len(en.ENDINGS), seed)
        # the email wave's Email 1 ends in other words than L2 (a reader who saw L2 sees a different line)
        out["ending_email"] = en.least_used(c.get("ending_email", {}), len(en.ENDINGS), seed + 1, avoid={out["ending"]})
        out["close_li"] = en.least_used(c.get("close_li", {}), len(en.CLOSES), seed)
        out["close_email"] = en.least_used(c.get("close_email", {}), len(en.CLOSES), seed + 1, avoid={out["close_li"]})
        out["offer"] = en.least_used(c.get("offer", {}), len(writing.OFFER_LINES), seed)
        out["ask"] = en.least_used(c.get("ask", {}), len(writing.OFFER_HINTS), seed)
        out["bridge"] = en.least_used(c.get("bridge", {}), len(named.BRIDGES), seed)          # P13 Part A 2
        out["capacity"] = en.least_used(c.get("capacity", {}), len(writing.CAPACITY), seed)
        out["capacity_email"] = en.least_used(c.get("capacity_email", {}), len(writing.CAPACITY), seed + 1, avoid={out["capacity"]})
        out["offer_email"] = en.least_used(c.get("offer_email", {}), len(writing.OFFER_LINES), seed + 1, avoid={out["offer"]})
        out["subject_hook"] = en.least_used(c.get("subject_hook", {}), len(writing.SUBJECTS_HOOK), seed)
        out["subject_close"] = en.least_used(c.get("subject_close", {}), len(writing.SUBJECTS_CLOSE), seed)
        opened: dict[int, int] = {}
        for k in ("leadin_hook", "leadin_approach"):
            for i, n in c.get(k, {}).items():
                opened[i] = opened.get(i, 0) + n
        used_words: set[str] = set()
        for j in ("hook", "approach"):
            h = (fact_for or {}).get(j)
            if h is None:
                continue
            allowed = writing.agency_openers(_kind(h))
            # least used across the campaign, among the openers this kind of fact can take; never the same word twice in a wave
            order = sorted(allowed, key=lambda i: (opened.get(i, 0), (i - seed) % len(writing.OPENERS)))
            pick_ = next((i for i in order if not i or writing.OPENERS[i].split(" ")[0] not in used_words), 0)
            if pick_:
                used_words.add(writing.OPENERS[pick_].split(" ")[0])
            out[f"leadin_{j}"] = pick_
            opened[pick_] = opened.get(pick_, 0) + 1
    return out


def ledger_view(s: Session, lead: MetroLead) -> dict[int, dict]:
    return {h.id: {"fact": h.fact, "kind": h.kind, "paths": [p.strip() for p in (h.source_field or "").split(",")]}
            for h in hk.hooks_query(s, lead).all()}


def used_by_others(s: Session, lead: MetroLead) -> set[int]:
    """Hooks of this lead's ledger held by a touch of ANOTHER lead (a colleague at the same company)."""
    out = set()
    for h in hk.hooks_query(s, lead).filter(MetroHook.used_touch_id.isnot(None)).all():
        t = s.get(MetroTouch, h.used_touch_id)
        if t is not None and t.lead_id != lead.id:
            out.add(h.id)
    return out


def _jobs_of(notes: dict) -> dict[int, dict]:
    return {int(x["step"]): x for x in (notes.get("plan") or {}).get("steps", [])}


def recheck(s: Session, lead: MetroLead, campaign: MetroCampaign) -> dict:
    """Run the checks again over the stored wave (after an edit, or when the panel opens) and store the results."""
    touches = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                         MetroTouch.status != "cancelled").order_by(MetroTouch.step).all()
    notes = json.loads(lead.chain_json or "{}") if lead.chain_json else {}
    brief = _brief(campaign)
    jobs = _jobs_of(notes)
    seg = hk.segment_of(campaign)
    first = lead.first_name or (lead.full_name or "").split(" ")[0]
    sender = sender_of(s)["first"]
    mask_names = _own_names(s, lead) + named.client_names([_hd(h) for h in hk.hooks_query(s, lead).all()])          # P13 Part D 2
    tl = [{"mask": mask_names, "step": t.step, "channel": t.channel, "subject": t.subject, "body": _model_text(t), "hook_ids": json.loads(t.hook_ids_json or "[]"),
           "job": (jobs.get(t.step) or {}).get("job"), "reply": bool((jobs.get(t.step) or {}).get("reply")),
           "audit": bool((jobs.get(t.step) or {}).get("audit")),
           "day": t.day, "after_step": (jobs.get(t.step) or {}).get("after_step"), "leadin": (jobs.get(t.step) or {}).get("leadin"),
           "wave": (jobs.get(t.step) or {}).get("wave") or ("email" if t.channel == "email" else "linkedin"), "company": lead.company_name,
           "segment": seg, "case_id": t.case_link_id, "case": _case_of(s, t.case_link_id), "full_body": t.body or "",
           # P12 Part E 5: the message's one service, and whether its case was chosen by hand (then it is never "too far")
           "service": (jobs.get(t.step) or {}).get("service"),
           # P13: the fact whose client this message's case stands next to (Email 2 of a one-fact wave carries no fact of its own)
           "about_ids": [x for x in [((jobs.get(t.step) or {}).get("about") or {}).get("hook")] if x],
           "case_by_hand": bool(t.case_link_id and t.case_link_id == lead.case_choice_id)} for t in touches]
    hook_steps = [x["step"] for x in tl if x["job"] in ("hook", "li_hook")] if is_wave(notes) else None
    res = chaincheck.check_chain(tl, lead_first=first, hooks=ledger_view(s, lead), other_leads_used=used_by_others(s, lead), segment=seg,
                                 allowed_numbers=ITFORCE_NUMBERS | set(notes.get("allowed_numbers") or []),
                                 plan_channels=[x["channel"] for x in sorted(jobs.values(), key=lambda x: x["step"])] if jobs else None,
                                 do_not_claim=[str(x) for x in brief.get("do_not_claim") or []],
                                 base_chain=bool((notes.get("plan") or {}).get("base")), require_hook_steps=hook_steps,
                                 own_names=mask_names)
    if is_wave(notes):
        niche_words = [notes.get("niche") or "", notes.get("service") or ""] + [w for n in [notes.get("niche") or ""] for w in cases.NICHE_TAGS.get(n, [])]
        lint = writing.lint_wave(tl, names=[first, lead.last_name or "", lead.company_name or "", sender], tagline_texts=notes.get("taglines") or [],
                                 sender=sender, keep_words=niche_words)
        for x in res["touches"]:
            seen = {f["text"] for f in x["flags"]}
            for f in lint["by_step"].get(x["step"], []):
                if f["text"] not in seen:
                    x["flags"].append(f)
                    seen.add(f["text"])
            x["ok"] = not x["flags"]
        res["flags"] = res["flags"] + lint["chain"]
        for m in notes.get("missing_steps") or []:
            res["flags"].append({"rule": "missing", "text": f"the model left out step {m}"})
        res["ok"] = not res["flags"] and all(x["ok"] for x in res["touches"])
    # P8: the claims, the case identity and the phrase lists (claims.py), on every stored chain
    cl = claims.check_chain(tl, claims_context(s, lead, campaign, notes))
    for x in res["touches"]:
        seen = {f["text"] for f in x["flags"]}
        for f in cl["by_step"].get(x["step"], []):
            if f["text"] not in seen:
                x["flags"].append(f)
                seen.add(f["text"])
        x["ok"] = not x["flags"]
    res["flags"] = res["flags"] + [f for f in cl["chain"] if f["text"] not in {g["text"] for g in res["flags"]}]
    if seg == "agency":                            # P8 Part G 6: a chain written before the rule (Rewrite flagged removes it)
        why = vendor_reason(s, lead)
        if why:
            res["flags"] = res["flags"] + [{"rule": "vendor", "text": f"Not a fit: white-label vendor ({why}): no chain for a competitor"}]
    res["ok"] = not res["flags"] and all(x["ok"] for x in res["touches"])
    by_step = {x["step"]: x for x in res["touches"]}
    for t in touches:
        r = by_step.get(t.step) or {"ok": False, "flags": []}
        t.checks_json = json.dumps(r["flags"], ensure_ascii=False)
        t.checks_passed = bool(r["ok"])
    # P4d (Part E2, Oleh's answer to P4c question 1): the model's "a fact may contradict the angle" is a NOTE on the Whole chain
    # strip; it never makes a chain "Do not send as is" by itself (real chain checks still block)
    res["notes"] = ([{"rule": "angle", "text": f"the model says a fact may contradict the angle: {notes['angle_flag']}"}]
                    if notes.get("angle_flag") else [])
    notes["chain_flags"] = res["flags"]
    notes["chain_notes"] = res["notes"]
    notes["ok"] = res["ok"]
    lead.chain_json = json.dumps(notes, ensure_ascii=False)
    return res


def _case_of(s: Session, case_id: int | None) -> dict | None:
    if not case_id:
        return None
    c = s.get(MetroCaseLink, case_id)
    return cases.case_dict(c) if c is not None else None


def claims_context(s: Session, lead: MetroLead, campaign: MetroCampaign, notes: dict) -> dict:
    """What claims.check_chain needs about this lead (reads only): the backed sector x service pairs, their client niches (from
    client facts), the wave's niche and service, whether they sell both services, the case identities and the cases its EARLIER
    waves linked."""
    seg = hk.segment_of(campaign)
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    scan = _scan(company)
    all_h = list(hk.hooks_query(s, lead).all())
    ledger = {h.id: _hd(h) for h in all_h}
    rows = caseid.all_rows(s)
    ident = caseid.identities(rows)
    angle = angle_of(company, lead, all_h, seg, all_hooks=all_h)
    client = angle["client_niches"]
    niche = notes.get("wave_niche") if "wave_niche" in notes else (client[0] if client else None) if seg == "agency" else angle["niche"]
    first = lead.first_name or (lead.full_name or "").split(" ")[0]
    return {"segment": seg, "backed": caseid.backed(rows), "client_niches": client, "hooks": ledger, "niche": niche,
            "said_kind": caseid.said_kind(niche, " ".join([str(h["fact"] or "") for h in ledger.values()] + [str(x) for k in ("client_logos", "case_studies") for x in scan.get(k) or []])),
            "service": angle["service_key"] if angle["service_key"] in ("ppc", "seo") else None, "sells_both": angle["sells_both"],
            "names": _own_names(s, lead) + named.client_names(list(ledger.values())),
            "company": (company.name if company else None) or lead.company_name or "",
            "proper": writing.proper_words(*(h["fact"] for h in ledger.values())) | {first, lead.last_name or ""} - {""},
            "sender": sender_of(s)["first"], "ident": ident,
            "earlier": caseid.used_identities(s, lead.id, lead.current_cycle, ident, earlier_only=True)}


def _own_names(s: Session, lead: MetroLead) -> list[str]:
    """P4c (METRO_PLAN 27b): the company's own name and domain, whose numbers ("215 Marketing") are not claims."""
    comp = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    out = [lead.company_name, comp.name if comp else None, comp.domain if comp else None]
    if comp is not None and comp.domain:
        out.append(comp.domain.split(".")[0])
    return named.name_forms(lead.company_name or "", *out)          # P13 Part D 2: "215" of 215 Marketing, "i5" of i5 Web Works


# P4c: bump when the checks change, so every stored chain is checked again once at the next start (checks only: no model call, no
# text change, approvals and Send anyway dates kept). 1 = METRO_PLAN 27 (the false positives of the 30 Nov run). 2 = P4d: the voice
# checks (METRO_PLAN 33), long paragraphs, the case pointer, and the model's angle note no longer blocking. 3 = P8 (claims.py: a case
# identity linked twice, self-narration and the other phrase lists, unbacked claims, one industry / service per message, excluded
# cases, the case wording, the subjects).
# 4 = P9 (16 Dec: weak facts, the offer once per wave, stutter, one call to action, the case sentence, its place, the LinkedIn link
# line, a case client that sells goods for a service niche, a niche from one raw title).
# 5 = P10 (18 Dec: the offer in any shape, the close with no fact, how message 1 ends, probing questions, date-bound words, the
# sender who runs IT Force, a claim with no link, Email 2 that pitches again, "their team", framing lines, bios, assumed niches).
# 6 = P12 (21 Dec: a hiring fact offers its role's service; weak facts widened (service lists, generic methods and bios, no-tie
# newsletters, honours over 24 months old); non-sequitur bridges; an ask that is a command; Email 2's bridge to its case; a case
# too far for Email 2; a company name is not a service word).
CHECKS_VERSION = 7          # 7 = P13: true case sentences, honest bridges, names masked, weak bios (every stored chain is checked again once)


def recheck_all(s: Session, campaign_id: int | None = None) -> dict:
    """Run the checks again over every written chain (one campaign, or all). Reads and stores the flags only: recheck() never
    changes a text, an approval or a Send anyway date. -> {"leads", "flagged_before", "flagged_after", "failed"}"""
    q = s.query(MetroLead).filter(MetroLead.chain_written_at.isnot(None))
    if campaign_id is not None:
        q = q.filter(MetroLead.campaign_id == campaign_id)
    camps: dict[int, MetroCampaign | None] = {}
    out = {"leads": 0, "flagged_before": 0, "flagged_after": 0, "failed": 0}
    for lead in q.all():
        ts = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                        MetroTouch.status != "cancelled").all()
        if not ts:
            continue
        camp = camps.setdefault(lead.campaign_id, s.get(MetroCampaign, lead.campaign_id))
        if camp is None:
            continue
        out["leads"] += 1
        out["flagged_before"] += int(not all(t.checks_passed for t in ts))
        try:
            with s.begin_nested():
                recheck(s, lead, camp)
        except Exception:               # one broken chain never stops the others (its old flags stay)
            out["failed"] += 1
            continue
        out["flagged_after"] += int(not all(t.checks_passed for t in ts))
    s.commit()
    return out


CASE_MARK = "\n\n"


INLINE_URL = re.compile(r" ?\(https://itforce\.ua/[^)\s]*\)")


def _model_text(t: MetroTouch) -> str:
    """The text the checks read: the body without the case link code put in (the line it appended, or P8's inline "(url)" after
    the case's words on LinkedIn), which carries the one allowed URL."""
    body = t.body or ""
    if t.case_link_id:
        tail = body.rfind(CASE_MARK)
        if tail != -1 and "https://itforce.ua/" in body[tail:] and "\n" not in body[tail + 2:].strip():
            body = body[:tail]
        body = INLINE_URL.sub("", body)
    return body


def _with_case(body: str, channel: str, case: dict | None) -> str:
    """The case link, put in by code. Email: the line "<words>: <url>" under the text (mail/render.py turns it into a link on the
    case's words in the message). LinkedIn (no hyperlinks there), P9 Part B 9 (16 Dec): the raw address on its OWN last line, never
    inside a sentence (P8 put "(https://...)" after the case's words: "...for a residential complex developer (https://...) and
    conversions grew 84.97%")."""
    if not case:
        return body
    words = caseid.wording(case)
    if channel == "linkedin":
        return INLINE_URL.sub("", body).rstrip() + CASE_MARK + case["url"]
    return body.rstrip() + CASE_MARK + f"{words or case['title']}: {case['url']}"


def humanize(text: str) -> str:
    """DevScout's contractions on prose (writing.humanize), never inside quotes or URLs."""
    return writing.humanize(text)


def clean_text(text: str) -> str:
    t = str(text or "").replace("\r\n", "\n").strip()
    t = re.sub(r"[ \t]+\n", "\n", t)
    return humanize(t)


def clear_chain(s: Session, lead: MetroLead) -> int:
    """Remove the lead's DRAFT touches (not approved, not sent) and free their hooks."""
    n = hk._clear_drafts(s, [lead.id])
    lead.chain_approved_at = None
    return n


def _subject_of(steps: list[dict], got: dict, job: str) -> str | None:
    t = got.get(job) or {}
    return str(t.get("subject") or "").strip() or None


def _current(s: Session, lead: MetroLead) -> list[MetroTouch]:
    return s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                      MetroTouch.status != "cancelled").order_by(MetroTouch.step).all()


def _job_of(t: MetroTouch, jobs: dict[int, dict]) -> str | None:
    j = (jobs.get(t.step) or {}).get("job")
    if j:
        return j
    return "intro" if t.channel == "linkedin" and t.step in (0, 1) else None


def _kept_linkedin(touches: list[MetroTouch], jobs: dict[int, dict]) -> dict[str, MetroTouch]:
    """P4a: the LinkedIn touches a (re)write keeps: an intro that is approved, sending / sent or edited by hand, and a pointer that
    is sending or sent. P4b: L2 and L3 the same way as the intro. {job: touch}."""
    out: dict[str, MetroTouch] = {}
    for t in touches:
        if t.channel != "linkedin":
            continue
        job = _job_of(t, jobs)
        gone = t.status in ("scheduled", "sent", "unconfirmed")
        if job in ("intro", "li_hook", "li_close") and (gone or t.approved_at or t.send_anyway_at or t.edited_at):
            out[job] = t
        elif job == "pointer" and gone:
            out["pointer"] = t
    return out


def _clear_drafts_except(s: Session, lead: MetroLead, keep_ids: set[int]) -> int:
    """clear_chain, minus the touches kept (their hooks stay held)."""
    drafts = [t for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.status == "draft",
                                                   MetroTouch.approved_at.is_(None), MetroTouch.send_anyway_at.is_(None)).all()
              if t.id not in keep_ids]
    ids = [t.id for t in drafts]
    if ids:
        s.query(MetroHook).filter(MetroHook.used_touch_id.in_(ids)).update({MetroHook.used_touch_id: None}, synchronize_session=False)
        for t in drafts:
            s.delete(t)
    lead.chain_approved_at = None
    return len(ids)


def _not_written(s: Session, lead: MetroLead, reason: str, kept: dict[str, MetroTouch]) -> dict:
    """P6 rule 5: too few facts for a wave. The lead is not written; a PLAIN draft of it (an old shape, or one written before its
    facts were taken by a colleague) is removed so it cannot be sent as it is; kept messages (approved, sent, edited) stay."""
    removed = 0
    cur = _current(s, lead)
    if cur and not any(t.status != "draft" or t.approved_at or t.send_anyway_at or t.edited_at for t in cur if t.id not in {x.id for x in kept.values()}):
        removed = _clear_drafts_except(s, lead, {x.id for x in kept.values()})
        if removed and not kept:
            lead.chain_written_at, lead.chain_json, lead.chain_track = None, None, None
    s.commit()
    return {"lead_id": lead.id, "written": False, "too_few": True,
            "reason": reason + (f"; its old draft ({removed} {'message' if removed == 1 else 'messages'}) was removed" if removed else "")}


def close_problems(body: str, channel: str, *, earlier_shapes: set[str], case: dict | None, sender: str) -> list[str]:
    """P10 Part C 1 / H 1-2: why a close the model adapted cannot stand (then code uses the hand-written wording). Pure."""
    from .endings import CLOSE_OPEN_RX
    text = claims._content({"body": body, "channel": channel}, sender)
    sents = claims._sents(text)
    low = text.replace("’", "'")
    out = []
    if not CLOSE_OPEN_RX.search(low):
        out.append("does not say it is the last note")
    if len(sents) > 3 or writing._wc(text) > 55:
        out.append("too long")
    if "?" in text or writing.SOFTENER_ANY.search(low):
        out.append("a question")
    if any(claims.CLOSE_FACT.search(x) or claims.GUESS_CLOSE.search(x) for x in sents):
        out.append("a new fact or a guess")
    for rx, what in ((claims.FRAMING, "a framing line"), (claims.DATE_BOUND, "a date-bound word"), (claims.PROBE, "a probing question"),
                     (claims.THEIR_TEAM, "their team"), (claims.SELF_INTRO_BAD, "I work at")):
        if rx.search(low):
            out.append(what)
    if claims.offer_shapes(low) & earlier_shapes:
        out.append("the offer in the wave's earlier words")
    if case and caseid.wording(case).lower() not in low.lower():
        out.append("the case's words are missing")
    elif case and caseid.sentence_issue(case, next((x for x in sents if caseid.wording(case).lower() in x.lower()), "")):
        out.append("not what the case page says")            # P13 Part A 1: the model shortened "Google Ads and SEO" to one of them
    if any(b in low.lower() for b in writing.BANNED):
        out.append("a banned phrase")
    return out


def one_fact_approach(body: str, *, first: str, sender: str, ask: str) -> str:
    """P13 Part B 1: Email 2 of a wave that stands on one fact keeps only the model's one ask (else the hand-written one): "no second
    fact, no repeat of the first one". place_case puts the bridge and the case sentence before it. Pure."""
    sents = [x for p in writing.split_email(body, sender) for x in writing.split_sentences(p)]
    mine = next((x for x in reversed(sents) if claims.is_cta(x) and "?" not in x and not claims.COMMAND_ASK.search(x)
                 and not claims.offer_shapes(x)), None)
    return writing.join_email(first, [mine or ask[:1].upper() + ask[1:] + "."], sender)


def finish_close(body: str, channel: str, *, first: str, sender: str, variant: int, case: dict | None, svc: str | None, angle: dict,
                 niche: str | None, company: str, earlier_shapes: set[str]) -> tuple[str, str]:
    """-> (the close's body, "model" | "code"). The model's adaptation stays when it passes; else the hand-written wording, the
    campaign's variant first, then the next one whose offer words differ from the wave's earlier messages (Part H 2)."""
    if not close_problems(body, channel, earlier_shapes=earlier_shapes, case=case, sender=sender):
        return body, "model"
    from . import endings as en
    n = len(en.CLOSES_CASE if case else en.CLOSES)
    for k in range(n):
        line = close_text((variant + k) % n, case, svc, angle, niche, company, channel)
        if not (claims.offer_shapes(line) & earlier_shapes):
            break
    out = writing.join_email(first, [line], sender) if channel == "email" else writing.join_linkedin(first, [line])
    return out, "code"


def write_chain(s: Session, lead: MetroLead, campaign: MetroCampaign, *, ask: Callable[..., str] | None = None,
                protect_edits: bool = False) -> dict:
    """Write ONE lead's wave(s): plan, angle and facts by code, one model call for the messages, the intro (and P3b's pointer)
    built, the voice enforced, the checks run. Never touches an approved or sent touch. P4a: only for a lead with a channel;
    `protect_edits` (the batch click) leaves a wave whose emails Oleh edited. P4b: a connected lead gets LinkedIn FIRST (L1 built,
    L2 and L3 written) and, with a sendable email and an unused fact, the email wave on different facts; with no usable fact at
    all it gets the built intro only (no model call)."""
    ask = ask or aiclient.ask
    if lead.status != "new" or lead.stopped_reason:
        return {"lead_id": lead.id, "written": False, "reason": f"not usable ({lead.stopped_reason or lead.status})"}
    accounts.assign(s, [lead])
    if lead.account_role == "held":
        s.commit()
        return {"lead_id": lead.id, "written": False, "reason": "held: same company as the primary contact", "primary_lead_id": lead.primary_lead_id}
    if not has_channel(lead):
        ts0 = _current(s, lead)
        if stale_draft(lead, json.loads(lead.chain_json or "{}") if lead.chain_json else {}, ts0):      # P13 Part D 4
            res = _not_written(s, lead, waiting_reason(lead) or "no channel", {})
            return {**res, "too_few": False, "waiting": True, "removed": len(ts0)}
        s.commit()
        return {"lead_id": lead.id, "written": False, "waiting": True, "reason": waiting_reason(lead)}
    # P6 Part A (item 4): a lead whose wave is over rests 60-90 days; a new wave only when a re-read found 2+ new facts (then this
    # click starts it as the next cycle); resting, "re-read needed", "nothing new" and the yearly limit are not written
    from . import waves
    ws = waves.cycle_state(s, lead)
    if ws["state"] == "due":
        waves.start_next_cycle(s, lead)
    elif ws["state"] in waves.REST_STATES:
        s.commit()
        return {"lead_id": lead.id, "written": False, "resting": True, "reason": ws["label"]}
    cur = _current(s, lead)
    old_notes = json.loads(lead.chain_json or "{}") if lead.chain_json else {}
    old_jobs = _jobs_of(old_notes)
    if any(t.channel == "email" and t.status in ("scheduled", "sent", "unconfirmed") for t in cur):
        s.commit()
        return {"lead_id": lead.id, "written": False, "reason": "its chain is already sending"}
    old_plan = old_notes.get("plan") or {}
    # P6 item 6: an OLD shape (before the waves of 3) that Oleh edited keeps its shape on the batch click (the panel's Rewrite
    # rewrites it); an approved or sending one is kept by the rules below
    if protect_edits and cur and old_plan.get("version") in OLD_SHAPES and any(t.edited_at for t in cur):
        s.commit()
        return {"lead_id": lead.id, "written": False, "kept_edits": True,
                "reason": "kept in its old shape: you edited it (Rewrite in the panel writes it as waves of 3)"}
    linkedin_only_before = old_plan.get("email_part") is False and not old_plan.get("email_blocked")
    if lead.chain_approved_at is not None and not (linkedin_only_before and email_sendable(lead)):
        s.commit()
        return {"lead_id": lead.id, "written": False, "reason": "its chain is approved (unapprove it to write it again)"}
    if protect_edits and any(t.channel == "email" and t.status == "draft" and t.edited_at for t in cur):
        s.commit()
        return {"lead_id": lead.id, "written": False, "kept_edits": True, "reason": "kept: you edited its emails (Rewrite in the panel writes it again)"}
    # P8 Part G 6: an agency whose MAIN offer is white-label work for other agencies is a competitor, not a prospect: no chain
    if hk.segment_of(campaign) == "agency":
        why = vendor_reason(s, lead)
        if why:
            res = _not_written(s, lead, f"Not a fit: white-label vendor ({why})", _kept_linkedin(cur, old_jobs))
            return {**res, "too_few": False, "not_fit": True}
        ensure_gap_hook(s, lead)
    connected = lead.invite_status == "connected"
    kept = _kept_linkedin(cur, old_jobs)
    if not connected:
        kept = {j: t for j, t in kept.items() if j in ("intro", "pointer")}
    ctx = wave_context(s, lead, campaign, kept_jobs=set(kept), exclude_touch_ids={t.id for t in kept.values()})
    p = ctx["plan"]
    if p.get("too_few"):                                  # P6 rule 5: nothing new = no message (P4a's intro-only draft is gone)
        return _not_written(s, lead, p["waiting"], kept)
    steps = p["steps"]
    to_write = [st for st in steps if st["job"] not in ("intro", "pointer") and st["job"] not in kept]
    if not to_write:
        s.commit()
        return {"lead_id": lead.id, "written": False, "reason": "its LinkedIn messages are kept as they are (approved or edited); "
                + ("nothing else to write yet" if not p.get("email_part") else "the email wave has no fact left")}
    prompt = build_prompt(s, lead, campaign, ctx)
    s.commit()                                   # P3b #3: no transaction stays open across the model call
    data = aiclient.parse_json(ask(prompt, model=aiclient.SONNET, max_tokens=6000, kind="metro_chain"))
    if not isinstance(data, dict) or not isinstance(data.get("touches"), list):
        raise aiclient.AIError("unexpected answer shape")
    got: dict[str, dict] = {}
    alias = {"value4": "value", "tip": "value", "l2": "li_hook", "linkedin_hook": "li_hook", "linkedin_2": "li_hook",
             "l3": "li_close", "linkedin_close": "li_close", "linkedin_3": "li_close"}
    for t in data["touches"]:
        if isinstance(t, dict) and t.get("job"):
            j = str(t["job"]).strip().lower()
            got.setdefault(alias.get(j, j), t)
    seg, first, company = ctx["segment"], ctx["first"], ctx["company"]
    # the messages, as the model wrote them, then the deterministic rules
    items, missing = [], []
    for st in to_write:
        key = "value" if st["job"] in ("value", "value4") else st["job"]
        t = got.get(key)
        if t is None:
            missing.append(st["step"])
            continue
        items.append({"step": st["step"], "job": st["job"], "channel": st["channel"], "reply": st.get("reply"),
                      "leadin": ctx["leadin_for"].get(key),
                      "subject": None if (st.get("reply") or st["channel"] == "linkedin") else (str(t.get("subject") or "").strip() or None),
                      "body": str(t.get("body") or "")})
    # P10 Part B 4: the company's own words are kept capitalised only as its name ("Right Rudder Marketing"), never one by one
    proper = writing.proper_words(*(h.fact for h in ctx["facts"])) | {company, first} - {""}
    titles = [c["title"] for c in ctx["case_for"].values() if c]
    items = writing.apply_rules(items, first=first, company=company, seed=ctx["seed"], sender=ctx["sender"],
                                protect_extra=titles, proper=proper)
    # P12 Part E 1: the agency subjects are hand-written, rotated across the campaign (the model's subject is replaced). Set AFTER
    # apply_rules: the pool is in sentence case already and the company's short name keeps its own capitals ("FlyDog", "Commit")
    if seg == "agency":
        for x in items:
            if x["channel"] != "email" or x.get("reply"):
                continue
            j = "value" if x["job"] in ("value", "value4") else x["job"]
            pool, key = ((writing.SUBJECTS_HOOK, "subject_hook") if j == "hook" else (writing.SUBJECTS_CLOSE, "subject_close")
                         if j == "value" else (None, None))
            if pool is not None:
                from .endings import NICHE_ACCOUNT
                x["subject"] = writing.subject_text(pool, (ctx.get("variants") or {}).get(key, 0),
                                                    service=(ctx.get("svc_for") or {}).get(j) or ctx["angle"].get("service_key"),
                                                    niche_words=NICHE_ACCOUNT.get(str(ctx.get("said_kind") or "")),
                                                    company=writing.subject_company(company) if company else "")
    # P10 Part E 1: message 1 ends on the warm line + small offer given (no question)
    for x in items:
        line = (ctx.get("ending_for") or {}).get(x["step"])
        if line:
            x["body"] = writing.place_ending(x["body"], x["channel"], line, first=first, sender=ctx["sender"])
    # P9 Part B 4-5: THE case sentence (a subject, a whole number) where the model put it, before the call to action
    for x in items:
        c = ctx["case_for"].get(x["step"])
        if c and x["step"] in (ctx.get("close_for") or {}):
            continue                             # P10: the close names its case in its own wording
        if c:
            svc = (ctx.get("svc_for") or {}).get("value" if x["job"] in ("value", "value4") else x["job"])
            if x["job"] == "approach" and p.get("one_fact"):
                # P13 Part B 1: message 2 of a one-fact wave = our case next to the client message 1 named, and one ask; nothing else
                x["body"] = one_fact_approach(x["body"], first=first, sender=ctx["sender"], ask=writing.offer_hint((ctx.get("variants") or {}).get("ask", 0)))
            x["body"] = claims.place_case(x["body"], x["channel"], caseid.case_sentence(c, svc), caseid.wording(c), first=first,
                                          sender=ctx["sender"], bridge=(ctx.get("bridge_for") or {}).get(x["step"]))
        elif ctx["segment"] == "agency":
            x["body"] = claims.drop_empty_bridge(x["body"], x["channel"], first=first, sender=ctx["sender"])
    # P10 Part C 1 / H 1-2: the close: the model's adaptation if it holds, else the hand-written wording
    close_source = {}
    for x in items:
        if x["step"] not in (ctx.get("close_for") or {}):
            continue
        wave_ch = x["channel"]
        earlier = set().union(set(), *[claims.offer_shapes(claims._content(y, ctx["sender"])) for y in items
                                       if y["channel"] == wave_ch and y["step"] < x["step"] and y["job"] not in ("intro", "pointer")])
        j = "li_close" if x["job"] == "li_close" else "value"
        x["body"], close_source[x["step"]] = finish_close(
            x["body"], x["channel"], first=first, sender=ctx["sender"],
            variant=ctx["variants"]["close_li" if j == "li_close" else "close_email"], case=ctx["case_for"].get(x["step"]),
            svc=(ctx.get("svc_for") or {}).get(j), angle=ctx["angle"], niche=ctx.get("said_kind"), company=company, earlier_shapes=earlier)
    by_step = {x["step"]: x for x in items}
    # intro and (P3b's) pointer: BUILT by code
    value = next((x for x in items if x["job"] in ("value", "value4")), None)
    notes_issues = []
    for st in steps:
        if st["job"] in kept:
            continue
        if st["job"] == "intro":
            b = writing.build_intro(first=first, title=lead.title, company=company, families=ctx["angle"]["families"], seed=ctx["seed"], segment=seg,
                                    service=ctx["angle"].get("service_key"), sender=ctx.get("sender_info"),
                                    variant=(ctx.get("variants") or {}).get("intro"))
            if b["text"]:
                by_step[st["step"]] = {"step": st["step"], "job": "intro", "channel": "linkedin", "subject": None, "body": b["text"]}
            else:
                missing.append(st["step"])
                notes_issues.append(f"the intro could not be built (no {', '.join(b['missing'])})")
        elif st["job"] == "pointer":
            b = writing.build_pointer(first=first, subject=value["subject"] if value else None, company=company, seed=ctx["seed"])
            by_step[st["step"]] = {"step": st["step"], "job": "pointer", "channel": "linkedin", "subject": None, "body": b["text"]}
            if b["generic"]:
                notes_issues.append("the pointer's topic is generic (the value email has no usable subject)")
    # store: the old draft goes only now, after the model answered (an error above leaves the old draft as it was).
    # P4a / P4b: the LinkedIn messages that are approved, sent or edited stay (the wave "keeps its LinkedIn part").
    keep_ids = {x.id for x in kept.values()}
    kept_steps = {job: (x.step, x.day) for job, x in kept.items()}
    _clear_drafts_except(s, lead, keep_ids)
    s.flush()
    # _clear_drafts frees the hooks with a bulk UPDATE the session does not see, and SQLite reuses the deleted touch ids: without
    # this, a hook whose old and new touch share an id looks unchanged and stays NULL (the ledger loses the fact; found in P3b)
    s.expire_all()
    now = utcnow()
    for st in steps:
        if st["job"] in kept_steps:               # P4a: the kept message is not written again; the plan points at it
            ks, kd = kept_steps[st["job"]]
            st.update(step=ks, kept=True)
            if kd is not None:
                st["day"] = kd
            if ks == 0:
                st["on_accept"] = True
            continue
        x = by_step.get(st["step"])
        if x is None:
            continue
        st["leadin"] = x.get("leadin")
        if st["job"] in ("value", "value4") and ctx.get("value_kind"):
            st["variant"] = ctx["value_kind"]          # P4d: the agency Email 3 (second case / follow-up / callback)
            if ctx.get("case2_far"):
                st["case2_far"] = ctx["case2_far"]     # P5 Part 0: the second case left out as too far, and why (the panel says it)
        if st["job"] == "approach" and ctx.get("approach_far"):
            st["case2_far"] = ctx["approach_far"]
        fact = ctx["fact_for"].get(st["job"] if st["job"] not in ("value4",) else "value")
        hook_ids = [fact.id] if fact is not None else []
        attach = ctx["case_for"].get(st["step"])
        # P8: the one service and client industry of the message, and the identity of the case it links (the ledger across waves)
        st["service"] = (ctx.get("svc_for") or {}).get("value" if st["job"] in ("value", "value4") else st["job"])
        st["industry"] = ctx.get("wave_niche")
        if st["step"] in (ctx.get("bridge_to") or {}):         # P13: whose client the case stands next to (the check reads the ledger, not this)
            cl, word = ctx["bridge_to"][st["step"]]
            src = ctx["fact_for"].get("hook" if st["job"] == "approach" and p.get("one_fact") else st["job"])
            st["about"] = {"client": cl["name"], "trait": word, "hook": src.id if src is not None else None}
        st["case_identity"] = ctx["ident"].get(attach["id"]) if attach else None
        body = x["body"]
        row = MetroTouch(lead_id=lead.id, cycle=lead.current_cycle, step=st["step"], channel=st["channel"], subject=x.get("subject"),
                         body=_with_case(body, st["channel"], attach), model_body=body, day=st["day"], status="draft",
                         hook_ids_json=json.dumps(hook_ids), case_link_id=attach["id"] if attach else None)
        s.add(row)
        s.flush()
        for hid in hook_ids:                       # the ledger: this touch holds this fact now
            h = s.get(MetroHook, hid)
            if h is not None:
                h.used_touch_id = row.id
    ac = data.get("angle_check") if isinstance(data.get("angle_check"), dict) else {}
    angle_flag = str(ac.get("note") or "")[:500] if str(ac.get("verdict") or "").lower() == "flag" else None
    job_of_fact = {h.id: j for j, h in ctx["fact_for"].items()}
    lead.chain_track = p["track"]
    lead.chain_written_at = now
    lead.chain_approved_at = None
    case_main = ctx["case"]
    case_nums = sorted({n for c in ctx["case_for"].values() if c for n in caseid.case_numbers(c)})
    lead.chain_json = json.dumps({"plan": p, "angle": ctx["angle"]["text"], "niche": ctx["angle"]["niche"], "service": ctx["angle"]["service"],
                                  "wave_niche": ctx.get("wave_niche"), "case_niche": ctx.get("case_niche"), "allowed_numbers": case_nums,
                                  "facts": [{"id": h.id, "kind": h.kind, "fact": h.fact, "job": job_of_fact.get(h.id),
                                             "wave": "linkedin" if job_of_fact.get(h.id, "").startswith("li_") else "email"} for h in ctx["facts"]],
                                  "case": case_main, "cases_by_step": {str(k): v for k, v in ctx["case_for"].items()},
                                  "case_by_hand": bool(lead.case_choice_id and case_main),
                                  "case_note": None if case_main else "no IT Force case matches their client niche and the service: pick one with Change case",
                                  "missing_steps": missing, "hooks_offered": len(ctx["hooks"]), "angle_flag": angle_flag,
                                  "issues": notes_issues, "taglines": ctx["taglines"],
                                  # P10: the hand-written wordings this chain uses (rotation across the campaign), whose close stands
                                  "variants": ctx.get("variants") or {}, "close_source": {str(k): v for k, v in close_source.items()},
                                  "written_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}, ensure_ascii=False)
    s.flush()
    res = recheck(s, lead, campaign)
    s.commit()
    return {"lead_id": lead.id, "written": True, "touches": len([x for x in steps if x["step"] in by_step]), "ok": res["ok"],
            "track": p["track"], "waiting": p["waiting"], "emails": len([x for x in steps if x["channel"] == "email"]),
            "linkedin_wave": p.get("shape") == "linkedin_first"}


def vendor_reason(s: Session, lead: MetroLead) -> str | None:
    """P8 Part G 6: why this lead's agency is a white-label VENDOR to other agencies (its main offer), or None."""
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    desc = " | ".join(h.fact or "" for h in hk.hooks_query(s, lead).all() if "linkedhelper.company.description" in (h.source_field or ""))
    return claims.white_label_vendor(_scan(company), desc)


def ensure_gap_hook(s: Session, lead: MetroLead) -> MetroHook | None:
    """P8 Part E 6: a LIKELY service gap (claims.likely_gap: the service missing from their services list AND a services page
    read) is stored once as a company hook of kind service_gap with that evidence. It drives the angle only: it is never a fact a
    message recites (usable_facts leaves it out) and never asserted."""
    if not lead.company_id:
        return None
    company = s.get(MetroCompany, lead.company_id)
    gap = claims.likely_gap(_scan(company))
    if not gap:
        return None
    have = (s.query(MetroHook).filter(MetroHook.company_id == lead.company_id, MetroHook.scope == "company", MetroHook.kind == "service_gap",
                                      MetroHook.source_field == "website.services, website.pages_read").first())
    if have is not None:
        return have
    h = MetroHook(company_id=lead.company_id, scope="company", kind="service_gap", fact=gap["evidence"],
                  source_field="website.services, website.pages_read", seen_at=company.website_scan_at or utcnow(),
                  cycle=lead.current_cycle or 1, evidence_json=json.dumps({"service": gap["service"], "rule": "P8 likely_gap"}),
                  campaign_id=lead.campaign_id)
    s.add(h)
    s.flush()
    return h


def ensure_intro(s: Session, lead: MetroLead) -> bool:
    """Invited and not accepted when the wave was written: once the person ACCEPTS, the LinkedIn intro (built by code, no model
    call) joins the wave as step 0, "on acceptance". Never while the wave is sending; a chain that was approved needs a new
    Approve (the intro is a new message). True when it added one."""
    if lead.invite_status != "connected" or not lead.chain_json:
        return False
    notes = json.loads(lead.chain_json or "{}")
    p = notes.get("plan") or {}
    if p.get("version") not in WAVE_SHAPES or not p.get("intro_on_accept"):
        return False
    ts = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle, MetroTouch.status != "cancelled").all()
    if any(t.channel == "linkedin" for t in ts) or any(t.status in ("scheduled", "sent", "unconfirmed") for t in ts):
        return False
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    first = lead.first_name or (lead.full_name or "").split(" ")[0]
    fams = evm.service_families([str(x) for x in _scan(company).get("services") or []])
    camp = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
    svc = {"Google Ads": "ppc", "SEO": "seo"}.get(str(notes.get("service") or ""))
    seg = hk.segment_of(camp) if camp else "agency"
    vi = (notes.get("variants") or {}).get("intro")
    if vi is None:                               # P10 Part G 1: the intro the campaign used least
        from . import endings as en
        vi = en.least_used(variant_counts(s, lead).get("intro", {}), len(writing.INTRO_AGENCY if seg == "agency" else writing.INTRO_DIRECT), lead.id or 0)
    b = writing.build_intro(first=first, title=lead.title, company=(company.name if company else lead.company_name) or "", families=fams,
                            seed=lead.id or 0, segment=seg, service=svc, sender=sender_of(s), variant=vi)
    if not b["text"]:
        return False
    s.add(MetroTouch(lead_id=lead.id, cycle=lead.current_cycle, step=0, channel="linkedin", body=b["text"], model_body=b["text"], day=None,
                     status="draft", hook_ids_json="[]"))
    p["steps"] = [{"step": 0, "job": "intro", "channel": "linkedin", "day": None, "on_accept": True}] + [x for x in p.get("steps", []) if x.get("step") != 0]
    p["intro_on_accept"] = False
    notes["plan"] = p
    notes.setdefault("variants", {})["intro"] = b.get("variant", vi)
    lead.chain_json = json.dumps(notes, ensure_ascii=False)
    lead.chain_approved_at = None
    s.flush()
    if camp is not None:
        recheck(s, lead, camp)
    return True


def set_case(s: Session, lead: MetroLead, case_id: int | None) -> dict:
    """"Change case": the chosen case goes under ONE message (a draft only: P4b's LinkedIn L2, else the approach email) and is kept
    for later rewrites. case_id None = back to the automatic match. P8: never an excluded case, never an identity this chain or an
    earlier wave of the lead already links (two pages of one client are the same case), and on LinkedIn only an English address."""
    row = s.get(MetroCaseLink, case_id) if case_id is not None else None
    if case_id is not None and row is None:
        raise ValueError("no such case")
    if row is not None and row.excluded_at is not None:
        raise ValueError("this case is excluded" + (f" ({row.excluded_reason})" if row.excluded_reason else "") + ": include it again in Settings > Cases first")
    notes = json.loads(lead.chain_json or "{}") if lead.chain_json else {}
    jobs = _jobs_of(notes)
    cur = _current(s, lead)
    carriers = [t for t in cur if t.status == "draft" and (jobs.get(t.step) or {}).get("job") in ("approach", "li_hook")]
    case, per_job = None, {}
    if row is not None:
        case = cases.case_dict(row)
        if carriers:
            carriers = [t for t in carriers if t.channel != "linkedin" or case["english_url"]][:1]
            if not carriers:
                raise ValueError("LinkedIn shows the raw link and this case's address is a transliteration: pick a case with an English address")
        ident = caseid.identity_map(s)
        mine = ident.get(row.id)
        earlier = caseid.used_identities(s, lead.id, lead.current_cycle, ident, earlier_only=True)
        if mine in earlier:
            raise ValueError(f"this case (or another page of the same client) was already linked in wave {earlier[mine][0][0]} of this lead")
        other = next((t for t in cur if t.case_link_id and t not in carriers and ident.get(t.case_link_id) == mine), None)
        if other is not None:
            raise ValueError(f"step {other.step} of this chain already links this case (or another page of the same client): the same case is never linked twice")
    lead.case_choice_id = case_id
    if case_id is None and notes:
        camp = s.get(MetroCampaign, lead.campaign_id)
        if camp is not None:
            ctx = wave_context(s, lead, camp)
            case = ctx["case"]
            per_job = {x["job"]: ctx["case_for"].get(x["step"]) for x in ctx["plan"]["steps"]}
    if carriers:
        if any(t.approved_at is not None for t in carriers):
            raise ValueError("the message with the case is approved: unapprove the chain to change its case")
        for t in carriers:
            job = (jobs.get(t.step) or {}).get("job")
            c = case if case_id is not None else per_job.get(job, case)
            t.body = _with_case(_model_text(t), t.channel, c)
            t.case_link_id = c["id"] if c else None
        notes["case"] = case
        notes["case_by_hand"] = case_id is not None
        notes["case_note"] = None if case else "no IT Force case matches their client niche and the service: pick one with Change case"
        lead.chain_json = json.dumps(notes, ensure_ascii=False)
    s.commit()
    return {"case": case, "attached": bool(carriers)}


def case_options(s: Session, lead: MetroLead) -> dict:
    """The "Change case" picker: the cases that FIT (caseid.fits: the client niche AND the service, P8 Part E 4) first, then all the
    others; never an excluded case. `used` = the step or wave of this lead that already links the same case."""
    camp = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
    seg = hk.segment_of(camp) if camp else "agency"
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    facts = pick_facts(available_hooks(s, lead, seg) + [h for h in hk.hooks_query(s, lead).all() if h.used_touch_id is not None])
    angle = angle_of(company, lead, facts, seg, all_hooks=list(hk.hooks_query(s, lead).all()))
    ranked = cases.match_cases(s, angle["niches"], set(angle["services"]))
    notes = json.loads(lead.chain_json or "{}") if lead.chain_json else {}
    cur = (notes.get("case") or {}).get("id")
    niche = notes["wave_niche"] if "wave_niche" in notes else angle["niche"]
    ident = caseid.identity_map(s)
    used = caseid.used_identities(s, lead.id, lead.current_cycle, ident)
    matching, others = [], []
    for r in ranked:
        ok, why = caseid.fits(r, niche, angle["service_key"])
        hit = used.get(ident.get(r["id"]))
        r["used"] = (f"linked in step {hit[0][1]}" if hit[0][0] == lead.current_cycle else f"linked in wave {hit[0][0]}") if hit else None
        r["why"] = (f"their clients: {niche}, " if ok and niche else "") + " and ".join(cases.SERVICE_LABEL.get(x, x) for x in r["service_match"]) if ok else why
        (matching if ok else others).append(r)
    return {"niches": [niche] if niche else [], "service": angle["service"], "current_id": cur, "by_hand": bool(lead.case_choice_id),
            "matching": matching, "others": others}


# ───────────────────────── review: edit, approve, send anyway ─────────────────────────

def edit_touch(s: Session, touch: MetroTouch, *, body: str | None = None, subject: str | None = None) -> dict:
    """A person's edit. The case line stays code's (it is put back under the edited text); approvals of the chain are cleared."""
    lead = s.get(MetroLead, touch.lead_id)
    if touch.status != "draft":
        raise ValueError(f"this touch is {touch.status}; only a draft can be edited")
    if body is not None:
        case = None
        if touch.case_link_id:
            c = s.get(MetroCaseLink, touch.case_link_id)
            case = cases.case_dict(c) if c else None
        touch.body = _with_case(str(body).replace("\r\n", "\n").strip(), touch.channel, case)
    if subject is not None and touch.channel == "email":
        touch.subject = str(subject).strip() or None
    touch.edited_at = utcnow()
    for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.status == "draft").all():
        t.approved_at = None
        t.send_anyway_at = None
    lead.chain_approved_at = None
    camp = s.get(MetroCampaign, lead.campaign_id)
    res = recheck(s, lead, camp)
    s.commit()
    return res


def approve(s: Session, lead: MetroLead, *, send_anyway: bool = False) -> dict:
    """Approve a chain. A chain whose checks fail can only be approved with `send_anyway`, which records its date on every
    failing touch (the Hard rule: the person decides, the record shows it)."""
    camp = s.get(MetroCampaign, lead.campaign_id)
    res = recheck(s, lead, camp)
    touches = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.status == "draft").all()
    if not touches:
        raise ValueError("no chain to approve")
    if not res["ok"] and not send_anyway:
        raise ValueError("the chain fails its checks (Do not send as is): fix it, or use Send anyway")
    now = utcnow()
    for t in touches:
        t.approved_at = now
        if not t.checks_passed:
            t.send_anyway_at = now
    lead.chain_approved_at = now
    notes = json.loads(lead.chain_json or "{}")
    notes["approved"] = {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "send_anyway": bool(send_anyway and not res["ok"])}
    lead.chain_json = json.dumps(notes, ensure_ascii=False)
    s.commit()
    return {"approved": True, "send_anyway": bool(send_anyway and not res["ok"])}


def unapprove(s: Session, lead: MetroLead) -> dict:
    for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.status == "draft").all():
        t.approved_at = None
        t.send_anyway_at = None
    lead.chain_approved_at = None
    s.commit()
    return {"approved": False}


def unwritable(s: Session, lead: MetroLead, campaign: MetroCampaign | None) -> str | None:
    """P13 Part E: why the rules would not write this lead NOW ("1 usable fact, no fitting case"), or None when Write chains would.
    The same code that plans the wave says it (facts_plan), so the screen and the run agree. Reads only."""
    if campaign is None:
        return None
    kept = _kept_linkedin(_current(s, lead), _jobs_of(json.loads(lead.chain_json or "{}") if lead.chain_json else {}))
    if lead.invite_status != "connected":
        kept = {j: t for j, t in kept.items() if j in ("intro", "pointer")}
    f = facts_plan(s, lead, campaign, kept_jobs=set(kept), exclude_touch_ids={t.id for t in kept.values()})
    if not f["plan"].get("too_few"):
        return None
    n = f["usable"]
    if not f["all_h"]:
        return "no facts yet: Write hooks first"
    if n == 1 and f["why_one"]:
        return "1 usable fact, " + ("no fitting case" if f["why_one"].startswith("no fitting") else "not a strong one")
    return f"{n} usable {'fact' if n == 1 else 'facts'}"


def keeps_edits(s: Session, lead: MetroLead) -> bool:
    """The batch click (write_chain's protect_edits) leaves this wave as it is: Oleh edited its emails, or an old shape. Reads only."""
    cur = _current(s, lead)
    old = ((json.loads(lead.chain_json or "{}") if lead.chain_json else {}).get("plan") or {}).get("version") in OLD_SHAPES
    return any(t.edited_at for t in cur) if old else any(t.channel == "email" and t.status == "draft" and t.edited_at for t in cur)


def stale_draft(lead: MetroLead, notes: dict, ts: list[MetroTouch]) -> bool:
    """P13 Part D 4 (Ahmad's 4 messages from before P6): a plain draft that no button could reach, because its lead has no channel, so
    Write chains and Rewrite flagged both left it: an old shape, or one with "Do not send as is" flags. Pure."""
    if not ts or has_channel(lead) or lead.chain_approved_at or any(t.status != "draft" or t.edited_at or t.approved_at or t.send_anyway_at for t in ts):
        return False
    return (notes.get("plan") or {}).get("version") in OLD_SHAPES or not all(t.checks_passed for t in ts) or bool(notes.get("chain_flags"))


def chain_status(s: Session, lead: MetroLead, touches: list[MetroTouch] | None = None) -> dict:
    """The Chain cell: not written / written N touches / issues / approved / sending step X / held / stopped."""
    if lead.stopped_reason:
        from . import handmark                    # P11 Part A: "Replied (by hand)" / "Excluded from sending: <reason>"
        return handmark.status_label(lead) or {"state": "stopped", "label": "stopped: " + lead.stopped_reason}
    if lead.account_role == "held":
        return {"state": "held", "label": "held: same company", "primary_lead_id": lead.primary_lead_id}
    ts = touches if touches is not None else s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                                                        MetroTouch.status != "cancelled").order_by(MetroTouch.step).all()
    channel = has_channel(lead)
    if not ts:
        # P4a, fix 14: no chain is written for a lead without a channel; one with a channel is "ready to write"
        if lead.status != "new":
            return {"state": "none", "label": "not written"}
        if not channel:
            return {"state": "waiting", "label": waiting_reason(lead)}
        camp = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
        if camp is not None and hk.segment_of(camp) == "agency":
            why = vendor_reason(s, lead)              # P8 Part G 6
            if why:
                return {"state": "not_fit", "label": f"Not a fit: white-label vendor ({why})"}
        why = unwritable(s, lead, camp)              # P13 Part E: never "ready to write" for a lead the rules would not write
        if why:
            return {"state": "too_few", "label": f"not written: {why}"}
        return {"state": "ready", "label": "ready to write"}
    notes = json.loads(lead.chain_json or "{}") if lead.chain_json else {}
    # P6 Part A (item 4): the wave is over: resting / re-read needed / nothing new / the yearly limit, or due for a new wave
    from . import waves
    ws = waves.cycle_state(s, lead, ts)
    if ws["state"] in waves.REST_STATES:
        return {"state": "resting", "label": ws["label"], "wave_state": ws["state"]}
    if ws["state"] == "due":
        return {"state": "due", "label": ws["label"], "wave_state": "due"}
    sent = [t for t in ts if t.status in ("sent", "scheduled", "unconfirmed")]
    if sent and any(t.channel == "email" for t in sent):
        return {"state": "sending", "label": f"sending step {max(t.step for t in sent)}"}
    p = notes.get("plan") or {}
    li_shape = p.get("shape") == "linkedin_first"
    # P6 item 6: a plain draft of an OLD shape (before the waves of 3), or an email wave whose lead got connected before it went
    # out, is rewritten by the next Write chains click ("ready"); an approved, sending or edited one keeps its shape (below)
    plain = not sent and not lead.chain_approved_at and not any(t.edited_at or t.approved_at or t.send_anyway_at for t in ts)
    if plain and channel and p.get("version") in OLD_SHAPES:
        return {"state": "ready", "label": f"old shape ({len(ts)} messages): Write chains rewrites it as waves of 3", "touches": len(ts), "old_shape": True}
    if plain and p.get("version") == WAVE_VERSION and p.get("shape") == "email" and lead.invite_status == "connected":
        return {"state": "ready", "label": "connected since it was written: Write chains rewrites it LinkedIn first", "touches": len(ts)}
    if p.get("email_part") is False and not p.get("email_blocked") and email_sendable(lead):
        kept = "the LinkedIn messages are kept" if li_shape and not p.get("no_facts") else "the LinkedIn intro is kept"
        return {"state": "ready", "label": f"ready to write the emails ({kept})", "touches": len(ts)}
    if sent:
        return {"state": "sending", "label": f"sending step {max(t.step for t in sent)}"}
    if lead.chain_approved_at:
        anyway = any(t.send_anyway_at for t in ts)
        return {"state": "approved", "label": "approved" + (" (send anyway)" if anyway else ""), "touches": len(ts)}
    if stale_draft(lead, notes, ts):
        return {"state": "issues", "label": f"Do not send as is: a draft of {len(ts)} from before the current rules, and no channel to write a new "
                "one for. Rewrite flagged removes it", "touches": len(ts), "stale": True}
    if not channel:
        return {"state": "waiting", "label": f"{waiting_reason(lead)} · draft of {len(ts)} kept", "touches": len(ts)}
    if p.get("no_facts") or (p.get("email_part") is False and not li_shape):
        return {"state": "written", "label": "LinkedIn intro written · L2 and L3 need hooks" if p.get("no_facts")
                else "LinkedIn intro written · the emails wait for an email", "touches": len(ts)}
    if not all(t.checks_passed for t in ts) or notes.get("chain_flags"):
        return {"state": "issues", "label": f"Do not send as is ({len(ts)} touches)" + (" · old shape, kept: you edited it" if p.get("version") in OLD_SHAPES else ""),
                "touches": len(ts)}
    if p.get("version") in OLD_SHAPES:
        return {"state": "written", "label": f"written {len(ts)} messages (old shape, kept: you edited it; Rewrite makes waves of 3)", "touches": len(ts)}
    if li_shape:
        n_li = len([t for t in ts if t.channel == "linkedin"])
        n_em = len(ts) - n_li
        return {"state": "written", "label": f"written: LinkedIn {n_li}" + (f" + email {n_em} if no reply" if n_em else
                                                                             (" · the emails wait for an email" if not email_sendable(lead) else "")),
                "touches": len(ts)}
    return {"state": "written", "label": f"written {len(ts)} touches", "touches": len(ts)}


def old_mixed_shape(lead: MetroLead, notes: dict) -> bool:
    """P4b: a connected lead whose wave is still P3b's mixed shape (intro + emails + pointer, plan version 2). P6: one of the
    OLD_SHAPES (old_shape_note says what happens to it)."""
    p = notes.get("plan") or {}
    return lead.invite_status == "connected" and p.get("version") == 2 and p.get("track") == "linkedin_first" and p.get("email_part") is not False


def kyiv_today() -> str:
    from .gate import today
    return today()


def lead_canadian(s: Session, lead: MetroLead) -> bool:
    """P10 Part B 1: Canada Day is skipped for a lead in Canada (its location, or its company's country)."""
    from .holidays import lead_is_canadian
    return lead_is_canadian(lead, s.get(MetroCompany, lead.company_id) if lead.company_id else None)


def touch_dates(notes: dict, touches: list[MetroTouch], start_iso: str | None = None, canada: bool = False) -> dict[int, dict]:
    """P4b: {step: {"wd", "date", "wave"}} for a wave planned in working days (LinkedIn first): L1 on `start_iso` (default: today,
    Kyiv; a weekend start moves to Monday), every other message `wd` working days later. P10: holidays are skipped (Canada Day too
    for a Canadian lead)."""
    p = notes.get("plan") or {}
    steps = [x for x in p.get("steps") or [] if x.get("wd") is not None]
    if not steps:
        return {}
    dates = writing.step_dates(steps, start_iso or kyiv_today(), canada)
    return {int(x["step"]): {"wd": x["wd"], "date": dates.get(int(x["step"])), "wave": x.get("wave")} for x in steps}


def touch_dict(s: Session, t: MetroTouch, ledger: dict[int, dict], jobs: dict[int, dict] | None = None) -> dict:
    ids = json.loads(t.hook_ids_json or "[]")
    job = (jobs or {}).get(t.step) or {}
    case = None
    if t.case_link_id:
        c = s.get(MetroCaseLink, t.case_link_id)
        case = cases.case_dict(c) if c else None
    return {"id": t.id, "step": t.step, "channel": t.channel, "day": t.day, "subject": t.subject, "body": t.body,
            "text": _model_text(t), "hook_ids": ids, "hooks": [ledger[i]["fact"] for i in ids if i in ledger],
            "checks": json.loads(t.checks_json or "[]"), "checks_passed": bool(t.checks_passed), "status": t.status,
            "approved_at": t.approved_at.isoformat() if t.approved_at else None,
            "send_anyway_at": t.send_anyway_at.isoformat() if t.send_anyway_at else None,
            "edited": t.edited_at is not None, "case": case, "job": job.get("job"), "reply": bool(job.get("reply")),
            "after_step": job.get("after_step"), "working_days_after": job.get("working_days_after"), "on_accept": bool(job.get("on_accept")),
            "wave": job.get("wave"), "wd": job.get("wd"), "only_if_no_reply": bool(job.get("only_if_no_reply")), "kept": bool(job.get("kept")),
            "variant": job.get("variant"), "case2_far": job.get("case2_far"),
            # P5 item 7: the email as it will look (the case a link on natural words inside the message; LinkedIn keeps its line)
            "preview": (_mail_render.preview_segments(t.body or "", case, job=job.get("job")) if t.channel == "email" and case else None)}


def chain_view(s: Session, lead: MetroLead) -> dict:
    ts = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                    MetroTouch.status != "cancelled").order_by(MetroTouch.step).all()
    ledger = ledger_view(s, lead)
    notes = json.loads(lead.chain_json or "{}") if lead.chain_json else {}
    jobs = _jobs_of(notes)
    notes.pop("taglines", None)
    if notes.get("plan"):                       # P4a: what the wave waits for is today's answer, not the one stored when it was written
        p = dict(notes["plan"])
        if p.get("email_part") is False:
            p["waiting"] = None if email_sendable(lead) else p.get("waiting")
        else:
            p["waiting"] = waiting_reason(lead) or track_of(lead)[1]
        notes["plan"] = p
    notes["channel"] = has_channel(lead)
    # P4b: the dates of a LinkedIn-first plan (if L1 goes today), and why an old mixed wave keeps its shape
    start = kyiv_today()
    dates = touch_dates(notes, ts, start, lead_canadian(s, lead))
    out = []
    for t in ts:
        d = touch_dict(s, t, ledger, jobs)
        if t.step in dates:
            d["date"] = dates[t.step]["date"]
        out.append(d)
    if dates:
        notes["dates_from"] = start
    if ts and (notes.get("plan") or {}).get("version") in OLD_SHAPES:
        notes["shape_note"] = old_shape_note(lead, notes, ts)
    from . import waves
    notes["wave_state"] = waves.cycle_state(s, lead, ts)
    return {"status": chain_status(s, lead, ts), "track": lead.chain_track, "notes": notes, "touches": out}


def old_shape_note(lead: MetroLead, notes: dict, ts: list[MetroTouch]) -> str:
    """P6 item 6: why a chain written before the waves of 3 keeps its shape, or that the next Write chains click rewrites it."""
    n_li = len([t for t in ts if t.channel == "linkedin"])
    shape = f"{n_li} LinkedIn + {len(ts) - n_li} email messages" if n_li else f"{len(ts)} emails"
    why = ("it is sending" if any(t.status in ("scheduled", "sent", "unconfirmed") for t in ts) else
           "it is approved" if lead.chain_approved_at else
           "you edited it" if any(t.edited_at for t in ts) else None)
    if why:
        return (f"Written in the old shape ({shape}), before every wave became 3 messages. It keeps that shape because {why}; take "
                "the approval back or Rewrite to get waves of 3.")
    return f"Written in the old shape ({shape}): the next Write chains click rewrites it as waves of 3."


# ───────────────────────── a batch (background; one at a time) ─────────────────────────

class ChainsRun:
    lock = threading.Lock()
    state: dict = {"running": False}
    stop_flag = threading.Event()


def stop_chains() -> None:
    ChainsRun.stop_flag.set()


def targets(s: Session, campaign: MetroCampaign, lead_ids: list[int]) -> dict:
    """Which of these leads get a chain: usable leads, one primary per company (decided here). Returns the primaries to write
    and the held colleagues."""
    leads = [l for l in s.query(MetroLead).filter(MetroLead.id.in_(lead_ids)).all() if l.status == "new" and not l.stopped_reason] if lead_ids else []
    groups = accounts.assign(s, leads)
    primaries, held = [], []
    for l in leads:
        if l.account_role == "primary":
            primaries.append(l.id)
        else:
            held.append(l.id)
    # a primary that is not among the given leads (the person ticked a colleague): it gets the chain, never the colleague
    for _cid, ordered in groups.items():
        if ordered and ordered[0].id not in primaries and any(x.id in lead_ids for x in ordered):
            primaries.append(ordered[0].id)
    s.commit()
    return {"primaries": list(dict.fromkeys(primaries)), "held": held}


def rewritable(s: Session, lead: MetroLead, touches: list[MetroTouch] | None = None) -> bool:
    """P8 Part C 2: may "Rewrite flagged" write this chain again? Only a flagged one ("Do not send as is") in which nothing is
    approved, sending, sent or edited by hand."""
    ts = touches if touches is not None else _current(s, lead)
    if not ts or lead.chain_approved_at is not None:
        return False
    if any(t.status != "draft" or t.approved_at or t.send_anyway_at or t.edited_at for t in ts):
        return False
    return chain_status(s, lead, ts)["state"] == "issues"


def start_chains_run(campaign_id: int, lead_ids: list[int], *, ask=None, background: bool = True, batch: bool = True) -> dict:
    """`batch` (the Write card's click): only primaries with a channel (fix 14), and a wave whose emails Oleh edited is left as it
    is. batch=False is the panel's Rewrite of ONE lead: it writes that lead's wave again (still only with a channel)."""
    from . import progress
    with Session(get_engine()) as s:
        camp = s.get(MetroCampaign, campaign_id)
        tg = targets(s, camp, lead_ids)
        leads_ = {l.id: l for l in s.query(MetroLead).filter(MetroLead.id.in_(tg["primaries"])).all()} if tg["primaries"] else {}
        # P13 Part D 4: a stale draft of a lead with no channel goes through the run, which removes it (and writes nothing)
        waiting = [i for i in tg["primaries"] if i in leads_ and not has_channel(leads_[i])
                   and not stale_draft(leads_[i], json.loads(leads_[i].chain_json or "{}") if leads_[i].chain_json else {}, _current(s, leads_[i]))]
        why_waiting = waiting_reason(leads_[waiting[0]]) if waiting else None
    ids = [i for i in tg["primaries"] if i not in set(waiting)]
    if not ids:
        if waiting:
            one = len(waiting) == 1
            return {"started": False, "waiting": len(waiting), "held": len(tg["held"]),
                    "reason": (f"this lead has no channel yet: {why_waiting}" if one and not batch else
                               f"no lead with a channel yet: {len(waiting)} {'is' if one else 'are'} waiting for an email or a LinkedIn "
                               "acceptance (Find work emails, the Linked Helper webhook, or an import brings one)")}
        return {"started": False, "reason": "no lead to write for (every one is held, stopped or not usable)", "held": len(tg["held"])}
    with ChainsRun.lock:
        if ChainsRun.state.get("running"):
            return {"started": False, "reason": "a run is already going"}
        ChainsRun.stop_flag.clear()
        rid = progress.start("chains", "Writing chains", total=len(ids), campaign_id=campaign_id, stop=stop_chains, by_click=True)
        from . import runqueue
        qid = runqueue.begin("chains", campaign_id, ids, label="Writing chains", progress_id=rid)
        progress.update(rid, queue_id=qid)
        ChainsRun.state = {"running": True, "campaign_id": campaign_id, "total": len(ids), "done": 0, "failed": 0, "ok": 0,
                           "issues": 0, "skipped": 0, "held": len(tg["held"]), "log": [], "progress_id": rid,
                           "waiting": len(waiting), "kept_edits": 0, "linkedin_only": 0,
                           "resting": 0, "too_few": 0, "not_fit": 0, "removed": 0}

    def work():
        st = ChainsRun.state
        try:
            for lid in ids:
                if ChainsRun.stop_flag.is_set():
                    st["stopped"] = True
                    break
                with Session(get_engine()) as s:
                    lead, camp = s.get(MetroLead, lid), s.get(MetroCampaign, campaign_id)
                    progress.update(rid, current=" - ".join(x for x in (lead.full_name, lead.company_name) if x) or str(lid), step="writing the chain")
                    try:
                        r = write_chain(s, lead, camp, ask=ask, protect_edits=batch)
                        if r.get("not_fit"):
                            st["not_fit"] += 1
                        elif r.get("kept_edits"):
                            st["kept_edits"] += 1
                        elif r.get("resting"):
                            st["resting"] += 1
                        elif r.get("too_few"):
                            st["too_few"] += 1
                        elif r.get("removed"):
                            st["removed"] += 1
                        elif r.get("waiting"):
                            st["waiting"] += 1
                        elif not r.get("written"):
                            st["skipped"] += 1
                        elif r.get("linkedin_only"):
                            st["linkedin_only"] += 1
                        elif r.get("ok"):
                            st["ok"] += 1
                        else:
                            st["issues"] += 1
                    except aiclient.AILimitError as e:    # P12 A 2: the usage limit pauses the run; this lead is not done
                        s.rollback()
                        st["paused"] = runqueue.pause(qid, e.resets_at, str(e)) or "unknown"
                        break
                    except Exception as e:
                        s.rollback()
                        st["failed"] += 1
                        st["log"] = (st["log"] + [{"lead_id": lid, "error": f"{type(e).__name__}: {e}"[:200]}])[-20:]
                st["done"] += 1
                runqueue.item_done(qid, lid)
                progress.update(rid, done=st["done"], failed=st["failed"])
        finally:
            st["running"] = False
            from . import lines as _lines
            progress.finish(rid, _lines.line(f"Chains for {_lines.plural(st['done'], 'lead')}" + (" (paused at the Claude usage limit)" if st.get("paused") else " (stopped)" if st.get("stopped") else ""),
                                             _lines.part(st["ok"], "ready to review", "ready to review"),
                                             _lines.part(st["issues"], "with issues", "with issues"),
                                             _lines.part(st["linkedin_only"], "LinkedIn intro", "LinkedIn intros", "(L2 and L3 need hooks)"),
                                             _lines.part(st["held"], "colleague held", "colleagues held", "(same company)"),
                                             _lines.part(st["waiting"], "waiting for a channel", "waiting for a channel"),
                                             _lines.part(st["kept_edits"], "kept as you edited it", "kept as you edited them"),
                                             _lines.part(st["too_few"], "not written", "not written", "(too few usable facts, or one fact with no fitting case)"),
                                             _lines.part(st["removed"], "old draft removed", "old drafts removed", "(no channel yet, nothing written)"),
                                             _lines.part(st["resting"], "resting", "resting", "(their wave is over)"),
                                             _lines.part(st["not_fit"], "not a fit", "not a fit", "(white-label vendors: no chain)"),
                                             _lines.part(st["skipped"], "skipped", "skipped"),
                                             _lines.part(st["failed"], "failed", "failed")),
                            "stopped" if st.get("stopped") or st.get("paused") else "done")
            runqueue.end(qid, "stopped" if st.get("stopped") else "done")

    if background:
        threading.Thread(target=work, name="metro-chains", daemon=True).start()
    else:
        work()
    return {"started": True, "total": len(ids), "held": len(tg["held"]), "waiting": len(waiting), "progress_id": rid}
