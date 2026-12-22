"""P8 (Oleh, 8-15 Dec): what a message may CLAIM, which case it may carry, and the wording it must never use. CODE checks it; the
prompt only asks. Every flag here makes the chain "Do not send as is", with the hit shown on the card. PURE: no database, no
network (chains.recheck gathers the inputs).

Per message:
  * Part B: self-narration ("made me want to", their clients "made" us ...), vague fillers, hedged relevance lines, Metro's own
    counting ("the niche you name most"), L3 gimmicks, the cheesy intro lines, the fixed niche tip lines of the agency line, more
    than one delivery detail;
  * Part B 4: a case named or announced in two sentences; a case not named in its stored English description;
  * Part D: a sector track record ("we've run SEO for law firms") with no stored case for that sector AND service; a Google Ads
    idea (budget, spend, bids, paid clicks, search terms) in an SEO sentence or an SEO idea (rankings, organic, backlinks) in a
    Google Ads one;
  * Part E: more than one client industry in a message, "too" / "also" about an industry not mentioned before, two services in
    one message, a service gap ASSERTED ("you don't offer SEO"), a service pushed on an agency that sells both, a linked case that
    does not fit the message's industry and service;
  * Part F: "your <industry> clients" with no client fact of theirs in that industry (logos, case studies, reviews; a menu page
    is not one), an excluded case;
  * Part G: an echo fact or an absence as the opening line, a personal life fact, "Google Ads and SEO" when the angle is one
    service, a hedged "Google Ads or SEO" claim, the subject's case and brand, Ukraine named in the copy, a transliterated case
    address on LinkedIn.
Per chain: one case IDENTITY linked twice (this wave, the other wave, or an earlier wave of the lead: caseid.py), more than one
client niche in a wave, the time zone line / "behind a few agencies" / the pilot audit more than once in a wave.
"""
from __future__ import annotations

import re

from . import caseid
from . import writing as w

# ───────────────────────── words ─────────────────────────
PPC_NAME = re.compile(r"\bgoogle ads\b|\bppc\b|\bpaid search\b|\badwords\b|\bads side\b|\bsearch ads\b|\bshopping ads\b|\bperformance max\b|"
                      r"\bpmax\b|\bad accounts?\b", re.I)
SEO_NAME = re.compile(r"\bseo\b|\bsearch engine optimi[sz]ation\b|\borganic search\b", re.I)
PPC_IDEA = re.compile(r"\bbudgets?\b|\bad spend\b|\bspend(?:ing)?\b|\bbids?\b|\bbidding\b|\bpaid clicks?\b|\bclicks? (?:are|is|get|cost)\b|"
                      r"\bexpensive clicks?\b|\bcost per click\b|\bcpc\b|\bwasted (?:spend|budget|money)\b|\bsearch terms?\b|"
                      r"\bnegative keywords?\b|\bproduct feed\b|\bshopping\b|\bquality score\b|\broas\b|\bcost per lead\b", re.I)
SEO_IDEA = re.compile(r"\brankings?\b|\brank(?:s|ed)? (?:on|in|for|higher|first)\b|\borganic\b|\bbacklinks?\b|\blink building\b|"
                      r"\bsearch console\b|\bon-page\b|\bindexing\b", re.I)
# the role phrase naming both services: allowed only when the angle is capacity on both (Part G 8)
# P10: "more Google Ads or SEO hands than your team has" (Oleh's close for Tim) names the capacity on both too
ROLE_BOTH = re.compile(r"\b(?:google ads|ppc) (?:and|or) seo\b|\bseo (?:and|or) (?:google ads|ppc)\b|\bsearch and seo\b", re.I)
HEDGED_BOTH = re.compile(r"\b(?:we|we've|we have|we've run|our team)\b[^.?!\n]{0,40}\b(?:google ads|ppc|seo) or (?:google ads|ppc|seo)\b", re.I)
# a claim about OUR work: a track record ("we've run SEO for ...", "we do Google Ads for ...") or what we see in it
CLAIM = re.compile(r"\b(?:we(?:'ve| have)?(?: been| also| already| mostly| usually| often)?|our team(?:'s| has)?|i've)\s+"
                   r"(?:run|ran|running|done|did|doing|worked|work|handled|handle|managed|manage|built|grown|grew|helped|help|delivered|"
                   r"deliver|do|see|find|spend|focus|look after|looked after)\b|\bour (?:effort|work|time)\b|\bin (?:[\w/&'-]+ ){1,3}accounts\b",
                   re.I)
# industry words in a message (cases.NICHE_TEXT with whole-word starts, plus the words a message uses for them)
_EXTRA_NICHE = {"saas / tech": r"\btech\b|\bit companies\b", "legal": r"\blaw\b|\blaw firms?\b|\blawyers?\b",
                # P9: "moving clients such as Cordmoving" is a home-services client fact (it was read as no industry at all)
                "home services": r"\bhome[- ]service|\brepair\b|\bmovers?\b|\bmoving (?:compan|client|business|and storage)|\bhousehold\b",
                "e-commerce": r"\bstores?\b",
                "real estate": r"\bdevelopers? of\b|\bresidential\b", "medical": r"\bpractices?\b(?= in medic)|\bpatients?\b"}


def _niche_rx() -> dict[str, re.Pattern]:
    from .cases import NICHE_TEXT
    out = {}
    for k, v in NICHE_TEXT.items():
        if k == "entertainment":
            v = r"entertainment|gaming|\bevents\b"       # never the "event" inside "prevent"
        out[k] = re.compile(r"\b(?:" + v + ")" + ("|" + _EXTRA_NICHE[k] if k in _EXTRA_NICHE else ""), re.I)
    return out


NICHE_RX = _niche_rx()
# words that name an industry only inside another phrase ("online store" is the wording of a case of ours, not their industry)
_NOT_INDUSTRY = re.compile(r"\b(?:google|search|ads?|seo|agency|agencies|marketing|accounts?)\b", re.I)


def niches_named(text: str) -> list[str]:
    """The client industries a text names (cases.NICHE_TAGS keys), in order of first mention. Pure."""
    hits = []
    for k, rx in NICHE_RX.items():
        m = rx.search(text or "")
        if m:
            hits.append((m.start(), k))
    return [k for _, k in sorted(hits)]


def niches_with_case(text: str, case: dict | None) -> list[str]:
    """The industries a text names; the case's own description counts as its first sector (a "law firm for IT companies" is one
    client, not two industries). Pure."""
    words = caseid.wording(case) if case else ""
    if not words or words.lower() not in (text or "").lower():
        return niches_named(text)
    secs = caseid.case_sectors(case)
    return niches_named(re.sub(re.escape(words), " ", text, flags=re.I)) + ([secs[0]] if secs else [])


def families(niches: list[str]) -> list[str]:
    out = []
    for n in niches:
        f = caseid.family(n)
        if f and f not in out:
            out.append(f)
    return out


def services_named(text: str) -> set[str]:
    """{ppc, seo} a text is about: by name or by an idea of that service; the role phrase naming both is left out."""
    t = ROLE_BOTH.sub(" ", text or "")
    out = set()
    if PPC_NAME.search(t) or PPC_IDEA.search(t):
        out.add("ppc")
    if SEO_NAME.search(t) or SEO_IDEA.search(t):
        out.add("seo")
    return out


SVC_LABEL = {"ppc": "Google Ads", "seo": "SEO"}

# ───────────────────────── P12 Part B: a hiring fact offers that role's service ─────────────────────────
# Agatha / GRAIN Group (P10 trial): message 1 used a hiring fact for a Media Buying Analyst (paid media) and offered SEO. A hiring fact
# may only lead to the service of the role: a paid media / PPC role -> Google Ads; an SEO role -> SEO; a role naming neither (social,
# content, "digital marketing manager") or the other service than the wave's -> the fact is not used.
HIRE_PPC = re.compile(r"\bppc\b|\bpaid search\b|\bgoogle ads\b|\badwords\b|\bsem\b|search engine marketing|\bpaid media\b|"
                      r"\bmedia buy(?:ing|er|ers)?\b|\bpaid (?:ads|advertising|acquisition|digital)\b|\bperformance market\w*|"
                      r"\bdigital advertising\b|\bsearch ads\b|\bad ops\b|\bpay[- ]per[- ]click\b", re.I)
HIRE_SEO = re.compile(r"\bseo\b|search engine optimi[sz]|\borganic (?:search|growth)\b", re.I)


def hiring_service(fact: str) -> set[str]:
    """{ppc} / {seo} / {ppc, seo} the role in a hiring fact is about; empty = a role we do not offer (the fact is not used)."""
    t = fact or ""
    out = set()
    if HIRE_PPC.search(t):
        out.add("ppc")
    if HIRE_SEO.search(t):
        out.add("seo")
    return out


def hiring_mismatch(text: str, fact: str) -> str | None:
    """The message carries a hiring fact but offers the other service (or one the role is not about). -> the reason, or None."""
    role = hiring_service(fact)
    named = services_named(text)
    if not role:
        return "the role they hire for is not Google Ads or SEO work, so the hiring fact cannot lead to our offer"
    other = named - role
    if other and not (named & role):
        return (f"the role they hire for is {' and '.join(SVC_LABEL[x] for x in sorted(role))} work but the message offers "
                f"{' and '.join(SVC_LABEL[x] for x in sorted(other))}")
    return None


# ───────────────────────── P12 Part E (the planning chat's scan of run 23: 48 chains, 147 messages) ─────────────────────────
# E 6 (PPC Ninja flagged two_services because its NAME has "PPC"): a company's name, theirs or a client's, is never a service word
def without_names(text: str, ctx: dict) -> str:
    """The text with the company's own name (and its short form) and every name of 2+ words from the facts that holds a service
    word ("PPC Ninja", "SEO Werks Group") blanked out, so services_named() counts services, not names. Pure."""
    comp = str(ctx.get("company") or "").strip()
    names = [comp, w.short_company(comp) if comp else ""]
    names += [x for x in (ctx.get("proper") or set()) if " " in str(x) and (PPC_NAME.search(str(x)) or SEO_NAME.search(str(x)))]
    out = text or ""
    for n in sorted({x for x in names if x and len(x) >= 3}, key=len, reverse=True):
        out = re.sub(rf"(?<![\w]){re.escape(n)}(?:'s)?(?![\w])", " ", out, flags=re.I)
    return out


# E 3 (weak facts that still passed): a service list ("your expertise spans business strategy, branding, web design, SEO and paid
# online marketing"), a generic method ("media-agnostic approach"), a generic bio ("certified LinkedIn and social media marketer with
# over 10 years"), a fact with nothing to tie ("you share AI strategies in a weekly newsletter") and an old honour (over 24 months:
# "Top 10 ... of 2022", "Most Inspiring Women Leaders of 2021")
SERVICE_SPAN = re.compile(r"\b(?:expertise|experience|services?|offerings?|skills?|capabilities|skill ?set|work)\s+(?:spans?|covers?|includes?|"
                          r"ranges? (?:from|across)|range (?:from|across))\b", re.I)
SERVICE_WORDS = re.compile(r"\b(?:branding|brand strategy|web design|web development|website design|website development|seo|ppc|google ads|"
                           r"paid (?:online )?(?:marketing|media|social|search|advertising)|social media(?: marketing)?|content (?:marketing|creation|strategy)|"
                           r"email marketing|business strategy|marketing strategy|graphic design|video production|photography|public relations|"
                           r"marketing automation|copywriting|analytics|ux|ui|app development|influencer marketing|print design)\b", re.I)
GENERIC_METHOD = re.compile(r"\b(?:media|channel|platform|vendor)[- ]agnostic\b|\b(?:data|results|insights?|performance|roi)[- ]driven "
                            r"(?:approach|strateg(?:y|ies)|marketing|agency|team|mindset)\b|\bholistic (?:approach|strateg(?:y|ies)|marketing)\b|"
                            r"\bfull[- ]funnel (?:approach|strateg(?:y|ies)|marketing)\b|\bintegrated (?:marketing )?approach\b|"
                            r"\btailored (?:approach|strateg(?:y|ies))\b|\bcustom(?:ized)? strateg(?:y|ies)\b|\bone[- ]size[- ]fits[- ]all\b", re.I)
GENERIC_BIO = re.compile(r"\bcertified\b[^.?!\n]{0,50}\b(?:marketer|specialist|professional|expert|consultant|strategist|trainer)\b|"
                         r"\b(?:over|more than|nearly|almost)\s+(?:a decade|two decades|\d+\+?\s+years?) of experience\b|\b\d+\+\s+years? of experience\b|"
                         r"\b(?:marketer|strategist|consultant|specialist) with (?:over|more than|nearly|almost) (?:a decade|\d+\+?\s+years?)\b", re.I)
NO_TIE = re.compile(r"\bnewsletters?\b|\bpodcasts?\b|\bwebinars?\b|\bblog posts?\b|\bshares? (?:\w+ ){0,3}(?:tips|strategies|insights|thoughts|ideas|advice|lessons)\b", re.I)
HONOUR = re.compile(r"\btop \d+\b|\bmost (?:inspiring|influential|innovative|promising|admired)\b|\bbest (?:of|places|agenc(?:y|ies))\b|"
                    r"\b(?:named|ranked|recogni[sz]ed|listed|selected|honou?red|nominated|featured)\b|\bwinners?\b|\bfinalists?\b|\bhonou?rees?\b|"
                    r"\b\d+ under \d+\b|\bawards?\b|\bleaders of\b", re.I)
YEAR = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
STALE_MONTHS = 24


def stale_honour(text: str, today=None) -> str | None:
    """An honour or a list whose newest year is over 24 months old ("Top 10 agencies of 2022"), else None. Pure."""
    from datetime import date as _date
    y = (today or _date.today()).year
    years = [int(x) for x in YEAR.findall(text or "")]
    m = HONOUR.search(text or "")
    if years and m and max(years) <= y - STALE_MONTHS // 12:
        return f'"{m.group(0)}", {max(years)}'
    return None


def weak_reason(text: str, today=None) -> str | None:
    """Why a fact (or a message's first sentence) cannot be tied to an agency offer, as a short quote, or None. Pure. P9's
    WEAK_FACT plus P12 Part E 3."""
    t = text or ""
    svcs = {x.lower() for x in SERVICE_WORDS.findall(t)}
    for rx in (WEAK_FACT, GENERIC_METHOD, GENERIC_BIO, NO_TIE):
        m = rx.search(t)
        if m:
            return m.group(0)
    m = SERVICE_SPAN.search(t)
    if m and len(svcs) >= 2:             # "expertise spans branding, web design ..."; "client work spans names like ..." is a client list
        return m.group(0)
    if len(svcs) >= 4:
        return "a list of services (" + ", ".join(sorted(svcs)[:4]) + ")"
    m = NOTHING_SAID.search(t) or BIO_LINE.search(t)
    if m:                                # P13 Parts B 1 / C 2
        return m.group(0)
    old = stale_honour(t, today)
    if old:
        return f"an honour over {STALE_MONTHS} months old ({old})"
    return None


# P13 Part C 2: the client fields a founder's background may be in
FIELD_BACKGROUND = re.compile(r"\b(?:pilot|aviation|flight|startups?|pr firms?|public relations|dentist|dental|doctor|physician|nurse|"
                              r"lawyer|attorney|realtor|real estate|broker|chef|restaurant|hotel|teacher|school|engineer(?:ing)? firms?|"
                              r"contractor|plumber|hvac|roofer|veterinar|pharmac|fitness|coach|accountant|cpa|mortgage|insurance|"
                              r"saas|software compan|e-?commerce|retail|fashion|beauty|winery|brewer|farm|nonprofit)\b", re.I)
# "You've been CEO of Digital Position since March 2023 and list PPC and Google Analytics among your skills" (Grant), "You lead ATAK's
# technical direction ..." (David), "Over 14 years in digital marketing, and strategies built for 175+ clients." (Frank), "Your focus
# is connecting brand strategy to real business outcomes" (Michael): a career line, whatever its field words
BIO_LINE = re.compile(r"\bskills?\b|\bbattle-ready\b|\bteam of experts\b|\b(?:CEO|president|founder) of [^.]{2,40} since\b|\bmaster's degree\b|"
                      r"\badjunct professor\b|\bteach(?:es|ing)\b|\bco-?chairs?\b|\btechnical direction\b|\bskills? center\b|"
                      r"\b\d+\+? years? (?:of|in) (?:digital )?marketing\b|\byear veteran of (?:digital )?marketing\b", re.I)


def weak_bio(h: dict) -> str | None:
    """P13 Part C 2: why a founder / team fact is only a bio, or None. A background stands only when it is in a field a client can be
    in ("a pilot who runs the agency for flight schools", "a hotel marketing veteran across dozens of hotel brands": P10 Part C 3);
    a career line, a list of skills, a mission sentence or a boast about the team ties to nothing. h = chains._hd(hook). Pure."""
    if h.get("kind") not in ("founder_background", "team_size"):
        return None
    t = str(h.get("fact") or "").replace("’", "'")
    m = BIO_LINE.search(t)
    if m:
        return f'a bio line ("{m.group(0)}")'
    if h.get("kind") == "founder_background" and not (niches_named(t) or FIELD_BACKGROUND.search(t)):
        return "a founder's bio that names no field their clients are in"
    return None


def hook_text(h: dict) -> str:
    """The fact with the client names it states masked (P13 Part D 2): what the word checks read."""
    from . import named
    return named.mask(str(h.get("fact") or ""), named.client_names([h]))


# P13 Part B 1: "They publish case studies on their site." says nothing about any client
NOTHING_SAID = re.compile(r"\bpublish(?:es)? (?:client )?case studies on (?:their|its|your) (?:own )?(?:site|website)\b", re.I)

# E 4: non-sequitur bridges
NON_SEQUITUR = re.compile(r"\byou know\b[^.?!\n]{0,80}\b(?:so|which is why|that's why|and)\s+we\b|\bfrom the inside\b|"
                          r"\bmore (?:work|clients|accounts|projects|demand) (?:tends? to|usually|often|will|is (?:likely to |about to )?|may|might|"
                          r"could|should)\s*(?:follow|come|be coming|be on (?:its|the) way|arrive|grow|land)\b|"
                          r"\b(?:that|which|this|it) (?:usually|often|tends? to|typically|probably|will|may|might) (?:means?|brings?|bring|leads? to|lead to) "
                          r"more (?:work|clients|accounts|projects|demand)\b|\bbusier (?:months|weeks|season|times|year|quarter) ahead\b|"
                          r"\bworkload (?:will|is going to|tends to|may|might|is about to|is likely to) (?:grow|increase|rise|climb|go up)\b|"
                          r"\bmore work (?:is )?on (?:its|the) way\b", re.I)
# E 7: an ask is an offer, never a command ("Start with a free pilot audit on one of your accounts.")
COMMAND_ASK = re.compile(r"^\s*(?:(?:so|and|just|then|please)\s+)?(?:send|hand|pick|choose|start|book|try|give|forward|tell|share|let's)\b", re.I)
# E 2: what ties their fact to our case in Email 2 ("Clients like First Foundation are where we've done this:")
CASE_TIE = re.compile(r"\b(?:clients?|accounts?|businesses|brands|firms|practices|companies|work|projects?) like\b|\blike (?:that|this|those|these|"
                      r"them|yours|your)\b|\bsimilar\b|\bsame (?:kind|type|space|field|niche|industry|sort)\b|\bclose to\b|\bnot far from\b|"
                      r"\bwhere we've\b|\bthe kind of\b|\bwe've done this\b|\bwe've (?:also )?(?:done|run|seen) (?:the same|this|that)\b|"
                      r"\bin (?:that|this|the same) (?:space|field|niche|industry|line)\b|\bthat's (?:the|our) (?:kind|sort)\b", re.I)
# ───────────────────────── Part E 6 / G 3 / G 4 / G 5: facts that are never an opener ─────────────────────────
GAP_ASSERT = re.compile(r"\b(?:you|they|your (?:team|agency|site|services?)|[A-Z][\w&'-]+)\s+(?:don't|do not|doesn't|does not|isn't|is not|aren't|"
                        r"are not|never)\s+(?:offer|offering|do|doing|sell|selling|provide|run|running|cover|list|have|handle)\b[^.?!\n]{0,30}"
                        r"\b(?:seo|google ads|ppc|paid search|search)\b|\b(?:since|as|because) you (?:don't|do not)\b|"
                        r"\bbut not (?:seo|search|paid search|google ads|ppc)\b|\bno (?:seo|paid search|google ads|ppc)\b(?! (?:team|work|accounts?))|"
                        r"\b(?:seo|google ads|ppc|paid search|search) (?:is|are) (?:missing|absent|not (?:there|on (?:the|your) list))\b|"
                        r"\bmissing (?:seo|search|google ads|ppc|paid search)\b|\bwithout (?:seo|search|google ads|ppc|paid search)\b", re.I)
PUSH = re.compile(r"\b(?:add|start offering|bring in|launch|you(?:'d| would)? need|you should (?:add|offer))\s+(?:seo|google ads|ppc|paid search)\b|"
                  r"\bso you can offer (?:search|seo|google ads|ppc|paid search)\b", re.I)
ECHO_OPENER = re.compile(r"\byour (?:services?|service list|service page|site|website|menu|industr(?:y|ies) page)\b[^.?!\n]{0,40}"
                         r"\b(?:cover|covers|include|includes|list|lists|leans?|already)\b|\byour service list\b|\bgets a single line\b|"
                         r"\b(?:your|the) (?:services|industries) (?:page|menu)\b", re.I)
ABSENCE = re.compile(r"\bno (?:google )?ads? (?:turned up|running|showed?|found|at all)|\bzero\b|\b(?:isn't|is not|aren't|are not|not) running (?:any|google)\b|"
                     r"\blists? no\b|\bno (?:google )?partner badge\b|\b(?:doesn't|does not|don't|do not) (?:run|list|show) (?:any|a |google)|"
                     r"\bnone (?:turned up|showed|running)\b|\bwithout (?:a|any) (?:google|partner|ads?)\b", re.I)
PERSONAL = re.compile(r"\bcitizen(?:ship)?\b|\bimmigra|\bborn (?:in|and raised)\b|\bgrew up\b|\braised in\b|\bmoved (?:to|from) (?:the )?[A-Z]|"
                      r"\b(?:his|her|their|your) (?:wife|husband|kids|children|family|son|daughter|mom|dad|mother|father|health)\b|"
                      r"\byears old\b|\bdiagnos|\bcancer\b|\bpregnan|\bnative of\b|\bvirtual assistant\b|\bwhere (?:you|they) (?:grew up|are from)\b|"
                      r"\b(?:religio|faith\b|church\b)", re.I)
# the paths of a hook that is a CLIENT fact of theirs (Part F 2, G 7): their logos, case studies, reviews or testimonials
CLIENT_PATHS = ("website.client_logos", "website.case_studies", "website.testimonials", "website.reviews", "reviews")
# the paths of an ECHO fact (Part G 3): their own service list, niche menu or tagline read back to them
ECHO_PATHS = ("website.services", "website.industries", "website.niches", "website.title", "website.meta_description", "website.h1",
              "website.marketing_terms", "linkedhelper.company.description")
YOUR_CLIENTS = re.compile(r"\byour\b(?:\s+[\w/&'-]+){0,4}?\s+clients\b(?:\s+(?:in|from)\s+[\w/&'-]+(?:\s+[\w/&'-]+){0,2})?|"
                          r"\byou (?:work with|serve)\s+(?:a lot of\s+|many\s+|several\s+|mostly\s+)?[\w/&'-]+(?:\s+[\w/&'-]+){0,2}", re.I)
UKRAINE = re.compile(r"\bukrain\w*|\bkyiv\b|\bkiev\b|\bkharkiv\b|\blviv\b|\bodes+a\b|\bdnipro\b", re.I)
TOO_ALSO = re.compile(r"\btoo\b|\balso\b|\bas well\b(?!\s+as\b)", re.I)
# Part B 4: a sentence that announces or describes a case (the second one is the hit)
CASE_ANNOUNCE = re.compile(r"\bhere(?:'s| is) (?:another|a similar|one more|one|a)\b[^.?!\n]{0,30}\b(?:case|project|one of ours|example)\b|"
                           r"\banother one of ours\b|\b(?:one more|another|a similar) (?:project|case|piece of (?:our )?work)\b|"
                           r"\bproject of ours\b|\bcase of ours\b|\bone of our (?:projects|cases)\b|^\s*it was\b|\bthat (?:project|case)\b|"
                           r"\bthis (?:project|case)\b", re.I)
SUBJECT_FROM_US = re.compile(r"\bfrom us\b", re.I)

# ───────────────────────── P9 (Oleh + the planning chat, 16 Dec: the first real P8 rewrites) ─────────────────────────
# B 1: a WEAK fact (their own ads count, a partner badge, a review rating, their Google profile category, a skills list) cannot be
# tied to the offer for an agency ("Alpha Efficiency runs its own Google ads, 65 of them", then an offer to run Google Ads for
# them): it never carries or opens an agency message. The direct line keeps them: there they ARE the observation.
WEAK_KINDS = {"runs_ads", "partner_badge", "reviews"}
WEAK_FACT = re.compile(r"\b(?:running|runs?|ran)\b[^.?!\n]{0,25}\bads?\b[^.?!\n]{0,20}\b(?:themselves|yourselves|itself|of (?:their|your|its) own)\b|"
                       r"\b(?:their|your|its) own (?:google )?ads\b|\b\d[\d,]* ads\b|\bads? transparency\b|\bpartner badges?\b|"
                       r"\bgoogle partner\b|\b(?:hubspot|meta|microsoft|bing|shopify|semrush|salesforce)(?: \w+)? partner\b(?! status)|"
                       r"\b\d(?:\.\d)? (?:rating|stars?)\b|\b(?:a|its|their|your) (?:\d(?:\.\d)? )?rating\b|\b\d[\d,]* (?:google )?reviews\b|"
                       r"\bgoogle business profile\b|\blisted as an? \w+|\blisted skills\b|\bskills include\b|\b(?:their|his|her|its) own skills\b|"
                       # P10 Part D 3 (Jason): press / publication logos on THEIR site are their clients' coverage, not a need for search
                       # capacity; an "Inc 5000" logo the same (Mark: "so more client work may be on its way" was a guess)
                       r"\b(?:publication|press|media|news) logos?\b|\blogos? of (?:publications|press|media outlets)\b|\bas (?:seen|featured) (?:in|on)\b|"
                       r"\bfeatured in (?:fortune|forbes|techcrunch|inc|entrepreneur|the )|\binc\.? ?5000\b|"
                       # P10 Part H 3 (Hayley): a generic leadership bio says nothing specific and ties to no need
                       r"\b(?:guides?|leads?|drives?|oversees?|shapes?) (?:the )?(?:agency's|company's|team's|firm's)? ?(?:overall )?(?:vision|strategy|direction|growth)\b|"
                       r"\bvision, team and partnerships\b|\bbuilt (?:the )?processes\b|\bhelp(?:s)? the team do its best work\b|"
                       r"\b(?:worked|spent|has|have|with) (?:for )?(?:more than |over |nearly |almost )?(?:a|one|two|three|\d+\+?) (?:decades?|years?)(?: of experience)? "
                       r"(?:across|in) (?:paid media|digital marketing|marketing|digital|the industry|advertising)\b(?! for)", re.I)
# B 2: the offer stated (behind the scenes / white-label, or "under your name"): once per wave; later messages refer to it in other
# words ("that offer", "the overflow idea"). The real P8 chains said it in every message: ATAK's Email 1 "...the behind-the-scenes
# Google Ads and SEO team for your real estate clients, under your name" and Email 3 "...for your real estate clients, under your name".
FULL_OFFER = re.compile(r"\bbehind[- ]the[- ]scenes\b|\bwhite[- ]label(?:ed)?\b|\bunder (?:your|their|the agency's) (?:own )?(?:name|brand)\b", re.I)
# B 3: a stutter = two sentences in a row with the same subject, the same verb and the same service
_AUX = {"have", "has", "'ve", "'re", "are", "also", "already", "often", "usually", "mostly", "just", "really", "still", "been", "even"}
_LEMMA = {"ran": "run", "running": "run", "runs": "run", "did": "do", "done": "do", "doing": "do", "does": "do", "could": "can",
          "'d": "would", "took": "take", "taken": "take", "takes": "take", "taking": "take", "handled": "handle", "handles": "handle",
          "managed": "manage", "manages": "manage", "worked": "work", "works": "work", "helped": "help", "helps": "help", "built": "build",
          "grew": "grow", "grown": "grow", "had": "have", "carried": "carry", "carries": "carry", "covered": "cover", "covers": "cover"}
_SUBJECT = {"we": "we", "we've": "we", "we're": "we", "we'd": "we", "we'll": "we", "i": "i", "i've": "i", "i'm": "i", "i'd": "i", "i'll": "i"}
# B 4: a call to action = a question, or an ask for something ("Send us one account ...", "start with a free pilot audit")
CTA_ASK = re.compile(r"^\s*(?:(?:so|and|or|just|then)\s+)?(?:send|hand|pick|tell|reply|share|point|forward|give us|drop me|let me know|"
                     r"book|grab)\b|\bwe'll scope it\b|\bstart with (?:a |one )?(?:free )?(?:pilot|audit|account|trial)\b|"
                     # P12 Part E 7: the asks are offers now ("happy to scope one account ...", "we could start small ...")
                     r"\b(?:happy|glad) to (?:scope|start|look|take|put together|show|audit|review|begin|walk)\b|"
                     r"\bwe(?:'d| would) (?:gladly|be glad to|be happy to) (?:scope|start|look|take|put together|show|audit|review|begin)\b|"
                     r"^\s*we could start\b|\bwe can (?:begin|start) with\b", re.I)
APPROACH_PARAS = 5
# B 5: the case sentence: a subject, a whole number, "about Nx" above 300%
CASE_DECIMALS = re.compile(r"\b\d+[.,]\d+\s*%")
PCT = re.compile(r"\b(\d[\d,.]*)\s*%")
# B 9: on LinkedIn the case address stands on its own last line
URL_ANY = re.compile(r"https?://\S+", re.I)


def is_client_fact(h: dict) -> bool:
    paths = h.get("paths") or []
    return any(p.startswith(CLIENT_PATHS) or "review" in p or "testimonial" in p for p in paths) or h.get("kind") == "case_study"


def is_echo_fact(h: dict) -> bool:
    """A fact that is only their own service list / niche menu / tagline (Part G 3)."""
    kind = h.get("kind") or ""
    paths = [p for p in h.get("paths") or [] if p]
    if kind in ("services", "service_gap"):
        return True
    return kind == "clients_niche" and bool(paths) and all(p in ECHO_PATHS or p == "website.geo_phrases" for p in paths)


def is_absence_fact(text: str) -> bool:
    return bool(ABSENCE.search(text or ""))


def is_personal_fact(text: str) -> bool:
    return bool(PERSONAL.search(text or ""))


# P10 Part D 1 (Jason, The Profound Agency): its "client logos" were PRESS logos (Tech Advisor, Tech Crunch, Fortune, GQ,
# VentureBeat), and "tech" in two of them made "your SaaS clients"; their_clients did not fire because SaaS counted as a client niche
PRESS_NAMES = re.compile(r"^\s*(?:the )?(?:fortune|forbes|gq|venture ?beat|tech ?crunch|tech advisor|techradar|wired|the verge|mashable|"
                         r"fast company|inc\.?(?: 5000| magazine)?|entrepreneur|business insider|insider|bloomberg|reuters|cnbc|cnn|bbc|"
                         r"huff(?:ington )?post|usa today|new york times|nyt|wall street journal|wsj|washington post|the guardian|guardian|"
                         r"times|the times|miami herald|yahoo(?: finance| news)?|marketwatch|adweek|ad ?age|search engine (?:journal|land)|"
                         r"engadget|zdnet|cnet|the next web|tnw|axios|politico|vice|buzzfeed|time|newsweek|forbes advisor|abc|nbc|cbs|fox(?: news)?|"
                         r"npr|the atlantic|vogue|elle|cosmopolitan|men's health|women's health)\s*$|"
                         r"\b(?:news|times|post|herald|journal|magazine|tribune|gazette|daily|weekly|digest|chronicle|courier)\s*$", re.I)
PRESS_FACT = re.compile(r"\b(?:publication|press|media|news) logos?\b|\bas (?:seen|featured) (?:in|on)\b|\bfeatured in\b", re.I)


def is_press_name(name: str) -> bool:
    return bool(PRESS_NAMES.search(name or ""))


def client_niches(hooks: dict[int, dict], scan: dict | None = None) -> list[str]:
    """Part E 5 / G 7: the client niches a text of ours may name ("your dental clients"), most shown first. A menu page, a niche word
    count or their own description is never one, except P13's "the only ones we serve".
    P9 Part B 7: one raw title on their work page is not a client niche (ATAK's "Property Management"). P13 Part C 1 (Oleh, 22 Dec):
    one STATED client is not one either (Steve: "your financial services clients" from one credit union among furniture makers;
    Grant, Brian): two or more of their clients are in it, or they say they serve nobody else (named.stated_niches)."""
    from . import named
    return named.stated_niches(list(hooks.values()), scan)


# ───────────────────────── Part G 6: a vendor TO agencies is a competitor, not a prospect ─────────────────────────
WL_OFFER = re.compile(r"white[- ]label\b|\bwholesale (?:seo|ppc|marketing|link)|\bprivate[- ]label (?:seo|ppc)|\breseller (?:program|seo|ppc)|"
                      r"\bfor (?:other )?agencies\b", re.I)
# "Trusted by 500+ agencies": marketing agencies only (never "300+ government agencies"); it may sit anywhere in the scan's texts
WL_COUNT = re.compile(r"\b(?:trusted by|serving|partner(?:ed)? (?:to|with)|work(?:ing)? with) (?:over )?\d[\d,]*\+? "
                      r"(?:(?:digital|marketing|partner|seo|advertising|creative|ppc|web) ){0,2}agencies\b", re.I)


def white_label_vendor(scan: dict | None, description: str | None = None) -> str | None:
    """The evidence when the agency's MAIN offer is white-label / wholesale work for other agencies (Selfcraft: "White Label
    Link Building", "trusted by 500+ agencies"), else None: its title or headline says so, most of its listed services are
    white-label, or it counts the AGENCIES it works for anywhere on the pages read or in its description. One "white label" among
    an agency's services is no such sign: many prospects offer it on the side. Pure."""
    scan = scan or {}
    head = " | ".join(str(scan.get(k) or "") for k in ("title", "meta_description", "h1"))
    m = WL_OFFER.search(head)
    if m and re.search(r"white[- ]label|wholesale|private[- ]label|reseller|agencies", m.group(0), re.I):
        return f'its site headline says "{m.group(0).strip()}"'
    svcs = [str(x) for x in scan.get("services") or []]
    wl = [x for x in svcs if re.search(r"white[- ]label|wholesale|private[- ]label|reseller", x, re.I)]
    if svcs and len(wl) * 2 >= len(svcs) and wl:
        return f"{len(wl)} of its {len(svcs)} listed services are white-label ({wl[0]})"
    texts = [x for v in scan.values() for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]
    for where, hay in (("site", texts), ("description", [str(description or "")])):
        m = next((y for y in (WL_COUNT.search(x) for x in hay) if y), None)
        if m:
            return f'its {where} says "{m.group(0)}"'
    return None


# ───────────────────────── one message ─────────────────────────

def _f(rule: str, text: str) -> dict:
    return {"rule": rule, "text": text}


def _sents(text: str) -> list[str]:
    out = []
    for para in re.split(r"\n\s*\n", text or ""):
        out += [x for x in w.split_sentences(para.replace("\n", " ")) if x.strip()]
    return out


def _content(t: dict, sender: str) -> str:
    """The message without greeting and sign-off."""
    body = str(t.get("body") or "")
    if t.get("channel") == "email":
        return "\n\n".join(w.split_email(body, sender))
    return "\n\n".join(w._li_paras(body))


def phrase_hits(text: str) -> list[dict]:
    """The P8 phrase lists (writing.py), case-insensitively; every hit named."""
    low = str(text or "").replace("’", "'").lower()
    flags = []
    for x in w.SELF_NARRATION:
        if re.search(rf"(?<![a-z]){re.escape(x)}(?![a-z])", low):
            flags.append(_f("self_narration", f'narrates our own motive ("{x}"): introduce the work plainly, one fact and the link'))
            break
    m = w.SELF_MADE.search(text or "")
    if m and not flags:
        flags.append(_f("self_narration", f'their clients or work "made" us do something ("{m.group(0)}")'))
    for x in w.VAGUE_FILLERS:
        if re.search(rf"(?<![a-z]){re.escape(x)}(?![a-z])", low):
            flags.append(_f("filler", f'a vague filler ("{x}"): one concrete fact instead'))
            break
    for x in w.HEDGED_RELEVANCE:
        if x in low:
            flags.append(_f("hedged", f'a hedged relevance line ("{x}")'))
            break
    m = w.METRO_COUNTING.search(text or "")
    if m:
        flags.append(_f("counting", f'Metro\'s own counting in the copy ("{m.group(0)}"): say whom they work with plainly'))
    for x in w.L3_GIMMICKS:
        if x in low:
            flags.append(_f("gimmick", f'a gimmick or filler ("{x}"): one plain line of offer and an easy reply'))
            break
    for x in w.INTRO_CHEESY:
        if x in low:
            flags.append(_f("cheesy", f'a cheesy or date-bound line ("{x}")'))
            break
    return flags


# ───────────────────────── P9 helpers (pure) ─────────────────────────

def is_weak_fact(h: dict) -> bool:
    """P9 B 1: a fact that cannot be tied to an agency offer (their own ads, a badge, a rating, a profile category, skills)."""
    return (h.get("kind") or "") in WEAK_KINDS or bool(weak_reason(hook_text(h)) or weak_bio(h))


def _norm_words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9'-]*", str(s or "").replace("’", "'").lower())


def subject_verb(sentence: str) -> tuple[str, str] | None:
    """("we", "run") for "We've run Google Ads for ...", ("we", "can") for "We can take on ..."; None when it opens on no "we" / "I"."""
    ws = _norm_words(sentence)
    if not ws:
        return None
    if ws[0] in ("so", "and", "but", "also", "then") and len(ws) > 1:
        ws = ws[1:]
    subj = _SUBJECT.get(ws[0])
    if ws[:2] == ["our", "team"]:
        subj, ws = "we", ws[1:]
    if not subj:
        return None
    rest = ws[1:]
    if ws[0].endswith("'d"):
        return subj, "would"
    for x in rest:
        if x in _AUX:
            continue
        return subj, _LEMMA.get(x, x)
    return None


def stutter(sents: list[str]) -> tuple[str, str] | None:
    """P9 B 3: two sentences in a row saying the same thing: the same subject, verb and service. -> the pair, or None."""
    for a, b in zip(sents, sents[1:]):
        sa, sb = subject_verb(a), subject_verb(b)
        if sa and sa == sb and services_named(a) & services_named(b):
            return a, b
    return None


def is_cta(sentence: str) -> bool:
    """P9 B 4: a call to action: a question, or an ask ("Send us one account ...", "start with a free pilot audit")."""
    s = str(sentence or "").strip()
    return s.rstrip(" \"”’')").endswith("?") or bool(CTA_ASK.search(s))


def case_number_issue(sentence: str) -> str | None:
    """P9 B 5: the case result written as a person would: no two decimals, nothing over 300% as a percentage."""
    m = CASE_DECIMALS.search(sentence or "")
    if m:
        return f'"{m.group(0)}" has decimals: a whole number ("conversions grew 85%")'
    for m in PCT.finditer(sentence or ""):
        try:
            n = float(m.group(1).replace(",", "."))
        except ValueError:
            continue
        if n > 300:
            return f'"{m.group(0)}" reads as hype: above 300% write "about {round(1 + n / 100)}x"'
    return None


def same_sentence(a: str, b: str) -> bool:
    """P9 B 2: the same sentence, or nearly (6+ words, 80% of the words shared)."""
    wa, wb = _norm_words(a), _norm_words(b)
    if len(wa) < 6 or len(wb) < 6:
        return False
    sa, sb = set(wa), set(wb)
    return len(sa & sb) / len(sa | sb) >= 0.8


def check_message(t: dict, ctx: dict) -> list[dict]:
    """Flags for one message. t = {step, job, channel, subject, body (the model's text, no case line), hook_ids, case (dict or
    None), wave, segment}. ctx (chains.claims_context) = {backed, client_niches, hooks, niche, service, sells_both, gap,
    company, proper, sender}."""
    from . import named
    sender = ctx.get("sender") or "Artem"
    job = t.get("job")
    seg = t.get("segment") or ctx.get("segment") or "agency"
    body = str(t.get("body") or "")
    subject = str(t.get("subject") or "")
    real = _content(t, sender)                     # as written: the checks that need the names themselves
    # P13 Part D 2: company and client names are masked before every other check ("PPC Ninja" is no service, "Tate's Bake Shop" no shop)
    names = list(ctx.get("names") or []) + named.name_forms(str(ctx.get("company") or ""))
    text = named.mask(real, names)
    flags = phrase_hits(named.mask(subject, names) + "\n" + text)
    if job == "intro":
        if not re.match(r"^\s*Hi\b", body):
            flags.append(_f("greeting", 'the LinkedIn intro opens with "Hi <first name>,"'))
        comp = str(ctx.get("company") or "").strip()
        if comp and len(re.findall(re.escape(comp), body, re.I)) > 1:
            flags.append(_f("intro_company", "the intro names the company twice"))
        flags += sender_flags(text)
        return flags
    if job == "pointer":
        return flags
    sents = _sents(text)
    hooks = ctx.get("hooks") or {}
    fact_hooks = [hooks[i] for i in t.get("hook_ids") or [] if i in hooks]
    case = t.get("case")
    # ── Part G 1: the fixed niche tip lines (agency line) and the delivery details
    if seg == "agency":
        m = w.TEMPLATE_LINES.search(text)
        if m:
            flags.append(_f("template", f'a fixed niche tip line every chain had ("{m.group(0)}"): agencies know their niche'))
    kinds = [k for k, rx in w.DELIVERY_DETAILS.items() if rx.search(text)]
    if len(kinds) > 1:
        flags.append(_f("delivery_many", f"{len(kinds)} delivery details in one message ({', '.join(k.replace('_', ' ') for k in kinds)}): one at most"))
    # ── Part G 3 / G 4 / G 5: the opening fact
    first = sents[0] if sents else ""
    for h in fact_hooks:
        if is_echo_fact(h) and job in ("hook", "li_hook", "approach", "li_close"):
            flags.append(_f("echo", "the message's fact is their own service list or niche menu read back to them: a fact must be "
                                    "specific (a named client, a published result, a launch, a hire, a post)"))
            break
    if not any(x["rule"] == "echo" for x in flags) and ECHO_OPENER.search(first):
        flags.append(_f("echo", f'opens on their own service list or menu ("{ECHO_OPENER.search(first).group(0)}")'))
    if ABSENCE.search(first) or any(is_absence_fact(h.get("fact") or "") for h in fact_hooks):
        flags.append(_f("absence", "opens on something they do NOT have or do: a missing thing may drive the angle, never be stated"))
    m = PERSONAL.search(text)
    if m or any(is_personal_fact(hook_text(h)) for h in fact_hooks):
        flags.append(_f("personal", f'a personal life fact ("{m.group(0) if m else "in the fact it carries"}"): work facts only'))
    # ── Part E 6: a gap asserted, a service pushed on an agency that sells both
    for snt in sents:
        m = GAP_ASSERT.search(snt)
        if m:
            flags.append(_f("gap_assert", f'asserts a service they do not sell ("{m.group(0)}"): offer and ask, never assert'))
            break
    if seg == "agency" and ctx.get("sells_both"):
        m = PUSH.search(text)
        if m:
            flags.append(_f("push", f'pushes a service they already sell ("{m.group(0)}"): the angle is extra capacity'))
    # ── services: one per message (E 6), "Google Ads and SEO" only for capacity on both (G 8), no hedged "or" claim (G 11)
    # P13 Part A 1: the sentence of a page of both services ("We ran SEO and Google Ads for ...; organic traffic grew 92%") is about our
    # project, not a second service of the message: it is left out of the service count (its own check is case_claim below)
    words0 = caseid.wording(case).lower() if case else ""
    own_case = [x for x in sents if words0 and words0 in x.lower()] if case and caseid.is_combined(case) else []
    svc_text = " ".join(x for x in sents if x not in own_case)
    svcs_said = services_named(without_names(svc_text, ctx))          # P12 Part E 6: a name is not a service word
    if seg == "agency" and len(svcs_said) > 1:
        flags.append(_f("two_services", "two services in one message (Google Ads and SEO ideas): the fact, the offer and the case "
                                        "are all Google Ads or all SEO"))
    if seg == "agency" and ROLE_BOTH.search(svc_text) and ctx.get("service") in ("ppc", "seo") and not (
            job in LAST_JOBS and case and caseid.is_combined(case)):
        flags.append(_f("role_both", f'says "{ROLE_BOTH.search(svc_text).group(0)}" but the angle is {SVC_LABEL[ctx["service"]]} only'))
    m = HEDGED_BOTH.search(text)
    if m:
        flags.append(_f("hedged_claim", f'a hedged claim ("{m.group(0)}"): name the one service a stored case backs'))
    # ── Part D 1 / D 2 / E 2: claims, services and industries sentence by sentence
    backed = ctx.get("backed") or set()
    current_svc, seen_niches = None, []
    for snt in sents:
        sn = ROLE_BOTH.sub(" ", snt)
        if snt in own_case:                       # P13: a page of both services, checked by case_claim
            continue
        said = ({"ppc"} if PPC_NAME.search(sn) else set()) | ({"seo"} if SEO_NAME.search(sn) else set())
        if len(said) == 1:
            current_svc = next(iter(said))
        elif len(said) > 1:
            current_svc = None
        ideas = ({"ppc"} if PPC_IDEA.search(sn) else set()) | ({"seo"} if SEO_IDEA.search(sn) else set())
        # D 2: a Google Ads idea in an SEO sentence (named here, or the service the message is on), and the other way round
        if current_svc == "seo" and "ppc" in ideas and "ppc" not in said:
            flags.append(_f("service_mix", f'a Google Ads idea in an SEO sentence ("{PPC_IDEA.search(sn).group(0)}")'))
        elif current_svc == "ppc" and "seo" in ideas and "seo" not in said:
            flags.append(_f("service_mix", f'an SEO idea in a Google Ads sentence ("{SEO_IDEA.search(sn).group(0)}")'))
        here_all = niches_with_case(snt, case)
        # E 2: "too" / "also" about an industry nobody mentioned before
        if TOO_ALSO.search(snt) and job not in LAST_JOBS and not named.is_bridge(snt):     # P10: the close's "we also ran ..." is about the wave's earlier work
            new = [n for n in here_all if caseid.family(n) not in {caseid.family(x) for x in seen_niches}]
            if new:
                flags.append(_f("dangling_too", f'"{TOO_ALSO.search(snt).group(0)}" about {caseid.NICHE_WORDS.get(new[0], new[0])} '
                                                f'with no earlier mention of it'))
        # D 1: a track record for a sector needs a stored case of that sector AND that service
        if CLAIM.search(snt) and not named.is_bridge(snt):      # P13: the bridge has its own check (no_shared_trait)
            by_fam: dict = {}
            for n in here_all:                     # "dental clinics" is one sector (dental), not dental and medical
                by_fam.setdefault(caseid.family(n), n)
            secs = list(by_fam.values()) or ([seen_niches[-1]] if seen_niches and re.search(r"\b(?:accounts?|firms?|clients?|businesses|practices|those)\b", snt, re.I) else [])
            svcs = said or ideas or ({current_svc} if current_svc else set())
            for sec in secs:
                if ctx.get("said_kind") == "hotels" and caseid.family(sec) == caseid.family("restaurants / hospitality"):
                    sec = "hotels"                 # P13: a hotel agency reads "that field" as hotels
                if sec not in caseid.FAMILY and sec not in caseid.NICHE_WORDS:
                    continue
                if svcs:
                    for svc in sorted(svcs):
                        if not caseid.is_backed(backed, sec, svc):
                            flags.append(_f("unbacked", f'"{snt.strip()[:90]}": no stored case for {sec} + {SVC_LABEL[svc]}'))
                elif not (caseid.is_backed(backed, sec, "ppc") or caseid.is_backed(backed, sec, "seo")):
                    flags.append(_f("unbacked", f'"{snt.strip()[:90]}": no stored case for {sec}'))
        for n in here_all:
            if n not in seen_niches:
                seen_niches.append(n)
    fams = families(seen_niches)
    if len(fams) > 1:
        flags.append(_f("two_industries", f"opens on {fams[0]}, then talks about {fams[1]}: one client industry per message"))
    elif fams and ctx.get("niche") and caseid.family(ctx["niche"]) not in fams and seg == "agency":
        flags.append(_f("off_niche", f"talks about {fams[0]}, but the wave is about their {ctx['niche']} clients"))
    # ── Part F 2: "your <industry> clients" needs a client fact of theirs in that industry
    cn = {caseid.family(x) for x in ctx.get("client_niches") or []}
    for m in YOUR_CLIENTS.finditer(text):
        phrase = m.group(0)
        # P13 (the full rewrite, Chris: "You work with industrial and B2B clients like Vulcan Materials"): the sentence that names such a
        # client IS the client fact ("your manufacturing clients" alone still needs 2+ of them: Part C 1)
        beside = {caseid.family(c["niche"]) for snt in _sents(real) if phrase in snt.replace("\u2019", "'") for h in fact_hooks for c in named.clients_in(h)
                  if c["niche"] and named.mentions(snt, c["name"])}
        for n in niches_named(phrase):
            if caseid.family(n) not in cn | beside:
                flags.append(_f("their_clients", f'"{phrase.strip()}": no client fact of theirs in {n} (logos, case studies, reviews); '
                                                 "a menu page is not one"))
                break
    # ── Part G 13: no place in Ukraine in the copy
    m = UKRAINE.search(subject + "\n" + text)
    if m:
        flags.append(_f("ukraine", f'names a place in Ukraine ("{m.group(0)}"): a case is named without its place'))
    # ── the case it carries
    if case:
        if case.get("excluded"):
            flags.append(_f("excluded_case", f'links an excluded case ("{case.get("title")}"' + (f': {case["excluded_reason"]}' if case.get("excluded_reason") else "") + ")"))
        words = caseid.wording(case)
        if case.get("description") and words.lower() not in text.lower():
            flags.append(_f("case_wording", f'the case is not named in its English description ("{words}"): one sentence with '
                                            "those words (the link goes on them)"))
        n_ann = 0
        for snt in sents:
            if (words and words.lower() in snt.lower()) or CASE_ANNOUNCE.search(snt):
                n_ann += 1
        if n_ann > 1:
            flags.append(_f("case_twice_msg", "the case is named or announced in two sentences: ONE sentence names the work with the "
                                              "link on its words, plus one stored fact"))
        svc = (next(iter(svcs_said)) if len(svcs_said) == 1 else None) or ctx.get("service")
        svc = svc if svc in ("ppc", "seo") else None
        if seg == "agency" and job in ("hook", "li_hook", "approach"):
            if not t.get("case_by_hand"):
                flags += trait_flags(t, ctx, real, case, fact_hooks, svc)
        else:
            fact_niches = [n for h in fact_hooks for n in niches_named(h.get("fact") or "")]
            msg_niche = (fact_niches[0] if fact_niches else None) or ctx.get("niche") or (seen_niches[0] if seen_niches else None)
            ok, why = caseid.fits(case, msg_niche, svc)
            if not ok and why != "excluded":
                flags.append(_f("case_fit", f'the case "{words}" does not fit this message: {why}'))
        # P13 Part A 1: the service and the number the sentence gives the case are the ones its page ties together
        for snt in sents:
            if words and words.lower() in snt.lower():
                why = caseid.sentence_issue(case, snt)
                if why:
                    flags.append(_f("case_claim", f'the case sentence is not what its page says: {why}'))
                break
        if t.get("channel") == "linkedin" and not case.get("english_url", True):
            flags.append(_f("case_url", "LinkedIn shows the raw link and this case's address is a transliteration: an English "
                                        "address, or no link on LinkedIn"))
    # ── P9 (16 Dec): what the first real P8 rewrites showed
    flags += p9_message_flags(t, ctx, text, sents, fact_hooks, seg)
    # ── P10 (18 Dec): Oleh's review of the rewritten chains
    flags += p10_message_flags(t, ctx, text, sents, fact_hooks, seg)
    # ── Part G 12: subjects
    if subject and t.get("channel") == "email":
        if SUBJECT_FROM_US.search(subject):
            flags.append(_f("subject", f'the subject says "{SUBJECT_FROM_US.search(subject).group(0)}" (reads as "from the US")'))
        comp = str(ctx.get("company") or "")
        # P10 Part B 4: a name of several words ("Skyway Flight", the company's own name) is kept whole; any other capitalised
        # word after the first must be a name of one word ("Flight school clients" is not)
        phrases = [x for x in list(w.PROPER) + list(ctx.get("proper") or set()) + [comp, w.short_company(comp)] if x and " " in x]
        subj = subject
        for ph in sorted(phrases, key=len, reverse=True):
            subj = re.sub(rf"(?<![\w]){re.escape(ph)}(?![\w])", lambda m: ("X" if not m.start() else "x") + "x" * (len(m.group(0)) - 1), subj, flags=re.I)
        props = {x.lower() for x in list(w.PROPER) + list(ctx.get("proper") or set()) if x and " " not in x}
        props |= {x.lower() for x in re.findall(r"[\w&'-]+", comp) if x not in w.COMMON_CAPS}
        for i, word in enumerate(subj.split()):
            core = re.sub(r"^[^\w]+|[^\w]+$", "", word)
            core = re.sub(r"'s$", "", core)
            if i and core[:1].isupper() and not core.isupper() and core.lower() not in props and not re.search(r"\d", core):
                flags.append(_f("subject_case", f'the subject is not in sentence case ("{core}")'))
                break
        for cw in re.findall(r"[A-Za-z][\w&-]{2,}", comp):
            m = re.search(rf"(?<![\w]){re.escape(cw)}(?![\w])", subject, re.I)
            if m and m.group(0) != cw and not (m.start() == 0 and m.group(0)[0].isupper() and m.group(0)[1:] == cw[1:]):
                flags.append(_f("subject_brand", f'the brand is written "{m.group(0)}" in the subject; they write it "{cw}"'))
                break
    out, seen_t = [], set()
    for x in flags:                       # one line per hit
        if x["text"] not in seen_t:
            seen_t.add(x["text"])
            out.append(x)
    return out


def trait_flags(t: dict, ctx: dict, real: str, case: dict, fact_hooks: list[dict], svc: str | None) -> list[dict]:
    """P13 Part A 2 (Isadora: The Honest Company -> "Accounts like that are the kind we know" -> a residential complex developer): a
    case stands in a message only next to a client of theirs the message NAMES and that shares a plain trait with it (named.shared:
    the industry of THAT client, not of the wave), or next to "your clients" when the text names the niche they are known for."""
    from . import named
    hooks = ctx.get("hooks") or {}
    facts = fact_hooks or [hooks[i] for i in t.get("about_ids") or [] if i in hooks]
    words = caseid.wording(case)
    hit = named.shared(case, facts, svc, text=real)
    if hit is None:
        rest = re.sub(re.escape(words), " ", real, flags=re.I) if words else real
        here = {caseid.family(n) for n in niches_named(rest)}
        for n in ctx.get("client_niches") or []:
            if caseid.family(n) in here and named.trait(n, case) and caseid.fits(
                    case, n, svc, strict=True, client_text=" ".join(str(h.get("fact") or "") for h in hooks.values()))[0]:
                return []
        who = [c["name"] for h in facts for c in named.clients_in(h) if named.mentions(real, c["name"])]
        return [_f("no_shared_trait", f'our case "{words}" has nothing in common with ' + (f"the client this message names ({', '.join(who[:2])})" if who else
                   "a client this message names (it names none)") + ": no bridge and no case in that message")]
    return []


def p9_message_flags(t: dict, ctx: dict, text: str, sents: list[str], fact_hooks: list[dict], seg: str) -> list[dict]:
    """P9 Part B 1, 3, 4, 5, 6, 9 on one message (not the built intro or pointer). Pure."""
    flags: list[dict] = []
    job = t.get("job")
    first = sents[0] if sents else ""
    # B 1: a weak fact never carries or opens an agency message (the P8 echo check, extended)
    if seg == "agency":
        weak = next((h for h in fact_hooks if is_weak_fact(h)), None)
        if weak is not None:
            flags.append(_f("weak_fact", f'its fact cannot be tied to the offer ("{(weak.get("fact") or "")[:70]}"): their own ads, a badge, a '
                                         "rating or a profile category is never an agency message's fact"))
        elif weak_reason(first):
            flags.append(_f("weak_fact", f'opens on a weak fact ({weak_reason(first)}): open on a fact that leads to the offer '
                                         "(a client of theirs, a hire, a launch)"))
    # B 3: two sentences in a row saying the same thing
    st = stutter(sents)
    if st:
        flags.append(_f("stutter", f'two sentences in a row say the same thing ("{st[0][:60]}" / "{st[1][:60]}"): keep one'))
    # B 4: ONE call to action; Email 2 at most 5 short paragraphs; the case sentence before the call to action
    ctas = [s for s in sents if is_cta(s)]
    if len(ctas) > 1:
        flags.append(_f("two_ctas", f'{len(ctas)} calls to action ("{ctas[0][:50]}" and "{ctas[1][:50]}"): one per message'))
    paras = [p for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    if job == "approach" and len(paras) > APPROACH_PARAS:
        flags.append(_f("long_approach", f"Email 2 has {len(paras)} paragraphs: {APPROACH_PARAS} short ones at most"))
    case = t.get("case")
    words = caseid.wording(case).lower() if case else ""
    if case and words:
        idx = [i for i, s in enumerate(sents) if words in s.lower()]
        cta_i = next((i for i, s in enumerate(sents) if is_cta(s)), None)
        if idx and cta_i is not None and idx[0] > cta_i:
            flags.append(_f("case_after_cta", "the case sentence comes after the call to action: it goes before it"))
        # B 6: a message opens on the wave's fact or a plain line, never on the case
        if idx and idx[0] == 0:
            flags.append(_f("case_opener", "opens on the case: open on the wave's fact or a plain line about them, then the case"))
        # B 5: "We ran Google Ads for <words>; conversions grew 85%."
        if idx:
            cs = sents[idx[0]]
            if not re.match(r"^\s*(?:we|we've|we have|our team)\b", cs.replace("’", "'"), re.I):
                flags.append(_f("case_sentence", f'the case sentence has no subject ("{cs[:60]}"): "{caseid.case_sentence(case, ctx.get("service"))}"'))
            why = case_number_issue(cs)
            if why:
                flags.append(_f("case_number", why))
    # B 9: on LinkedIn the link goes on its own last line, never inside a sentence
    if t.get("channel") == "linkedin":
        full = str(t.get("full_body") or t.get("body") or "")
        bad = next((ln for ln in full.splitlines() if URL_ANY.search(ln) and URL_ANY.sub("", ln).strip(" ()[]:.,-")), None)
        if bad is not None:
            flags.append(_f("li_url_inline", "the link is inside a sentence: on LinkedIn it goes on its own last line"))
    return flags


# ───────────────────────── P10 (Oleh, 18 Dec: the rewritten chains) ─────────────────────────
# A 2: "While that takes their hours" in a message to David about HIS team: "their" for the reader's own team, hours or agency
THEIR_TEAM = re.compile(r"\btheir (?:own )?(?:team(?:'s)?|hours|staff|agency|people|bandwidth|capacity|week|desk|plate|roster|calendar)\b", re.I)
# B 2 / D 2 / H 2: the offer in any of its shapes
OFFER_SHAPES = {
    "full offer": FULL_OFFER,
    "we can take on": re.compile(r"\bwe(?: can|'d| could| would)(?: also)? (?:take|carry|handle|run|be your|cover|pick up|absorb|step in|"
                                 r"add|do the|look after|help (?:with|on|carry))\b", re.I),
    "when your team is full": re.compile(r"\bwhen (?:your|the) team(?:'s| is) (?:full|stretched|at capacity|maxed(?: out)?|busy|swamped|short)\b|"
                                         r"\bwhen (?:that|the) work (?:piles up|outgrows)|\bwhen the work outgrows\b", re.I),
    "more than your team has": re.compile(r"\bmore\b[^.?!\n]{0,60}\bthan (?:your|the) team (?:has|can)\b|\b(?:runs?|goes) past what (?:your|the) team can\b", re.I),
}
OFFER_SENT = re.compile(OFFER_SHAPES["we can take on"].pattern + "|" + FULL_OFFER.pattern, re.I)
FIRST_JOBS = ("hook", "li_hook")
LAST_JOBS = ("value", "value4", "li_close")
# D 4: the send date is not known when the text is written
DATE_BOUND = re.compile(r"\bthis (?:quarter|month|year|week|season|spring|summer|fall|autumn|winter)\b|\brest of the (?:year|quarter|month)\b|"
                        r"\bbefore the (?:holidays?|new year|end of the (?:year|quarter|month)|year (?:ends|is out))\b|\bnext (?:quarter|month|year)\b|"
                        r"\b(?:end|start) of the (?:year|quarter|month)\b|\bholiday season\b|\bin the new year\b|\bQ[1-4]\b|\bthese holidays\b", re.I)
# E 4: the probing-question shapes (they sound AI-generated)
PROBE = re.compile(r"\bhow do (?:you|they) (?:handle|cover|deal with|manage|keep up|juggle|staff)\b|\bwho looks after\b|"
                   r"\bwhere does (?:your|the) team get stretched\b|\bwhat happens on your (?:side|end)\b|"
                   r"\bdo (?:your|any of your)\b[^.?!\n]{0,60}\bclients (?:ever )?ask (?:you )?(?:about|for)\b|\bhow are you covering\b", re.I)
# G 1: Artem RUNS IT Force
SELF_INTRO_BAD = re.compile(r"\bI(?:'m| am) (?:with|part of|on(?: the)?) (?:the )?IT Force\b|\bI work (?:at|for|with|in) IT Force\b|"
                            r"\bIT Force,? where I work\b|\bI(?:'m| am) on the IT Force team\b|\bI(?:'m| am) part of (?:the )?IT Force\b", re.I)
# E 5: help WHILE they hire, never instead of the hire they chose to make
INSTEAD_HIRE = re.compile(r"\binstead of (?:the |a |that |this |making the |your |a new )?(?:hire|hiring|new hire|role|seat)\b|"
                          r"\brather than (?:hiring|a hire|the hire)\b|\bor instead\b|\bskip the hire\b|\bno need to hire\b", re.I)
# H 1: framing lines that promise something the message does not deliver
FRAMING = re.compile(r"\b(?:one more thought|a quick (?:idea|thought|tip|note)|one more (?:thing|idea)|something i noticed|one thought|"
                     r"a thought on|another thought)\b", re.I)
# C 4: a bio read back to them
DESCRIBE = re.compile(r"\byou describe yourself\b|\byou call yourself\b|\byour (?:summary|bio|profile|headline) (?:says|describes)\b", re.I)
BIO = re.compile(r"^\s*(?:you(?:'ve| have)? spent\b|you went from\b|you(?:'ve| have) (?:worked|been working|built|been in)\b|you worked\b|"
                 r"you started (?:out|your career)\b|you(?:'ve| have) been\b[^.?!]{0,40}\byears\b|your (?:background|career)\b|"
                 r"as a former\b|with (?:over |more than )?(?:\d+|two|three|a) (?:decades?|years?)\b)", re.I)
# C 1: the last message carries no new fact and no guess
CLOSE_FACT = re.compile(r"^\s*(?:your (?:site|website|team|agency|summary|profile|linkedin|case stud\w*|clients?|logos?|page|blog|post|work)\b|"
                        r"you(?:'re| are| have|'ve| run| work| spent| went| describe| started| built| recently| just)\b|saw (?:that|your)|"
                        r"read (?:that|your)|noticed\b|i see (?:that|your)|i noticed\b)", re.I)
GUESS_CLOSE = re.compile(r"\bmay be on (?:its|the) way\b|\bmust be\b|\bprobably\b|\bi(?:'d| would) guess\b|\bi imagine\b|\bchances are\b|"
                         r"\bi bet\b|\blikely\b|\bmay (?:soon )?(?:need|bring|have)\b", re.I)
# B 3: the case result names its metric
CASE_IT = re.compile(r"\bit (?:grew|rose|went up|increased|doubled|tripled|jumped)\b", re.I)
# F 1 / B 6: a sector track record ("We've run SEO for food and drink brands")
TRACK = re.compile(r"\b(?:we(?:'ve| have)(?: also| already)?|we(?: also)?)\s+(?:run|ran|done|did|worked (?:on|for|with)|handled|managed|built|"
                   r"grown|grew|helped|delivered)\b", re.I)
# F 3: the offer in the words "<service> for your <niche> clients / accounts like those"
REPITCH = re.compile(r"\b(?:google ads|seo|ppc|search)\b[^.?!\n]{0,50}\bfor (?:your (?:[\w&/'-]+ ){0,3}(?:clients|accounts)|(?:accounts|clients) "
                     r"like (?:those|that one|these|that|theirs))\b|\b(?:accounts|clients) like (?:those|that one|these)\b", re.I)


def offer_shapes(text: str) -> set[str]:
    low = (text or "").replace("’", "'")
    return {k for k, rx in OFFER_SHAPES.items() if rx.search(low)}


def _is_last(t: dict, ts: list[dict]) -> bool:
    """The wave's close (L3, Email 3): by its job."""
    return t.get("job") in LAST_JOBS


def sender_flags(text: str) -> list[dict]:
    m = SELF_INTRO_BAD.search((text or "").replace("’", "'"))
    return [_f("self_intro", f'"{m.group(0)}": Artem RUNS IT Force ("I run IT Force, ...")')] if m else []


def p10_message_flags(t: dict, ctx: dict, text: str, sents: list[str], fact_hooks: list[dict], seg: str) -> list[dict]:
    """P10 on one message the model wrote (not the built intro or pointer). Pure."""
    flags: list[dict] = []
    job = t.get("job")
    low = (text or "").replace("’", "'")
    m = THEIR_TEAM.search(low)
    if m:
        flags.append(_f("pronoun", f'"{m.group(0)}" in a message to them about their own team: say "your team" ("your team\'s hours")'))
    m = DATE_BOUND.search(low)
    if m:
        flags.append(_f("date_bound", f'"{m.group(0)}": the send date is not known when the text is written (holidays move it)'))
    m = PROBE.search(low)
    if m:
        flags.append(_f("probe", f'a probing question ("{m.group(0)}"): it sounds generated; end on a warm plain line instead'))
    flags += sender_flags(low)
    last = job in LAST_JOBS
    m = FRAMING.search(low)
    if m and (last or not fact_hooks):
        flags.append(_f("framing", f'"{m.group(0)}" announces something the message does not deliver' +
                        (': the last message says plainly it is the last note ("Last note from me on this ...")' if last else "")))
    case = t.get("case")
    words = caseid.wording(case).lower() if case else ""
    for snt in sents:
        if CASE_IT.search(snt) and (not words or words in snt.lower() or re.search(r"\d\s*%|\d+x\b", snt)):
            flags.append(_f("case_metric", f'"{CASE_IT.search(snt).group(0)}": the case result names its metric ("organic traffic grew 155%"); '
                                           "no metric, no number"))
            break
    if seg != "agency":
        return flags
    offers = [x for x in sents if OFFER_SENT.search(x.replace("’", "'"))]
    if len(offers) > 1:
        flags.append(_f("two_offers", f'two offer sentences in one message ("{offers[0][:50]}" / "{offers[1][:50]}"): one'))
    m = INSTEAD_HIRE.search(low)
    if m:
        flags.append(_f("instead_of_hire", f'"{m.group(0)}": with a hiring fact we help WHILE they hire, never instead of the hire'))
    # P12 Part E 4: a non-sequitur bridge; E 7: an ask that is a command
    from . import named as nm
    m = nm.EMPTY_BRIDGE.search(low)
    if m:                                     # P13 Part A 2
        flags.append(_f("empty_bridge", f'"{m.group(0)}" says our work is like theirs without saying how: name the trait the two clients '
                                        "share, or leave the case out"))
    m = NON_SEQUITUR.search(low)
    if m:
        flags.append(_f("non_sequitur", f'"{m.group(0)}" does not follow (a guess about their workload or a "you know ... so we"): '
                                        "tie the fact to the offer plainly"))
    cmd = next((x for x in sents if COMMAND_ASK.search(x) and is_cta(x)), None)
    if cmd:
        flags.append(_f("command_ask", f'the ask is a command ("{cmd[:60]}"): say it as an offer ("happy to ...", "glad to ...")'))
    if job == "approach" and case and words:
        # E 2: ONE bridge sentence ties their fact to our case (or the case's relevance to their clients opens the message)
        idx = next((i for i, x in enumerate(sents) if words in x.lower()), None)
        if idx:
            prev, cs = sents[idx - 1], sents[idx]
            fam = {caseid.family(x) for x in caseid.case_sectors(case)}
            from . import named
            tied = (named.is_bridge(prev) or CASE_TIE.search(prev) or CASE_TIE.search(re.sub(re.escape(words), " ", cs, flags=re.I))
                    or {caseid.family(x) for x in niches_named(prev)} & fam)
            if not tied:
                flags.append(_f("case_bridge", "Email 2 jumps from their fact to our case: one bridge sentence names what the two "
                                               "clients share (\"<their client> is close to work we've done in <their field>.\") or the case is left out"))
    for h in fact_hooks:                      # P12 Part B
        if (h.get("kind") or "") == "hiring":
            why = hiring_mismatch(text, h.get("fact") or "")
            if why:
                flags.append(_f("hiring_service", f"{why}: a hiring fact offers only the service of that role"))
                break
    m = DESCRIBE.search(low)
    if m:
        flags.append(_f("bio", f'"{m.group(0)}" reads their bio back to them: tie the background to the offer in one sentence'))
    else:
        for i, snt in enumerate(sents):
            if BIO.search(snt) and not (OFFER_SENT.search(snt) or offer_shapes(snt) or
                                         (i + 1 < len(sents) and (OFFER_SENT.search(sents[i + 1]) or offer_shapes(sents[i + 1])))):
                flags.append(_f("bio", f'a bio sentence not tied to the offer ("{snt[:70]}"): the offer in the same or the next sentence'))
                break
    # D 1: an industry no client fact of theirs names ("your SaaS clients", "more SaaS work", "for SaaS companies")
    cn = {caseid.family(x) for x in ctx.get("client_niches") or []}
    own = {caseid.family(n) for h in fact_hooks for n in niches_named(h.get("fact") or "")}
    # P13: the hand-written bridge names the shared field of a client the wave named ("dental care"): no_shared_trait is its check
    from . import named as _named
    plain = " ".join(x.lower() for x in sents if not _named.is_bridge(x))
    plain = re.sub(re.escape(words), " ", plain, flags=re.I) if words else plain
    for n in niches_named(plain):
        f = caseid.family(n)
        if f not in cn and f not in own:
            flags.append(_f("assumed_niche", f'talks about {caseid.NICHE_WORDS.get(n, n)}, but no client fact of theirs is in {n}: '
                                             "never assume whom they serve"))
            break
    if job in FIRST_JOBS:
        if "?" in text:
            flags.append(_f("question", "message 1 ends on a warm line and a small offer (case studies, a sample report), not a question"))
        paras = [p for p in re.split(r"\n\s*\n", text or "") if p.strip()]
        from .endings import ENDING_RX
        if paras and not ENDING_RX.search(paras[-1]):
            flags.append(_f("ending", "message 1 ends with a warm line and a concrete small offer (a couple of case studies and a "
                                      "sample of our reporting)"))
    if last:
        if t.get("hook_ids"):
            flags.append(_f("close_fact", "the last message carries a fact: it is a short close with no new fact"))
        else:
            bad = next((x for x in sents if CLOSE_FACT.search(x) or GUESS_CLOSE.search(x)), None)
            if bad:
                flags.append(_f("close_fact", f'a new fact or a guess in the last message ("{bad[:70]}"): it is a short close'))
        if "?" in text or w.SOFTENER_ANY.search(low):
            flags.append(_f("close_question", "the last message has no question and no softener: one easy reply"))
        if len(sents) > 3 or w._wc(text) > 60:
            flags.append(_f("close_long", f"the last message has {len(sents)} sentences / {w._wc(text)} words: 2-3 short sentences"))
        from .endings import CLOSE_OPEN_RX
        if not CLOSE_OPEN_RX.search(low):
            flags.append(_f("close_open", 'the last message says plainly it is the last note ("Last note from me on this ...")'))
    return flags


def p10_wave_flags(ts: list[dict], wv: str, sender: str, ctx: dict) -> list[dict]:
    """P10 over one wave: the close points back in its own words (H 2), a sector claim has its case in the wave and says it in the
    case's words (F 1, B 6), Email 2 proves and does not pitch again (F 3). Pure."""
    from . import named as nm
    out: list[dict] = []
    body = [t for t in ts if t.get("job") not in ("intro", "pointer")]
    if not body:
        return out
    last = next((t for t in reversed(body) if _is_last(t, body)), None)
    if last is not None and (last.get("segment") or ctx.get("segment") or "agency") == "agency":
        before = set().union(*[offer_shapes(_content(t, sender)) for t in body if t is not last]) if len(body) > 1 else set()
        same = offer_shapes(_content(last, sender)) & before
        if same:
            out.append(_f("close_repeat", f'the last message (step {last["step"]}) says the offer in the wave\'s earlier words '
                                          f'("{sorted(same)[0]}"): it points back briefly in words of its own'))
    cases_ = [t["case"] for t in ts if t.get("case")]
    case_words = [caseid.wording(c).lower() for c in cases_ if caseid.wording(c)]
    for t in body:
        ss = _sents(_content(t, sender))
        for k, snt in enumerate(ss):
            lowc = snt.lower()
            if not TRACK.search(snt) or not niches_named(snt) or any(cw in lowc for cw in case_words) or nm.is_bridge(snt):
                continue
            # P12 Part E 2: the bridge right before the case sentence ("Dental clients like yours are where we've done this.")
            if k + 1 < len(ss) and any(cw in ss[k + 1].lower() for cw in case_words) and CASE_TIE.search(snt):
                continue
            if not cases_:
                out.append(_f("claim_no_link", f'step {t["step"]}: "{snt[:80]}" is a track record with no case linked in the {wv} wave: '
                                               "link the case that backs it, or leave the line out"))
            else:
                out.append(_f("thin_proof", f'step {t["step"]}: "{snt[:80]}": say it in the case\'s words ("{case_words[0]}") or leave it '
                                            "to the case sentence"))
            break
    first = next((t for t in body if t.get("job") == "hook"), None)
    second = next((t for t in body if t.get("job") == "approach"), None)
    if first is not None and second is not None:
        a, b = REPITCH.search(_content(first, sender)), REPITCH.search(_content(second, sender))
        if a and b:
            out.append(_f("proof_repitch", f'Email 2 pitches again ("{b.group(0)}" after Email 1\'s "{a.group(0)}"): Email 2 is the proof '
                                           "(their client fact, our case, the one ask)"))
    return out


_CLAUSE = re.compile(r",\s+and\s+|;\s+|\s+[—–]\s+|\s+-\s+|,\s+so\s+")
_RESULTISH = re.compile(r"\d|\b(?:grew|rose|increased?|doubled|tripled|up|down)\b", re.I)


def _case_leftover(sentence: str, low: str) -> list[str]:
    """The parts of a sentence that names the case which are NOT the case: "We ran Google Ads for X, and we can be your team, under
    your name." keeps "We can be your team, under your name." (the offer); a result clause ("; ROAS grew 50%") goes with the case."""
    end = sentence.rstrip()[-1:] if sentence.rstrip()[-1:] in ".?!" else "."
    parts = [x.strip(" ,;.") for x in _CLAUSE.split(sentence.rstrip().rstrip(".?!"))]
    rest = [x for x in parts if x and low not in x.lower() and not _RESULTISH.search(x) and len(x.split()) >= 3]
    return [x[:1].upper() + x[1:] + ("." if i < len(rest) - 1 else end) for i, x in enumerate(rest)]


def place_case(body: str, channel: str, sentence: str, words: str, *, first: str, sender: str = "Artem", bridge: str | None = None) -> str:
    """P9 Part B 4-5, made true by code after the model: every sentence that names the case (by its stored words) is replaced by
    THE case sentence (caseid.case_sentence: a subject, a whole number), as its own short paragraph where the model had it, moved up
    to just before the call to action when it came after it. When the model left it out it goes before the last paragraph. It is
    never moved to the top by code: a message that opens on the case stays flagged (case_opener), the model's shape to fix.
    P13 Part A 2: `bridge` (hand-written, named.bridge) stands right before the case sentence, and the model's own all-purpose bridge
    ("Accounts like that are the kind we know.") goes. Pure."""
    if not words or not sentence:
        return body
    from . import named
    paras = w.split_email(body, sender) if channel == "email" else w._li_paras(body)
    clean = [" ".join(x for x in w.split_sentences(p) if not (named.is_bridge(x) or named.is_empty_bridge(x))) for p in paras]
    paras = [p for p in clean if p.strip()] or paras
    sentence = f"{bridge} {sentence}" if bridge else sentence
    if not paras:
        return body
    low = words.lower()
    out: list[str] = []
    where = None
    for p in paras:
        ss = w.split_sentences(p)
        if not any(low in x.lower() for x in ss):
            out.append(p)
            continue
        keep = [y for x in ss for y in ([x] if low not in x.lower() else _case_leftover(x, low))]
        pos = next(i for i, x in enumerate(ss) if low in x.lower())
        if where is None and pos == 0:
            where = len(out)                  # it opened its paragraph: it stays before what followed it
        if keep:
            out.append(" ".join(keep))
        if where is None:
            where = len(out)
    if where is None:
        where = len(out) - 1 if len(out) >= 2 else len(out)
    cta = next((i for i, p in enumerate(out) if any(is_cta(x) for x in w.split_sentences(p))), None)
    if cta is not None and where > cta:
        where = cta
    out.insert(where, sentence)
    return w.join_email(first, out, sender) if channel == "email" else w.join_linkedin(first, out)


def drop_empty_bridge(body: str, channel: str, *, first: str, sender: str = "Artem") -> str:
    """P13 Part A 2: a message with no case keeps no all-purpose bridge either ("Accounts like that are the kind we know.": the kind
    of what?). Only a sentence that is nothing but the bridge goes; one that also states their fact stays, flagged. Pure."""
    from . import named
    paras = w.split_email(body, sender) if channel == "email" else w._li_paras(body)
    if not any(named.is_empty_bridge(x) for p in paras for x in w.split_sentences(p)):
        return body
    out = [q for q in (" ".join(x for x in w.split_sentences(p) if not named.is_empty_bridge(x)) for p in paras) if q.strip()]
    if len(out) < 2:
        return body
    return w.join_email(first, out, sender) if channel == "email" else w.join_linkedin(first, out)


def p9_wave_flags(touches: list[dict], wv: str, sender: str) -> list[dict]:
    """P9 Part B 2 over one wave: no sentence (6+ words) said twice, and the full offer stated once. Pure."""
    out: list[dict] = []
    ts = [t for t in touches if t.get("job") not in ("intro", "pointer")]
    sents = {t["step"]: _sents(_content(t, sender)) for t in ts}
    seen = set()
    for i, a in enumerate(ts):
        for b in ts[i + 1:]:
            hit = next(((x, y) for x in sents[a["step"]] for y in sents[b["step"]] if same_sentence(x, y)), None)
            if hit and (a["step"], b["step"]) not in seen:
                seen.add((a["step"], b["step"]))
                out.append(_f("repeat_sentence", f'steps {a["step"]} and {b["step"]} say the same sentence ("{hit[1][:70]}"): '
                                                 "say it once per wave"))
    # P10 Part B 2 (Tim: "We can take on Google Ads and SEO for clients like those when your team is full" in Email 1, the same for
    # "accounts like that one" in Email 2, "more Google Ads and SEO capacity than your team has" in Email 3): the offer in ANY of its
    # shapes counts; the full offer once per wave. The last message is the close (Part C): its own check is close_repeat (p10).
    body_ts = [t for t in ts if not _is_last(t, ts)]
    offer = [t["step"] for t in body_ts if offer_shapes(_content(t, sender))]
    if len(offer) > 1:
        out.append(_f("offer_repeat", f"the offer (we can take on / when your team is full / more than your team has / behind the scenes / "
                                      f"under your name) is said in {len(offer)} messages of the {wv} wave (steps {', '.join(str(x) for x in offer)}): "
                                      "the full offer once per wave; later messages only a short pointer in other words, or none"))
    return out


# ───────────────────────── the chain ─────────────────────────

def check_chain(touches: list[dict], ctx: dict) -> dict:
    """{"by_step": {step: [flags]}, "chain": [flags]}. touches as for check_message, plus "case_id"; ctx adds `ident`
    ({case id: identity}) and `earlier` ({identity: [(cycle, step)]}, the cases the lead's EARLIER waves linked)."""
    by_step = {t["step"]: check_message(t, ctx) for t in touches}
    chain: list[dict] = []
    ident = ctx.get("ident") or {}
    seen: dict[str, list] = {}
    for t in touches:
        cid = t.get("case_id")
        if not cid:
            continue
        k = ident.get(cid, f"c{cid}")
        seen.setdefault(k, []).append(t)
    for k, ts in seen.items():
        words = caseid.wording(ts[0].get("case")) or f"case {ts[0].get('case_id')}"
        if len(ts) > 1:
            same = len({x.get("case_id") for x in ts}) == 1
            chain.append(_f("case_repeat", f'the same case is linked twice (steps {", ".join(str(x["step"]) for x in ts)}): "{words}"'
                                           + ("" if same else " and another page of the same client or work")))
        if k in (ctx.get("earlier") or {}):
            cyc = sorted({c for c, _s in ctx["earlier"][k]})
            chain.append(_f("case_repeat", f'"{words}" was already linked in wave {", ".join(str(c) for c in cyc)} of this lead'))
    # Part F 4: one client niche per wave; Part G 1: the time zone line, "behind a few agencies" and the pilot audit once per wave
    waves: dict[str, list[dict]] = {}
    for t in touches:
        waves.setdefault(t.get("wave") or t.get("channel") or "", []).append(t)
    sender = ctx.get("sender") or "Artem"
    for wv, ts in waves.items():
        fams: list[str] = []
        for t in ts:
            if t.get("job") in ("intro", "pointer"):
                continue
            for f in families(niches_with_case(_content(t, sender), t.get("case"))):
                if f not in fams:
                    fams.append(f)
        if len(fams) > 1:
            chain.append(_f("wave_niches", f"the {wv} wave goes {' -> '.join(fams)}: one client niche per wave"))
        for name, rx in (("the time zone line", w.DELIVERY_DETAILS["time_zone"]), ('"behind a few agencies"', w.DELIVERY_DETAILS["behind_agencies"]),
                         ("the pilot audit", w.PILOT_AUDIT)):
            steps = [t["step"] for t in ts if t.get("job") not in ("intro", "pointer") and rx.search(_content(t, sender))]
            if len(steps) > 1:
                chain.append(_f("once_per_wave", f"{name} is in {len(steps)} messages of the {wv} wave (steps {', '.join(str(s) for s in steps)}): once per wave"))
        chain += p9_wave_flags(ts, wv, sender)
        chain += p10_wave_flags(ts, wv, sender, ctx)
    return {"by_step": by_step, "chain": chain}


# ───────────────────────── Part E 6: a service gap is only LIKELY ─────────────────────────

def likely_gap(scan: dict | None) -> dict | None:
    """{"service": "ppc" | "seo", "evidence"} when one of our two services is LIKELY missing from what they sell: their services
    list (3+ names) names it nowhere AND a services page of theirs was read. Never confirmed (the word may sit elsewhere on the
    site: ECD lists 21 services from 5 pages, none is SEO, yet "seo" appears in its text), so it drives the angle and is never
    asserted. None otherwise (they sell both, or the scan cannot tell)."""
    if not isinstance(scan, dict) or not scan.get("ok"):
        return None
    names = [str(x) for x in scan.get("services") or []]
    read = [p for p in scan.get("pages_read") or [] if str(p).startswith("service")]
    if len(names) < 3 or not read:
        return None
    from .evidence import service_families
    fam = service_families(names)
    have_ppc, have_seo = "paid search / Google Ads" in fam, "SEO" in fam
    if have_ppc and have_seo:
        return None
    svc = "ppc" if not have_ppc else "seo"
    label = "paid search / Google Ads" if svc == "ppc" else "SEO"
    terms = set(scan.get("marketing_terms") or [])
    elsewhere = (svc == "ppc" and terms & {"ppc", "google_ads"}) or (svc == "seo" and "seo" in terms)
    return {"service": svc, "evidence": (f"Likely, not confirmed: the {len(names)} services listed on the services pages read name no "
                                         f"{label}" + (f" (the word appears elsewhere on the site)" if elsewhere else "") + ".")}
