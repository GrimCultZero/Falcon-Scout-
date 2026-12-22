"""P8 (Oleh, 8 Dec): a case is never repeated, and a case fits the message it is in. CODE decides, never the prompt.

CASE IDENTITY (Part A 1). Two stored case pages are the SAME case when
  (a) they are the same client: the same client site on the case page ("fridgefix.us" on both "Google Ads for a Household
      Refrigerator Repair Service" and "Google Ads Optimization for a Refrigeration Equipment Repair website"), or the same client
      name once punctuation is gone ("mst-nutrition" = "mstnutrition"); platform pages (instagram.com, play.google.com) are no
      client and decide nothing; or
  (b) the same KIND OF WORK (one service in common: Google Ads, SEO, social, email, web, ASO) for a NEAR-IDENTICAL client: the
      client words of the two titles (the title minus the service and filler words, stemmed so "refrigerator" = "refrigeration",
      "cosmetics" = "cosmetic") overlap by half or more. To the reader "Google Ads for a cosmetics store" and "Comprehensive
      marketing for a cosmetics store" are the same case twice.
Identity is a pure function of the stored rows (`identities`); groups are joined transitively.

SECTORS (Part D 1). Each case proves a few client sectors (cases.NICHE_TAGS keys): set by hand in case_seed.py for the 90 pages of
15 Dec (a law firm for IT companies is "legal", not "saas / tech"), else read from the case's main industry tags. A track-record
claim ("we've run SEO for law firms") is BACKED only by a stored, not excluded case of that sector AND that service.

THE CASE A MESSAGE CARRIES (Part A 2, E 4, G 13-15): `pick_case` = the closest stored case for the message's client niche (the same
industry FAMILY) AND service, never an excluded one, never an identity the chain or an earlier wave of the lead already linked, a
non-Ukrainian client first; on LinkedIn only a page with an English address (the raw link shows there). None when nothing fits:
a weak case is worse than none.
"""
from __future__ import annotations

import functools
import re

from sqlalchemy.orm import Session

from . import cases
from .db import MetroCaseLink, MetroTouch

PLATFORM_DOMAINS = {"instagram.com", "facebook.com", "play.google.com", "apps.apple.com", "t.me", "tiktok.com", "youtube.com",
                    "linkedin.com", "google.com", "twitter.com", "x.com"}
PLATFORM_NAMES = {"instagram", "facebook", "play", "google", "tiktok", "youtube", "linkedin", "telegram", "nda"}

# words that say what the work was, not whom it was for
_WORK_WORDS = set((
    "google ads adwords ppc seo smm sem aso email emails mailing mailings marketing advertising advert advertisement ads ad targeted "
    "target targeting contextual paid media social facebook instagram meta tiktok search engine engines optimization optimisation "
    "optimizing promotion promoting promote setting setup set up settings scaling scale scaled comprehensive complex integrated "
    "performance max pmax shopping campaign campaigns management service services support development develop website websites site "
    "online store stores shop shops project projects company companies business businesses brand brands platform horoshop shopify "
    "from scratch launch phase during after for of a an the and to in on with by at increase increased sales sale restore "
    "restoring results result growth new local").split())
_ONE_SERVICE = {"ppc", "seo", "social", "email", "web", "aso"}


def _stem(w: str) -> str:
    w = w.lower().strip("'’")
    for suf in ("ations", "ation", "ators", "ator", "ings", "ing", "ists", "ist", "ers", "er", "ies", "es", "s", "ed", "ion", "al"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            w = w[: -len(suf)]
            break
    return w[:8]


@functools.lru_cache(maxsize=1)
def _place_words() -> frozenset[str]:
    """The stemmed place names that say where, not who. Built once (the checks compare every pair of 90 pages)."""
    from .writing import PLACES
    return frozenset({_stem(p) for p in PLACES if " " not in p} | {
        "san", "antonio", "orange", "county", "czech", "republic", "usa", "ukrain", "europ", "kyiv", "kharkiv", "germany", "canada",
        "barcelo", "monaco", "slovaki", "israel", "austral", "switzer", "poland", "online", "pre", "own"})


@functools.lru_cache(maxsize=2048)
def client_words(title: str | None) -> frozenset[str]:
    """The stemmed words of a case title that describe the CLIENT (not the work). Pure.
    'Google Ads for a Household Refrigerator Repair Service' -> {'househol', 'refriger', 'repair'}."""
    words = re.findall(r"[a-z][a-z'’-]+", str(title or "").lower())
    out = set()
    for w in words:
        for part in w.split("-"):
            if part and part not in _WORK_WORDS and len(part) > 2:
                out.add(_stem(part))
    return frozenset(out) - _place_words()


def _client_keys(c: dict) -> set[str]:
    keys = set()
    dom = cases.domain_of(c.get("client_domain")) if c.get("client_domain") else None
    if dom and dom not in PLATFORM_DOMAINS and not any(dom.endswith("." + p) for p in PLATFORM_DOMAINS):
        keys.add("d:" + dom)
        keys.add("n:" + re.sub(r"[^a-z0-9]", "", dom.split(".")[0]))
    name = re.sub(r"[^a-z0-9]", "", str(c.get("client_name") or "").lower())
    if len(name) >= 4 and name not in PLATFORM_NAMES:
        keys.add("n:" + name)
    return keys


def _near(wa: set[str], wb: set[str]) -> bool:
    shared = wa & wb
    # two client words in common ("refrigerator ... repair"), or the whole client in one word on both sides ("cosmetics store");
    # one word of several is not enough ("food truck" is not "trucking company")
    return bool(wa) and bool(wb) and len(shared) / len(wa | wb) >= 0.5 and (len(shared) >= 2 or (len(wa) == 1 and len(wb) == 1))


def same_kind_near_client(a: dict, b: dict) -> bool:
    """Rule (b): one service in common, and the client words of the titles, or of the English descriptions the reader sees,
    overlap by half or more. Pure."""
    if not (cases.case_services(a) & cases.case_services(b) & _ONE_SERVICE):
        return False
    return (_near(client_words(a.get("title")), client_words(b.get("title")))
            or _near(client_words(a.get("description")), client_words(b.get("description"))))


def identities(rows: list[dict]) -> dict[int, str]:
    """{case id: identity key} (the smallest id of its group, "c<id>"). Pure; joins transitively. The answer is kept for the same
    rows (the start checks every stored chain: 90 x 90 pairs per chain took minutes)."""
    key = tuple((r["id"], r.get("title"), r.get("description"), r.get("client_domain"), r.get("client_name"),
                 tuple(r.get("service_tags") or ()), tuple(r.get("industry_tags") or ())) for r in rows)
    if key not in _IDENT_CACHE:
        if len(_IDENT_CACHE) >= 8:
            _IDENT_CACHE.clear()
        _IDENT_CACHE[key] = _identities(rows)
    return dict(_IDENT_CACHE[key])


_IDENT_CACHE: dict[tuple, dict[int, str]] = {}


def _identities(rows: list[dict]) -> dict[int, str]:
    parent = {r["id"]: r["id"] for r in rows}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(x, y):
        a, b = find(x), find(y)
        if a != b:
            parent[max(a, b)] = min(a, b)
    by_key: dict[str, int] = {}
    for r in rows:
        for k in _client_keys(r):
            if k in by_key:
                join(by_key[k], r["id"])
            else:
                by_key[k] = r["id"]
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if find(a["id"]) != find(b["id"]) and same_kind_near_client(a, b):
                join(a["id"], b["id"])
    return {r["id"]: f"c{find(r['id'])}" for r in rows}


def groups(rows: list[dict]) -> list[dict]:
    """Every identity with more than one page: [{"key", "ids", "titles", "why"}] (for the handoff and Settings > Cases)."""
    ident = identities(rows)
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(ident[r["id"]], []).append(r)
    out = []
    for key, rs in sorted(by.items(), key=lambda kv: int(kv[0][1:])):
        if len(rs) < 2:
            continue
        same = []
        for i, a in enumerate(rs):
            for b in rs[i + 1:]:
                k = _client_keys(a) & _client_keys(b)
                if k:
                    d = sorted(x[2:] for x in k if x.startswith("d:")) or sorted(x[2:] for x in k)
                    if d[0] not in same:
                        same.append(d[0])
        near = len(rs) > 1 and (not same or any(same_kind_near_client(a, b) for i, a in enumerate(rs) for b in rs[i + 1:]))
        why = "; ".join(([f"the same client ({', '.join(same)})"] if same else [])
                        + (["the same kind of work for a near-identical client"] if near else []))
        out.append({"key": key, "ids": [r["id"] for r in rs], "titles": [r.get("title") for r in rs], "why": why})
    return out


def all_rows(s: Session, *, with_excluded: bool = True) -> list[dict]:
    q = s.query(MetroCaseLink).order_by(MetroCaseLink.id)
    if not with_excluded:
        q = q.filter(MetroCaseLink.excluded_at.is_(None))
    return [cases.case_dict(c) for c in q.all()]


def identity_map(s: Session) -> dict[int, str]:
    return identities(all_rows(s))


# ───────────────────────── sectors, families, backed claims ─────────────────────────

# The industry FAMILY of a client niche: "the same industry family, different client" (Part A 2); one family per message (Part E 2).
FAMILY = {
    "dental": "health", "medical": "health", "med spa / aesthetics": "health", "wellness": "health", "fitness": "health",
    "legal": "legal", "professional services": "professional services",
    "home services": "home services", "construction": "home services", "solar / energy": "home services",
    "real estate": "real estate",
    "restaurants / hospitality": "food and hospitality", "food & beverage": "food and hospitality", "travel": "travel",
    "e-commerce": "retail", "fashion": "retail", "beauty": "retail", "furniture": "retail", "gifts": "retail",
    "saas / tech": "saas / tech", "b2b": "b2b", "manufacturing": "b2b",
    "automotive": "automotive", "education": "education", "finance": "finance", "entertainment": "entertainment",
    "hr / staffing": "hr / staffing", "franchise / multi-location": "franchise", "nonprofit": "nonprofit", "cannabis": "cannabis",
    "senior living": "health", "veterinary": "veterinary",
}
# How a niche is named in a message (the wave's niche, said plainly)
NICHE_WORDS = {
    "dental": "dental practices", "medical": "medical practices", "med spa / aesthetics": "med spas", "wellness": "wellness businesses",
    "legal": "law firms", "home services": "home services businesses", "real estate": "real estate businesses",
    "restaurants / hospitality": "restaurants and hotels", "hotels": "hotels", "e-commerce": "online stores", "saas / tech": "SaaS companies",
    "b2b": "B2B companies", "beauty": "beauty brands", "fashion": "fashion brands", "fitness": "fitness businesses",
    "automotive": "automotive businesses", "manufacturing": "manufacturers", "education": "schools", "food & beverage": "food and drink brands",
    "construction": "contractors", "entertainment": "entertainment businesses", "professional services": "professional services firms",
    "travel": "travel businesses", "finance": "financial services firms", "furniture": "furniture stores", "gifts": "gift and flower shops",
    "hr / staffing": "staffing agencies", "senior living": "senior living communities", "veterinary": "veterinary practices",
}


def family(niche: str | None) -> str | None:
    return FAMILY.get(str(niche or ""), niche or None)


def case_sectors(c: dict) -> list[str]:
    """The sectors a case proves: the hand-set ones (case_seed), else every niche whose MAIN tag the case carries."""
    if c.get("sectors"):
        return list(c["sectors"])
    tags = {t.lower() for t in c.get("industry_tags") or []}
    return [n for n, ts in cases.NICHE_TAGS.items() if ts and ts[0].lower() in tags]


def backed(rows: list[dict]) -> set[tuple[str, str]]:
    """{(sector, service)} a stored, not excluded case backs; service is "ppc" or "seo" (Part D 1)."""
    out = set()
    for c in rows:
        if c.get("excluded"):
            continue
        for sec in case_sectors(c):
            for svc in cases.case_services(c) & {"ppc", "seo"}:
                out.add((sec, svc))
                # P13: a hotel agency's claim is backed by a hotel case, not by an Irish pub ("We do Google Ads for clients in that field")
                if sec == "restaurants / hospitality" and SUBNICHE[sec].search(f"{wording(c)} {c.get('title') or ''}"):
                    out.add(("hotels", svc))
    return out


def is_backed(pairs: set[tuple[str, str]], niche: str | None, service: str) -> bool:
    """A claim of a track record in this niche and service: a case of that sector, or of the same family when the niche itself is
    a family member nobody tags (dental is backed by a dental case only; "med spa" by a med spa case only)."""
    return bool(niche) and (niche, service) in pairs


def backed_text(pairs: set[tuple[str, str]]) -> str:
    """'legal: SEO; home services: Google Ads; ...' for the prompt."""
    by: dict[str, set[str]] = {}
    for sec, svc in pairs:
        by.setdefault(sec, set()).add(svc)
    lab = {"ppc": "Google Ads", "seo": "SEO"}
    return "; ".join(f"{sec}: {' and '.join(lab[x] for x in sorted(v))}" for sec, v in sorted(by.items()))


# ───────────────────────── the one stored fact about a case (Part B 4) ─────────────────────────
_MONEY = re.compile(r"[$€£₴₪]|\buah\b|\busd\b|\beur\b|\bgbp\b|\bcad\b", re.I)


_RESULT_LABEL = [(re.compile(r"^(?:purchase )?conversions?$", re.I), "conversions"), (re.compile(r"^traffic|^search engine traffic|^organic", re.I), "traffic"),
                 (re.compile(r"^(?:income|revenue|advertising income)$", re.I), "revenue"), (re.compile(r"^transactions?$|^orders$", re.I), "orders"),
                 (re.compile(r"^new users$|^users$|^visitors$", re.I), "new visitors"), (re.compile(r"^(?:avg\.? )?roas", re.I), "ROAS"),
                 (re.compile(r"^growth (?:since|from) the start", re.I), "growth since we started"), (re.compile(r"^sessions$", re.I), "sessions"),
                 (re.compile(r"^views$", re.I), "store page views"), (re.compile(r"^leads$", re.I), "leads")]


SINCE = " since we started"


def told_results(c: dict) -> list[dict]:
    """The results of a case page a message may state, in the page's order: [{"service", "metric", "value", "phrase"}]. Growth in a
    percentage under a plain English label (conversions, traffic, revenue, orders, ROAS ...) or an absolute ROAS; never money, a cost, a
    rate, a ranking count, a share, or a number whose page does not say which service it is of. P10 Part B 3: a "growth since the start"
    result names the metric of the result stored before it. P13 Part A 1: each with the service its page ties it to (case_results.py).
    Pure."""
    out, metric = [], None
    own = cases.case_services(c) & {"ppc", "seo"}
    default = next(iter(own)) if len(own) == 1 else "unknown"
    for r in c.get("results") or []:
        lab, val = str(r.get("label") or "").strip(), str(r.get("value") or "").strip()
        svc, kind = r.get("service") or default, r.get("kind") or ("growth" if val.startswith("+") else "absolute")
        name = next((n for rx, n in _RESULT_LABEL if rx.search(lab)), None)
        if name == "growth since we started":
            name = (metric + SINCE) if metric else None
        elif name:
            metric = name
        if "%" not in val or _MONEY.search(lab + " " + val) or re.search(r"[^\x00-\x7f]", lab + val) or val.startswith("-"):
            continue
        if not name or svc not in ("ppc", "seo", "both") or (own and svc != "both" and svc not in own):
            continue
        if kind != "growth" and not (kind == "absolute" and name == "ROAS"):
            continue
        if r.get("metric"):
            name = r["metric"] + (SINCE if name.endswith(SINCE) else "")
        elif name.startswith("traffic") and svc == "seo":
            name = "organic " + name             # the traffic SEO grew is organic traffic
        val = re.sub(r"(?<=\d)\s+(?=\d)", "", val)          # "+1 171.40%" is one number
        phrase = _phrase(name, val, absolute=kind == "absolute")
        if phrase:
            out.append({"service": svc, "metric": name.replace(SINCE, ""), "value": val, "phrase": phrase})
    return out


def _result_for(c: dict, service: str | None) -> dict | None:
    """The one result a sentence about `service` may carry: the first the page ties to it (or to the whole project). With no single
    service: the first of any."""
    return next((r for r in told_results(c) if service not in ("ppc", "seo") or r["service"] in (service, "both")), None)


SERVICE_DONE = {"ppc": "ran Google Ads", "seo": "ran SEO", "social": "ran social ads", "email": "ran email marketing", "web": "built the site",
                "aso": "ran app store optimization"}

# P9 Part B 5 (16 Dec): a case result reads as a person would say it. "Google Ads for a residential complex developer took conversions
# up 84.97%" (no subject, two decimals) and "conversions grew 1405%" (reads as hype) were the model's. A whole number; above 300%
# "about Nx" (1405% growth = 15.05 times = "about 15x"); never two decimals. The label is the thing that grew (P10 B 3: always a
# metric, never "it").


def _pct(val: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", val or "")
    return float(m.group(0).replace(",", ".")) if m else None


def _phrase(name: str, val: str, *, absolute: bool = False) -> str | None:
    n = _pct(val)
    if n is None:
        return None
    if absolute:                                            # an absolute ROAS: revenue per unit of spend, never "growth"
        x = n / 100
        return f"ROAS reached about {round(x)}x" if x >= 3 else f"ROAS reached {round(n)}%"
    subj, tail = (name[: -len(SINCE)], SINCE) if name.endswith(SINCE) else (name, "")
    amount = f"about {round(1 + n / 100)}x" if n > 300 else f"{round(n)}%"
    return f"{subj} grew {amount}{tail}"


def result_phrase(c: dict, service: str | None = None) -> str | None:
    """The case's one result in plain words, or None: "conversions grew 85%", "conversions grew about 15x", "ROAS grew 50%",
    "ROAS reached about 10x" (an absolute ROAS of 978%). P13: with `service`, only a result its page ties to that service. Pure."""
    r = _result_for(c, service)
    return r["phrase"] if r else None


BOTH_WORDS = "SEO and Google Ads"


def is_combined(c: dict) -> bool:
    """The page is about SEO AND Google Ads for one client."""
    return {"ppc", "seo"} <= cases.case_services(c)


def _combined_phrase(r: dict) -> str:
    """The result of a combined project says whose it is: "organic traffic grew 92%", "conversions from the ads grew about 13x"."""
    if r["service"] != "ppc" or r["metric"].startswith("ad ") or r["metric"] == "ROAS":
        return r["phrase"]
    return r["phrase"].replace(r["metric"], r["metric"] + " from the ads", 1)


def case_sentence(c: dict, service: str | None = None) -> str:
    """P9 Part B 5: THE sentence a message names the case with (code puts the link on its words): "We ran Google Ads for <the
    stored English description>; conversions grew 85%." P13 Part A 1: the number is one the page ties to the service named; a page of
    both services says so ("We ran SEO and Google Ads for a car insurance seller; conversions from the ads grew about 13x.") and carries
    the number of the message's service, or none."""
    own = cases.case_services(c) & {"ppc", "seo"}
    obj = wording(c)
    if not c.get("description"):                 # a page with no description yet: its title "Google Ads for a dental clinic"
        obj = re.sub(r"^.*?\bfor\s+", "", obj, count=1, flags=re.I) if re.search(r"\bfor\s+\S", obj, re.I) else obj
    if is_combined(c):
        r = _result_for(c, service)
        return f"We ran {BOTH_WORDS} for {obj}" + (f"; {_combined_phrase(r)}." if r else ".")
    svc = next(iter(own)) if own else None
    res = result_phrase(c, svc)
    return f"We {SERVICE_DONE[svc] if svc else 'did the marketing'} for {obj}" + (f"; {res}." if res else ".")


def case_fact(c: dict, service: str | None = None) -> str:
    """The stored fact a message states about the case: a result when the page has one (P9: in plain words), else what we did."""
    r = _result_for(c, service)
    if r:
        return _combined_phrase(r) if is_combined(c) else r["phrase"]
    if is_combined(c):
        return f"we ran {BOTH_WORDS}"
    svc = (cases.case_services(c) & ({service} if service in ("ppc", "seo") else {"ppc", "seo"})) or cases.case_services(c)
    return f"we {SERVICE_DONE.get(sorted(svc)[0], 'did the marketing')}" if svc else "what we did, in a few plain words"


def case_numbers(c: dict) -> set[str]:
    """The numbers its TOLD results allow a message to carry (the chain check's number rule), as stored and rounded. P13: a number no
    service of ours owns (a share, web push, a tile its own page contradicts) is not among them."""
    out = set()
    for r in told_results(c):
        for n in re.findall(r"\d[\d,.]*", r["value"]):
            out.add(re.sub(r"[^\d]", "", n))
            out.add(re.sub(r"[^\d]", "", re.split(r"[.,](?=\d)", n)[0]))
        out |= set(re.findall(r"\d+", r["phrase"]))
    return {x for x in out if x}


def _x_or_pct(text: str) -> list[int]:
    return [round(float(n.replace(",", "."))) for n in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:%|x\b|times\b)", text, re.I)]


def sentence_issue(c: dict, sentence: str) -> str | None:
    """P13 Part A 1, the code check: does a sentence that names this case say what its page says? The service named is one the page is
    about (a page of both names both), and a number in it is one the page ties to that service, under its own metric. -> what is wrong,
    or None. Pure."""
    low = (sentence or "").replace("\u2019", "'")
    rest = re.sub(re.escape(wording(c)), " ", low, flags=re.I) if wording(c) else low
    own = cases.case_services(c) & {"ppc", "seo"}
    said = {k for k, rx in (("ppc", r"\bgoogle ads\b|\bppc\b|\bpaid search\b"), ("seo", r"\bseo\b")) if re.search(rx, rest, re.I)}
    lab = {"ppc": "Google Ads", "seo": "SEO"}
    if said - own:
        return f"says {lab[sorted(said - own)[0]]}, but the case page is about {' and '.join(lab[x] for x in sorted(own)) or 'another service'}"
    if len(own) == 2 and len(said) == 1:
        return f'the page is about {BOTH_WORDS} together: say so ("We ran {BOTH_WORDS} for ...")'
    nums = _x_or_pct(rest)
    if not nums:
        return None
    told = told_results(c)
    for n in nums:
        hits = [r for r in told if n in _x_or_pct(r["phrase"]) or n in _x_or_pct(r["value"])]
        if not hits:
            return f"the number {n} is not a result the case page ties to our work"
        noun = lambda r: r["metric"].split(" ")[-1]  # noqa: E731
        fit = [r for r in hits if (r["service"] == "both" or r["service"] in (said or own)) and re.search(rf"\b{re.escape(noun(r))}", rest, re.I)]
        if not fit:
            r = hits[0]
            return f'on the case page {n} is {r["metric"]} from {lab.get(r["service"], "the whole project")}, not what the sentence says'
        if all(r["metric"].startswith(("organic ", "ad ")) for r in fit) and not any(r["metric"].lower() in rest.lower() for r in fit):
            return f'name the exact metric of the page: "{fit[0]["metric"]}"'
        if all("reached" in r["phrase"] for r in fit) and re.search(r"\bgrew\b|\bgrowth\b|\bincreased\b|\brose\b", rest, re.I):
            return f'{fit[0]["metric"]} of {fit[0]["value"]} is where it stood, not growth: "{fit[0]["phrase"]}"'
    return None


def wording(c: dict | None) -> str:
    """The words a message names the case with (the link goes on them): the stored English description, else the title."""
    if not c:
        return ""
    return str(c.get("description") or "").strip() or str(c.get("title") or "").strip()


# ───────────────────────── picking a case ─────────────────────────
_SERVICE_OF = {"ppc": {"ppc"}, "seo": {"seo"}, "both": {"ppc", "seo"}}
# P9 Part B 6 (16 Dec): a construction-equipment STORE went to a home-services agency, because "construction" is in the home
# services family. A niche whose clients sell a SERVICE (plumbers, law firms, clinics, agents) is never matched by a case whose
# client is a store, a supplier or a brand that sells goods: that is another kind of business, whatever its products are for.
SERVICE_NICHES = {"home services", "construction", "solar / energy", "legal", "dental", "medical", "med spa / aesthetics", "wellness",
                  "fitness", "real estate", "restaurants / hospitality", "professional services", "finance", "education", "travel",
                  "hr / staffing", "automotive", "senior living", "veterinary"}
_STORE = re.compile(r"\bonline\b|\be-?commerce\b|\bstores?\b|(?<!coffee )(?<!barber )\bshops?\b|\bsuppliers?\b|\bresellers?\b|"
                    r"\bretailers?\b|\bmarketplace\b|\bbrand\b|\bmakers?\b|\bmanufacturers?\b|\bimporters?\b|\bwholesal", re.I)


def is_store(c: dict) -> bool:
    """The case's client sells goods (an online store, a shop, a supplier, a brand), by its English description. Pure."""
    words = wording(c)
    return bool(_STORE.search(words)) if words else "e-commerce" in case_sectors(c)


# P12 Part E 5: within a broad niche, the kind of client the agency's own facts name (a hotel agency is not a pub's industry)
SUBNICHE = {"restaurants / hospitality": re.compile(r"\bhotels?\b|\bresorts?\b|\bmotels?\b|\blodg(?:e|es|ing)\b|\binns?\b|"
                                                  r"\bb&b\b|\bbed and breakfasts?\b|\bvacation rentals?\b", re.I),
            "automotive": re.compile(r"\bdealers?(?:hips?)?\b|\bcar (?:sales|lots?)\b|\bauto (?:repair|body|shops?)\b|\bcollision\b|"
                                     r"\btires?\b|\bmechanics?\b|\bcar washe?s?\b", re.I)}


_RESTAURANT = re.compile(r"\brestaurants?\b|\bcaf[eé]s?\b|\bpubs?\b|\bbars?\b|\bdiners?\b|\bpizz\w+|\bfood\b|\bdining\b|\bcater\w+|\bkitchens?\b", re.I)


def said_kind(niche: str | None, client_text: str) -> str | None:
    """How the niche is SAID: "hotels" when every client fact of a restaurant / hotel agency is about hotels (the full rewrite of 22 Dec:
    a hotel-only agency was offered help with "a restaurant or hotel account"), else the niche itself. Pure."""
    if niche == "restaurants / hospitality" and SUBNICHE[niche].search(client_text or "") and not _RESTAURANT.search(client_text or ""):
        return "hotels"
    return niche


def too_far(c: dict, niche: str, client_text: str = "") -> str | None:
    """P12 Part E 5 (run 23: a food truck builder as proof for automotive and manufacturing agencies, an Irish pub in Switzerland for
    a hotel agency, an online store for aesthetic medicine products for e-commerce agencies): why a case that FITS the niche by its
    sectors is still too far to be the proof of message 2, or None. Read as the agency reads it: the industries its own words name
    (claims.niches_named; a "store" is only a channel unless the niche is e-commerce itself) must be the niche's family alone, and
    a kind of client their facts name inside a broad niche (hotels) must be the case's kind too. Pure."""
    from .claims import niches_named
    words = wording(c)
    fam = family(niche)
    order = [family(x) for x in niches_named(words)]
    named = set(order)
    if fam == "retail":
        # an online store for an e-commerce agency: a store that names another industry sells THAT industry's goods
        if named - {"retail"}:
            return f"its client ({words}) reads as {sorted(named - {'retail'})[0]}, not {NICHE_WORDS.get(niche, niche)}"
    else:
        # the client is the FIRST industry its words name ("a law firm for IT companies" is a law firm); a "store" is a channel
        first = next((x for x in order if x != "retail"), None)
        if first is not None and first != fam:
            return f"its client ({words}) reads as {first}, not {NICHE_WORDS.get(niche, niche)}"
        named.discard("retail")
    if not named and niche not in case_sectors(c):
        return f"its client ({words}) is only near {NICHE_WORDS.get(niche, niche)}"
    rx = SUBNICHE.get(niche)
    if rx is not None and client_text and rx.search(client_text) and not rx.search(words):
        return f"their clients are {rx.search(client_text).group(0).lower()}, its client ({words}) is not"
    return None


def fits(c: dict, niche: str | None, service: str | None, *, strict: bool = False, client_text: str = "") -> tuple[bool, str]:
    """(fits, why not): may this case stand in a message about this client niche and service? Pure. `strict` (P12 Part E 5, the
    proof of message 2): also not too_far() for their clients (client_text: their client facts); no case is better than a far one."""
    if c.get("excluded"):
        return False, "excluded"
    if not niche:
        return False, "no client niche of theirs to match"
    fam = family(niche)
    secs = case_sectors(c)
    if niche not in secs and fam not in {family(x) for x in secs}:
        return False, f"its client is not {NICHE_WORDS.get(niche, niche)}"
    if strict:
        why = too_far(c, niche, client_text)
        if why:
            return False, "too far for the proof: " + why
    if niche in SERVICE_NICHES and is_store(c):
        return False, f"its client sells goods ({wording(c)}), it is not one of {NICHE_WORDS.get(niche, niche)}"
    if (niche in cases.NICHE_TAGS and cases.niche_client_type(niche) == "brand" and cases.case_client_type(c) == "local"
            and niche not in (c.get("sectors") or [])):
        # P5 Part 0 (kept): a pub is not the same kind of client as food and beverage BRANDS. P10 Part F 2 (Oleh, 18 Dec): a case
        # whose HAND-SET sectors name the niche itself is a fair proof all the same: the coffee shop chain (#74, sectors "restaurants /
        # hospitality, food & beverage") for "SEO for food and drink brands", the car insurance seller (#14, finance) for finance
        return False, "a local business, their clients are brands"
    want = _SERVICE_OF.get(service or "both", {"ppc", "seo"})
    if not (cases.case_services(c) & want):
        return False, "not the service the message is about"
    return True, ""


_ADULT_GOODS = re.compile(r"\balcohol\b|\bcigarettes?\b|\bvape\b", re.I)          # P13: the last choice next to a granola brand


def pick_case(rows: list[dict], ident: dict[int, str], niche: str | None, service: str | None, *, taken: set[str] | None = None,
              linkedin: bool = False, strict: bool = False, client_text: str = "") -> dict | None:
    """The case for one message, or None. Same sector first, then the same family; a non-Ukrainian client first (North America
    best); on LinkedIn only an English address. Never an identity in `taken`."""
    cands = []
    for c in rows:
        ok, _why = fits(c, niche, service, strict=strict, client_text=client_text)
        if not ok or ident.get(c["id"]) in (taken or set()):
            continue
        if linkedin and not c.get("english_url", cases.english_url(c.get("url"))):
            continue
        country = (c.get("country") or "").lower()
        exact = niche in case_sectors(c)
        want = _SERVICE_OF.get(service or "both", {"ppc", "seo"})
        svc_exact = (cases.case_services(c) & {"ppc", "seo"}) == want
        cands.append(((0 if exact else 1, 2 if country == "ukraine" else 0 if country in cases.NORTH_AMERICA else 1,
                       0 if svc_exact else 1, 1 if _ADULT_GOODS.search(wording(c)) else 0, -c["id"]), c))
    cands.sort(key=lambda x: x[0])
    return cands[0][1] if cands else None


def used_identities(s: Session, lead_id: int, cycle: int | None, ident: dict[int, str], *, earlier_only: bool = False) -> dict[str, list]:
    """{identity: [(cycle, step)]} of the cases the lead's touches link (Part A 3, the ledger across waves). earlier_only = only
    the cycles before `cycle` (the waves already over)."""
    q = s.query(MetroTouch).filter(MetroTouch.lead_id == lead_id, MetroTouch.case_link_id.isnot(None), MetroTouch.status != "cancelled")
    if earlier_only and cycle is not None:
        q = q.filter(MetroTouch.cycle < cycle)
    out: dict[str, list] = {}
    for t in q.all():
        k = ident.get(t.case_link_id)
        if k:
            out.setdefault(k, []).append((t.cycle, t.step))
    return out
