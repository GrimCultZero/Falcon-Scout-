"""Writing rules for Metro's waves (P3b, 27 Nov 2026): DevScout's `writingRules.js` + `applyWritingRules.js`
(baba-leada, Oleh's code, ported to Python) rewritten for IT Force's agency line.

Why (METRO_PLAN.md, decision "Chain shape", 27 Nov): P3's chains gave every email a new recited fact ("touches = distinct
hooks") and read like a scraper reading their site back to them. DevScout's shape is the fix:
  * ONE angle per agency, carried through the wave ("you serve clients in X / you sell Y but not Z -> we've done X -> we can be
    your behind-the-scenes Google Ads and SEO team, under your name");
  * only 2-3 real facts in the WHOLE wave: the hook email's observation, a second fact (the approach) and the close's anchor;
    every other message adds an argument, never a new recited fact;
  * every message has a fixed job (WAVE_JOBS); the delivery details live in the approach email only;
  * the human voice is made true BY CODE after the model (`apply_rules`): contractions, soft question lead-ins (never one twice
    in a wave), no em dash or "!", sentence-case subjects, the greeting and the "Artem" sign-off; the LinkedIn intro and the
    pointer to the email are BUILT here and the model never writes them;
  * `lint_wave` reads the whole wave the way the recipient would (DevScout's lintChain + lintBlockers, plus P3b's rules).
P4b (30 Nov, METRO_PLAN 22 and 24, Oleh's FIREBELLY review of 28 Nov):
  * a lead CONNECTED on LinkedIn gets LinkedIn FIRST (`linkedin_first_steps`): L1 the built intro (working day 0), L2 the
    observation + offer written for chat (working day 4), L3 a short close (working day 9); the EMAIL wave starts only if there
    is no reply, 3 working days after L3, on DIFFERENT facts (the ledger: nothing reused across the two waves);
  * the fact is stated PLAINLY ("your services cover social, creators, paid social and retail media, but not search"), never
    vague praise; the reason it matters is NICHE-specific (`NICHE_WHY`), never "I've seen that when an agency ..."; no filler
    openers ("Came across", "I stumbled upon", "Hope you're well"); no compliment closes; one question per message at most;
    "Here's a similar project of ours" is not a phrase to repeat; no false disclaimers ("no agenda", "nothing to sell").
Pure: no database, no AI call, no clock. Running `apply_rules` twice gives the same text.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

# ───────────────────────── 1. One job per touch ─────────────────────────

ONE_ANGLE_RULE = ("One agency = ONE angle, carried through every message of the wave. Only 2-3 real facts in the WHOLE wave: the "
                  "hook email's observation (F1), the second fact (F2, in the approach) and the close's anchor (F3). Every other "
                  "message adds a new ARGUMENT, never a new recited fact and never a new wording of the offer. Check the premise "
                  "against the facts: if a fact contradicts the angle, say so in angle_check (verdict \"flag\").")

WAVE_JOBS = {
    "intro": "LinkedIn intro on acceptance (built by code, not written by you).",
    # P4d (METRO_PLAN 33, the voice pass): the fact, then what WE see in our own work (never their own business explained to them),
    # then the offer in one sentence, then one PLAIN question; short paragraphs (code splits a block over 45 words anyway)
    # P8 (Oleh, 8-15 Dec): no niche tip paragraph for agencies (they know their niche: "steady until the weather turns", "the product
    # feed and Shopping" read as a lecture and repeated across leads); ONE service and ONE client industry per message; the proof is a
    # backed track record or the plain capability; the role names only the service the message is about
    # P9 Part B 1-4 (16 Dec): the fact must lead to the offer (its BRIDGE, given with the fact), the offer is stated in full ONCE
    # per wave, never two sentences in a row saying the same thing, ONE call to action per message, the case before it
    # P10 (Oleh, 18 Dec): message 1 ends on a warm line and a concrete small offer ({ending}, placed by code), never a question;
    # no track-record sentence without its case linked in the wave (Part F 1); the strongest founder fact opens it when it ties
    # to the offer (Part C 3); with a hiring fact, help WHILE they hire, never instead (Part E 5)
    "hook": ("First email of the wave, a NEW thread (write a subject): the observed fact F1 about their clients, their work or their own "
             "background in their clients' field, stated plainly in one sentence (open on it, or with the lead-in given; never their "
             "tagline, never their service list or menu, never something they do NOT have, never \"You describe yourself as\"); then "
             "ONE sentence that ties THIS fact to the offer by its BRIDGE and states the offer (we can take that work on as {role}); "
             "{proof}; then END with this line, word for word, as its own last paragraph: \"{ending}\". No question anywhere in this "
             "email. This is the only message of the wave that states the offer. No tip about their niche. 40-75 words, 3 short "
             "paragraphs."),
    # P10 Part F 3: Email 2's job is PROOF: their client fact + our case sentence + the one ask; it never pitches again
    "approach": ("A reply in the same thread (NO subject). Its job is PROOF, not a second pitch: the second fact F2 (a client of theirs "
                 "or their work) stated plainly in one sentence; {case} Then ONE call to action as the LAST sentence ({offer_hint}). "
                 "Never the offer again in any words: no \"we can take on\", \"we can carry\", \"when your team is full\", \"more ... than "
                 "your team has\", \"for accounts like those\", \"for your <niche> clients\", \"behind-the-scenes\", \"under your name\". "
                 "No question. At most 4 short paragraphs, 35-90 words."),
    # P13 Part B 1 (Oleh, 22 Dec): a wave may stand on ONE strong fact; then message 2 is our case next to the client it named
    "approach_one": ("A reply in the same thread (NO subject). Write ONLY its last sentence: ONE call to action ({offer_hint}). {case} "
                     "Never repeat the fact of the first email, never the offer again, no question. One sentence."),
    "value": ("A NEW thread (write a subject): one practical Google Ads or SEO tip for THEIR clients ({niche}) that they can use "
              "without us. No re-sell, no delivery details, no new fact about them. It closes this 3-email wave, so end with ONE "
              "soft way back (no question needed). 55-85 words."),
    "value4": ("A NEW thread (write a subject): one practical Google Ads or SEO tip for THEIR clients ({niche}) that they can use "
               "without us. No re-sell, no delivery details, no new fact about them. End with one plain question about how they "
               "handle it. 55-85 words."),
    "pointer": "LinkedIn pointer to the email (built by code, not written by you).",
    "close": ("A reply in the value thread (NO subject): a short close, UNDER 60 words, anchored on F3 in one short clause, no "
              "re-sell, one soft way back, graceful, never a compliment."),
    # P4b, LinkedIn FIRST for a connected lead: the hook email's content written for chat, then a short close
    "li_hook": ("LinkedIn message L2 (chat, NO subject, opens \"Hi <first name>,\", no sign-off): the observed fact about their "
                "clients, their work or their own background in their clients' field, stated plainly (F), then ONE sentence that ties "
                "THIS fact to the offer by its BRIDGE and states the offer (we can be {role}), then {proof}, then END with this line, "
                "word for word, as its own last paragraph: \"{ending}\". No question anywhere. This is the only message of the LinkedIn "
                "wave that states the offer. No tip about their niche. UNDER 90 words, short paragraphs. {case}"),
    # P10 Part C 1 / H 1-2: the last message is a short close with NO new fact, built on a hand-written wording ({close})
    "li_close": ("LinkedIn message L3 (chat, NO subject, opens \"Hi <first name>,\", no sign-off), the LAST message of the wave: "
                 "{close_job}"),
}
# P10 Part C 1 (Oleh, 18 Dec): the LAST message of every wave is a short, low-pressure close that knows it is the last one. No new
# fact, 2-3 short sentences, one easy reply, no question and no softener, never "One more thought" / "A quick idea" (Part H 1); it
# points back to the offer in words of its own (Part H 2). The wording is one of endings.CLOSES / CLOSES_CASE, rotated across the
# campaign; the model adapts a few words for the niche and the company, code checks it and falls back to the wording itself.
CLOSE_JOB = ("write THIS close, adapting only a few words so it reads naturally for their clients ({niche}) and {company}: "
             "\"{close}\". Keep its first words (it says plainly it is the last note), keep it to 2-3 short sentences, UNDER 50 words. "
             "No new fact about them, no question, no softener, no compliment, nothing about their time zone, never \"One more "
             "thought\", \"A quick idea\", \"One more thing\", \"Something I noticed\".")
# P4d (METRO_PLAN 32-33, Oleh's note c): the AGENCY line has no tip email. A PPC agency taught PPC basics is "tutoring the expert".
# Email 3 carries a SECOND, different matching case for the same client niche; with none, a short soft follow-up on another fact.
AGENCY_VALUE = {
    # P10 Part C 1 (supersedes P4d's tip-free Email 3 and P9 B 6's callback): Email 3 is the wave's close; with a second case of ours
    # (another identity, the same niche) the close names it plainly as evidence, never as "a thought"
    "close": ("A NEW thread (write a subject: short, sentence case, plain), the LAST email of the wave: " + CLOSE_JOB),
    "close_case": ("A NEW thread (write a subject: short, sentence case, plain), the LAST email of the wave, carrying a second case of "
                   "ours as plain evidence (no result number, the case's words as given): " + CLOSE_JOB),
}
# P6 Part B (Oleh, 1 Dec): the DIRECT (niche) line writes to business owners, not marketers. Every message: ONE thing we noticed on
# their site or in Google, why it costs them customers in plain words, and a SMALL next step tied to that observation (never "book a
# call", never the audit). A matching case of ours (same niche, attached by code) is the proof. The free mini-audit comes only LATER:
# Email 3, or the next wave; never the first message. Tips are allowed here (they are not marketers). The P4d voice rules apply.
DIRECT_JOBS = {
    "hook": ("First email of the wave, a NEW thread (write a subject): ONE thing we noticed on their site or in Google (F, stated "
             "plainly in one sentence, never their tagline); then why it costs them customers, in plain words, tied to that fact "
             "(WHY above, one or two sentences, said as what happens to a customer, never as a lesson); then a SMALL next step tied "
             "to that observation, asked as ONE plain question ({next_step}). No audit, no call, no list of services. "
             "50-90 words, 3-4 short paragraphs."),
    "approach": ("A reply in the same thread (NO subject): a SECOND thing we noticed (F), stated plainly, and why it costs them "
                 "customers in a few words; then in one sentence what we would do about it for them (Google Ads, SEO or the site). "
                 "{case} Then a SMALL next step tied to this observation, as one plain question ({next_step}). No audit, no call. "
                 "50-100 words (UNDER 120, counted by code), short paragraphs."),
    "value": ("A NEW thread (write a subject): Email 3 closes the wave. One practical tip for THEIR business, tied to the angle, that "
              "they can use without us (tips are welcome here: they are business owners, not marketers; no new fact about them). "
              "{audit} 45-85 words."),
    "li_hook": ("LinkedIn message L2 (chat, NO subject, opens \"Hi <first name>,\", no sign-off): ONE thing we noticed on their site "
                "or in Google (F, stated plainly), why it costs them customers in a few plain words (WHY above), then a SMALL next "
                "step tied to it, as one plain question ({next_step}). No audit, no call. UNDER 90 words, short paragraphs. {case}"),
    "li_close": ("LinkedIn message L3 (chat, NO subject, opens \"Hi <first name>,\", no sign-off): a short close, UNDER 50 words, on "
                 "{anchor} in one short clause (what it costs them, in a few words), then one easy way back in your OWN words. {audit} "
                 "No compliment, no re-sell, no claim about their location that the facts do not state."),
}
DIRECT_AUDIT_YES = ("Then, for the FIRST time in this chain, offer the free mini-audit as the easy next step (what it would look at, "
                    "in a few words; free, no price, no call).")
DIRECT_AUDIT_NO = "No audit offer here (it comes in a later message), no question needed."
# The small next step, by the kind of fact it is tied to (the model words it; these are the shape, never copied)
DIRECT_NEXT_STEP = {
    "runs_ads": ["want the three searches where a competitor's ad shows up and yours doesn't?", "should I send what a customer sees when they google your service?"],
    "reviews": ["should I send how your Google listing looks next to the top three near you?", "want the list of what customers mention in the reviews of the places that rank above you?"],
    "site_speed": ["should I send a screenshot of what a customer sees on mobile while the page loads?", "want the two pages that load slowest on a phone?"],
    "site_tracking": ["want me to show which calls and form sends your site is not counting?", "should I send the two actions on your site nobody is measuring?"],
    "site_booking": ["should I send a screenshot of where a customer looks for the booking button?", "want the three steps a customer goes through to book, as they are now?"],
    "site_pages": ["want the list of searches you're missing a page for?", "should I send the searches where a page of yours could show up?"],
    "site_content": ["want the list of searches you're missing?", "should I send the questions customers google that your site doesn't answer?"],
}
DIRECT_NEXT_STEP_DEFAULT = ["want the list of searches you're missing?", "should I send what a customer sees when they google your service near you?"]
# The order in which a fact makes a good observation on the DIRECT line: ranked by what it costs them in customers (PLANNING_CHAT
# handoff: "Direct: ranked by cost to them")
DIRECT_KIND_RANK = ["runs_ads", "reviews", "site_booking", "site_speed", "site_tracking", "site_pages", "site_content", "services",
                    "service_gap", "clients_niche", "case_study", "geography", "hiring", "team_size", "public_voice",
                    "partner_badge", "agency_age", "founder_background"]
AUDIT_WORDS = re.compile(r"\b(?:mini[- ]?audit|free audit|(?:quick|short|free|small) (?:review|check) of your|audit (?:of|for) your)\b", re.I)


def direct_next_step(kind: str | None, seed: int) -> str:
    """The shape of the small next step for a fact of this kind (the model words it in its own way)."""
    return pick(DIRECT_NEXT_STEP.get(str(kind or ""), DIRECT_NEXT_STEP_DEFAULT), seed)


WORDS_MAX = {"intro": 50, "close": 60, "li_hook": 90, "li_close": 50, "approach": 120}
PARA_MAX = 45                 # P4d (METRO_PLAN 31): no paragraph over about 45 words; code splits longer ones at sentence ends
PARA_FLAG = 60                # a paragraph still longer than this (one very long sentence, or a hand edit) is flagged

# P4d (note b): the delivery paragraph keeps its facts but is worded differently per chain: each lead gets two of these, rotated
# P8 Part G 1 (Oleh, 15 Dec): ONE delivery detail per message, rotated from these (the same lines in every chain were a template
# prospects compare); "we already work behind a few agencies" is TRUE (METRO_PLAN 36) and is one of them, at most once per wave
DELIVERY_FACTS = ["the reports and the work carry only your agency's name, never ours",   # P9: "under your name" is the offer, said once
                  "we never talk to your client: the client only ever hears from you",
                  "we work on a European time zone, so what you hand over at the end of your day is back by your morning",
                  "we already work behind a few agencies (say only that, vaguely)",
                  "you keep the client relationship and the strategy; we do the hands-on work in the account"]
DELIVERY_PAIRS = [(0, 1), (0, 2), (1, 2), (0, 3), (2, 3), (1, 3)]
# P10 Part A 2: written to the reader ("you", "your team"), as the message says it.
# P12 Part E 1 / E 7 (the planning chat's scan of run 23: "Send us one account / Pick one client" in 30 of 147 messages, and "Start
# with a free pilot audit on one of your accounts." read as a command): 10 hand-written asks, each an OFFER from us ("happy to ...",
# "glad to ..."), never an imperative; rotated across the CAMPAIGN (chains.choose_variants: the one its other chains used least).
OFFER_HINTS = ["happy to scope one account you're stretched on, if you send it over",       # P9 Part B 4: ONE ask per message
               "happy to start with a free pilot audit on one account",
               "glad to look at one account you'd like a hand with and say what we'd do",
               "if one client is hard to keep up with, we'd gladly take a look and scope it",
               "happy to put together a short plan for one of your accounts, free",
               "we could start small, with one account of your choosing",
               "if an account is waiting for hands, we'd be glad to scope it",
               "happy to walk you through one of your accounts and what we'd change, if you point us to one",
               "glad to take a first look at one account, free of charge",
               "if it helps, we can begin with a single account and see how it goes"]


def delivery_hint(seed: int) -> str:
    return f"this one, in your own words, and no other: {DELIVERY_FACTS[seed % len(DELIVERY_FACTS)]}"


def offer_hint(i: int) -> str:
    """The ask of Email 2, the campaign's least-used wording (P12: was picked by the lead's seed, so 4 wordings filled 147 messages)."""
    return OFFER_HINTS[int(i or 0) % len(OFFER_HINTS)]


# P12 Part E 1 (run 23: "behind-the-scenes" in 51 of 147 messages, "under your name" in 49): message 1 states the offer in ONE of
# these hand-written wordings, rotated across the campaign; "behind-the-scenes" and "under your name" are two of ten, not every chain.
OFFER_LINES = ["your behind-the-scenes {svc} team",
               "extra {svc} hands, with the work going out under your name",
               "a {svc} team your clients never see: they only ever hear from you",
               "a second {svc} team that works inside your process and reports to you",
               "the hands-on {svc} work, while you keep the client and the strategy",
               "{svc} help on the accounts you choose, invisible to the client",
               "a {svc} partner your clients never hear from",
               "a {svc} desk you can hand accounts to, with your name on the reports",
               "overflow {svc} capacity that slots in next to your team",
               "the {svc} people behind your team, never in front of the client"]


def role_words(service: str | None, i: int = 0) -> str:
    """P8 Part G 8: "Google Ads and SEO" only when the angle is capacity on both; else the one service. P12 Part E 1: the wording
    is OFFER_LINES[i], the campaign's least-used one."""
    svc = {"ppc": "Google Ads", "seo": "SEO"}.get(str(service or ""), "Google Ads and SEO")
    return OFFER_LINES[int(i or 0) % len(OFFER_LINES)].replace("{svc}", svc)


# P12 Part E 1 ("when your team is full" in 24 of 147): the capacity words of a fact's BRIDGE, rotated across the campaign
CAPACITY = ["when your team is full", "on the months the work piles up", "when a new client lands before you have the hands for it",
            "for the accounts you'd rather not hire for", "when deadlines stack up", "for the overflow",
            "when the week runs out before the work does", "on the accounts that need more hours than you have spare",
            "while your own people stay on the bigger accounts", "when you want to say yes to more clients"]

# P12 Part E 1 (run 23: "Google Ads and SEO for <X> clients" was the subject of 25 of 48 chains, "Last note ..." of most closes):
# the agency subjects are hand-written and set by code (the model's subject is replaced), rotated across the campaign.
# {svc} the message's one service, {clients} "your dental clients" / "your clients", {company} their short name.
SUBJECTS_HOOK = ["{svc} help for {clients}", "Extra {svc} hands for {company}", "A {svc} team for {clients}", "{svc} capacity for {company}",
                 "{svc} work for {clients}", "Help with {svc} for {company}", "{svc} support behind {company}", "More {svc} room for {company}",
                 "Room for more {svc} at {company}", "A hand with {svc} at {company}"]
SUBJECTS_CLOSE = ["One last note", "Before I go quiet", "Leaving this with you", "An open offer for {company}", "My last email on this",
                  "If {clients} need {svc} help", "Parking this here", "{svc} help, whenever it suits", "A last word on {svc}",
                  "Wrapping up my notes"]


def subject_company(name: str) -> str:
    """The company as a subject names it: a domain-style ending dropped ("Jetfuel.agency" -> "Jetfuel"); the whole name when it is
    short (3 words, 24 characters: "Integrated Media Group", never "Integrated"), else short_company() ("Full Circle")."""
    n = re.sub(r"\.(?:agency|com|co|io|net|org|digital|marketing)$", "", str(name or "").strip(), flags=re.I)
    return n if len(n.split()) <= 3 and len(n) <= 24 else short_company(n)


def subject_text(pool: list[str], i: int, *, service: str | None, niche_words: str | None, company: str) -> str:
    """P12 Part E 1: an agency subject from its pool, filled; sentence case is applied later by apply_rules (subject_case).
    niche_words: the niche as a word before "clients" (endings.NICHE_ACCOUNT: "dental", "law firm"), or None."""
    svc = {"ppc": "Google Ads", "seo": "SEO"}.get(str(service or ""), "Google Ads and SEO")
    clients = f"your {niche_words} clients" if niche_words else "your clients"
    out = pool[int(i or 0) % len(pool)].replace("{svc}", svc).replace("{clients}", clients).replace("{company}", company or "your agency")
    return out[:1].upper() + out[1:]


def agency_value_job(kind: str, case_title: str | None = None) -> str:
    """Email 3 of an AGENCY wave (P10 Part C 1): the close, with a second case of ours or without one."""
    return AGENCY_VALUE["close_case" if kind == "close_case" else "close"]
LI_JOBS = ("intro", "li_hook", "li_close", "pointer")

# Day offsets (DevScout wave-3e-v1 / wave-4e-v1; its LinkedIn "thought" touch is not part of Metro's agency wave).
DAY = {"intro": 0, "hook": 0, "approach": 5, "value": 14, "value4": 14, "close": 21}
POINTER_WORKING_DAYS = 2


def wave_steps(*, linkedin: bool, four: bool) -> list[dict]:
    """LEGACY (P3b, kept only to read chains written before P6 and for their tests; never planned since P6): the touches of one
    wave, in send order. linkedin = connected on LinkedIn (intro + pointer); four = 4 emails."""
    jobs = (["intro"] if linkedin else []) + ["hook", "approach", "value4" if four else "value"]
    if linkedin:
        jobs.append("pointer")
    if four:
        jobs.append("close")
    out, thread_of = [], {"hook": "A", "approach": "A", "value": "B", "value4": "B", "close": "B"}
    for n, j in enumerate(jobs, 1):
        st = {"step": n, "job": j, "channel": "linkedin" if j in ("intro", "pointer") else "email"}
        if j == "pointer":
            val = next(x for x in out if x["job"] in ("value", "value4"))
            st.update(day=val["day"] + POINTER_WORKING_DAYS, after_step=val["step"], working_days_after=POINTER_WORKING_DAYS)
        else:
            st["day"] = DAY[j]
        if st["channel"] == "email":
            st["thread"] = thread_of[j]
            st["reply"] = j in ("approach", "close")
        out.append(st)
    return out


# P6 Part A (Oleh, 2 Dec: "make Metro match the story"): a WAVE is exactly 3 messages on ONE channel, on working days 0 / 4 / 9
# (Kyiv, `add_working_days`). Connected: the LinkedIn wave (L1 intro, L2, L3); if LinkedIn stays quiet (no reply by L3 + 3 working
# days) the email wave of 3 (E1, E2, E3) follows right after. Not connected (or invited, not accepted): the email wave of 3 alone.
# Then the REST (60-90 days, waves.py). Replaces P4b's 3 LinkedIn + 3-4 emails and P3b's 4-email wave.
WAVE_WD = (0, 4, 9)
LI_JOBS_WAVE = ("intro", "li_hook", "li_close")
EMAIL_JOBS_WAVE = ("hook", "approach", "value")      # E1 a new fact + the offer; E2 how it works + the case; E3 a short close
LI_WD = dict(zip(LI_JOBS_WAVE, WAVE_WD))
EMAIL_AFTER_LI_WD = 3
EMAIL_WD = dict(zip(EMAIL_JOBS_WAVE, WAVE_WD))
EMAIL_THREAD = {"hook": "A", "approach": "A", "value": "B"}


def email_wave_steps(*, start_wd: int = 0, first_step: int = 1, after_linkedin: bool = False) -> list[dict]:
    """P6: the email wave of 3 (E1 hook, a new thread; E2 approach, a reply in it; E3 a short close, a new thread) on working days
    start + 0 / 4 / 9. after_linkedin = it follows a LinkedIn wave and goes only if there was no reply there."""
    out = []
    for n, j in enumerate(EMAIL_JOBS_WAVE):
        wd = start_wd + EMAIL_WD[j]
        st = {"step": first_step + n, "job": j, "channel": "email", "wave": "email", "wd": wd, "day": wd, "day_unit": "working",
              "thread": EMAIL_THREAD[j], "reply": j == "approach"}
        if after_linkedin:
            st["only_if_no_reply"] = True
        out.append(st)
    return out


def linkedin_wave_steps() -> list[dict]:
    """P6: the LinkedIn wave of 3: L1 the built intro, L2 the observation + offer, L3 a short close (working days 0 / 4 / 9)."""
    return [{"step": n + 1, "job": j, "channel": "linkedin", "wave": "linkedin", "wd": LI_WD[j], "day": LI_WD[j], "day_unit": "working"}
            for n, j in enumerate(LI_JOBS_WAVE)]


def linkedin_first_steps(*, email: bool) -> list[dict]:
    """A connected lead's waves, in send order: the LinkedIn wave (L1 intro, L2, L3), then (email = a sendable address and facts
    for it) the email wave of 3, only if no reply, from L3 + 3 working days. Every step carries `wave`, `wd` (working days after
    L1) and `day` = wd (`day_unit` "working")."""
    out = linkedin_wave_steps()
    if email:
        out += email_wave_steps(start_wd=LI_WD["li_close"] + EMAIL_AFTER_LI_WD, first_step=len(out) + 1, after_linkedin=True)
    return out


def step_dates(steps: list[dict], start_iso: str, canada: bool = False) -> dict[int, str]:
    """{step: ISO date} for steps planned in working days (`wd`), L1 on `start_iso` (a weekend or holiday start moves to the next
    working day)."""
    first = add_working_days(start_iso, 0, canada)
    return {int(st["step"]): add_working_days(first, int(st["wd"]), canada) for st in steps if st.get("wd") is not None}


def add_working_days(iso: str, n: int, canada: bool = False) -> str:
    """n working days after a date: Friday + 2 = Tuesday. n = 0 moves a weekend date to Monday (DevScout). P10 Part B 1: a US holiday
    (and Canada Day for a Canadian lead) is not a working day either (holidays.py): Wed 23 Dec 2026 + 1 = Mon 28 Dec."""
    from .holidays import off
    d = date.fromisoformat(iso)
    left = n
    while left > 0:
        d += timedelta(days=1)
        if not off(d, canada):
            left -= 1
    while off(d, canada):
        d += timedelta(days=1)
    return d.isoformat()


# ───────────────────────── 2. Tone pools (rotate by seed; never twice in one wave) ─────────────────────────

# Observation lead-ins, picked by the KIND of fact (DevScout's OBSERVATION_LEADINS, keyed by Metro's hook kinds).
LEADINS = {
    "hiring":      ["Noticed", "I see that"],
    "case_study":  ["Was reading about", "Was looking at"],
    "services":    ["Was looking at", "Noticed"],
    "service_gap": ["Was looking at", "Noticed"],
    "clients_niche": ["Was looking at", "Noticed"],
    "partner_badge": ["Saw that", "Noticed"],
    "public_voice": ["Saw that", "Read that"],
    "geography":   ["Noticed", "I see that"],
    "agency_age":  ["Saw that", "Noticed"],
    "team_size":   ["Noticed", "Saw that"],
    "runs_ads":    ["Noticed", "Saw that"],
    "reviews":     ["Saw that", "Noticed"],
    "founder_background": ["Was reading about", "Read that"],
    "followup":    ["Coming back to", "Thinking more about", "Since my last note,"],
}
ALL_LEADINS = sorted({x for v in LEADINS.values() for x in v}, key=len, reverse=True)
# P12 Part E 1 (run 23: "Read that / Was reading" opened 34 of 147 messages): on the AGENCY line the opener of a fact is rotated
# across the CAMPAIGN, and "" (open straight on the fact, no lead-in) is one of the choices for every kind, the first one tried.
OPENERS = ["", "Noticed", "Saw that", "I see that", "Was looking at", "Read that", "Was reading about"]


def agency_openers(kind: str) -> list[int]:
    """The OPENERS indices a fact of this kind may open with (always "" first). "Read that" is left out on the agency line: with
    "Was reading about" it made one family of two in seven openers (the first full rewrite on the copy: 20 of 70 still opened so)."""
    pool = [x for x in LEADINS.get(kind, LEADINS["services"]) if x != "Read that"]
    out = [0] + [OPENERS.index(x) for x in pool if x in OPENERS]
    return out if len(out) > 1 else out + [OPENERS.index("Noticed")]
SOFT_LEADINS = ["Just curious, ", "Out of curiosity, ", "I was wondering, ", "I'm curious, ", "By the way, "]
FIRST_EMAIL_BRIDGE = "So I wanted to ask:"
BRIDGES = ["So I'm curious:", "So I wanted to ask:"]
HAS_LEADIN = re.compile(r"^(So I'm curious|So I wanted to ask|Which made me wonder|I'm curious|Out of curiosity|Just curious|I was wondering|By the way)")

# P8 Part G 9 (Oleh, 15 Dec): the old L1 formula ("I see you're running X ... so X's SEO and social media work is close to ours") named
# the company twice and read robotic; its closes were cheesy or date-bound ("Who knows where our paths cross next", "Good luck with
# the rest of the year", "Just glad to be in touch"). Now: hand-written WHOLE wordings, rotated by lead; the "Hi <first name>,"
# greeting always from code; the company named at most once; the one service of the angle ({svc}); no date, no question, no pitch.
# P10 Part G 1 (Oleh, 18 Dec): messages go out as Artem Yatsuk, CEO of IT Force: every self-introduction says he RUNS the company,
# never "I work at / I'm with / I'm part of IT Force" (claims.SELF_INTRO_BAD flags those). {me} = "I run IT Force" for a role that
# runs the company (endings.sender_parts), else "I'm the <role> of IT Force". Rotated across the campaign (least used first).
# P12 Part E 1: at most two of the eight say "behind the scenes" (it was in four of six).
INTRO_AGENCY = [
    "Good to be connected. {me}, a Google Ads and SEO agency; for other agencies we do the {svc} work behind the scenes.",
    "Nice to connect. {me}: agencies bring us in for {svc} when their own team is busy.",
    "Glad we're connected. {me}, a {svc} team that agencies use; their clients only ever see the agency.",
    "Good to have you in my network. {me}, a behind-the-scenes {svc} team for agencies.",
    "Glad to be connected. A word on me: {me_lc}, where we do {svc} for other agencies' clients.",
    "Nice to be connected. {me}; we take on {svc} work for agencies and it goes out under their name.",
    "Good to connect. {me}; most of our {svc} work is for agencies, on their clients' accounts.",
    "Glad we're connected. {me}, a {svc} team that works alongside agencies rather than competing with them.",
]
INTRO_DIRECT = [
    "Good to be connected. {me}; we look after Google Ads and SEO for businesses like {company}.",
    "Nice to connect. {me}, a Google Ads and SEO team for local and online businesses.",
    "Glad we're connected. {me}, a Google Ads and SEO agency.",
    "Good to have you in my network. {me}; we run Google Ads and SEO for business owners.",
    "Nice to be connected. {me}: Google Ads, SEO and websites for businesses like yours.",
]
INTRO_CLOSES: list[str] = []          # P8: no closing line (every one of them read as a template)
POINTERS = [
    "{first}, I sent you a short note by email about {topic} and wanted to make sure it didn't get buried.\n\n"
    "If it's not your area, a pointer to the right person would be great.",
    "{first}, I wrote to you by email about {topic} and didn't want it to get buried in a busy inbox.\n\n"
    "If it's not your area, a pointer to the right person would be great.",
    "{first}, a short note here: I emailed you about {topic} and didn't want it buried.\n\n"
    "If it's not your area, a pointer to the right person would be great.",
]
GENERIC_TOPIC = "Google Ads and SEO for your clients"
CLOSE_OPENERS = ["Last note from me on this.", "I'll stop here after this one.", "Closing the loop on my notes.", "This is my last email on it.",
                 "I won't keep filling your inbox.", "One last line from me."]
OPENER_LIKE = re.compile(r"(last note|closing the loop|i['’]ll stop here|final note|stop here|last email|filling your inbox|last line)", re.I)

# ───────────────────────── 3. Never write ─────────────────────────

BANNED = [
    # DevScout writingRules.js BANNED (the em dash is fixed by apply_rules and caught by chaincheck)
    "i hope this finds you well", "i wanted to reach out", "i came across your profile", "i help companies like yours", "quick question",
    "just checking in", "just following up", "circling back", "touching base", "bumping this", "did you get a chance", "did you see my message",
    "nothing to answer here", "no need to reply", "no need to answer", "no reply is fine", "sorry to bother",
    "resonat", "genuinely", "quietly", "leverage", "seamless", "game-changer", "unlock", "in today's landscape", "covers a lot of ground",
    "is rarely simple", "looking forward to networking", "let's connect and grow", "no worries either way",
    "decision makers", "decision-makers",
    # P3b (Oleh, 27 Nov): empty invitations, IT Force's line, labels for the reader
    "thanks for connecting", "thank you for connecting", "good to meet you", "nice to meet you", "following up", "follow up on my",
    "from ukraine", "ukrainian team", "based in ukraine", "in ukraine",
    "agency owners", "agency leaders", "founders like you", "owners like you", "busy agency owner",
]
# ── P8 (Oleh, 8-15 Dec): the phrase lists of P8, all here with the other banned phrases, matched case-insensitively; the hit is
# shown on the card (claims.py runs them). Each list is its own rule so the card says what is wrong.
# Part B 1: we never narrate our own motive or feeling, or what made us write ("Your home services clients made me want to share").
SELF_NARRATION = ["made me want to", "made me think of", "made me think about", "i wanted to share", "wanted to share", "i thought you might like",
                  "thought you might like", "one more piece of our work", "couldn't help but", "could not help but", "it got me thinking",
                  "got me thinking", "inspired me", "inspired us", "so i thought", "i thought one more", "i thought i'd", "i thought i would",
                  "i figured", "felt like sharing", "had to share", "wanted to pass along", "wanted to send", "i'd like to share",
                  "i would like to share", "worth sending", "thought of you", "reminded me of", "caught my eye", "caught my attention"]
# any sentence where THEIR clients / work / site "made" us do something
SELF_MADE = re.compile(r"\b(?:your|their)\b[^.?!\n]{0,60}\b(?:made|make|makes|led|prompted|got)\s+(?:me|us)\b", re.I)
# Part B 4: vague fillers about a case or our work
VAGUE_FILLERS = ["covering the whole picture", "the whole picture", "the full picture", "end to end", "end-to-end", "from end to end",
                 "full-cycle", "full cycle", "a to z", "all-in-one", "soup to nuts"]
# Part F 3: hedged relevance lines
HEDGED_RELEVANCE = ["might make this one relevant", "might make this relevant", "this may be relevant", "this might be relevant",
                    "may be relevant", "might be relevant", "in case it's useful", "in case it is useful", "in case it helps",
                    "might be useful", "may be useful", "could be relevant", "might resonate", "if it's relevant", "if relevant"]
# Part G 2: Metro's own counting leaking into the copy ("X is the niche you name most")
METRO_COUNTING = re.compile(r"\bnames? (?:it |them )?most\b|\bname most\b|\b(?:named|mentioned|listed|featured|cited) most often\b|\bcomes? up more than any\b|\bmentions? (?:it |them )?most\b|"
                            r"\bmentioned most\b|\bmost mentioned\b|\bmore than any other (?:client |niche|field|industry)|\bthe niche you name\b|"
                            r"\bshows? up most\b|\bappears? most\b", re.I)
# Part G 10: LinkedIn L3 gimmicks and fillers (and anywhere else)
L3_GIMMICKS = ["send me the word", "the word \"", "reply with the word", "just reply with", "so i'll keep this short", "i'll keep this short",
               "i will keep this short", "i'll keep it short", "i'll leave this with you", "i'll leave one thought with you",
               "i'll leave you with", "leave one thought with you", "one thought with you", "i'll leave it there", "i'll leave it with you"]
# Part G 9: the cheesy L1 sign-offs (the intro is rebuilt from fixed variants; the old ones are flagged on stored chains)
INTRO_CHEESY = ["who knows where our paths cross", "good luck with the rest of the year", "just glad to be in touch",
                "wishing you and the team a good end to the year", "end to the year", "rest of the year", "happy holidays",
                "merry christmas", "happy new year"]
# Part G 1: the template lines repeated across leads (prospects talk to each other). The niche tip paragraph is gone for agencies
# (they know their niche; it lectures); a stored chain that still has one is flagged.
TEMPLATE_LINES = re.compile(r"\bweather (?:turns|changes|shifts)\b|\buntil the weather\b|\bproduct feed\b|\bfeed and shopping\b|"
                            r"\bcheap leads\b|\bturn into listings\b|\bpast the form\b|\bad policies\b|\bsteady until\b|\bcalm (?:for weeks|until)\b",
                            re.I)
# Part G 1: the delivery details (at most ONE per message; the time zone line and "behind a few agencies" at most once per wave)
DELIVERY_DETAILS = {
    "time_zone": re.compile(r"\btime ?zone\b|\bby (?:your |the )?morning\b|\bovernight\b|\bend of your day\b|\byour evening\b", re.I),
    "no_contact": re.compile(r"\bnever (?:talk|speak|contact|hears?|reach)|\bwe (?:never|don't) (?:talk|speak|contact|reach)|\bclients? never hears?\b|"
                             r"\bnever hear from us\b|\bstay out of sight\b|\bkeep every conversation\b|\bthat relationship stays with you\b|"
                             r"\bonly see [\w' ]+name\b|\breaches the client as\b", re.I),
    "behind_agencies": re.compile(r"\bbehind (?:a few|several|other) agencies\b|\bwith a few agencies\b|\bbehind other agencies'", re.I),
}
# P8 Part D 1: the fixed safe wording when no stored case backs a track record for that sector and service
SAFE_CAPABILITY = "we can take on {svc} for {who}"
NO_TIP_AGENCY = ("none: agencies know their niche. Never tell them what accounts in it are like (the weather, the product feed and "
                 "Shopping, cheap leads, ad policies, \"past the form\"); never a tip paragraph")
PILOT_AUDIT = re.compile(r"\bpilot audit\b|\bfree audit\b", re.I)
CALL_ASKS = ["short call", "quick call", "15 minutes", "15-minute", "hop on a call", "jump on a call", "book a time", "calendar link",
             "calendly", "schedule a call", "a quick chat", "a call", "a meeting", "zoom"]
# Delivery details: the approach email ONLY (DevScout's DELIVERY_TERMS, IT Force's delivery model).
DELIVERY_TERMS = ["never contact", "never speak to", "won't contact", "will not contact", "don't contact", "no contact with your client",
                  "time zone", "timezone", "pilot audit", "scope it", "struggling to deliver", "send us one client",
                  "send us a client", "send one client"]
# P4c (METRO_PLAN 27c): the overnight DELIVERY claim, not every "overnight" ("demand jumps overnight" is about their clients)
DELIVERY_CLAIM = re.compile(r"\b(?:done|delivered|ready|finished|turned around|handled|completed|back to you)\s+overnight\b|"
                            r"\bovernight\s+(?:for you|turnaround|delivery)\b|\bwhile you(?:'re| are)?\s+(?:sleep|asleep)\b|"
                            r"\b(?:ready|done|back)\s+by\s+(?:the\s+|your\s+)?morning\b", re.I)
# Task 49 blockers (DevScout lintBlockers): meeting lengths, apologies, sales hints.
MEETING_MINUTES = re.compile(r"\b\d{1,3}\s*(?:-\s*)?(?:minutes?|mins?)\b", re.I)
APOLOGY_PHRASES = ["sorry about that", "we never made it", "we didn't make it", "never got back to you", "that's on us", "a miss on our side"]
# P4d: "we could take" left the list: Oleh's APPROVED example says "we could take it on under your name"
# P10 Part C (Oleh, 18 Dec): "extra hands" left the list: his own close examples say "If an account ever needs extra hands, just reply here"
SALES_HINT_PHRASES = ["in case a project comes up", "if you need", "we'd be glad to help", "we could help",
                      "take that off your hands"]
# Generalisations about THEIR clients or money written as if known (planning chat, 27 Nov: "Cases like those usually come with ad budgets").
GENERALISATIONS = ["usually come with", "come with ad budgets", "ad budgets", "big budgets", "budgets to", "must have budget",
                   "clients like those usually", "cases like those"]
VANITY = re.compile(r"\b\d[\d,.]*\s*(?:k\s+)?(?:followers?|connections?|subscribers?)\b|\b(?:followers?|connections?)\b", re.I)
WHITE_LABEL = re.compile(r"white[- ]label", re.I)
BEHIND = re.compile(r"behind[- ]the[- ]scenes", re.I)
UNDER_NAME = re.compile(r"under (?:your|the agency's|their) (?:name|brand)", re.I)
# Agency proof stays VAGUE ("we already work behind a few agencies"): no numbers, countries, durations or names.
AGENCY_PROOF = re.compile(r"\b(?:we|we've|we're|we already|we have)\b[^.?!\n]{0,60}\b(?:work(?:ed|ing)?|partner(?:ed|ing)?|deliver(?:ed|ing)?)\b"
                          r"[^.?!\n]{0,40}\bagenc(?:y|ies)\b[^.?!\n]*", re.I)
PROOF_DETAIL = re.compile(r"\d|\byears?\b|\bmonths?\b|\bsince\b|\bincluding\b|\bsuch as\b|\blike [A-Z]|\b(?:US|USA|UK|Canada|Canadian|"
                          r"American|British|Germany|German|Australia|Australian|Europe|European|Poland|Ireland|Switzerland)\b")
# A list of capitalised names: "Smile Dental, Bright Teeth and Happy Molar" (three names = one too many).
_NAME = r"[A-Z][A-Za-z0-9&'-]+(?: (?:& )?[A-Z][A-Za-z0-9&'-]+)*"
NAME_LIST = re.compile(rf"{_NAME}(?:\s*,\s*{_NAME})+(?:\s*,?\s+(?:and|or)\s+{_NAME})")
OUR_NAMES = {"Google Ads", "SEO", "PPC", "Google", "IT Force", "Artem"}
LIST_SKIP = {"I", "We", "You", "Your", "They", "Their", "It", "Hi", "So", "Just", "Out", "By", "The", "A", "An"}
# P4c (METRO_PLAN 27f): places never count as "names" (the rule is for client and brand names), and neither do services or the
# platforms they run (the approved FIREBELLY rule: a plain list of their services is fine; see tagline_copy below).
PLACES = {x.lower() for x in (
    "Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia Hawaii Idaho Illinois Indiana Iowa Kansas "
    "Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana Nebraska Nevada Ohio Oklahoma Oregon "
    "Pennsylvania Tennessee Texas Utah Vermont Virginia Washington Wisconsin Wyoming Ontario Quebec Alberta Manitoba Saskatchewan Yukon "
    "Toronto Vancouver Montreal Calgary Ottawa Edmonton Winnipeg Halifax Boston Chicago Houston Dallas Austin Denver Phoenix Seattle Portland "
    "Atlanta Miami Orlando Tampa Philadelphia Pittsburgh Baltimore Detroit Cleveland Columbus Cincinnati Nashville Memphis Charlotte Raleigh "
    "Providence Hartford Newark Brooklyn Manhattan Queens Minneapolis Milwaukee Indianapolis Louisville Omaha Sacramento Oakland Riverside "
    "Richmond Norfolk Buffalo Rochester Albany Tucson Albuquerque Honolulu Anchorage Boise Spokane Tulsa Wichita Jacksonville Savannah "
    "Charleston Birmingham Knoxville Lexington Madison Scottsdale Irvine Pasadena Brighton Bristol Manchester Leeds Liverpool Glasgow "
    "Edinburgh Dublin London Paris Berlin Munich Hamburg Madrid Barcelona Lisbon Rome Milan Amsterdam Rotterdam Brussels Vienna Zurich Geneva "
    "Prague Warsaw Krakow Stockholm Oslo Copenhagen Helsinki Sydney Melbourne Brisbane Perth Adelaide Auckland Wellington Dubai Singapore "
    "Mumbai Delhi Noida Bangalore Bengaluru Hyderabad Pune Chennai Kolkata Gurgaon Gurugram Karachi Lahore Manila Jakarta Tokyo "
    "USA America Canada Mexico Brazil Argentina Chile Colombia Peru UK England Scotland Wales Ireland France Germany Spain Portugal Italy "
    "Netherlands Belgium Austria Switzerland Poland Czechia Sweden Norway Denmark Finland Australia Zealand India Pakistan Philippines "
    "Indonesia Japan China Korea Israel Ukraine Europe Asia Africa EMEA APAC LATAM").split()} | {
    "new york", "new jersey", "new hampshire", "new mexico", "north carolina", "south carolina", "north dakota", "south dakota",
    "west virginia", "rhode island", "los angeles", "san francisco", "san diego", "san jose", "san antonio", "las vegas", "salt lake city",
    "st. louis", "st louis", "kansas city", "fort worth", "el paso", "oklahoma city", "new orleans", "long island", "bay area",
    "washington dc", "british columbia", "nova scotia", "new brunswick", "united states", "united kingdom", "new zealand",
    "south africa", "middle east", "north america", "latin america", "grand rapids", "orange county", "silicon valley"}
SERVICE_NAMES = {x.lower() for x in (
    "SEO PPC SEM CRO CRM RevOps GEO AEO SMM PR UX UI Google Ads AdWords Meta Facebook Instagram LinkedIn TikTok YouTube Pinterest Snapchat "
    "Reddit Twitter X Bing Microsoft Amazon Shopify WordPress Webflow Wix Squarespace Magento WooCommerce BigCommerce HubSpot Salesforce "
    "Klaviyo Mailchimp Marketing Sales Content Hub Hubs Service Operations Commerce CMS Design Branding Brand Web Website Websites "
    "Development Social Media Email Video Creative Analytics Strategy Paid Search Organic Local Maps Shopping Display Performance Max "
    "PMax Programmatic Influencer Influencers Affiliate Copywriting Photography Print Digital Advertising Ecommerce E-commerce Apps App "
    "Mobile Automation Lead Generation Conversion Rate Optimization Link Building Technical Retail Media Creators Podcasts Events").split()}
# a list right after one of these is a list of places ("offices in Providence, Boston and New York")
PLACE_LEAD = re.compile(r"\b(?:in|across|offices in|based in|from|around|near|throughout|serving|covering)\s*$", re.I)


def _not_a_name(name: str) -> bool:
    """A place, or a service / platform ("Meta Ads", "Content Hub"): every word of it is one of those."""
    low = name.lower().strip(" .")
    if low in PLACES:
        return True
    ws = [w.strip(".,'") for w in re.split(r"[\s&/-]+", low) if w.strip(".,'")]
    return bool(ws) and all(w in SERVICE_NAMES or w in PLACES or w in ("ads", "and", "the") for w in ws)
OUR_WORDS = {"google", "ads", "seo", "ppc", "it", "force", "itforce", "behind-the-scenes", "white-label", "agencies", "agency", "team",
             "name", "artem", "under", "work", "clients", "client", "we're", "we've", "we'd"}
# P4b (Oleh's FIREBELLY review, 28 Nov; METRO_PLAN 22, 24). Each is a lint rule of its own, so the panel says what is wrong.
# Vague praise instead of the observed fact ("strong on social and branding"), and compliment closes ("Keep up the great work").
PRAISE = ["strong on ", "impressive", "love what you", "love your", "love how you", "great work", "amazing work", "great job",
          "keep up the great", "keep up the good", "big fan", "huge fan", "admire", "it's clear you", "clearly know what",
          "high standard", "really like what", "nice work", "stellar", "top-notch", "well done", "kudos", "fantastic", "awesome"]
# The generic "why it matters" line (the reason must be about THEIR clients' niche).
GENERIC_WHY = re.compile(r"\bI(?:'ve|’ve| have)\s+(?:seen|noticed|found|learned)\s+(?:that\s+)?(?:when\s+)?(?:an?\s+|most\s+|many\s+|other\s+)?"
                         r"agenc(?:y|ies)\b", re.I)
FILLER_OPENERS = ["came across", "stumbled upon", "stumbled across", "hope you're well", "hope you are well", "hope this finds",
                  "hope all is well", "hope you're doing well", "hope you had a great", "trust you're well"]
# False disclaimers (METRO_PLAN 24): we DO have an agenda.
FALSE_DISCLAIMERS = ["no agenda", "nothing to sell", "not selling anything", "not trying to sell", "no pitch", "not a pitch",
                     "no sales pitch", "not a sales pitch", "no strings attached", "no hidden agenda", "not here to sell"]
# The approach's stock case phrase repeated in most waves (P3b run): vary it or drop it; the link stands under the text anyway.
CASE_STOCK = ["here's a similar project of ours", "here is a similar project of ours", "here's a similar project", "similar project of ours"]

# ── P4d, the voice pass (METRO_PLAN 33; Oleh 1 Dec: "the machine wrote it", "tutoring"). Each is its own lint rule. ──
# (2) staged hypothetical scenes: "When a pipe bursts or a roof starts leaking, the homeowner googles ...", "Picture a ...",
# "Imagine ...", "The moment a ... needs ...". A plain question that starts "When a client asks ..., how do you ..." is not a scene.
_SCENE_WHO = (r"(?:a|an|the|someone|somebody|your|their|people|homeowners?|patients?|customers?|buyers?|shoppers?|clients?|guests?|"
              r"users?|visitors?|families|parents|students|drivers|owners?)")
STAGED_SCENE = [
    re.compile(r"(?:^|[.?!]\s+|\n)(?:When|Whenever|Once|Every time|As soon as)\s+" + _SCENE_WHO + r"\b[^.?!\n]{2,140},\s*"
               r"(?:the|a|an|they|he|she|it|their|that|this|people|homeowners?|patients?|customers?|buyers?|shoppers?|guests?|"
               r"someone|everyone|nobody)\b"),
    re.compile(r"(?:^|[.?!]\s+|\n)(?:Picture|Imagine)\b"),
    re.compile(r"\b(?:picture|imagine)\s+(?:a|an|this|that|yourself|if|what|how|being)\b", re.I),
    re.compile(r"\bthe moment (?:a|an|someone|somebody|your|their|people|homeowners?|patients?|customers?|buyers?)\b", re.I),
]
# (4) "not just X but Y", "it's less about X and more about Y", "it isn't X, it's Y"
CONTRAST = re.compile(r"\bnot (?:just|only|simply|merely)\b[^.?!\n]{1,80}\bbut\b|\bless about\b[^.?!\n]{1,80}\bmore about\b|"
                      r"\b(?:it|this|that)(?:\s+is\s+not|\s+isn't|'s\s+not|\s+wasn't|\s+was\s+not)\b[^.?!;\n]{1,60}[,;]\s*"
                      r"(?:it|this|that)(?:'s|\s+is|\s+was)\b|\b(?:it|this|that)(?:'s| is)(?: not|n't) (?:really )?about\b", re.I)
# (6) tidy moral endings and announcer lines
MORAL = re.compile(r"\bthat matters:|\bhere's how (?:it|this|that) (?:would )?works?\b|\bhere's the thing\b|\bthe bottom line\b|"
                   r"\band that's (?:the one|who|what|where|why)\b|\bthat's what (?:wins|gets|makes|separates)\b|\bthe result\?|"
                   r"\band that makes all the difference\b|\bthat's the difference\b", re.I)
# (8) the extended word list (crucial, vital, ...; leverage / seamless / unlock / game-changer are in BANNED already)
AI_WORDS = re.compile(r"\b(?:crucial|vital|robust|streamlin(?:e|es|ed|ing)|elevat(?:e|es|ed|ing)|tailored|navigat(?:e|es|ed|ing)|"
                      r"leverag(?:es|ed|ing)|moreover|furthermore|game[- ]changers?)\b|\bdon't hesitate\b|\bi'd love to\b|"
                      r"\b(?:excited|thrilled) to\b|\bit's worth noting\b|\bworth noting\b|\bthat said\b|"
                      r"\blandscape\b(?!\s+(?:design|architect|lighting|maintenance|contractor|company|companies|business|crew|services?))", re.I)
# (9) a fact about how their WEBSITE is organised is never a hook (Oleh's note a: "sits under Paid Media, next to a Google Ads one")
SITE_LAYOUT = re.compile(r"\b(?:sits?|sitting|listed|filed|tucked|grouped|placed)\s+under\b|\b(?:sits?|sitting|listed|filed|tucked|grouped|"
                         r"placed)\s+in\s+(?:the\s+|your\s+|their\s+)?(?:menu|footer|header|section|tab|category|sidebar)\b|"
                         r"\bin (?:your|the|their) (?:menu|footer|header|navigation|nav|sidebar|top bar)\b|"
                         r"\b(?:your|their) (?:site's |website's )?(?:menu|footer|navigation)\b|\bunder the [A-Z][\w &]{1,30} (?:tab|menu|section)\b", re.I)
NEXT_TO_A = re.compile(r"\bnext to (?:a|an|the)\b", re.I)
SITE_WORDS = re.compile(r"\b(?:page|pages|section|menu|category|categories|tab|footer|header|listed|sits|case stud(?:y|ies)|homepage|site)\b", re.I)
# (10) claims about IT Force stay true: never "a lot of", "many agencies", numbers we do not have
INFLATED = re.compile(r"\b(?:we|we've|we're|we have|we've done|our team)\b[^.?!\n]{0,50}(?<!as )(?<!how )\b(?:a lot of|lots of|many|"
                      r"dozens of|hundreds of|countless|numerous|plenty of|tons of)\b|\bmany agencies\b", re.I)
# P4d (METRO_PLAN 31): the case line stands on its own under the message; no pointer sentence to it
CASE_POINTER = re.compile(r"\bbelow\b|\bsee (?:the )?(?:link|case)\b|\bhere it is\b|\b(?:here's|here is) (?:one|a case|the case|an example)\b|"
                          r"\bone close to\b|\banother [\w ]{0,30}project of ours\b|\blink (?:is )?(?:under|after)\b", re.I)
# the agency line has no tip email (note c): a lesson in Email 3 is caught
AGENCY_LESSON = re.compile(r"\btips?\b|\badd(?:ing)? (?:negatives|negative keywords)\b|\bone setting\b|\btry (?:adding|splitting|setting|"
                           r"using|turning)\b|\bmake sure (?:you|your)\b", re.I)
# (5) question softeners: at most ONCE per chain, most questions plain (code strips the extra ones; the check counts them)
SOFTENERS = ["Just curious", "Out of curiosity", "I'm curious", "I was wondering", "So I'm curious", "So I wanted to ask", "By the way",
             "Curious"]
SOFTENER_RX = re.compile(r"(?:^|(?<=[.?!]\s)|(?<=\n))\s*(?:" + "|".join(re.escape(x) for x in sorted(SOFTENERS, key=len, reverse=True))
                         + r")\s*[,:]\s*", re.I)
SOFTENER_ANY = re.compile(r"\b(?:just curious|out of curiosity|i'm curious|i was wondering|so i wanted to ask)\b", re.I)
# The niche-specific reason for the "why it matters" line (Oleh: for food and beverage, shoppers google "where to buy"; Shopping and
# branded search turn a social campaign into a sale). Keyed by cases.NICHE_TAGS; the model says it in its own words.
NICHE_WHY = {
    "food & beverage": 'people see the product on social, then google "where to buy" it; Shopping and branded search turn a social campaign into a sale',
    "e-commerce": "most purchases start with a Google search; Shopping and search ads catch buyers while they compare, which social alone does not",
    "dental": 'patients search "dentist near me" when they are ready to book; local search and Maps decide who gets the call',
    "medical": 'patients search for a treatment or a clinic "near me" when they are ready to book; local search and Maps decide who gets the call',
    "med spa / aesthetics": "clients search the treatment by name and city before they book; search ads and Maps catch them at that moment",
    "wellness": "people search for the service near them when they decide to book; local search and Maps catch that moment",
    "legal": "people search for a lawyer at the moment they need one; paid search and the local results win those cases",
    "home services": "homeowners google a plumber or a roofer when something breaks; local ads and Maps get that call",
    "real estate": "buyers and sellers search by neighbourhood before they pick an agent; local SEO and search ads reach them first",
    "restaurants / hospitality": 'guests search "near me" and read the Maps reviews before they book a table or a room',
    "saas / tech": "buyers search for the problem and compare tools on Google before they ask for a demo",
    "b2b": "B2B buyers research on Google long before they talk to sales; search catches them while they compare suppliers",
    "beauty": "shoppers search the product or the treatment by name after they see it on social; search ads catch that moment",
    "fashion": "shoppers search for the item they saw on social; Shopping ads put it in front of them at that moment",
    "fitness": "people search for a gym, a class or a product near them when they decide to start",
    "automotive": "car buyers compare models and dealers on Google before they visit",
    "manufacturing": "buyers search for a supplier by product and spec; search reaches them while they shortlist",
    "education": "students and parents compare programmes on Google before they enquire",
    "travel": "travellers compare and book through search",
    "finance": "people search for a provider when the need comes up and compare on Google first",
    "professional services": "clients search for the service when the need comes up and compare firms on Google",
    "construction": "clients search for a contractor by service and area before they ask for quotes",
    "furniture": "shoppers search the piece they want and compare stores before they buy",
    "gifts": "people search for a gift or flowers at the moment they need them, often on their phone, and buy fast",
    "entertainment": "people search for the event or the venue when they plan; search catches them as they decide",
    "hr / staffing": "employers search for a recruiter in their field when a hire is urgent",
}
GENERIC_WHY_FALLBACK = "clients usually ask about search once their other channels work: people google what they have just seen"

# P4d (METRO_PLAN 33, rule 1): NICHE_WHY above explains their clients' customers to an agency that already knows them ("homeowners
# google a plumber when something breaks" to an agency for plumbers) - Oleh: "tutoring". The prompt gives OUR VIEW instead: what WE
# see when we run accounts like those (the approved Brad example: "Those accounts are steady until the weather turns, and then
# everyone needs more at once."). Background for the model, never a line to copy; NICHE_WHY stays for reference only.
OUR_VIEW = {
    "home services": "those accounts are steady until the weather turns, and then everyone needs more at once",
    "legal": "law firm clicks are expensive, so most of the work is keeping the spend on the case types the firm actually takes",
    "dental": "dental accounts live on local search and Maps, and most of the work is in the calls: which ones turn into bookings",
    "medical": "clinic accounts need care with ad policies on treatments, and most of the spend goes to a few local searches",
    "med spa / aesthetics": "treatment searches swing with seasons and promotions, and ad policies on some treatments take real care",
    "e-commerce": "in store accounts most of the work is the product feed and Shopping, not the text ads",
    "food & beverage": "in food and drink accounts, Shopping and branded search do most of the selling once social has done its part",
    "real estate": "real estate accounts bring plenty of cheap leads; the work is in sorting the ones that turn into listings",
    "restaurants / hospitality": "for restaurants and hotels, Maps and the local results bring most of the bookings, and reviews move them",
    "saas / tech": "SaaS accounts spend a lot on searches that never turn into a demo, so much of the work is cutting that",
    "b2b": "B2B accounts have long cycles, so the work is in following a lead past the form and into sales",
    "beauty": "beauty accounts sell through Shopping and searches for the product by name after people see it on social",
    "fashion": "fashion accounts live on the product feed and Shopping; the creative matters less than the feed",
    "finance": "finance accounts are strict on ad policies and expensive per click, so tracking which leads close matters most",
    "automotive": "dealer and repair accounts are local and seasonal, and most of the value is in the calls",
    "construction": "contractor accounts are local and lumpy: a few good jobs a month pay for the whole account",
    "professional services": "service firm accounts get few clicks, so each one has to be the right search",
    "education": "education accounts peak around enrolment dates, and the rest of the year is about keeping costs down",
    "fitness": "gym and studio accounts peak in January and after summer; the rest of the year is about keeping the cost per sign-up down",
    "furniture": "furniture accounts sell through Shopping and long consideration; people come back several times before they buy",
}


def our_view(niche: str | None) -> str:
    """P4d: what WE see in accounts of this client niche (background for the model; '' = nothing to say for this niche)."""
    return OUR_VIEW.get(str(niche or ""), "")

PROPER = ["Google Ads", "Google Partner", "Google Business Profile", "Google", "IT Force", "LinkedIn", "HubSpot", "Shopify", "Meta",
          "TikTok", "Amazon", "Microsoft", "Salesforce", "Klaviyo", "Semrush", "BigCommerce", "WooCommerce", "Clutch", "Instagram",
          "Facebook", "YouTube", "Canada", "Quebec", "Montreal", "Toronto", "Europe", "European", "PPC", "SEO", "B2B", "B2C", "SaaS",
          "Artem", "GA4", "AI", "US", "USA", "UK", "New York", "Los Angeles", "Texas", "California"]


# ───────────────────────── 4. Helpers ─────────────────────────

def fill(s: str, **v) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(v.get(m.group(1), m.group(0))), s)


def pick(pool: list, i: int, offset: int = 0):
    return pool[((i + offset) % len(pool) + len(pool)) % len(pool)]


def possessive(name: str) -> str:
    return name + ("'" if re.search(r"s$", name, re.I) else "'s")


CONTRACTIONS = [
    (r"\bdoes not\b", "doesn't"), (r"\bdo not\b", "don't"), (r"\bDo not\b", "Don't"), (r"\bis not\b", "isn't"), (r"\bare not\b", "aren't"),
    (r"\bit is\b", "it's"), (r"\bIt is\b", "It's"), (r"\bthat is\b", "that's"), (r"\bThat is\b", "That's"), (r"\bI am\b", "I'm"),
    (r"\bwe are\b", "we're"), (r"\bWe are\b", "We're"), (r"\byou are\b", "you're"), (r"\bYou are\b", "You're"), (r"\bwe would\b", "we'd"),
    (r"\bWe would\b", "We'd"), (r"\bI will\b", "I'll"), (r"\bwe will\b", "we'll"), (r"\bWe will\b", "We'll"),      # P4b: lowercase "here is" is NOT contracted ("a one-line reply here is enough" became "here's enough")
    (r"\bHere is\b", "Here's"), (r"\bcannot\b", "can't"), (r"\bwill not\b", "won't"), (r"\bdid not\b", "didn't"), (r"\bI would\b", "I'd"),
    (r"\bI have (?=(?:been|seen|worked|built|learned|done|found|helped|noticed|read|looked|spent|had|got|made|run|delivered|heard|started|written|taken|gone|used|tried)\b)", "I've "),
    (r"\bwe have (?=(?:been|seen|worked|built|learned|done|found|helped|noticed|read|looked|spent|had|got|made|run|delivered|heard|started|written|taken|gone|used|tried)\b)", "we've "),
    (r"\bWe have (?=(?:been|seen|worked|built|learned|done|found|helped|noticed|read|looked|spent|had|got|made|run|delivered|heard|started|written|taken|gone|used|tried)\b)", "We've "),
]
_L, _R = "", ""


def protect(text: str, extra: list[str] | None = None) -> tuple[str, list[str]]:
    """Mask URLs, email addresses, quoted text, the company name and case titles while prose is rewritten."""
    saved: list[str] = []

    def keep(m):
        saved.append(m.group(0))
        return f"{_L}{len(saved) - 1}{_R}"
    t = re.sub(r"https?://\S+|www\.\S+", keep, str(text or ""), flags=re.I)
    t = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", keep, t)
    t = re.sub(r"\"[^\"\n]{1,160}\"|“[^”\n]{1,160}”", keep, t)
    for e in sorted({str(x).strip() for x in (extra or []) if x and len(str(x).strip()) >= 3}, key=len, reverse=True):
        t = re.sub(re.escape(e), keep, t)
    return t, saved


def unprotect(t: str, saved: list[str]) -> str:
    return re.sub(f"{_L}(\\d+){_R}", lambda m: saved[int(m.group(1))], t)


# A contraction is never the last word of a clause ("healthier than it is." stays) and never the stressed verb of a comparison
# ("as busy on Google as it is on social"): the P3b run wrote "than it's." and "as it's on social". "it is fine" -> "it's fine".
# Negations ("does not", "cannot") always have a verb after them and are left as they were.
_ENDS_WITH_VERB = re.compile(r"(?:is|are|am|will|would)\\b$")


def humanize(text: str, extra: list[str] | None = None) -> str:
    t, saved = protect(text, extra)
    for a, b in CONTRACTIONS:
        if _ENDS_WITH_VERB.search(a) and " not" not in a:
            a = r"(?<!than )(?<!as )" + a + r"(?=\s+[A-Za-z])"
        t = re.sub(a, b, t)
    return unprotect(t, saved)


def fix_marks(text: str, extra: list[str] | None = None) -> str:
    """No em / en dash, no "!" (the voice rule; code makes it true). Quotes, URLs and names are left alone."""
    t, saved = protect(text, extra)
    t = re.sub(r"\s*[—–―]\s*", ", ", t)
    t = re.sub(r"\s--\s", ", ", t)
    t = re.sub(r",\s*,", ",", t)
    t = re.sub(r"!+", ".", t)
    t = re.sub(r"\.\.(?!\.)", ".", t)
    t = re.sub(r"\b([Aa]) (?=SEO\b)", r"\1n ", t)                      # P13: "as a SEO desk"
    t = re.sub(r"\b(?:quietly|genuinely) (?=[a-z])", "", t)        # DevScout's AI-sounding adverbs: dropped, the verb stays
    return unprotect(t, saved)


def leadin_key(q: str) -> str:
    m = HAS_LEADIN.match(str(q))
    return m.group(1).replace("So I'm curious", "I'm curious") if m else ""


def soften_question(q: str, used: set, n: int = 0) -> str:
    """A question opens with a soft lead-in, never one already used in this wave (DevScout softenQuestion)."""
    k = leadin_key(q)
    if k:
        used.add(k)
        return q
    for j in range(len(SOFT_LEADINS)):
        lead = pick(SOFT_LEADINS, n, j)
        key = lead.rstrip(", ").rstrip(",")
        if key in used:
            continue
        used.add(key)
        first = q.split(" ")[0]
        keep_case = first == "I" or bool(re.match(r"^[A-Z]{2}", first)) or first.startswith("I'")
        return lead + (q if keep_case else q[0].lower() + q[1:])
    return q


def _strip_leadin(q: str) -> str | None:
    for lead in [x.strip() for x in SOFT_LEADINS] + BRIDGES:
        if q.startswith(lead):
            rest = q[len(lead):].strip()
            return rest[0].upper() + rest[1:] if rest else None
    return None


def _sentences(p: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.?!])\s+", p.strip()) if x]


# ── P4d (METRO_PLAN 31): messages breathe. A deterministic splitter after the model answers: before the offer sentence, before the
# final question, then at sentence ends while a paragraph is still over PARA_MAX words. Never inside a sentence, a URL or a quote.
_ABBR_END = re.compile(r"(?:\b(?:Dr|Mr|Mrs|Ms|St|Jr|Sr|Inc|Ltd|Co|Corp|vs|etc|approx|No|Mt|Ft)|\be\.g|\bi\.e|\bU\.S|\bU\.K|(?<![A-Za-z])[A-Z])\.$")
OFFER_RX = re.compile(r"\bwe (?:can|could|'d|would)\b|\bwe(?:'d| would) be\b|\bunder (?:your|the agency's|their) (?:name|brand)\b|"
                      r"\bbehind[- ]the[- ]scenes\b|\bwhite[- ]label\b|\bsend us\b|\bhand us\b|\bpilot audit\b|\bmini[- ]audit\b|"
                      r"\btake (?:it|that|them|this|some of (?:it|that)) (?:on|off)\b|\bI'm here\b", re.I)


def split_sentences(p: str) -> list[str]:
    """Sentences of one paragraph: a split only at whitespace after . ? ! (and a closing quote or bracket), never after a common
    abbreviation or an initial, never inside a quoted span. A URL has no whitespace inside, so it is never cut."""
    out, start = [], 0
    for m in re.finditer(r"[.?!][\"”’')\]]*\s+", p):
        chunk = p[start:m.end()]
        if chunk.count('"') % 2 == 1 or chunk.count("“") > chunk.count("”"):
            continue                                   # inside a quotation
        if _ABBR_END.search(p[start:m.start() + 1]):
            continue
        out.append(chunk.strip())
        start = m.end()
    if p[start:].strip():
        out.append(p[start:].strip())
    return out


def _cap_words(sents: list[str], max_words: int) -> list[str]:
    """Join sentences into paragraphs of at most max_words, cutting at the sentence end that makes the parts most even."""
    if _wc(" ".join(sents)) <= max_words or len(sents) == 1:
        return [" ".join(sents)]
    best, cut = None, 1
    for k in range(1, len(sents)):
        a, b = _wc(" ".join(sents[:k])), _wc(" ".join(sents[k:]))
        score = max(a, b)
        if best is None or score < best:
            best, cut = score, k
    return _cap_words(sents[:cut], max_words) + _cap_words(sents[cut:], max_words)


def breathe(paras: list[str], max_words: int = PARA_MAX) -> list[str]:
    """Short paragraphs (observation / what it means / offer / question). The words are never changed, only the blank lines."""
    out: list[str] = []
    for p in paras:
        p = re.sub(r"[ \t]*\n[ \t]*", " ", p.strip())
        ss = split_sentences(p)
        if len(ss) <= 1:
            out.append(p)
            continue
        groups: list[list[str]] = [[ss[0]]]
        offer_open = bool(OFFER_RX.search(ss[0]))
        for k in range(1, len(ss)):
            s = ss[k]
            last_q = k == len(ss) - 1 and s.rstrip("\"”’') ").endswith("?")
            if last_q:
                groups.append([s])
            elif OFFER_RX.search(s) and not offer_open:
                groups.append([s])
                offer_open = True
            else:
                groups[-1].append(s)
        for g in groups:
            out.extend(_cap_words(g, max_words))
    return [x for x in out if x.strip()]


def limit_softeners(paras: list[str], state: dict) -> list[str]:
    """Rule 5: a question softener ("Just curious,", "Out of curiosity,", ...) at most ONCE per chain. The first one the model wrote
    is kept; every later one is taken out (the question starts with a capital). `state["used"]` carries across the messages."""
    out = []
    for p in paras:
        def strip(m):
            if not state.get("used"):
                state["used"] = m.group(0).strip(" ,:")
                return m.group(0)
            return m.group(0)[:len(m.group(0)) - len(m.group(0).lstrip())] + "\x00"
        q = SOFTENER_RX.sub(strip, p)
        q = re.sub("\x00([a-z])", lambda m: m.group(1).upper(), q).replace("\x00", "")
        out.append(q)
    return out


def soften_final(paras: list[str], used: set, n: int, bridge: bool = False) -> list[str]:
    """The final question of a message gets a soft lead-in; a final paragraph with more than the question is split so the
    question stands alone. The FIRST email uses the bridge "So I wanted to ask:" so the soft lead-ins are left for later."""
    if not paras:
        return paras
    end = len(paras) - 1
    para = paras[end].strip()
    if not para.endswith("?"):
        return paras
    ss = _sentences(para)
    q, before = ss[-1], ss[:-1]
    k = leadin_key(q)
    if k and k in used:
        bare = _strip_leadin(q)
        if bare:
            q = bare
    k2 = leadin_key(q)
    if k2:
        used.add(k2)
    elif bridge:
        first = q.split(" ")[0]
        keep = first == "I" or bool(re.match(r"^[A-Z]{2}", first)) or first.startswith("I'")
        q = f"{FIRST_EMAIL_BRIDGE} {q if keep else q[0].lower() + q[1:]}"
        used.add(leadin_key(q))
    else:
        q = soften_question(q, used, n)
    out = list(paras)
    if before:
        out[end:end + 1] = [" ".join(before), q]
    else:
        out[end] = q
    return out


# ───────────────────────── 5. Built by code: the intro, the pointer, the subject ─────────────────────────

ROLE = [
    ("co-founder", "a co-founder of"), ("cofounder", "a co-founder of"), ("founding partner", "a founding partner at"),
    ("founder", "the founder of"), ("owner", "the owner of"), ("chief executive", "running"), ("ceo", "running"),
    ("managing director", "running"), ("managing partner", "a managing partner at"), ("president", "the president of"),
    ("principal", "the principal at"), ("chief operating", "running operations at"), ("coo", "running operations at"),
    ("chief marketing", "leading marketing at"), ("cmo", "leading marketing at"), ("chief growth", "leading growth at"),
    ("head of seo", "leading SEO at"), ("seo director", "leading SEO at"), ("director of seo", "leading SEO at"),
    ("head of paid", "leading paid media at"), ("paid media director", "leading paid media at"), ("head of growth", "leading growth at"),
    ("director of marketing", "leading marketing at"), ("marketing director", "leading marketing at"), ("head of marketing", "leading marketing at"),
    ("director of client", "leading client services at"), ("client services director", "leading client services at"),
    ("head of digital", "leading digital at"), ("digital director", "leading digital at"), ("director of operations", "running operations at"),
    ("general manager", "running"), ("partner", "a partner at"), ("vice president", "leading"), ("vp", "leading"),
]


def role_phrase(title: str | None) -> str:
    """'Founder at TISKON' -> 'the founder of'. Word-boundary match ("coo" must not match inside "cool"). '' = unknown."""
    t = str(title or "").lower()
    for k, p in ROLE:
        if re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", t):
            return p
    return ""


BUSINESS_WORDS = {"SEO": "SEO", "paid social": "paid social", "social media": "social media", "web design / development": "web development",
                  "branding": "branding", "content": "content", "email marketing": "email marketing"}


def business_phrase(families: list[str]) -> str:
    """What the agency sells, short: 'SEO and web development' (paid search left out: that is what we add)."""
    names = [BUSINESS_WORDS[f] for f in families if f in BUSINESS_WORDS]
    if "social media" in names and "paid social" in names:      # "paid social and social media work" says social twice
        names.remove("paid social")
    if not names:
        return "marketing"
    return " and ".join(names[:2])


def _wc(t: str) -> int:
    return len(re.findall(r"\S+", t or ""))


def build_intro(*, first: str, title: str | None, company: str, families: list[str], seed: int = 0, segment: str = "agency",
                service: str | None = None, sender: dict | None = None, variant: int | None = None) -> dict:
    """The LinkedIn intro L1 (Artem's invitations were EMPTY), built by code, never by the model. P8 Part G 9: "Hi <first name>,"
    then ONE hand-written wording rotated by lead (INTRO_AGENCY / INTRO_DIRECT), naming the angle's one service ("Google Ads and
    SEO" only for capacity on both) and the company at most once. No question, no pitch, no date, under 50 words and 300
    characters. -> {text, missing}"""
    missing = [k for k, v in (("first name", first), ("company", company)) if not v]
    if missing:
        return {"text": "", "missing": missing}
    svc = {"ppc": "Google Ads", "seo": "SEO"}.get(str(service or ""), "Google Ads and SEO")
    lines = INTRO_AGENCY if segment == "agency" else INTRO_DIRECT
    from .endings import sender_parts
    who = sender or sender_parts(None)
    me = "I run IT Force" if who.get("runs", True) else f"I'm the {who.get('role') or 'founder'} of IT Force"
    start = variant if variant is not None else seed
    for k in range(len(lines)):
        i = (start + k) % len(lines)
        text = f"Hi {first},\n\n" + fill(lines[i], svc=svc, company=company, me=me, me_lc=me)
        if _wc(text) <= WORDS_MAX["intro"] and len(text) <= 300:
            return {"text": text, "missing": [], "variant": i}
    return {"text": f"Hi {first},\n\n" + fill(lines[3], svc=svc, company=company, me=me, me_lc=me), "missing": [], "variant": 3}


def pointer_topic(subject: str | None, company: str = "") -> str:
    t = re.sub(r"^\s*(re|aw|sv|fwd?)\s*:\s*", "", str(subject or ""), flags=re.I).strip().rstrip(".?")
    if company and t.lower() == company.lower():
        t = ""
    if _wc(t) < 2:
        return ""
    first = t.split(" ")[0]
    if re.match(r"^[A-Z][a-z]*$", first) and first not in ("I",) and not any(t.startswith(p) for p in PROPER) and not (company and t.startswith(company)):
        t = t[0].lower() + t[1:]
    # "about search terms tip for food brands" needs its article: a subject built around one tip / check / idea gets "a"
    if not re.match(r"^(?:a|an|the|your|our|my|one|some|how|why|what|which|\d)\b", t, re.I) and re.search(r"\b(?:tip|check|idea|note|setting|fix|test)\b", t, re.I):
        t = ("an " if re.match(r"^[aeiou]", t, re.I) else "a ") + t
    return t


def build_pointer(*, first: str, subject: str | None, company: str = "", seed: int = 0) -> dict:
    topic = pointer_topic(subject, company)
    return {"text": fill(pick(POINTERS, seed, 2), first=first or "Hi", topic=topic or GENERIC_TOPIC), "generic": not topic}


def proper_words(*texts: str) -> set[str]:
    """Proper nouns: words written capitalised NOT at the start of a sentence in the given texts (the facts, the company).
    P10 Part B 4 (Oleh, 18 Dec: "Google Ads and SEO for your Flight school clients"): a word the same texts also write in lower case
    is a common noun ("Skyway Flight" and "flight school client logos": "flight" is not a name), so a subject never keeps it capitalised."""
    out: set[str] = set()
    lower: set[str] = set()
    for t in texts:
        for sent in _sentences(str(t or "")):
            ws = re.findall(r"[A-Za-z][A-Za-z0-9&'.-]*", sent)
            for w in ws:
                if w[0].islower():
                    lower.add(w.strip(".'").lower())
            for w in ws[1:]:
                if w[0].isupper() and w.strip(".'") not in COMMON_CAPS:
                    out.add(w.strip(".'"))
            # a name of 2+ capitalised words ("Skyway Flight", "Mesa Flight Training") is kept whole
            for m in re.finditer(r"(?<![A-Za-z])[A-Z][A-Za-z0-9&'-]*(?: (?:&|of|and) )?(?: ?[A-Z][A-Za-z0-9&'-]*)+", sent):
                run = m.group(0).strip()
                if m.start() > 0 and " " in run and not re.search(r"\b(?:and|of)$", run):
                    out.add(run)
    return {w for w in out if " " in w or w.lower() not in lower or w.isupper()}


# capitalised in a site's own wording ("Search, PMax and YouTube"), but common words in a subject
COMMON_CAPS = {"Search", "Services", "Service", "Marketing", "Advertising", "Digital", "Agency", "Web", "Design", "Development", "Content",
               "Social", "Media", "Email", "Strategy", "Growth", "Brand", "Branding", "Creative", "Paid", "Performance", "Partner",
               "Partners", "Business", "Solutions", "Studio", "Group", "Display", "Video", "Shopping", "Local"}


def subject_case(subject: str | None, proper: set[str] | None = None) -> str:
    """Sentence case, proper nouns capitalised: 'White-Label Google ads For tiskon Clients' -> 'White-label Google Ads for TISKON clients'
    (with TISKON among the proper words). Acronyms (SEO, PPC, B2B) are kept as written."""
    s = re.sub(r"\s+", " ", str(subject or "")).strip().rstrip(".")
    if not s:
        return s
    props = {p.lower(): p for p in PROPER}
    props.update({p.lower(): p for p in (proper or set()) if p})
    words = s.split(" ")
    lw = [re.sub(r"['’]s$", "", re.sub(r"[^a-z0-9&'’-]", "", w.lower())) for w in words]
    keep: list[str | None] = [None] * len(words)
    for p in sorted([p for p in props.values() if " " in p], key=lambda x: -len(x.split(" "))):
        pw = p.lower().split(" ")
        n = len(pw)
        for i in range(len(words) - n + 1):
            if lw[i:i + n] == pw and all(k is None for k in keep[i:i + n]):
                for j, x in enumerate(p.split(" ")):
                    keep[i + j] = x
    out = []
    for i, w in enumerate(words):
        core = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", w)
        if re.search(r"['’]s$", core):
            core = core[:-2]
        low = core.lower()
        if keep[i]:
            out.append(w.replace(core, keep[i]) if core else w)
        elif low in props and " " not in props[low]:
            out.append(w.replace(core, props[low]) if core else w)
        elif (len(core) > 1 and core.isupper() and any(c.isalpha() for c in core)) or core in ("I", "I'm", "I'll", "I've", "I'd"):
            out.append(w)                          # P12: "Before I go quiet" keeps its "I"
        elif i == 0:
            out.append(w[:1].upper() + w[1:].lower())
        else:
            out.append(w.lower())
    return " ".join(out)


# ───────────────────────── 6. Enforced after the model (applyWritingRules) ─────────────────────────

GREETING_RX = re.compile(r"^\s*(?:hi|hello|hey|dear)\b[^\n,]*,?\s*\n+", re.I)
SIGNOFF_WORDS = r"(?:best|best regards|regards|kind regards|thanks|cheers|all the best|warm regards|talk soon)"


def split_email(body: str, sender: str = "Artem") -> list[str]:
    """The content paragraphs of an email (greeting and sign-off removed)."""
    t = str(body or "").replace("\r\n", "\n").strip()
    t = GREETING_RX.sub("", t, count=1)
    t = re.sub(r"\n\s*(?:" + SIGNOFF_WORDS + r"[,.]?\s*\n+\s*)?" + re.escape(sender) + r"\s*$", "", t, flags=re.I)
    t = re.sub(r"\n\s*" + SIGNOFF_WORDS + r"[,.]?\s*$", "", t, flags=re.I)
    return [p.strip() for p in re.split(r"\n\s*\n", t) if p.strip()]


def join_email(first: str, paras: list[str], sender: str = "Artem") -> str:
    return "\n\n".join([f"Hi {first}," if first else "Hi,"] + paras + [sender])


def _li_paras(body: str) -> list[str]:
    """The content paragraphs of a LinkedIn message (the greeting line taken off)."""
    t = GREETING_RX.sub("", str(body or "").replace("\r\n", "\n").strip(), count=1)
    return [p.strip() for p in re.split(r"\n\s*\n", t) if p.strip()]


def join_linkedin(first: str, paras: list[str]) -> str:
    """A LinkedIn chat message (P4b L2 / L3): the greeting line, then the paragraphs; no sign-off (the name is on the profile)."""
    return "\n\n".join([f"Hi {first}," if first else "Hi,"] + paras)


# A lead-in that can open a clause ("Noticed that your clients ..."); the others need an object and are left to the model.
CLAUSE_FORM = {"Noticed": "Noticed that", "Saw that": "Saw that", "Read that": "Read that", "I see that": "I see that"}


def ensure_leadin(paras: list[str], leadin: str | None, company: str, avoid: set | None = None, *, insert: bool = False) -> tuple[list[str], str | None]:
    """The lead-in the observation opens with (None = it opens on the plain fact). P4b (Oleh's FIREBELLY shape, 28 Nov): stating
    the fact plainly ("FIREBELLY's services cover ..., but not search.") is the approved opener, so code no longer puts "Noticed
    that" in front by itself; `insert=True` keeps P3b's behaviour (the planned lead-in when it can open a clause).
    -> (paragraphs, the lead-in it opens with or None)"""
    if not paras:
        return paras, None
    p = paras[0]
    have = next((x for x in ALL_LEADINS if p.startswith(x)), None)
    if have or not insert:
        return paras, have
    head = p.split(" ")[0]
    if not (head in ("Your", "You", "You're", "They", "Their", "They're") or (company and p.startswith(company))):
        return paras, None
    options = ([CLAUSE_FORM[leadin]] if leadin in CLAUSE_FORM else []) + list(CLAUSE_FORM.values())
    lead = next((o for o in options if o.split(" ")[0] not in (avoid or set()) and o not in (avoid or set())), options[0])
    rest = p if (company and p.startswith(company)) else p[0].lower() + p[1:]
    out = list(paras)
    out[0] = f"{lead} {rest}"
    return out, lead


def apply_rules(touches: list[dict], *, first: str, company: str, seed: int = 0, sender: str = "Artem",
                protect_extra: list[str] | None = None, proper: set[str] | None = None, used_before: set | None = None) -> list[dict]:
    """touches: [{step, job, channel, subject, body, leadin}] in send order -> the same list with the deterministic rules made true.
    Intro and pointer are left as built. `used_before`: question lead-ins of earlier waves (never reused for the same lead)."""
    # P4d (METRO_PLAN 33 rule 5): code no longer ADDS a softener to every question (P3b's soften_final / the first email's "So I
    # wanted to ask:" bridge); it keeps at most ONE per chain and takes the rest out. `used_before`: an earlier wave used one already.
    soft = {"used": "earlier wave" if used_before else None}
    leadins_used: set = set()
    extra = [company, *(protect_extra or [])]
    out = []
    for i, t in enumerate(touches):
        t = dict(t)
        if t["job"] in ("intro", "pointer"):
            out.append(t)
            continue
        if t["job"] in ("li_hook", "li_close"):           # P4b: chat messages: "Hi <first>," then short paragraphs, no subject, no sign-off
            paras = [fix_marks(humanize(p, extra), extra) for p in split_email(t.get("body") or "", sender)]
            paras = breathe(limit_softeners(paras, soft))
            t["body"] = join_linkedin(first, paras)
            t["subject"] = None
            out.append(t)
            continue
        paras = split_email(t.get("body") or "", sender)
        paras = [fix_marks(humanize(p, extra), extra) for p in paras]
        if t["job"] in ("hook", "approach"):
            paras, got = ensure_leadin(paras, t.get("leadin"), company, leadins_used)
            if got:
                leadins_used.add(got)
        if t["job"] == "close" and paras and OPENER_LIKE.search(paras[0]) and _wc(paras[0]) <= 12 and "?" not in paras[0]:
            paras[0] = pick(CLOSE_OPENERS, seed)
        paras = breathe(limit_softeners(paras, soft))
        t["body"] = join_email(first, paras, sender)
        if t.get("subject") and not t.get("reply"):
            # P10 trial (19 Dec, Tim): "Last note for right rudder" - the model shortened "Right Rudder Marketing", so the full name
            # did not match; every run of 2+ words of the company name counts as a proper phrase too
            cw = re.findall(r"[A-Za-z][\w&'-]+", company or "")
            co_parts = {" ".join(cw[i:j]) for i in range(len(cw)) for j in range(i + 2, len(cw) + 1)}   # "Right Rudder", never "Growth" alone
            t["subject"] = subject_case(fix_marks(t["subject"], extra), set(proper or set()) | co_parts)
        else:
            t["subject"] = None if t.get("reply") else t.get("subject")
        out.append(t)
    return out


# P10 Part E 1 (Oleh, 18 Dec): message 1 ends on the warm line + small offer (endings.py), never a question. Code makes it true after
# the model: every question goes (no closing question is written any more), the model's own version of the ending goes, and the
# ending given stands as the last paragraph, once.
ENDING_LIKE = re.compile(r"\b(?:happy|glad|ready) to (?:send|share)\b|\bi can (?:send|share)\b|\ba sample (?:of our|report|monthly|seo|google)\b|"
                         r"\bwould be (?:glad|good|happy) to (?:work|team)\b|\b(?:glad|good|happy) to work together\b|\bhope we get to work\b|"
                         r"\bwould be good to team up\b|\bready to send if\b", re.I)


def place_ending(body: str, channel: str, line: str, *, first: str, sender: str = "Artem") -> str:
    paras = split_email(body, sender) if channel == "email" else _li_paras(body)
    # P10 trial (19 Dec, Onur): the model wrote "Glad to help whenever it suits you." and the line added it again: a sentence the
    # line itself carries is dropped from the body (case, spaces and end marks ignored)
    key = lambda x: re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", x.lower())).strip()   # noqa: E731
    own = {key(x) for x in split_sentences(line or "") if x.strip()}
    out = []
    for p in paras:
        ss = [x for x in split_sentences(p) if x.strip() and not x.rstrip(" \"”’')").endswith("?") and not ENDING_LIKE.search(x)
              and key(x) not in own]
        if ss:
            out.append(" ".join(ss))
    if line:
        out.append(line)
    return join_email(first, out, sender) if channel == "email" else join_linkedin(first, out)


# ───────────────────────── 7. Checks (lintChain + lintBlockers + P3b) ─────────────────────────

STOP = set(("a an the and or but of to in on at for with by from as is are was were be been it its it's this that these those i we you your our "
            "my me us they them their there here what which who how when where why do does did don't doesn't not no so if then than too very just "
            "also only one more most much many some any every each all can could would should will i'm i've i'd we're we've we'd you're that's "
            "there's hi thanks thank glad good last note quick thought something mention time today usually").split())
CAP_SKIP = {"Noticed", "Since", "Was", "Saw", "Came", "Thinking", "Coming", "Read", "Reading", "Looking", "Out", "Just", "By", "So", "Hi", "I",
            "It", "They", "This", "There", "That", "We", "We're", "We've", "We'd", "You", "Your", "If", "Which", "What", "How", "Who", "When",
            "Happy", "Good", "Wishing", "Last", "Closing", "One", "Here's", "Artem", "Google", "Ads", "SEO", "PPC", "IT", "Force", "LinkedIn",
            "Glad", "Nice", "No", "Would", "Is", "Do", "Does", "Are", "A", "An", "The", "In", "For", "With", "And", "But", "Or", "On", "At",
            "Here", "Here's", "Since", "Either", "Also", "Then", "Even", "Thanks", "Wishing", "Coming", "Send", "Our", "Their", "These", "Those"}


def _words(t: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9][a-z0-9\-']*", str(t).lower()) if w not in STOP and w not in OUR_WORDS and len(w) > 2]


def _pairs(t: str, names: set[str]) -> set[str]:
    w = [x for x in _words(t) if x not in names]
    return {w[k] + " " + w[k + 1] for k in range(len(w) - 1)}


def _questions(t: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!])\s+", str(t).replace("\n", " ")) if s.strip().endswith("?")]


def _final_question(body: str, sender: str = "Artem") -> str:
    ps = split_email(body, sender) if "\n" in str(body) else [str(body)]
    if not ps:
        return ""
    q = _sentences(ps[-1])
    return q[-1] if q and q[-1].endswith("?") else ""


COMPANY_SUFFIX = re.compile(r"(?:\s*,?\s+(?:and\s+|&\s+)?(?:marketing|agency|digital|group|media|design|solutions|studio|studios|partners|"
                            r"consulting|creative|interactive|llc|inc\.?|ltd\.?|co\.?|corp\.?|company|strategy|strategies|"
                            r"advertising|labs?|collective|services))+\s*$", re.I)


def short_company(name: str) -> str:
    """"Full Circle Marketing and Design" -> "Full Circle"; a name that is only generic words stays whole."""
    n = str(name or "").strip()
    short = COMPANY_SUFFIX.sub("", n).strip(" ,&")
    return short if len(short) >= 3 else n


# P4c (METRO_PLAN 27d): a "tagline" flag is a QUOTED or near-verbatim copy of their slogan / meta description. A plain list of their
# services in our own words ("Your team already handles Shopify store design, Google Ads and PPC") is the approved FIREBELLY rule.
TAGLINE_RUN = 7               # tagline words in the same order (ignoring "and", "&" and punctuation)
TAGLINE_CONTENT = 4           # of which at least this many are content words that are not service, place or stop words
_QUOTED = re.compile(r"[\"“”]([^\"“”]{8,200})[\"“”]")


def _tl_tokens(t: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9']+", str(t).lower().replace("’", "'")) if w not in ("and", "amp")]


def tagline_copy(body: str, taglines: list[str]) -> str | None:
    """The copied words, or None. Quoted text taken from a tagline counts at 3+ words; unquoted, a run of TAGLINE_RUN+ tagline words
    in order with TAGLINE_CONTENT+ content words."""
    tls = [_tl_tokens(x) for x in taglines or [] if x]
    if not tls:
        return None
    for q in _QUOTED.findall(str(body)):
        qw = _tl_tokens(q)
        if len(qw) >= 3 and any(f" {' '.join(qw)} " in f" {' '.join(tw)} " for tw in tls):
            return q.strip()
    bw = _tl_tokens(body)
    for tw in tls:
        best: list[str] = []
        for i in range(len(bw)):          # the longest common run (short texts: plain loops are fine)
            for j in range(len(tw)):
                k = 0
                while i + k < len(bw) and j + k < len(tw) and bw[i + k] == tw[j + k]:
                    k += 1
                if k > len(best):
                    best = bw[i:i + k]
        content = [w for w in best if w not in STOP and w not in SERVICE_NAMES and w not in PLACES and len(w) > 2 and not w.isdigit()]
        if len(best) >= TAGLINE_RUN and len(content) >= TAGLINE_CONTENT:
            return " ".join(best)
    return None


def lint_message(t: dict, *, tagline_texts: list[str] | None = None, sender: str = "Artem") -> list[dict]:
    """Flags for one message of a wave: {job, channel, subject, body (model text, no case line)}."""
    flags = []
    body = str(t.get("body") or "")
    # P13 Part D 2: phrase checks read the text with the company's and its clients' names masked (`mask`: named.name_forms / client_names)
    from .named import mask
    full = mask(str(t.get("subject") or "") + "\n" + body, list(t.get("mask") or [])).replace("’", "'")
    low = full.lower()
    job = t.get("job")

    def f(rule, text):
        flags.append({"rule": rule, "text": text})
    for b in BANNED:
        if b in low:
            f("banned", f'banned phrase "{b}"')
    for c in CALL_ASKS:
        if re.search(rf"(?<![a-z]){re.escape(c)}(?![a-z])", low):
            f("call_ask", f'asks for a call or meeting ("{c}")')
    m = MEETING_MINUTES.search(full)
    if m:
        f("blocker", f'meeting length "{m.group(0)}"')
    for a in APOLOGY_PHRASES:
        if a in low:
            f("blocker", f'apology for an old miss "{a}"')
    for h in SALES_HINT_PHRASES:
        if h in low:
            f("blocker", f'sales hint "{h}"')
    for g in GENERALISATIONS:
        if g in low:
            f("generalisation", f'a generalisation about their clients written as known ("{g}")')
    # P4b (Oleh's FIREBELLY review, 28 Nov; METRO_PLAN 24)
    for x in PRAISE:
        if x in low:
            f("praise", f'vague praise or a compliment ("{x.strip()}"): state the observed fact plainly instead')
            break
    m = GENERIC_WHY.search(full)
    if m:
        f("generic_why", f'the generic "{m.group(0)} ..." line: give the reason for THEIR clients\' niche instead')
    for x in FILLER_OPENERS:
        if x in low:
            f("filler", f'filler opener "{x}"')
    for x in FALSE_DISCLAIMERS:
        if re.search(rf"(?<![a-z]){re.escape(x)}(?![a-z])", low):
            f("disclaimer", f'a false disclaimer "{x}" (we do have an agenda)')
    for x in CASE_STOCK:
        if x in low:
            f("case_phrase", '"Here\'s a similar project of ours" is the stock phrase of every wave: vary it or drop it (the link is under the text)')
            break
    if job != "intro" and len(_questions(body)) > 1:
        f("questions", f"{len(_questions(body))} questions: one question per message at most")
    if job != "approach":
        for d in DELIVERY_TERMS:
            if d in low:
                f("delivery", f'delivery detail "{d}" outside the approach email')
        m = DELIVERY_CLAIM.search(full)
        if m:
            f("delivery", f'delivery detail "{m.group(0)}" outside the approach email')
    if VANITY.search(full):
        f("vanity", "a vanity number or followers / connections about the person")
    if WHITE_LABEL.search(full) and BEHIND.search(full):
        f("role_wording", '"white-label" and "behind-the-scenes" in one message: use one of them')
    for sent in _sentences(body.replace("\n", " ")):
        m = AGENCY_PROOF.search(sent)
        if m and PROOF_DETAIL.search(m.group(0)):
            f("agency_proof", "agency proof must stay vague (\"we already work behind a few agencies\"): no numbers, countries, durations or names")
            break
    flat = body.replace("\n", " ")
    for m in NAME_LIST.finditer(flat):
        names = [x.strip() for x in re.split(r",\s*(?:and\s+|or\s+)?|\s+and\s+|\s+or\s+", m.group(0)) if x.strip()]
        names = [x for x in names if x.split(" ")[0] not in LIST_SKIP and x not in OUR_NAMES]
        if PLACE_LEAD.search(flat[max(0, m.start() - 24):m.start()]):     # P4c (27f): "offices in Providence, Boston and New York"
            continue
        names = [x for x in names if not _not_a_name(x)]
        if len(names) >= 3:
            f("names_list", f"lists more than two names ({', '.join(names[:4])}): name two at most")
            break
    hit = tagline_copy(body, tagline_texts or [])
    if hit:
        f("tagline", f'copies their tagline or site description ("{hit}"): say it in your own words')
    words = _wc(body)
    if job == "intro":
        if "?" in body:
            f("intro_question", "the LinkedIn intro must not ask a question")
        if words > WORDS_MAX["intro"]:
            f("length", f"the LinkedIn intro has {words} words (50 at most)")
    if job in ("close", "li_hook", "li_close", "approach"):
        content = " ".join(split_email(body, sender))
        if _wc(content) > WORDS_MAX[job]:
            what = {"close": "the close", "li_hook": "the LinkedIn message L2", "li_close": "the LinkedIn close L3", "approach": "the approach email"}[job]
            f("length", f"{what} has {_wc(content)} words ({WORDS_MAX[job]} at most)")
    if job in ("li_hook", "li_close") and t.get("subject"):
        f("subject", "a LinkedIn message has no subject")
    # P4d: the P3b rule "the final question has no soft lead-in" is gone: most questions are plain now (METRO_PLAN 33 rule 5)
    # ── P4d, the voice pass (METRO_PLAN 33); intro and pointer are built by code and are not held to these
    if job not in ("intro", "pointer"):
        flat_full = full.replace("\n", " \n")
        for rx in STAGED_SCENE:
            m = rx.search(flat_full)
            if m:
                f("staged_scene", f'a staged scene ("{m.group(0).strip(" .?!" + chr(10))[:60]}"): say what WE see in our own work instead')
                break
        m = CONTRAST.search(full)
        if m:
            f("contrast", f'the "not just X but Y" / "less about X, more about Y" figure ("{m.group(0)[:60]}")')
        m = MORAL.search(full)
        if m:
            f("moral", f'a tidy moral ending or announcer line ("{m.group(0)}")')
        for m in AI_WORDS.finditer(full):
            f("ai_word", f'a word from the AI list ("{m.group(0)}")')
            break
        m = SITE_LAYOUT.search(full)
        if not m:
            for sent in _sentences(body.replace("\n", " ")):
                if NEXT_TO_A.search(sent) and SITE_WORDS.search(sent):
                    m = NEXT_TO_A.search(sent)
                    break
        if m:
            f("site_layout", f'a fact about how their website is organised ("{m.group(0)}"): facts are about their clients or their work')
        m = INFLATED.search(full)
        if m:
            f("inflated", f'an inflated claim about us ("{m.group(0)[:60]}"): say only what is true ("we\'ve run Google Ads for ...")')
        model_paras = split_email(body, sender) if t.get("channel") == "email" else _li_paras(body)
        if model_paras and model_paras[-1].rstrip().endswith(":"):
            f("case_pointer", "the message ends on a line with a colon: the case line stands on its own under the message")
        else:
            m = CASE_POINTER.search(body)
            if m:
                f("case_pointer", f'a pointer to the case line ("{m.group(0)}"): the case line stands on its own under the message')
        long_p = [_wc(p) for p in model_paras if _wc(p) > PARA_FLAG]
        if long_p:
            f("paragraph", f"a paragraph of {long_p[0]} words: break it into short paragraphs (about {PARA_MAX} words at most)")
        if job in ("value", "value4") and t.get("segment") == "agency":
            m = AGENCY_LESSON.search(full)
            if m:
                f("lesson", f'a tip or lesson in an agency email ("{m.group(0)}"): they are the experts; Email 3 carries the second case')
    if t.get("channel") == "email":
        if not re.match(r"^\s*Hi\b", body):
            f("greeting", 'an email opens with "Hi <first name>,"')
        if not re.search(re.escape(sender) + r"\s*$", body.strip()):
            f("signoff", f'an email is signed "{sender}"')
        subj = str(t.get("subject") or "")
        if subj and not t.get("reply"):
            if subj[:1].islower():
                f("subject_case", "the subject is not in sentence case")
            else:
                prop = {x.lower() for p in PROPER for x in p.split(" ")} | {x.lower() for x in str(t.get("company") or "").split(" ") if x}
                rest = [x for x in subj.split()[1:] if x.strip(".,:;").lower() not in prop and not x.isupper()]
                caps = [x for x in rest if x[:1].isupper()]
                if len(caps) >= 2 and len(caps) > len(rest) / 2:
                    f("subject_case", "the subject is in Title Case; use sentence case (proper nouns capitalised)")
    # P4b: an observation may open on the plain fact (the FIREBELLY shape) or with a lead-in; no flag for a missing lead-in
    # P4c (27e): it fired on the TIP email, which opens on a general tip for their client niche by design (the tip job), so the tip
    # is not held to it; and the company may be named by its short form ("Full Circle" for "Full Circle Marketing and Design").
    if job in ("approach", "close") and t.get("company"):
        ps = split_email(body, sender)
        head = " ".join(ps[:2]).lower()
        own = {t["company"].lower(), short_company(t["company"]).lower()} - {""}
        from . import named                               # P13 Part B 1: Email 2 of a one-fact wave opens on the bridge: THEIR client
        if ps and not any(n in head for n in own) and not re.search(r"\byour\b|\byou\b", head) and not named.BRIDGE_RX.search(" ".join(ps[:2])):
            f("this_company", "a follow-up opens on THIS company (their name or \"your ...\" in the first lines)")
    return flags


# Capitalised words that are the trade's vocabulary or the angle's niche, never a recited fact of theirs (scratch run, 27 Nov:
# "B2B" and "CRM" in a B2B tip were flagged as the hook's fact coming back)
GENERIC_CAPS = {"CRM", "B2B", "B2C", "SaaS", "ROAS", "CPA", "CPC", "CTR", "PMax", "Performance", "Max", "Shopping", "Search", "YouTube",
                "AI", "GEO", "DTC", "D2C", "E-commerce", "Ecommerce", "HVAC", "SMB", "SMBs", "Display", "Merchant", "Center", "Local"}


def lint_wave(touches: list[dict], *, names: list[str], tagline_texts: list[str] | None = None, sender: str = "Artem",
              keep_words: list[str] | None = None) -> dict:
    """The whole wave read the way the recipient would (DevScout lintChain + P3b). touches: [{step, job, channel, subject, body,
    day, leadin, company}]. -> {"by_step": {step: [flags]}, "chain": [flags]}"""
    by_step: dict[int, list[dict]] = {}
    chain: list[dict] = []
    nm = {x for n in names if n for x in [str(n).lower(), *re.split(r"[\s-]+", str(n).lower())] if x}
    for t in touches:
        by_step[t["step"]] = lint_message(t, tagline_texts=tagline_texts, sender=sender)
    text = {t["step"]: "\n".join(split_email(t["body"], sender)) if t["channel"] == "email" else t["body"] for t in touches}
    # P10 Parts C 1 / E 1: our hand-written ending lines (the case studies and a sample report) are said once per wave by design, in
    # rotated words; they are not the model repeating itself, so they are left out of the wording comparison. The two closes (L3 and
    # Email 3) are the same job in two waves and are not compared with each other either.
    from .endings import ENDING_OPENS
    for k in list(text):
        text[k] = "\n".join(p_ for p_ in text[k].split("\n") if not p_.strip().startswith(ENDING_OPENS))
    # P13 Part D 2: Email 2 of a wave on one fact names message 1's client again in its bridge: a name is no repeated wording
    from .named import MASK, mask
    for t in touches:
        if t.get("mask"):
            text[t["step"]] = mask(text[t["step"]], list(t["mask"])).replace(MASK, "")
    closes = {t["step"] for t in touches if t["job"] in ("li_close", "value")}
    steps = [t["step"] for t in touches]
    built = {t["step"] for t in touches if t["job"] == "pointer"}
    for x in range(len(steps)):
        for y in range(x + 1, len(steps)):
            a, b = steps[x], steps[y]
            if a in built or b in built or (a in closes and b in closes):
                continue
            shared = [p for p in _pairs(text[a], nm) if p in _pairs(text[b], nm)]
            if len(shared) >= 3:
                chain.append({"rule": "repeat", "text": f"steps {a} and {b} repeat wording ({'; '.join(sorted(shared)[:3])})"})
            for qa in _questions(text[a]):
                for qb in _questions(text[b]):
                    wa, wb = set(_words(qa)) - nm, set(_words(qb)) - nm
                    uni = wa | wb
                    if uni and len(wa & wb) / len(uni) >= 0.4:
                        chain.append({"rule": "similar_questions", "text": f"steps {a} and {b} ask similar questions"})
    # the facts of the hook and the approach must not come back later (only the close may carry its own anchor F3)
    jobs = {t["step"]: t["job"] for t in touches}
    wave = {t["step"]: t.get("wave") for t in touches}
    fact_steps = [s for s in steps if jobs[s] in ("hook", "approach", "li_hook", "li_close")]
    keep = {x.lower() for k in (keep_words or []) for x in re.split(r"[\s/&,-]+", str(k)) if x}
    for fs in fact_steps:
        # the same wave: the hook / approach fact must not come back in the tip or the close; P4b, two waves (LinkedIn first, then
        # email): a fact of one wave must not come back ANYWHERE in the other wave (the ledger: nothing reused across the waves)
        later = [s for s in steps if s != fs and (
            (jobs[s] in ("value", "value4", "close") and wave.get(s) == wave.get(fs) and s > fs)
            or (wave.get(s) and wave.get(fs) and wave.get(s) != wave.get(fs) and jobs[s] not in ("intro", "pointer")))]
        paras = split_email(next(t["body"] for t in touches if t["step"] == fs), sender)
        obs = paras[0] if paras else ""
        caps = {w.strip(".'") for w in re.findall(r"\b(?:[A-Z][A-Za-z0-9&-]{2,}|\d[\d,.]*%?)", obs)
                if w not in CAP_SKIP and w.lower() not in nm and w.strip(".'") not in CAP_SKIP and not any(w.startswith(p) for p in ("Google",))
                and w.strip(".'") not in GENERIC_CAPS and w.strip(".'").lower() not in keep}
        for s in later:
            hit = sorted(w for w in caps if re.search(rf"(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])", text[s]))
            if hit:
                chain.append({"rule": "fact_reused", "text": f"step {s} reuses the fact of step {fs} ({', '.join(hit[:4])})"})
    # lead-ins: observation and question lead-ins, never the same one twice in a wave
    seen: dict[str, int] = {}
    for t in touches:
        if t["channel"] != "email":
            continue
        ps = split_email(t["body"], sender)
        lead = next((x for x in ALL_LEADINS if ps and ps[0].startswith(x)), None)
        q = _final_question(t["body"], sender)
        for k in [lead, leadin_key(q) if q else None]:
            if not k:
                continue
            key = k.rstrip(",")
            if key in seen:
                chain.append({"rule": "leadin_twice", "text": f'the lead-in "{key}" is used twice in the wave (steps {seen[key]} and {t["step"]})'})
            else:
                seen[key] = t["step"]
    # P4d (METRO_PLAN 33 rule 5): a question softener at most ONCE in the whole chain (both waves)
    soft_steps = [t["step"] for t in touches if t["job"] not in ("intro", "pointer") and SOFTENER_ANY.search(str(t.get("body") or "").replace("’", "'"))]
    if len(soft_steps) > 1:
        chain.append({"rule": "softeners", "text": f"question softeners (\"Just curious,\", \"Out of curiosity,\" ...) in {len(soft_steps)} "
                                                   f"messages (steps {', '.join(str(x) for x in soft_steps)}): once per chain at most"})
    # P4d (METRO_PLAN 32): never the same case twice in a wave
    case_steps: dict = {}
    for t in touches:
        if t.get("case_id"):
            case_steps.setdefault((t.get("wave"), t["case_id"]), []).append(t["step"])
    for (_wv, _cid), st_ in case_steps.items():
        if len(st_) > 1:
            chain.append({"rule": "case_twice", "text": f"the same case is attached twice in one wave (steps {', '.join(str(x) for x in st_)})"})
    for t in touches:
        if t["job"] == "pointer":
            src = next((x for x in touches if x["step"] == t.get("after_step")), None)
            if src is not None and t.get("day") is not None and src.get("day") is not None and t["day"] <= src["day"]:
                chain.append({"rule": "pointer_day", "text": f"the pointer (step {t['step']}) goes out the same day as its email (step {src['step']})"})
    seen_rules = set()
    uniq = []
    for c in chain:
        if c["text"] not in seen_rules:
            seen_rules.add(c["text"])
            uniq.append(c)
    return {"by_step": by_step, "chain": uniq}


# ───────────────────────── 8. The prompt's style block ─────────────────────────

# Oleh approved this direction on 28 Nov (FIREBELLY review): the reference shape of the hook message (LinkedIn L2 and the hook email).
FIREBELLY_EXAMPLE = ("FIREBELLY's services cover social, creators, paid social and retail media, but not search. For food and beverage "
                     "brands, that's often where a social campaign turns into a sale: people see the product, then google \"where to buy\" "
                     "it. We can be your behind-the-scenes Google Ads and SEO team, under your name, so you can offer search to clients "
                     "without hiring for it. When a client asks about Google today, how do you handle it?")


def niche_why(niche: str | None) -> str:
    """The niche-specific reason for the "why it matters" line (P4b), or a plain fallback when the niche is not known."""
    return NICHE_WHY.get(str(niche or ""), GENERIC_WHY_FALLBACK)


# P4d (METRO_PLAN 33): Oleh's APPROVED example (1 Dec, Brad L. / NetConnect Digital Agency, Email 1) and the Eric shapes of his
# review notes (b) and (c). STYLE MODELS in the prompt, never copied word for word into another lead's message.
# P10 (Oleh, 18 Dec): the approved Brad email ends on the warm line and the small offer, no longer on a question (Part E 1); Email 2
# is the proof, never a second pitch (Part F 3); Email 3 is the close, the second case named plainly as evidence (Part C 1, H 1)
BRAD_EXAMPLE = ("Hi Brad,\n\nSaw that most of NetConnect's clients are home services: movers, HVAC, plumbing, roofing.\n\n"
                "If search ever gets more than your team can carry, we could take it on under your name.\n\n"
                "Would be glad to work together. Happy to send a couple of case studies and a sample of our monthly reporting if "
                "useful.\n\nArtem")
# P9 Part B 4 (16 Dec): ONE call to action per message, the case before the ask
ERIC_APPROACH_EXAMPLE = ("Hi Eric,\n\nSaw you've done SEO for a family law firm.\n\nWe ran SEO for a law firm for IT "
                         "companies; its search traffic grew 138%.\n\nHappy to scope one account you're stretched on, if you send it over."
                         "\n\nArtem")
ERIC_CASE2_EXAMPLE = ("Hi Dana,\n\nLast note from me. We also ran Google Ads for a refrigerator repair service in Orange County, "
                      "California, close to your HVAC work. If an account ever needs extra hands, just reply here.\n\nArtem")


def _quote_example(t: str) -> str:
    return "\n".join("    | " + x for x in t.split("\n"))


def style_rules_text(sender: str = "Artem", segment: str = "agency") -> str:
    """The voice rules (P4d). P6 Part B: the DIRECT line keeps every voice rule but swaps the agency-only bullets (they are the
    experts, our role behind agencies, the agency style models) for the business-owner ones (DIRECT_STYLE)."""
    txt = _style_rules_agency(sender)
    if segment == "agency":
        return txt
    for old, new in DIRECT_STYLE + [(_style_models(), "- STYLE MODELS: no approved direct example yet; keep the voice of these rules "
                                                      "(the agency examples are not shown here: their offer is not this line's)")]:
        assert old in txt, old[:60]
        txt = txt.replace(old, new)
    return txt


def _style_models() -> str:
    return f"""- STYLE MODELS (Oleh approved them; learn the voice, NEVER copy their sentences into this person's messages):
  The approved hook email (its last line is the ENDING given for this person's message 1, never these words):
{_quote_example(BRAD_EXAMPLE)}
  An approach email in the right shape (Email 2 is the proof: their client fact, our case, the one ask):
{_quote_example(ERIC_APPROACH_EXAMPLE)}
  The agency Email 3, the close, with a second case (the case line itself is added under the signature by code):
{_quote_example(ERIC_CASE2_EXAMPLE)}"""


QUESTIONS_P10 = """(P10) NO QUESTIONS on the agency line: never a probing question ("How do you handle it when ...", "How do you cover ...", "Who
  looks after ...", "Where does your team get stretched ...", "What happens on your side when ...", "Do your ... clients ask you
  about ..."): they read as generated. Message 1 ends on the ENDING line given, Email 2 on its one ask, the last message on the CLOSE
  given. No softener ("Just curious,", "Out of curiosity,", "I'm curious,", "I was wondering,")."""
QUESTIONS_DIRECT = """Questions: ONE per message at most, PLAIN. A softener ("Just curious,", "Out of curiosity,", "I'm curious,", "I was
  wondering,") at most ONCE in the whole chain; code takes out the extra ones."""
# P10 (18 Dec): the agency line's new rules in one bullet (the direct line leaves it out)
P10_BULLET = """- (P10, code checks every one) THE OFFER IN ANY SHAPE COUNTS ("we can take on ...", "when your team is full", "more ... than
  your team has", "behind-the-scenes", "under your name"): it is said in message 1 only, in ONE sentence; Email 2 never offers again;
  the last message points back in the CLOSE's own words. Never two "we can ..." sentences in one message. A sector track record
  ("We've run SEO for food and drink brands") only when the case that backs it is linked in the wave, and in the case's words. Never
  a date-bound word ("this quarter", "this month", "this year", "before the holidays", "rest of the year"): the send date is not
  known. Never read their bio back ("You describe yourself as ...", "You spent X years ..." on its own): a background fact is tied
  to the offer in the same or the next sentence. With a hiring fact we help WHILE they hire, never "instead of the hire". Never
  "their team" / "their hours" for the reader's own team: "your team". The sender RUNS IT Force: never "I work at / I'm with /
  I'm part of IT Force".
- (P12 / P13, code checks every one) Email 2 with a case: code writes how our case is close to a client of theirs and the case
  sentence; you write neither, and never "Accounts like that are the kind we know" or "where we've done this" (it was not true).
  No non-sequitur: never "you know ... so we", "from the inside", and never a guess about their future
  workload ("More work tends to follow that", "that usually means more work"). An ask is an offer ("happy to ..."), never a
  command ("Start with a free pilot audit ...")."""
# P6 Part B: the bullets the DIRECT line swaps (old text of the agency rules -> the business-owner version). No direct example is
# approved yet, so the direct prompt carries no style model (the agency ones would pull it back to the agency offer).
DIRECT_STYLE = [
    (QUESTIONS_P10, QUESTIONS_DIRECT),
    (P10_BULLET, ""),
    (ONE_ANGLE_RULE,
     "One business = ONE angle (what we noticed and what it costs them in customers), carried through every message of the wave. "
     "Each message states only the fact named for it, never a second angle. Check the premise against the facts: if a fact "
     "contradicts the angle, say so in angle_check (verdict \"flag\")."),
    ("""- THEY ARE THE EXPERTS. Never explain their own business or their clients' customers to them (an agency that serves plumbers knows
  homeowners google plumbers; a PPC agency knows negative keywords). Say what WE see in our own work instead (OUR VIEW), as one
  plain observation from running such accounts. A small honest admission is fine.""",
     """- THEY ARE BUSINESS OWNERS, NOT MARKETERS. Say why the thing we noticed costs them customers in plain words (what a customer
  does: searches, waits, leaves, calls someone else), never jargon (no CTR, ROAS, Quality Score, conversion rate, funnel) and never
  a lesson. Never explain their own trade to them. A tip they can use is welcome where the message asks for one."""),
    ("make it about THEIR CLIENTS or THEIR WORK, leading to the offer.",
     "make it about what THEIR CUSTOMERS meet (their site, their Google listing, their ads, the search results), leading to the small "
     "next step."),
    # P9 Part B 1-2: the bridge and the offer-once words are the agency line's; the direct line keeps the shape
    ("""A FACT LEADS TO THE OFFER: each fact comes with its BRIDGE (a client of theirs in X -> help on accounts
  like that; a hire -> help while they hire; a launch or a new client -> help on that client); the sentence after the fact uses it.
  Never a fact that only sits there next to a stock offer. THE OFFER ONCE PER WAVE: the offer's words appear in ONE message of the
  wave; later messages refer to it in a few new words ("that offer", "the extra hands"); never""",
     """A FACT LEADS TO THE NEXT STEP: the sentence after the fact says what it costs them and what we would do about
  it. Never a fact that only sits there next to a stock offer. THE OFFER ONCE PER WAVE: later messages refer to it in a few new
  words; never"""),
    ("""- Our role: in the words given with message 1 (rotated across the campaign, so each chain says it differently); never add
  "behind-the-scenes", "white-label" or "under your name" when those are not the words given.
- Agency proof only VAGUE: "we already work behind a few agencies". No numbers, countries, durations or partner names.""",
     """- Our role: we would run their Google Ads or SEO, or fix the site, for them (never "white-label", "behind the scenes" or "under
  your name": that is the agency line). The proof is the matching case of ours named above; no numbers, countries, durations or
  partner names."""),
]


def _style_rules_agency(sender: str) -> str:
    return f"""HUMAN WRITING STYLE (DevScout's rules, Oleh's FIREBELLY review of 28 Nov and his VOICE PASS of 1 Dec; code checks them afterwards):
- {ONE_ANGLE_RULE}
- THEY ARE THE EXPERTS. Never explain their own business or their clients' customers to them (an agency that serves plumbers knows
  homeowners google plumbers; a PPC agency knows negative keywords). Say what WE see in our own work instead (OUR VIEW), as one
  plain observation from running such accounts. A small honest admission is fine.
- No staged scenes: never "When a pipe bursts ..., the homeowner googles ...", "Picture a ...", "Imagine ...", "The moment a ...".
- No "not just X but Y", "it's less about X and more about Y", "it isn't X, it's Y". No tidy moral endings ("..., and that's the one
  that gets the call"), no announcer lines ("That matters:", "Here's how it would work:", "Here's the thing").
- No balanced pairs and triads in every sentence: one list per message at most. Vary the sentence length: put a short sentence next
  to a longer one. Plain verbs.
- (P10) NO QUESTIONS on the agency line: never a probing question ("How do you handle it when ...", "How do you cover ...", "Who
  looks after ...", "Where does your team get stretched ...", "What happens on your side when ...", "Do your ... clients ask you
  about ..."): they read as generated. Message 1 ends on the ENDING line given, Email 2 on its one ask, the last message on the CLOSE
  given. No softener ("Just curious,", "Out of curiosity,", "I'm curious,", "I was wondering,").
- Never these words: crucial, vital, robust, streamline, elevate, unlock, tailored, seamless, leverage, navigate, landscape,
  game-changer, "don't hesitate", "I'd love to", "excited to", moreover, furthermore, "it's worth noting", "that said".
- STATE THE OBSERVED FACT PLAINLY, in one sentence, and make it about THEIR CLIENTS or THEIR WORK, leading to the offer. Never a fact
  about how their website is organised (menus, categories, which section a page sits under, what sits next to what, footers).
  Never vague praise ("strong on social and branding", "impressive work") and never a compliment close. Never read their tagline
  back to them, never list more than two names (clients, cases, badges), never a follower count or any number about the person.
- Claims about IT Force stay TRUE: "we've run Google Ads for repair and home-service businesses" only for a sector AND service in
  OUR TRACK RECORD above; otherwise the capability only ("we can take on SEO for law firms"). Never "Google Ads or SEO" in one claim,
  never "a lot of", "many agencies", "dozens of", never a number we do not have.
- ONE THREAD per message (P8, code checks it): one client industry (the one in brackets for the message, the industry of its fact)
  and ONE service (the fact, the proof, the offer and the case all Google Ads or all SEO; no Google Ads idea such as budget, spend,
  bids or search terms in an SEO sentence, no rankings or organic in a Google Ads one, no bridge sentence to the other service).
  "too" / "also" only about something already said. Never "your <industry> clients" unless THEIR CLIENTS above names it.
- Never ASSERT what they do not sell or have ("you don't offer SEO", "but not search", "no Google ads running"): offer and ask.
  When they sell both services, never push one of them as something they need: offer extra hands on the work of the message.
- Never narrate our own motive or what made us write: no "made me want to", "made me think of", "I wanted to share", "I thought
  you might like", "one more piece of our work", "couldn't help but", "it got me thinking", "inspired me", "caught my eye", "worth
  sending", never "your clients made me ...". No vague fillers ("the whole picture", "end to end"), no hedged relevance ("this may
  be relevant", "in case it's useful"), never Metro's counting ("the niche you name most", "comes up more than any").
- A case is named ONCE: one sentence with its exact words and its one stored fact; never "Here's another one of ours:", "Here's a
  similar case:", "It was ...". Never a place in Ukraine, never a personal fact about the person (origin, family, health, age).
- ONE delivery detail per message at most; the time zone line, "we already work behind a few agencies" and the pilot audit at most
  once per wave.
- (P9, code checks every one) A FACT LEADS TO THE OFFER: each fact comes with its BRIDGE (a client of theirs in X -> help on accounts
  like that; a hire -> help while they hire; a launch or a new client -> help on that client); the sentence after the fact uses it.
  Never a fact that only sits there next to a stock offer. THE OFFER ONCE PER WAVE: the offer's words appear in ONE message of the
  wave; later messages refer to it in a few new words ("that offer", "the extra hands"); never the same sentence of
  6+ words twice in a wave. NO STUTTER: never two sentences in a row with the same
  subject, verb and service ("We've run Google Ads for X. We ran Google Ads for Y."). ONE CALL TO ACTION per message: a question OR
  an ask, never both; the case sentence comes before it. An ask is an OFFER from us ("happy to scope one account ..."), never a
  command ("Send us ...", "Start with ...", "Pick one ..."). Email 2: at most 5 short paragraphs.
{P10_BULLET}
- A case result is said as a person says it: "We ran Google Ads for <words>; conversions grew 85%." A whole number, never two
  decimals; above 300% "about Nx". Use the CASE sentence you are given word for word.
- No filler openers: never "Came across", "I came across", "I stumbled upon", "Hope you're well". Every follow-up opens on THIS company
  (their name or "your ...").
- SHORT PARAGRAPHS with a blank line between them: the observation / what we see / the offer / the question, none over about 45
  words (code splits longer ones at sentence ends).
{_style_models()}
- Contractions always (we're, it's, don't, we've). "I" for the observation and the question, "we" for IT Force.
- Never label the reader ("agency owners", "decision makers"); write to one person. Never ask for a call or a meeting.
- Our role: in the words given with message 1 (rotated across the campaign, so each chain says it differently); never add
  "behind-the-scenes", "white-label" or "under your name" when those are not the words given.
- Agency proof only VAGUE: "we already work behind a few agencies". No numbers, countries, durations or partner names.
- The case line ("<case title>: <link>") is added by code UNDER the message; never point at it ("below", "Here's a similar project
  of ours", "Below is one close to ...", a line ending with a colon) and never write the link.
- No false disclaimers: never "no agenda", "nothing to sell", "not selling anything", "no pitch", "no strings attached".
- Emails: "Hi <first name>," on the first line, short paragraphs, signed "{sender}" on the last line. Subjects short, sentence case,
  proper nouns capitalised (for example "Google Ads for TISKON clients"). Plain text. The approach email stays under 120 words.
- LinkedIn messages: "Hi <first name>," on the first line, no subject, no sign-off, chat-short.
- Never: a price, a fee or a rate; a URL or a domain (a case link is added by code); an em dash or "!"; "from Ukraine";
  {', '.join(sorted({b for b in BANNED if "ukrain" not in b and b not in ("decision makers", "decision-makers")}))}; also: likely,
  probably, I'd guess, if you need, we could help, "cases like those usually come with ad budgets"."""
