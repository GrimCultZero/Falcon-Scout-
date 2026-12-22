"""P10 (Oleh, 18 Dec 2026): how an agency message ENDS, and the LAST message of a wave. Hand-written wordings, rotated across the
campaign (the variant used least by the campaign's other chains first: agencies talk to each other), filled by code with the
wave's one service, its client niche and the company name. Pure: no database (chains.py counts the campaign's use).

* Part E 1, message 1 (the hook email, LinkedIn L2): a warm line + a concrete, low-effort offer: case studies and a sample of our
  reporting (IT Force HAS sample reports: the monthly SEO report and the Google Ads Looker Studio report). No question.
* Part C 1 / H 1-2, the LAST message (Email 3, L3): a short, low-pressure close that knows it is the last one; no new fact, 2-3
  short sentences, one easy reply, no question softener; it says plainly that it is the last note and points back to the offer in
  words of its own. It MAY carry a second case of ours (a different identity, the same niche), introduced plainly as evidence.
* Part G 1: the LinkedIn intro (writing.INTRO_AGENCY / INTRO_DIRECT) says Artem RUNS IT Force; the sender's name and role come from
  the one Setting "sender" (default "Artem Yatsuk, CEO").
"""
from __future__ import annotations

import re

# ───────────────────────── the sender (Part G 1) ─────────────────────────
DEFAULT_SENDER = "Artem Yatsuk, CEO"
RUNS_ROLES = re.compile(r"\b(?:ceo|chief executive|founder|co-?founder|owner|managing director|president|managing partner|md)\b", re.I)


def sender_parts(value: str | None) -> dict:
    """"Artem Yatsuk, CEO" -> {full: "Artem Yatsuk", first: "Artem", role: "CEO", runs: True}. `runs`: the role RUNS the company
    (the intro says "I run IT Force"); any other role says "I'm the <role> of IT Force"."""
    v = str(value or "").strip() or DEFAULT_SENDER
    full, _, role = v.partition(",")
    full, role = full.strip() or "Artem Yatsuk", role.strip()
    return {"full": full, "first": full.split(" ")[0], "role": role, "runs": not role or bool(RUNS_ROLES.search(role))}


# ───────────────────────── words the wordings are filled with ─────────────────────────
SVC = {"ppc": "Google Ads", "seo": "SEO"}
REPORT = {"ppc": "Google Ads report", "seo": "monthly SEO report"}
# the niche as a word before "account" / "work" ("a dental account", "your dental work")
NICHE_ACCOUNT = {"dental": "dental", "medical": "medical", "med spa / aesthetics": "med spa", "wellness": "wellness", "legal": "law firm",
                 "home services": "home services", "real estate": "real estate", "restaurants / hospitality": "restaurant", "hotels": "hotel",
                 "e-commerce": "online store", "beauty": "beauty", "fashion": "fashion", "fitness": "fitness", "automotive": "automotive",
                 "manufacturing": "manufacturing", "education": "school", "food & beverage": "food and drink", "construction": "contractor",
                 "entertainment": "entertainment", "professional services": "professional services", "travel": "travel",
                 "finance": "financial services", "furniture": "furniture", "gifts": "gift shop", "hr / staffing": "staffing",
                 "senior living": "senior living", "veterinary": "veterinary", "b2b": "B2B", "saas / tech": "SaaS"}


def _an(word: str) -> str:
    return ("an " if re.match(r"[aeiou]", word, re.I) and not re.match(r"(?:uni|use|eu)", word, re.I) else "a ") + word


def possessive(name: str) -> str:
    name = (name or "").strip()
    return name + ("'" if name.endswith("s") else "'s") if name else "your agency's"


def _slots(*, service: str | None, niche: str | None, company: str = "", case_words: str | None = None, with_case: bool = False) -> dict:
    nw = NICHE_ACCOUNT.get(str(niche or ""))
    svc = SVC.get(str(service or ""), "Google Ads and SEO")
    return {"svc": svc, "svc_or": SVC.get(str(service or ""), "Google Ads or SEO"),
            "an_account": _an(f"{nw} account") if nw else "a client account", "niche_work": f"your {nw} work" if nw else "the work you do",
            "niche_accounts": f"your {nw} accounts" if nw else "your accounts",
            "company": company or "your agency", "company_s": possessive(company),
            "case": case_words or "", "report": REPORT.get(str(service or ""), "monthly report"),
            "cases": "a couple more case studies" if with_case else "a couple of case studies"}


def fill(text: str, **slots) -> str:
    out = re.sub(r"\{(\w+)\}", lambda m: str(slots.get(m.group(1), m.group(0))), text)
    out = re.sub(r"([.?!]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)      # a slot that opens a sentence
    return out[:1].upper() + out[1:]


# ───────────────────────── Part E 1: how message 1 ends ─────────────────────────
ENDINGS = [
    "Would be glad to work together. Happy to send {cases} and a sample {report} if useful.",
    "It would be good to work together. If it helps, I can share {cases} and an example of the {report} your clients would get.",
    "Glad to help whenever it suits you. I can send {cases} and a sample {report}, so you can see how we work.",
    "Would be happy to work alongside your team. {cases} and a sample {report} are ready to send if you'd like a look.",
    "Hope we get to work together. I'm happy to send a sample {report} and {cases} if that's useful.",
    "Would be good to team up. Happy to share {cases} and what our {report} looks like, if useful.",
]
# the first words of each hand-written ending (the wave check leaves these lines out of its wording comparison)
ENDING_OPENS = tuple(e.split(".")[0] for e in ENDINGS)
# what marks an ending (the check finds it in the last paragraph of message 1)
ENDING_RX = re.compile(r"\bcase stud(?:y|ies)\b|\bsample\b[^.?!\n]{0,40}\breport|\breport(?:ing)?\b[^.?!\n]{0,40}\blooks like\b", re.I)


def ending(i: int, *, service: str | None, with_case: bool = False) -> str:
    return fill(ENDINGS[i % len(ENDINGS)], **_slots(service=service, niche=None, with_case=with_case))


# ───────────────────────── Part C 1: the last message of a wave ─────────────────────────
# Oleh's own example (18 Dec, Tim): "Last note from me on this. If a flight school account ever needs more Google Ads or SEO hands than
# your team has, just reply here. Happy to help under Right Rudder's name." Each says plainly it is the last note, points back to the
# offer in its own words (never "behind-the-scenes", "white-label", "when your team is full" or "we can take on"), one easy reply.
# P12 Part E 1 (run 23: "Last note / Last one from me / Closing the loop" in 42 of 147 messages): ten wordings, each opening in
# its own words, so no opening is in more than about one chain of six (the campaign rotates them, least used first).
CLOSES = [
    "Last note from me on this. If {an_account} ever needs more {svc_or} hands than your team has, just reply here. Happy to help under {company_s} name.",
    "That's all from me on this. If the {svc} work on {an_account} ever piles up, a one-line reply here is enough and we'll take it from there.",
    "I'll stop here after this one. Should {an_account} ever need a hand with {svc}, just reply here and we'll pick it up under {company_s} name.",
    "Closing the loop on my notes. If {company} ever has more {svc} work than hours, a short reply here is all it takes.",
    "This is my last {message} on it. Whenever {an_account} could use extra {svc} help, reply here and we'll take a share of it.",
    "I won't keep filling your inbox. If {niche_accounts} ever need more {svc} capacity, just reply and we'll take it from there.",
    "One last line from me. If {an_account} ever needs {svc} help you can't fit in, a reply here is enough.",
    "I'll leave it here. Whenever {company} has {svc} work to spare, a short reply is all it takes.",
    "Signing off on this one. Should {niche_accounts} ever need extra {svc} help, just reply here.",
    "Nothing more from me after this. If {an_account} ever needs a hand with {svc}, one line back is enough.",
]
# with a second case of ours (Oleh, 18 Dec, Chris: "Last note from me: we also ran SEO for <a laser medicine and surgery clinic>,
# close to your dental work. If an account ever needs extra hands, just reply here."), the case named plainly as evidence
CLOSES_CASE = [
    "Last note from me. We also ran {svc} for {case}, close to {niche_work}. If an account ever needs extra hands, just reply here.",
    "That's all from me on this. We've also done {svc} for {case}, not far from {niche_work}. If that work ever piles up, a reply here is enough.",
    "I'll stop here after this one. We also ran {svc} for {case}, which sits close to {niche_work}. If a client account ever needs more hands, just reply here.",
    "Closing the loop on my notes. We also ran {svc} for {case}, near {niche_work}. A one-line reply is enough whenever you want help.",
    "This is my last {message} on it. We've also run {svc} for {case}, close to {niche_work}. Whenever an account needs extra {svc} hands, reply here.",
    "I won't keep filling your inbox. We also ran {svc} for {case}, not far from {niche_work}. If you ever want a hand with it, just reply.",
    "One last line from me. We've also done {svc} for {case}, close to {niche_work}. If an account ever needs more hands, a reply is enough.",
    "I'll leave it here. We also ran {svc} for {case}, near {niche_work}. If that work ever piles up, a short reply is all it takes.",
    "Signing off on this one. We also ran {svc} for {case}, close to {niche_work}. If an account ever needs extra hands, just reply here.",
    "Nothing more from me after this. We've also run {svc} for {case}, not far from {niche_work}. One line back is enough whenever you want help.",
]
CLOSE_OPEN_RX = re.compile(r"\b(?:last note|last one from me|closing the loop|i'll stop here|that's my last|that's all from me|last (?:email|message|note)|"
                           r"filling your inbox|last line|i'll leave it here|signing off|last message|nothing more from me)\b", re.I)


# P13 Part D 3 (Gil's L3: "This is my last email on it." in a LinkedIn message): the wording follows the channel
MESSAGE_WORD = {"email": "email", "linkedin": "message"}


def close(i: int, *, service: str | None, niche: str | None, company: str, case_words: str | None = None, channel: str = "email") -> str:
    pool = CLOSES_CASE if case_words else CLOSES
    # a close with a case names ONE service: the case's (the caller passes it); a close without one may say both
    return fill(pool[i % len(pool)], message=MESSAGE_WORD.get(channel, "message"),
                **_slots(service=service, niche=niche, company=company, case_words=case_words))


def least_used(counts: dict[int, int], n: int, seed: int, avoid: set[int] | frozenset = frozenset()) -> int:
    """The variant the campaign used least (ties: by the lead's seed), never one in `avoid`."""
    order = sorted(range(n), key=lambda i: (counts.get(i, 0), (i - seed) % n))
    return next((i for i in order if i not in avoid), order[0])
