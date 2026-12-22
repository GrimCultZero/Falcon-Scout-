"""IT Force case pages (METRO_PLAN.md Phase 3, step 1): the English cases at itforce.ua/en/cases, with URL, title and tags.

Every case card on the listing pages (/en/cases/, /en/cases/page/2/ ...) carries the case's English URL, its title, its
categories (industries such as "Medicine / Health / Aesthetics" and services such as "PPC contextual advertising"), the
client's country and a one-line task. That is all the chain writer needs, so the listing pages are read and nothing else;
Ukrainian-only cases never appear there and stay unlinked background.

The link a message carries is chosen and attached BY CODE (`best_case`), never written by the model (the locked decision
"Case studies"; DevScout's rule). `metro_case_links` is the store; the KB table is untouched.
"""
from __future__ import annotations

import html as _html
import json
import re
import time
from typing import Callable

from sqlalchemy.orm import Session

from . import case_results
from .db import MetroCaseLink, utcnow

INDEX_URL = "https://itforce.ua/en/cases/"
CASE_URL = re.compile(r"^https://itforce\.ua/en/cases/[a-z0-9-]+/$")
MAX_PAGES = 20
# The site's service categories; every other category is an industry.
SERVICE_CATEGORIES = {"ppc contextual advertising", "seo", "smm", "email", "aso", "development", "by shopify", "horoshop",
                      "web analytics", "website development", "contextual advertising", "targeted advertising"}

_ITEM = re.compile(r'<div class="case__item"\s', re.I)
_LINK = re.compile(r'<a href="([^"]+)" class="case__item-link">(.*?)</a>', re.I | re.S)
_CAT = re.compile(r'<a href="[^"]*" class="case__item-category">(.*?)</a>', re.I | re.S)
_COUNTRY = re.compile(r'<div class="case__additional-country-name">(.*?)</div>', re.I | re.S)
_TASK = re.compile(r'<div class="case__additional-task">(.*?)</div>', re.I | re.S)
_PAGE_N = re.compile(r'/en/cases/page/(\d+)/')


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse_listing(html: str) -> list[dict]:
    """The case cards of one listing page. Pure."""
    out = []
    for block in _ITEM.split(html or "")[1:]:
        m = _LINK.search(block)
        if not m:
            continue
        url = m.group(1).strip()
        if not CASE_URL.match(url):
            continue
        cats = [_txt(c) for c in _CAT.findall(block)]
        services = [c for c in cats if c.lower() in SERVICE_CATEGORIES]
        industries = [c for c in cats if c.lower() not in SERVICE_CATEGORIES]
        c = _COUNTRY.search(block)
        t = _TASK.search(block)
        out.append({"url": url, "title": _txt(m.group(2))[:200], "industry_tags": industries, "service_tags": services,
                    "country": _txt(c.group(1))[:60] if c else None, "task": _txt(t.group(1))[:400] if t else None})
    return out


def last_page(html: str) -> int:
    nums = [int(n) for n in _PAGE_N.findall(html or "")]
    return max(nums) if nums else 1


def fetch_all(fetch: Callable[[str], tuple[int, str, str]], *, sleep: Callable[[float], None] = time.sleep, pace: float = 1.5) -> dict:
    """Read every listing page. `fetch(url) -> (status, final_url, text)` (webscan.http_fetcher)."""
    status, _final, first = fetch(INDEX_URL)
    if not (status and 200 <= status < 300 and first):
        return {"ok": False, "error": f"the cases page did not answer ({status or 'no answer'})", "cases": []}
    cases = parse_listing(first)
    n = min(last_page(first), MAX_PAGES)
    errors = []
    for p in range(2, n + 1):
        sleep(pace)
        st, _f, txt = fetch(f"{INDEX_URL}page/{p}/")
        if st and 200 <= st < 300 and txt:
            cases += parse_listing(txt)
        else:
            errors.append(f"page {p}: {st or 'no answer'}")
    seen, uniq = set(), []
    for c in cases:
        if c["url"] not in seen:
            seen.add(c["url"])
            uniq.append(c)
    return {"ok": True, "pages": n, "cases": uniq, "errors": errors}


def store(s: Session, cases: list[dict]) -> dict:
    """Add new cases, update the tags of known ones (by URL). Never deletes."""
    added = updated = 0
    for c in cases:
        row = s.query(MetroCaseLink).filter_by(url=c["url"]).first()
        vals = {"title": c.get("title"), "industry_tags": ", ".join(c.get("industry_tags") or []) or None,
                "service_tags": ", ".join(c.get("service_tags") or []) or None, "country": c.get("country"), "task": c.get("task")}
        if row is None:
            s.add(MetroCaseLink(url=c["url"], **vals))
            added += 1
        else:
            if any(getattr(row, k) != v for k, v in vals.items()):
                for k, v in vals.items():
                    setattr(row, k, v)
                row.updated_at = utcnow()
                updated += 1
    s.commit()
    return {"added": added, "updated": updated, "total": s.query(MetroCaseLink).count()}


def import_cases(s: Session, fetch=None, **kw) -> dict:
    from .webscan import http_fetcher
    res = fetch_all(fetch or http_fetcher(timeout=20.0), **kw)
    if not res["ok"]:
        return res
    return {**store(s, res["cases"]), "pages": res["pages"], "read": len(res["cases"]), "errors": res["errors"], "ok": True}


def case_dict(c: MetroCaseLink) -> dict:
    split = lambda v: [x.strip() for x in (v or "").split(",") if x.strip()]  # noqa: E731
    try:
        results = json.loads(c.results_json) if getattr(c, "results_json", None) else []
    except ValueError:
        results = []
    tags = {"title": c.title, "industry_tags": split(c.industry_tags), "service_tags": split(c.service_tags)}
    # P13 Part A 1: every result with the service and the exact metric its page ties it to (case_results.py; a page re-read keeps it)
    results = case_results.annotate(c.url, results, case_services(tags)) if isinstance(results, list) else []
    return {"id": c.id, "url": c.url, **tags, "country": c.country, "task": c.task,
            # P8: the case page's client and results, the English wording the writer must use, the sectors it proves, exclusion
            "client_name": getattr(c, "client_name", None), "client_domain": getattr(c, "client_domain", None),
            "client_line": getattr(c, "client_line", None), "results": results,
            "description": getattr(c, "description", None), "description_source": getattr(c, "description_source", None),
            "sectors": split(getattr(c, "sectors", None)),
            "excluded": getattr(c, "excluded_at", None) is not None,
            "excluded_at": c.excluded_at.strftime("%Y-%m-%d") if getattr(c, "excluded_at", None) else None,
            "excluded_reason": getattr(c, "excluded_reason", None),
            "english_url": english_url(c.url), "translated_title": translated_title(c.title)}


# ───────────────────────── P8 (8 Dec): what the case PAGE says ─────────────────────────
# The listing gives title, tags, country and task. The case page itself names the client (a name and its site, even under NDA:
# "fridgefix / https://fridgefix.us/") and the headline results ("Conversions +1405%"). The client is half of a case's IDENTITY
# (caseid.py); a result is the one concrete fact a message may state about the case (Part B 4).
_P_NAME = re.compile(r'class="single-post__top-panel-name">(.*?)</div>', re.I | re.S)
_P_URL = re.compile(r'class="single-post__top-panel-url">(.*?)</div>', re.I | re.S)
_P_LINE = re.compile(r'class="single-post__top-panel-text">(.*?)</div>', re.I | re.S)
_P_TASK = re.compile(r'class="single-post__task-text">(.*?)</div>', re.I | re.S)
_P_STAT = re.compile(r'class="single-post__stats-item-title">.*?<span>(.*?)</span>.*?class="single-post__stats-item-value">(.*?)</div>', re.I | re.S)


def domain_of(url: str | None) -> str | None:
    """'https://www.fridgefix.us/en/' -> 'fridgefix.us'. None for no URL or IT Force's own."""
    u = str(url or "").strip().lower()
    if not u:
        return None
    u = re.sub(r"^[a-z]+://", "", u).split("/")[0].split("?")[0].split(":")[0]
    u = u.removeprefix("www.")
    if not u or "." not in u or u.endswith("itforce.ua"):
        return None
    return u


def parse_case_page(html: str) -> dict:
    """The client and the results one case page shows. Pure."""
    t = html or ""
    pick = lambda rx: (_txt(rx.search(t).group(1)) if rx.search(t) else None) or None  # noqa: E731
    name, url, line, task = pick(_P_NAME), pick(_P_URL), pick(_P_LINE), pick(_P_TASK)
    results = []
    for lab, val in _P_STAT.findall(t):
        lab, val = _txt(lab)[:60], _txt(val)[:30]
        if lab and val and {"label": lab, "value": val} not in results:
            results.append({"label": lab, "value": val})
    return {"client_name": name[:80] if name else None, "client_domain": domain_of(url), "client_line": line[:200] if line else None,
            "task": task[:400] if task else None, "results": results[:6]}


_TITLE_CLIENT = re.compile(r"\bfor (an?|the) (.+)$", re.I)


def description_from_title(title: str | None) -> str | None:
    """P8 Part F 1: the first English wording of a NEW case, from its title ("Google Ads for a flower shop in Canada" -> "a flower
    shop in Canada"); None when the title does not say it plainly or reads as a translation (Oleh then writes it in the list)."""
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    m = _TITLE_CLIENT.search(t)
    if not m or translated_title(t) or re.search(r"[^\x00-\x7f]|[\":;|]|\bproject\b", m.group(2)) or len(m.group(2).split()) > 9:
        return None
    from .writing import PLACES
    what = re.sub(r"\s+in (?:the )?(?:ukraine|kyiv|kharkiv|lviv|odesa|odessa|dnipro)\b.*$", "", m.group(2), flags=re.I)      # Part G 13: no such place
    places = {w for p in PLACES for w in p.split(" ")}
    words = [w if (w.isupper() and len(w) > 1) or re.sub(r"[^a-z]", "", w.lower()) in places else w[0].lower() + w[1:] for w in what.split(" ")]
    what = re.sub(r"\bwebsite$", "site", " ".join(words))
    return f"{'an' if re.match(r'[aeio]', what) else 'a'} {what}" if what else None


def read_case_pages(s: Session, fetch: Callable[[str], tuple[int, str, str]] | None = None, *, sleep: Callable[[float], None] = time.sleep,
                    pace: float = 1.0, only_unread: bool = False, on_page: Callable[[int, int, str], None] | None = None,
                    stopped: Callable[[], bool] | None = None) -> dict:
    """Read every stored case's own page for its client and results (Oleh's "Read the case pages again"). Never touches a
    description that is there, the exclusion or the sectors; never deletes. One short transaction per page, none open across a
    fetch. -> {"read", "failed", "total", "stopped"}"""
    from .webscan import http_fetcher
    fetch = fetch or http_fetcher(timeout=20.0)
    rows = [(r.id, r.url, r.title) for r in s.query(MetroCaseLink).order_by(MetroCaseLink.id).all() if not (only_unread and r.page_read_at)]
    s.rollback()                                   # reads only so far: no transaction stays open across the fetches
    read = failed = 0
    halted = False
    for i, (cid, url, title) in enumerate(rows):
        if stopped and stopped():
            halted = True
            break
        if on_page:
            on_page(i, len(rows), title or url)
        if i and pace:
            sleep(pace)
        st, _final, html = fetch(url)
        row = s.get(MetroCaseLink, cid)
        if row is None or not (st and 200 <= st < 300 and html):
            failed += 1
            continue
        d = parse_case_page(html)
        row.client_name = d["client_name"] or row.client_name
        row.client_domain = d["client_domain"] or row.client_domain
        row.client_line = d["client_line"] or row.client_line
        if d["results"]:
            row.results_json = json.dumps(d["results"], ensure_ascii=False)
        if not row.description:
            d1 = description_from_title(row.title)
            if d1:
                row.description, row.description_source = d1, "from the title"
        row.page_read_at = utcnow()
        s.commit()
        read += 1
    return {"read": read, "failed": failed, "total": len(rows), "stopped": halted}


# ── P8 Part G 14: a case page whose ADDRESS is a Ukrainian / Russian transliteration ("kompleksne-seo-prosuvannya-...") reads badly
# as a raw URL on LinkedIn; P8 Part F 1: a title that reads as a translation ("Online service for masters search"). Both are
# heuristics checked against all 90 stored pages (P8 handoff lists the result).
_TRANSLIT = re.compile(r"(?:^|-)(?:dlya|dlia|dlja|sajt\w*|sajtu|kompleks\w+|prosuv\w*|prosuvannya|prodvizh\w*|nalasht\w*|nalashtuvannia|"
                       r"mahazyn\w*|magazin\w*|reklam\w*|poshuk\w*|poisk\w*|tarhet\w*|targetir\w*|targetov\w*|kontekst\w*|uvelichen\w*|"
                       r"prodazh\w*|pomoshh\w*|vyrobn\w*|virobn\w*|parfum\w*|ahents\w*|okhoron\w*|vantazh\w*|syharet\w*|tovariv|"
                       r"dytiach\w*|mebliv|reselera|godynnyk\w*|nimechchyn\w*|izraili|ssha|trejler\w*|yizhi|alkogol\w*|nulja|tehnik\w*|"
                       r"stomatolog\w*|lazern\w*|epiliats\w*|hidravl\w*|obladnann\w*|kavy|amunitsii|vijskov\w*|peregon\w*|avtivok|"
                       r"zbilshenn\w*|kilkosti|pratsevlasht\w*|kompiuternoi|tekhnik\w*|ievropy|platna|muzychn\w*|muzykal\w*|"
                       r"instrument(?:iv|ov)|optimizac\w*|poslug|dekoruvannya|tary|alyumin\w*|produkcz\w*|dlja|kliient|pidvyshchennia|"
                       r"lyuksov\w*|vzhyvan\w*|kompleksnyj|marketyng|odiahu|kvartyr\w*|zhk|okhoronnoi|instrumentov|shhyo|shho|"
                       r"zajmaietsja|targetirovannaja|reklama|nalashtuvannia|kompleksne)(?=-|$)", re.I)


def english_url(url: str | None) -> bool:
    """False when the case page's address is a transliteration (P8 Part G 14: never a raw link of that kind on LinkedIn)."""
    slug = str(url or "").rstrip("/").rsplit("/", 1)[-1]
    return bool(slug) and not _TRANSLIT.search(slug)


# A title that is a literal translation: words an English speaker does not use that way ("masters" for tradespeople).
_TRANSLATED = re.compile(r"\bmasters? search\b|\bfor masters\b|\bsubject to\b|\bsolvent\b|\btarget for\b|\btargeting setting up\b|"
                         r"\bsetting up for\b|\bpromotion of the\b|\bthe polish\b|\bmusical instruments store\b|\bcontextual advertising\b|"
                         r"\bsearch engines promotion\b|\bseo promotion\b|\bsearch engine promotion\b|\bgoogle ads setting up\b|"
                         r"\bshopping setting up\b|\bthe b2b company\b|\bthe korean\b|\bthe aroma product\b|\bsmm marketing\b", re.I)


def translated_title(title: str | None) -> bool:
    return bool(_TRANSLATED.search(str(title or "")))


# What IT Force sells an agency: delivery of paid search and SEO. A case in those services is the stronger proof.
_OUR_SERVICES = ("ppc contextual advertising", "seo")


def best_case(s: Session, tag: str | None, *, segment: str = "agency", fallback_tags: list[str] | None = None) -> dict | None:
    """The case page a chain attaches, chosen by code: the industry tag (the one the hook writer matched to THEIR clients)
    first, then any fallback tag; among those, a PPC / SEO case first, then a client outside Ukraine (stronger proof for a
    US / Canadian reader), then the newest. None when nothing matches (the chain then carries no link)."""
    # P8 Part F 6: an excluded case is never offered and never linked
    rows = [case_dict(c) for c in s.query(MetroCaseLink).filter(MetroCaseLink.excluded_at.is_(None)).order_by(MetroCaseLink.id.desc()).all()]
    if not rows:
        return None
    for t in [x for x in [tag, *(fallback_tags or [])] if x]:
        hits = [r for r in rows if t.lower() in (x.lower() for x in r["industry_tags"])]
        if hits:
            hits.sort(key=lambda r: (not any(x.lower() in _OUR_SERVICES for x in r["service_tags"]),
                                     (r["country"] or "").lower() == "ukraine", -r["id"]))
            return hits[0]
    return None


# ───────────────────────── P3b: the case matched on the agency's client NICHE and the SERVICE we pitch ─────────────────────────
# Oleh, 27 Nov: "matched on the company's client niche AND the service (PPC/SEO), not on one industry tag", plus a "Change case"
# picker in the lead panel. The site files "SEO search promotion" as a category next to the industries, so a case's services are
# read from its service tags, that category and its title.

# The agency's client niche (webscan.NICHE_WORDS keys, or words in a hook) -> the IT Force case industry tags that prove it.
NICHE_TAGS = {
    "dental": ["Dentistry", "Medicine / Health / Aesthetics"], "medical": ["Medicine / Health / Aesthetics", "Dentistry"],
    "med spa / aesthetics": ["Medicine / Health / Aesthetics", "Cosmetics / Perfumery / Beauty"], "wellness": ["Medicine / Health / Aesthetics", "Cosmetics / Perfumery / Beauty", "Sports Nutrition & Supplements"],
    "legal": ["Legal services"], "home services": ["Household services", "Local business"], "real estate": ["Real estate"],
    "restaurants / hospitality": ["Coffee accessories / Establishments", "Events / Holiday services", "Alcohol-related topics"],
    "e-commerce": ["Online stores", "Shopify"], "saas / tech": ["Online services", "Technology and gadgets"], "b2b": ["B2B", "Industry / Equipment"],
    "beauty": ["Cosmetics / Perfumery / Beauty"], "fashion": ["Clothing", "shoes", "accessories", "Watches"], "fitness": ["Sports Nutrition & Supplements"],
    "automotive": ["Auto", "Tires"], "manufacturing": ["Industry / Equipment", "B2B"], "education": ["Education"],
    "food & beverage": ["Alcohol-related topics", "Coffee accessories / Establishments", "Sports Nutrition & Supplements"],
    # franchise / multi-location: no tag of its own ("Local business" alone matched an Irish pub to a real-estate agency, P3b run)
    "construction": ["Industry / Equipment", "Household services"],
    "entertainment": ["Events / Holiday services", "Online services"], "professional services": ["B2B", "Legal services"],
    "travel": ["Events / Holiday services"], "finance": ["Household services"], "furniture": ["Furniture"], "gifts": ["Flowers / Gifts"],
    "hr / staffing": ["HR agencies"],
}
NICHE_TEXT = {                       # the same niches found in free text (a clients_niche hook, a company industry line)
    "dental": r"dental|dentist", "medical": r"medical|health ?care|clinic|physician|hospital", "med spa / aesthetics": r"med ?spa|aesthetic|plastic surg",
    "wellness": r"wellness", "legal": r"\blegal\b|law firm|lawyer|attorney", "home services": r"home services|hvac|plumb|roofing|landscap|contractor",
    "real estate": r"real estate|realtor|property", "restaurants / hospitality": r"restaurant|hospitality|hotel|cafe|coffee",
    "e-commerce": r"e-?commerce|online stores?|\bdtc\b|\bd2c\b|shopify|retail", "saas / tech": r"\bsaas\b|software|tech compan|startup",
    "b2b": r"\bb2b\b", "beauty": r"beauty|cosmetic|skincare|perfume", "fashion": r"fashion|apparel|clothing|jewel", "fitness": r"fitness|\bgyms?\b|sports nutrition",
    "automotive": r"automotive|car dealer|dealership|\bauto\b", "manufacturing": r"manufactur|industrial|equipment",
    "education": r"education|school|universit", "food & beverage": r"food|beverage|spirits|brewer|drink|snack",
    "franchise / multi-location": r"franchis|multi-location", "construction": r"construction", "entertainment": r"entertainment|gaming|events?\b",
    "professional services": r"professional services|consult", "travel": r"travel|tourism", "finance": r"financ|fintech|insurance|accounting",
    "furniture": r"furniture|home decor|interior", "gifts": r"flowers?|gifts?", "hr / staffing": r"recruit|staffing|\bhr\b",
    # P10 Part A 1 (18 Dec): client words the stored hooks use that mapped to no niche (AGENCY NEXT: "assisted living", "coaching",
    # "mortgage"); the others found on the copy are listed in METRO_HANDOFF.md (P10) and left out on purpose
    "senior living": r"assisted living|senior living|memory care|nursing home|retirement communit",
    "veterinary": r"veterinar|\bvet (?:offices?|clinics?|practices?|hospitals?)",
}
# P10 Part A 1: the same words added to niches that already exist (whole-word starts in claims.NICHE_RX)
NICHE_TEXT["professional services"] += r"|coaching|\bcoach(?:es)?\b"
NICHE_TEXT["finance"] += r"|mortgage|home loans?|credit unions?|\blenders?\b"
NICHE_TEXT["education"] += r"|academ|college|edtech"
NICHE_TEXT["medical"] += r"|chiropract"
_NICHE_TEXT_RX = {k: re.compile(v, re.I) for k, v in NICHE_TEXT.items()}
SERVICE_LABEL = {"ppc": "Google Ads / PPC", "seo": "SEO"}


def niches_in_text(*texts: str) -> list[str]:
    """Niche keys named in free text, most mentioned first."""
    hay = " | ".join(str(t or "") for t in texts)
    hits = [(k, len(rx.findall(hay))) for k, rx in _NICHE_TEXT_RX.items()]
    return [k for k, n in sorted(hits, key=lambda kv: -kv[1]) if n]


def case_services(c: dict) -> set[str]:
    """What a case proves: ppc / seo / social / email / web / aso, from its service tags, the "SEO search promotion" category and its title."""
    tags = " | ".join([*(c.get("service_tags") or []), *(c.get("industry_tags") or [])]).lower()
    title = str(c.get("title") or "").lower()
    out = set()
    if "ppc" in tags or "contextual" in tags or re.search(r"google ads|\bppc\b|performance max|\bpmax\b|google shopping|contextual advertising|search engine marketing|paid advertising", title):
        out.add("ppc")
    if "seo" in tags or re.search(r"\bseo\b|search engine (?:optimi|promotion)|search engines? promotion", title):
        out.add("seo")
    if "targeted advertising" in tags or re.search(r"meta ads|facebook|instagram|targeted|\bsmm\b|tiktok", title):
        out.add("social")
    if "email" in tags or "email" in title:
        out.add("email")
    if "web development" in tags or re.search(r"development", title):
        out.add("web")
    if "aso" in tags:
        out.add("aso")
    return out


# Niches whose clients are local businesses: a "Local business" case fits them; for the others (brands, online stores, SaaS, B2B)
# a local case (a pub, a repair shop) is a weak proof (P3b run on the copy: an Irish pub for a food-brand agency, again).
LOCAL_NICHES = {"dental", "medical", "med spa / aesthetics", "legal", "home services", "real estate", "restaurants / hospitality",
                "franchise / multi-location", "construction", "fitness", "veterinary", "senior living"}
NICHES_COUNTED = 2            # only the agency's two most named client niches count for an automatic match
NORTH_AMERICA = {"usa", "united states", "us", "canada"}


def match_cases(s: Session, niches: list[str], services: set[str] | None = None) -> list[dict]:
    """Every case, ranked for this agency. Score: their client niche (the two named most; the first counts most; a case with the
    niche's main tag counts more; a case that also fits their other niche counts more), the service we pitch (PPC and / or SEO,
    both when both are wanted), a North American client (the readers are US / Canadian agencies), then other non-Ukrainian ones;
    a "Local business" case loses points for a niche that is not local. Each item carries `niche_match`, `service_match`, `why`."""
    want = set(services or {"ppc", "seo"})
    top = [n for n in (niches or []) if n in NICHE_TAGS][:NICHES_COUNTED]
    rows = [case_dict(c) for c in s.query(MetroCaseLink).filter(MetroCaseLink.excluded_at.is_(None)).order_by(MetroCaseLink.id.desc()).all()]
    out = []
    for r in rows:
        tags = {t.lower() for t in r["industry_tags"]}
        hit_niche, score = None, 0
        for rank, n in enumerate(top):
            mapped = [t.lower() for t in NICHE_TAGS.get(n, [])]
            if any(t in tags for t in mapped):
                hit_niche = n
                score = (6 - rank) * 10 + (3 if mapped and mapped[0] in tags else 0)
                if any(any(t.lower() in tags for t in NICHE_TAGS.get(o, [])) for o in top if o != n):
                    score += 2
                if "local business" in tags and n not in LOCAL_NICHES:
                    score -= 3
                break
        svc = case_services(r) & want
        if svc:
            score += 5 + (2 if svc == want and len(want) > 1 else 0)
        country = (r["country"] or "").lower()
        score += 3 if country in NORTH_AMERICA else 0 if country == "ukraine" else 1
        why = []
        if hit_niche:
            why.append(f"their clients: {hit_niche}")
        if svc:
            why.append(" and ".join(SERVICE_LABEL.get(x, x) for x in sorted(svc)))
        out.append({**r, "niche_match": hit_niche, "service_match": sorted(svc), "why": ", ".join(why) or "no match", "_score": score})
    out.sort(key=lambda r: (-r["_score"], -r["id"]))
    for r in out:
        r.pop("_score", None)
    return out


def best_match(s: Session, niches: list[str], services: set[str] | None = None) -> dict | None:
    """The case a wave attaches automatically: it must match BOTH a client niche and the service; otherwise none (a weak case
    is worse than no case; Oleh picks one with "Change case")."""
    ranked = [r for r in match_cases(s, niches, services) if r["niche_match"] and r["service_match"]]
    return ranked[0] if ranked else None


# ───────────────────────── P5 Part 0: a SECOND case must be CLOSE to the client niche ─────────────────────────
# Oleh, 1 Dec: sharing a tag is not enough (FIREBELLY, an agency for food and beverage BRANDS, got "an Irish pub in Switzerland";
# Brian, an agency for law firms, got "Online service for masters search"). CLOSE = all three:
#   1. the case carries the MAIN tag of the agency's main client niche (NICHE_TAGS[niche][0], not any tag of any niche);
#   2. the same kind of client: a local business (a venue, a practice, a repair service) for a local niche, a brand / online
#      business for the others (a pub is a venue, not a food brand);
#   3. one of the services we pitch (PPC / SEO).
# The task's wording was "same niche tag AND a shared service or client type"; with OR the Irish pub passes (it shares SEO with the
# coffee-chain case), so 2 and 3 are both required.
_VENUE = re.compile(r"\b(?:pub|bar|restaurant|cafe|coffee shop|clinic|salon|repair|towing|club|quest rooms?|hotel|agency|center|centre)\b", re.I)
_ONLINE_TAGS = {"online services", "online stores", "shopify", "horoshop"}


def case_client_type(c: dict) -> str:
    """'local' (a venue, a practice, a local service) or 'brand' (a brand, a store, an online service, B2B)."""
    tags = {t.lower() for t in (c.get("industry_tags") or [])}
    if tags & _ONLINE_TAGS and "local business" not in tags:
        return "brand"
    if "local business" in tags or _VENUE.search(str(c.get("title") or "")):
        return "local"
    return "brand"


def niche_client_type(niche: str | None) -> str:
    return "local" if niche in LOCAL_NICHES else "brand"


def close_case(c: dict, niche: str | None, services: set[str] | None = None) -> tuple[bool, str]:
    """(close, why not): may this case stand in an agency's Email 3 as a second case for their client niche? Pure."""
    if not niche or niche not in NICHE_TAGS:
        return False, "no client niche to match"
    main = NICHE_TAGS[niche][0].lower()
    if main not in {t.lower() for t in (c.get("industry_tags") or [])}:
        return False, f"not tagged {NICHE_TAGS[niche][0]} (their main client niche: {niche})"
    want = niche_client_type(niche)
    if case_client_type(c) != want:
        return False, ("a local business, their clients are brands" if want == "brand" else "not a local business like their clients")
    if not (case_services(c) & set(services or {"ppc", "seo"})):
        return False, "not Google Ads / PPC or SEO work"
    return True, ""
