"""P13 (Oleh + the planning chat, 22 Dec 2026): the CLIENTS a fact names, and the industry of each one.

Until P12 a fact had one set of industries, read from its whole text, and the wave had one niche. Both were too coarse:
  * "Accounts like that are the kind we know" tied Razor USA to a residential complex developer: the case fitted the WAVE's niche
    (one logo among six was a home builder), not the client the message named (Part A 2);
  * "case studies for Allied Public Adjusters in insurance, a leading legal firm, Compass Behavioral Health ..." was thrown away
    because it names several industries (Part B 2).
Here every client a fact names is read on its own: {"name", "niche", "how"}. The niche comes only from words, never from a guess:
  "name"  its own name says it ("Illinois Dermatology Institute", "LCI Realty", "Tate's Bake Shop");
  "fact"  the fact says it right next to the name ("hotels such as Arlo", "Allied Public Adjusters in insurance");
  "known" a household name (KNOWN: a handful, nobody would dispute them);
  None    nothing says it: the name may be stated as a plain fact, but no industry, no case and no bridge rests on it.
Everything is pure: no database, no model.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import caseid, claims

# ───────────────────────── what a name itself says ─────────────────────────
# Words that settle the industry when they stand in a company's NAME (claims.NICHE_RX reads free text and misses most of these).
_NAME_RX = [(n, re.compile(rx, re.I)) for n, rx in [
    ("dental", r"\bdent(?:al|ist|istry)\b|\bsmiles?\b|\borthodon"),
    ("med spa / aesthetics", r"\bmed ?spas?\b|\baesthetics?\b|\blaser hair\b"),
    ("medical", r"\borthop\w+|\bdermatolog\w+|\bradiolog\w+|\bcancer\b|\boncolog\w+|\bhospitals?\b|\bclinics?\b|\bmedical\b|\bhealth ?care\b|"
                r"\bhealth\b(?! careers)|\bsinus\b|\bsurg(?:ery|ical|eons?)\b|\bphysical therap\w+|\bmental health\b|\bnaturopath\w*|\bcardiolog\w+|\bpediatric\w*|\bchiropract\w+|\bautism\b"),
    ("legal", r"\blaw\b|\blawyers?\b|\battorneys?\b|\blegal\b"),
    ("finance", r"\binsurance\b|\bpublic adjusters?\b|\bmortgages?\b|\bhome loans?\b|\blending\b|\bfinancial\b|\bcredit union\b|\bbank\b|\bfunding\b|"
                r"\binvestments?\b"),
    ("real estate", r"\breal(?: estate|ty|tors?)\b|\bresidential\b|\bapartments?\b"),
    ("education", r"\buniversit\w+|\bcolleges?\b|\bacadem(?:y|ies)\b|\bschools?\b|\bflight training\b"),
    ("home services", r"\broofing\b|\bplumbing\b|\bhvac\b|\bfencing\b|\blandscap\w*|\btree service\b|\btile installers?\b|\bmoving\b|\bmovers?\b|"
                      r"\bimpact windows\b|\bpest\b|\bcleaning\b"),
    ("construction", r"\bconstruction\b|\belectric\b|\bcontract(?:ors?|ing)\b|\bbuilders?\b"),
    ("furniture", r"\bfurniture\b|\bmattress(?:es)?\b|\bseating\b|\bbeds\b"),
    ("fashion", r"\bsocks\b|\bshoes?\b|\bfootwear\b|\bapparel\b|\bclothing\b|\bswim(?:wear)?\b|\bjewel\w+"),
    ("beauty", r"\bbeauty\b|\bcosmetics?\b|\bskin ?care\b|\bsalons?\b|\bbarber\b"),
    ("restaurants / hospitality", r"\bhotels?\b|\bresorts?\b|\binns?\b|\brestaurants?\b|\bpizza\b|\bgrill[e]?\b|\bbistro\b|\bcaf[eé]\b|\bpub\b|\bdiner\b"),
    ("food & beverage", r"\bbak(?:e shop|ery|es?)\b|\bbrewing\b|\bbrewery\b|\bspirits\b|\bapples\b|\bolive oil\b|\bhot ?dogs\b|\bshortbread\b|"
                        r"\bfoodservice\b|\bcoffee\b|\bwinery\b|\bwines?\b|\bchocolates?\b|\bsnacks?\b"),
    ("automotive", r"\bauto(?:motive|elite|s)?\b|\btowing\b|\btires?\b|\bcollision\b"),
    ("fitness", r"\bfitness\b|\bgyms?\b|\bbarbell\b|\byoga\b"),
    ("veterinary", r"\bveterinar\w+|\bvet\b"),
    ("travel", r"\btravel\b|\bcruises?\b|\btours\b"),
]]
# Household names, and only those: what they sell is common knowledge, not a guess. Keep it short; a doubtful one is left out.
KNOWN = {"crocs": "fashion", "adidas": "fashion", "skims": "fashion", "dooney & bourke": "fashion", "ikea": "furniture",
         "coca-cola": "food & beverage", "marriott": "restaurants / hospitality", "the ritz carlton residences": "real estate",
         "royal lepage": "real estate", "cleveland clinic": "medical", "drunk elephant": "beauty", "church's chicken": "restaurants / hospitality"}

# ───────────────────────── finding the names ─────────────────────────
_CAP = r"(?:[A-Z][\w'’.\-/+&]*|\d[\w'’\-]*[A-Za-z][\w'’\-]*|\d+(?= [A-Z]))"
_JOIN = r"(?:&|of|by|le|la|de|the|du)"
_SPAN = re.compile(rf"(?:The |the )?{_CAP}(?: (?:{_JOIN} )*{_CAP})*")
# a small word that belongs to the name written before it ("Herzing college", "Portovino restaurant", "Atos medical center"), and one
# that only says what the client is ("a Calbright online college case study")
_TAIL_SAYS = re.compile(r"^ (?:online |local |private |family )?(college|university|school|hotel|restaurant|clinic|hospital|bakery|law firm|dental practice)\b", re.I)
_TAIL_NOUN = re.compile(r"^ (lepage|college|university|school|academy|restaurant|hotel|clinic|hospital|bakery|medical center|law firm)\b", re.I)
_IN = re.compile(r"^,? (?:\()?in ([a-z][a-z&/ -]{2,30})")
# words that never start a client's name: the sentence's own words and the service / platform names in front of one ("Their Kaplan ...")
_LEADING = re.compile(r"^(?:they|their|its|it|an?|one|another|both|this|that|these|those|no|and|our|&|"
                      r"google|adwords|linkedin|meta|facebook|instagram|tiktok|bing|youtube|semrush|seo|ppc|sem|smm|aeo|geo|aieo|ai|cro|b2b|b2c|d2c|dtc|cpg)$", re.I)
# a whole span that is a platform, a metric, a place, a month, an industry or a common noun, not a client
_NOT_CLIENT = re.compile(
    r"^(?:the|paid|team|make|yes|place|mom|city|home|garden|food|beverage|home & garden|food & beverage|clothing|apparel|ads|website|business profile|google business profile|marketing agency|paid media|"
    r"shopify(?: plus)?|hubspot|salesforce|wordpress|webflow|klaviyo|amazon|apple|ux|ui|roas|roi|ctr|cpc|cpa|kpi|yoy|saas|led|tv|it|"
    r"crm|ppc-crm|ugc|ugc-style|pmax|performance max|microsoft ads|search|shopping|pay|inc\.? ?5000|k-12|web3|gta|"
    r"january|february|march|april|may|june|july|august|september|october|november|december|"
    r"(?:the )?u\.?s\.?|usa|uk|canada|america|american|europe|european|english|french|spanish|new york|new orleans|colorado|indiana|missouri|florida|"
    r"south florida|texas|toronto|tennessee|california|quebec|montreal|arizona|ads transparency|"
    r"higher education|financial|medical|legal|dental|hvac|plumbing|roofing|family|family law|criminal defense|personal injury|"
    r"restaurants?|hotels?|bakery|clinic|college|school|(?:premier )?partner|certified partner|"
    # publications shown among the logos (claims.PRESS_NAMES has the general press)
    r"becker's hospital review|modern healthcare)$", re.I)
_PERSON = re.compile(r"\b(?:CEO|CMO|COO|Director|President|Founder|Manager|Head) (?:of|at)\b")
_MARK = re.compile(r"\b(?:such as|including|includes?|among them|like|names? like|for clients such as|for)\b", re.I)
# the noun right before a list marker says what the listed names ARE ("hotels such as", "law firms, among them", "mortgage clients such as")
_PEOPLE_NOUN = (r"(?:brands?|clients?|customers?|firms?|compan(?:y|ies)|businesses|organi[sz]ations?|contractors?|practices?|clinics?|hospitals?|hotels?|"
                r"restaurants?|schools?|manufacturers?|stores?|retailers?|dealers?(?:hips)?|providers?|agents?|studios?|case stud(?:y|ies)|"
                r"client logos?|logos?|projects?)")
_ARE_CLIENTS = re.compile(r"^\s*(?:their|its) (?:published )?(?:clients|client logos|case studies|client list|customers) (?:are|is)\b", re.I)
_CPG = re.compile(r"\bcpg\b|\bconsumer(?: goods| packaged goods)?\b", re.I)     # "CPG brands such as Decibullz" (earplugs) are not food brands
_VAGUE_LEAD = re.compile(r"\b(?:across|spanning|spans?|among (?:the|their) niches|niche(?:s)?|industries|sectors)\b", re.I)


def name_niche(name: str) -> str | None:
    """The industry a company's own name (or a household name) says, or None. Two industries in one name = None. Pure."""
    k = re.sub(r"\s+", " ", (name or "").replace("’", "'")).strip().lower()
    if k in KNOWN:
        return KNOWN[k]
    hits = [n for n, rx in _NAME_RX if rx.search(name or "")]
    fams = {caseid.family(n) for n in hits}
    return hits[0] if len(fams) == 1 else None


def _lead_niche(fact: str, start: int) -> str | None:
    """The industry the fact gives to the list a name stands in: "<industry> <people noun> such as A, B". None when the words before
    the marker name no industry or several, or only say which niches the agency lists."""
    head = fact[:start]
    marks = [m for m in _MARK.finditer(head)]
    if not marks:
        return None
    m = marks[-1]
    between = head[m.end():]
    if re.search(r"[.;]|\balongside\b|\bplus\b|\bspanning\b|\bcovering\b|\bwith\b|\breporting\b", between):
        return None                                     # the list ended before this name
    if re.search(r"\bbeyond\b|\bnot only\b|\bother than\b", head):
        return None                                     # "go beyond ecommerce brands to lead-gen clients, including ..."
    lead = re.split(r"[.;:]\s|, with | alongside | plus |, and (?=they|their|show)", head[: m.start()])[-1]
    if _VAGUE_LEAD.search(lead) or not re.search(rf"\b{_PEOPLE_NOUN},?\s*$|\b{_PEOPLE_NOUN}\b[^,]{{0,30}}$|\bproject$", lead.strip(), re.I):
        lead = ""
    if _CPG.search(lead):
        return None                                     # "CPG and beauty brands such as Chomps, Tate, ... Drunk Elephant": which is which?
    nic = claims.niches_named(lead)
    are = _ARE_CLIENTS.search(fact)
    if not nic and are:
        # "Their clients are primarily B2C e-commerce businesses, with published case studies for brands such as ..."
        first = _MARK.split(re.split(r"[,;.]", fact[are.start():])[0])[0]
        nic = [] if _VAGUE_LEAD.search(first) else claims.niches_named(_CPG.sub(" ", first))
    return nic[0] if nic and len(claims.families(nic)) == 1 else None


def clients_in(h: dict) -> list[dict]:
    """The clients a fact names (_clients, cached: planning reads the same facts many times). Pure."""
    return [dict(c) for c in _clients(str(h.get("fact") or ""), str(h.get("kind") or ""), tuple(h.get("paths") or ()))]


@lru_cache(maxsize=4096)
def _clients(fact_: str, kind: str, paths: tuple) -> tuple:
    """[{"name", "niche", "how"}] of the clients a CLIENT fact names (logos, case studies, testimonials), in order; [] for any other
    fact (a founder's bio, a service list, press logos). h = chains._hd(hook): {"fact", "kind", "paths"}. Pure."""
    h = {"fact": fact_, "kind": kind, "paths": list(paths)}
    fact = fact_.replace("’", "'")
    if h.get("kind") == "reviews" or not claims.is_client_fact(h) or claims.PRESS_FACT.search(fact):
        return ()
    out, seen = [], set()
    for m in _SPAN.finditer(fact):
        raw, end = m.group(0).strip(), m.end()
        words = raw.split(" ")
        while words and _LEADING.match(words[0].strip(".,'")):               # "... email/SMS, CRO and SEO." names no client "SEO"
            words = words[1:]
        name = " ".join(words).strip(" .,'")
        if name.endswith("'s") and re.match(r" [a-z]", fact[end:end + 2]):
            name = name[:-2]                             # "Dooney & Bourke's video campaigns"
        if m.end() < len(fact) and raw.endswith("Co."):
            name = raw if words == raw.split(" ") else " ".join(words)
        if not name or _NOT_CLIENT.match(name) or _PERSON.search(name) or claims.is_press_name(name) or len(name) < 3 or re.fullmatch(r"[\d.,%+-]+", name):
            continue
        t = _TAIL_NOUN.match(fact[end:end + 20])
        if t:
            name += " " + " ".join(x[:1].upper() + x[1:] for x in t.group(0).split())      # "Herzing college" -> "Herzing College"
            end += len(t.group(0))
        before = fact[: m.start()]
        # a place after "in" ("in Lee's Summit", "in Louisville") and a plain sentence start are not clients
        if re.search(r"\b(?:in|from|to|based in)\s$", before) and not name_niche(name):
            continue
        if name.lower() in seen or (" " not in name and re.search(r"(?:^|[.!?]\s)$", before)):      # "Restaurants and hospitality are ..."
            continue
        seen.add(name.lower())
        niche, how = name_niche(name), None
        if niche:
            how = "known" if name.lower() in KNOWN else "name"
        else:
            says, tail = _TAIL_SAYS.match(fact[end:end + 40]), _IN.match(fact[end:end + 40])
            nic = claims.niches_named(says.group(1) if says else tail.group(1)) if says or tail else []
            if nic and len(claims.families(nic)) == 1:
                niche, how = nic[0], "fact"
            else:
                niche = _lead_niche(fact, m.start())
                how = "fact" if niche else None
        out.append({"name": name, "niche": niche, "how": how})
    return tuple(out)


# ───────────────────────── Part A 2: the trait a named client and a case of ours share ─────────────────────────
# A bridge must be true of BOTH. Same niche = that niche's own word. Two niches of one family only where one plain word covers both.
TRAIT = {"beauty": "beauty", "fashion": "fashion", "furniture": "furniture", "gifts": "gifts and flowers", "e-commerce": "online retail",
         "food & beverage": "food and drink", "restaurants / hospitality": "food and drink", "real estate": "real estate", "legal": "law",
         "finance": "financial services", "education": "education", "home services": "home services", "construction": "construction",
         "solar / energy": "solar energy", "medical": "healthcare", "dental": "dental care", "med spa / aesthetics": "aesthetics",
         "wellness": "health and wellness", "senior living": "senior care", "fitness": "fitness", "automotive": "the auto business",
         "manufacturing": "manufacturing and industry", "entertainment": "entertainment", "travel": "travel", "veterinary": "veterinary care",
         "saas / tech": "software", "professional services": "professional services", "b2b": "business-to-business sales"}
SHARED_WORD = [({"dental", "medical", "med spa / aesthetics", "wellness", "senior living"}, "healthcare"),
               ({"restaurants / hospitality", "food & beverage"}, "food and drink")]


# goods a case carries under a wider sector tag that the sector's plain word does not describe: a watch buyer is no fashion brand's
# peer, a home fragrance is not beauty; they only stand next to a client who says the same goods in its name
_OTHER_GOODS = [("fashion", re.compile(r"\bwatch(?:es)?\b|\bwristwatch", re.I)), ("beauty", re.compile(r"\bhome fragrance\b", re.I))]
_INSURANCE = re.compile(r"\binsur\w+|\bpublic adjusters?\b", re.I)


# a household name that does not say its own kind of business (caseid.SUBNICHE: a pub is no peer for a hotel group)
_KIND = {"marriott": "hotels"}


def says_insurance(name: str) -> bool:
    return bool(_INSURANCE.search(name or ""))


def trait(niche: str | None, case: dict, client: str = "") -> str | None:
    """The plain word for what a client in `niche` (named `client`) and this case's client have in common, or None. Pure."""
    if not niche:
        return None
    words = caseid.wording(case)
    if any(niche == n and rx.search(words) and not rx.search(client) for n, rx in _OTHER_GOODS):
        return None
    if niche == "finance":
        if _INSURANCE.search(words):
            return "insurance" if _INSURANCE.search(client) else "finance and insurance"
        if not re.search(r"financ|\bbank|\bloan|mortgage|accounting|\blend", words, re.I):
            return None                                 # the site tags its insurer "Household services", as it tags a fridge repair
    secs = caseid.case_sectors(case)
    if niche in secs:
        return TRAIT.get(niche)
    return next((word for group, word in SHARED_WORD if niche in group and group & set(secs)), None)


def meets(client: dict, case: dict, service: str | None, fact: str = "") -> str | None:
    """The shared trait when this case may stand as proof next to this NAMED client: the client's own niche is known, the case fits
    it strictly (caseid.fits: sector, kind of business, service) and one plain word is true of both. Else None. Pure."""
    n = client.get("niche")
    word = trait(n, case, client["name"]) if client.get("name") else None
    if not word:
        return None
    ok, _why = caseid.fits(case, n, service, strict=True, client_text=" ".join(
        [client["name"], _KIND.get(client["name"].lower(), ""), fact if client.get("how") == "fact" else ""]))
    return word if ok else None


def shared(case: dict, facts: list[dict], service: str | None = None, text: str | None = None) -> tuple[dict, str] | None:
    """(client, trait) for the first client named in these facts that shares a trait with the case; with `text`, only a client the
    message itself names. None = no honest bridge, so no case in that message. Pure."""
    for h in facts:
        for c in clients_in(h):
            if text is not None and not mentions(text, c["name"]):
                continue
            w = meets(c, case, service, h.get("fact") or "")
            if w:
                return c, w
    return None


def mentions(text: str, name: str) -> bool:
    return bool(re.search(rf"(?<![\w]){re.escape(name.rstrip('.'))}(?![\w])", (text or "").replace("’", "'"), re.I))


# ───────────────────────── the bridge sentence (hand-written, rotated across the campaign: P12 Part E 1) ─────────────────────────
# Glen's "This one comes from home services, the same field as your clients." was the good model. Each names THEIR client and the
# shared field; none says "the kind we know" or "where we've done this" (14 and 7 of 44 chains, mostly untrue).
BRIDGES = [
    "This one comes from {trait}, the same field as {client}.",
    "{client} is close to work we've done in {trait}.",
    "We know {trait} from our own work, and that is {client}'s field.",
    "Our nearest match to {client} is this one, from {trait} as well.",
    "Like {client}, this client of ours is in {trait}.",
    "{client} is in {trait}, and so was this account.",
    "The closest thing we've done to {client} comes from {trait}.",
    "{trait_cap} is what {client} and this client of ours have in common.",
    "For {client}, the fitting example from our side is in {trait}.",
]


# the wordings that also read right with "those clients" in the client's place (the message has just told a fact that names none)
BRIDGES_PLURAL = (0, 4, 7, 8)


def bridge_index(i: int, plural: bool = False) -> int:
    i %= len(BRIDGES)
    return i if not plural or i in BRIDGES_PLURAL else BRIDGES_PLURAL[i % len(BRIDGES_PLURAL)]


def bridge(i: int, client: str, word: str) -> str:
    t = BRIDGES[i % len(BRIDGES)]
    if client.endswith("s") and "{client}'s" in t:
        t = t.replace("{client}'s", "{client}'")
    out = t.format(client=client.rstrip("."), trait=word, trait_cap=word[:1].upper() + word[1:])
    return out[:1].upper() + out[1:]


BRIDGE_RX = re.compile("|".join(
    "(?:" + re.sub(r"\\\{(?:client|trait|trait_cap)\\\}", r"(?:[^.?!\\n]|\\.(?=\\S)){2,80}?", re.escape(b)).replace("'s\\ field", "'s?\\ field") + ")"
    for b in BRIDGES), re.I)
# the untrue all-purpose bridges of P12, and their relatives, whoever writes them
EMPTY_BRIDGE = re.compile(r"\b(?:the kind|the sort|the type)(?: of \w+)? we (?:know|like|do|work)\b|\bwe know best\b|\bwhere we(?:'ve| have) done this\b|"
                          r"\b(?:clients?|accounts?|brands?|businesses|companies|projects?|work) like (?:that|those|this|these)\b[^.,?!\n]{0,30}\b(?:is|are)\b[^.,?!\n]{0,20}\bwe\b", re.I)


_ONLY_BRIDGE = re.compile(r"^\s*(?:(?:and |so )?(?:clients?|accounts?|brands?|businesses|companies|projects?|work|practices|stores|firms)\s+like\b|"
                          r"that(?:'s| is)\b|those are\b|they(?:'re| are)\b|it(?:'s| is)\b|this is\b)", re.I)


def is_empty_bridge(sentence: str) -> bool:
    """The whole sentence is an all-purpose bridge, with no fact of theirs in it. Pure."""
    x = (sentence or "").replace("’", "'")
    return bool(EMPTY_BRIDGE.search(x) and _ONLY_BRIDGE.match(x))


def is_bridge(sentence: str) -> bool:
    return bool(BRIDGE_RX.search((sentence or "").replace("’", "'")))


# ───────────────────────── Part C 1: which niches a text may say in the plural ("your dental clients") ─────────────────────────
ONLY_SERVE = re.compile(r"\b\w+[- ]only\b[^.;]{0,40}\bagency\b|\b(?:only|exclusively|solely) (?:works? with|serves?|for|with)\b|\b(?:works?|serves?)\b[^.;]{0,20}\b(?:only|exclusively|solely)\b|"
                        r"\ball (?:they|we) do\b|\bagency (?:dedicated|devoted) (?:only |exclusively |solely )?to\b", re.I)
_GROUP = re.compile(r"\b(?:law firms|hotels|clinics|practices|manufacturers|contractors|restaurants|flight schools|schools|dealerships|"
                    r"case stud(?:y|ies)(?= (?:including|such|are|include|for))|clients|brands|businesses|organi[sz]ations|companies|stores)\b", re.I)


_MOST_ARE = re.compile(r"\b(?:most|(?:almost |nearly )?all) of their (?:client logos|clients|case studies) are ([a-z][a-z &/-]{2,40})", re.I)
_SEVERAL = re.compile(r"\b(?:several|many|multiple|mostly|dozens? of|two|three|four|five|six|seven|eight|nine|ten|\d+)\b[^.;,]{0,40}$", re.I)


def only_serves(facts: list[dict]) -> list[str]:
    """The niches the agency says are the ONLY ones it serves ("a hotel-only marketing agency", "hotels are all they do"). Pure."""
    out: list[str] = []
    for h in facts:
        t = str(h.get("fact") or "")
        if ONLY_SERVE.search(t) and h.get("kind") in ("clients_niche", "services", "founder_background", "public_voice"):
            nic = claims.niches_named(t)
            if nic and len(claims.families(nic)) == 1 and nic[0] not in out:
                out.append(nic[0])
    return out


def _described(fact: str) -> dict[str, int]:
    """Clients a client fact lists by KIND, without names: "case studies are almost all wellness and health practices: naturopathic
    medicine, mental health therapy, physical therapy ..." -> {medical: 3}; "several law firms" -> {legal: 2}. A plural group noun
    with its industry counts as two clients; one described item as one."""
    out: dict[str, int] = {}
    head, _sep, tail = fact.partition(": ")
    items = [x for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", tail) if x.strip()] if tail else []
    for x in items:
        one = re.sub(r"s\b", "", x)                       # "roofers", "plumbers"
        nic = [n for n, rx in _NAME_RX if rx.search(x) or rx.search(one)] or claims.niches_named(x)
        if nic and not re.search(r"[A-Z](?!VAC\b)", x):
            out[nic[0]] = out.get(nic[0], 0) + 1
    m = _MOST_ARE.search(head)
    if m:                                               # "Most of their client logos are home services: roofers, plumbers ..."
        nic = claims.niches_named(m.group(1))
        if len(claims.families(nic)) == 1:
            out[nic[0]] = max(out.get(nic[0], 0), 2)
    here = clients_in({"fact": fact, "kind": "case_study", "paths": []})
    for m in _GROUP.finditer(head):
        if _VAGUE_LEAD.search(head[: m.end()]):
            break
        near = head[max(0, m.start() - 90): m.end()]
        if here and not (_SEVERAL.search(near) and any(c["niche"] for c in here)):
            continue                                    # its clients are named: the names count, one by one (niche_counts)
        nic = [n for n in claims.niches_named(near) if not here or n in {c["niche"] for c in here}]
        if nic and len(claims.families(nic)) == 1:
            out[nic[0]] = max(out.get(nic[0], 0), 2)
    return out


# words that do not tell two clients apart ("Insurance allied public adjusters" on the site = "Allied Public Adjusters" in the fact;
# "Calbright Online college website" = "Calbright"), or that name nobody ("Healthcare ppc marketing case study", "A leading legal firm")
_NOT_TELLING = set("a an the of and for in on at to by with our their leading local case study studies client website site web design redesign online digital marketing seo ppc "
                   "google ads campaign project success story inc llc co ltd company firm group branding logo image photo insurance legal law medical health healthcare dental "
                   "financial finance clinic hospital school college university real estate restaurant hotel store shop services service agency".split())


def _telling(name: str) -> frozenset[str]:
    return frozenset(x for x in re.findall(r"[a-z0-9]+", name.lower().replace("'", "")) if x not in _NOT_TELLING and not re.fullmatch(r"20\d\d", x))


def _add_name(names: list[tuple[frozenset, str]], name: str, niche: str) -> None:
    """Count this client once: the same telling words (or a part of them) as one already there = the same client."""
    k = _telling(name)
    if k and not any(k <= o or o <= k for o, _n in names):
        names.append((k, niche))


def niche_counts(facts: list[dict], scan: dict | None = None) -> dict[str, int]:
    """{niche: how many clients of theirs are in it} over their client facts and the logos / case studies the site scan listed; each
    name once. Pure."""
    names: list[tuple[frozenset, str]] = []
    out: dict[str, int] = {}
    for h in facts:
        for c in clients_in(h):
            if c["niche"]:
                _add_name(names, c["name"], c["niche"])
        if claims.is_client_fact(h) and not claims.PRESS_FACT.search(h.get("fact") or ""):
            for n, k in _described(str(h.get("fact") or "")).items():
                out[n] = max(out.get(n, 0), k)
    for key in ("client_logos", "case_studies"):
        for x in (scan or {}).get(key) or []:
            x = str(x).strip()
            if x and not claims.is_press_name(x) and len(x) <= 60:
                n = name_niche(x)
                if n:
                    _add_name(names, x, n)
    by: dict[str, int] = {}
    for _k, n in names:
        by[n] = by.get(n, 0) + 1
    for n, k in by.items():
        out[n] = max(out.get(n, 0), k)
    return out


def stated_niches(facts: list[dict], scan: dict | None = None) -> list[str]:
    """Part C 1: the niches a text or a subject may call "your <niche> clients": two or more of their clients are in it (a niche and
    its close kin count together: a pelvic floor therapist and a naturopath are both healthcare), or they say they only serve it."""
    counts = niche_counts(facts, scan)
    only = only_serves(facts)
    kin = lambda n: sum(k for m, k in counts.items() if m == n or any(n in g and m in g for g, _w in SHARED_WORD))  # noqa: E731
    keep = [n for n in counts if kin(n) >= 2]
    return only + sorted((n for n in keep if n not in only), key=lambda n: -counts[n])


# ───────────────────────── Part B 1-2: strong facts, and the names of a mixed list that fit the wave ─────────────────────────
PUBLISHED = re.compile(r"\d[\d,.]*\s*(?:%|x\b)|\bfrom (?:about )?\d[\d,.]* (?:\w+ ){0,3}to \d|\b(?:doubl|tripl|quadrupl)\w+|\b\d+X\b", re.I)


def group_client(h: dict, niche: str | None, stated: list[str]) -> dict | None:
    """Glen's model bridge ("This one comes from home services, the same field as your clients."): a client fact on the wave's niche
    that names nobody ("case studies for personal injury law firms") may still tie to a case through THEIR clients, when that niche is
    one the text may name (Part C 1: stated_niches). Never enough for a one-fact wave (that needs a named client). Pure."""
    if not niche or not claims.is_client_fact(h) or clients_in(h):
        return None
    n = next((x for x in stated if x == niche or any({x, niche} <= g for g, _w in SHARED_WORD)), None)
    if n is None or caseid.family(niche) not in claims.families(claims.niches_named(str(h.get("fact") or ""))):
        return None
    return {"name": "those clients", "niche": n, "how": "group"}


def strong_fact(h: dict, service_key: str | None = None) -> str | None:
    """Part B 1: why this fact is STRONG enough to carry a wave alone ("client" / "result" / "role"), or None. Never a founder's bio,
    "they publish case studies", a field with no name, or a positioning line (none of those names a client or a result). Pure."""
    if h.get("kind") == "hiring":
        role = claims.hiring_service(h.get("fact") or "")
        return "role" if role and (service_key not in ("ppc", "seo") or service_key in role) else None
    if clients_in(h):
        return "client"
    return "result" if claims.is_client_fact(h) and PUBLISHED.search(h.get("fact") or "") else None


def on_niche(h: dict, niche: str | None) -> list[dict]:
    """The clients of a fact that stand in this niche (the same trait word, not only the same broad family). Pure."""
    if not niche:
        return []
    return [c for c in clients_in(h) if c["niche"] and (c["niche"] == niche or any({c["niche"], niche} <= g for g, _w in SHARED_WORD)
                                                        or {c["niche"], niche} <= {"home services", "construction"})]


def told_fact(h: dict, niche: str | None) -> str:
    """Part B 2: the fact as the wave may state it. A list that mixes industries keeps only the clients on the wave's niche, in plain
    words ("They publish case studies for Colorado Advanced Orthopedics."); any other fact is told as stored. Pure."""
    fact = str(h.get("fact") or "")
    cs = clients_in(h)
    mine = on_niche(h, niche)
    if not mine or len(cs) < 2 or len(mine) == len(cs) or PUBLISHED.search(fact):
        return fact
    names = [c["name"].rstrip(".") for c in mine[:3]]
    said = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    paths = " ".join(h.get("paths") or [])
    lead = "They publish client work for" if h.get("kind") == "case_study" or "case_stud" in paths else "Their client logos include"
    return f"{lead} {said}."


# ───────────────────────── Part D 2: names are masked before every check ─────────────────────────
MASK = "Xname"


def name_forms(company: str, *more: str | None) -> list[str]:
    """Every form a company is written in: its name, the short form, a first word that carries a digit ("215" of 215 Marketing, "i5"
    of i5 Web Works), plus the other forms given (its domain). Pure."""
    from . import writing as w
    out = [str(x).strip() for x in (company, *more) if x and str(x).strip()]
    if company:
        out += [w.short_company(company), w.subject_company(company)]
        first = str(company).strip().split(" ")[0]
        if re.search(r"\d", first):
            out.append(first)
    return [x for x in dict.fromkeys(out) if len(x) >= 2]


def client_names(facts: list[dict]) -> list[str]:
    return list(dict.fromkeys(c["name"] for h in facts for c in clients_in(h) if len(c["name"]) >= 3))


def mask(text: str, names: list[str]) -> str:
    """The text with every company and client name replaced by one neutral word, so "215 Marketing" is no unknown number, "i5" no
    lowercase i, "PPC Ninja" no service and "The Honest Company" no industry. A name of one word only as it is written (its own capitals). Pure."""
    out = str(text or "").replace("’", "'")
    for n in sorted({x.replace("’", "'") for x in names if x}, key=len, reverse=True):
        out = re.sub(rf"(?<![\w]){re.escape(n)}(?![\w])", MASK, out, flags=re.I if " " in n else 0)
    return out
