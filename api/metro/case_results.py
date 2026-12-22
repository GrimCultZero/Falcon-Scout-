"""P13 Part A 1 (Oleh, 22 Dec 2026): what each number on a case page BELONGS to. A prospect can open the page and check it.

"We ran Google Ads for an online cosmetics store; traffic grew 92%" was false: page #18 gives +91.58% as ORGANIC traffic. The sentence
took the first stored number whatever service it came from. Now every stored result carries
  * service: "seo" | "ppc" (the section of the page that states it), "both" (stated for the whole project together), "unknown" (the
    page does not say) or "other" (another channel: web push, SMM);
  * metric: the exact thing that grew ("organic traffic", "organic sessions", "ad revenue", "conversions");
  * kind: "growth" | "absolute" | "share" | "conflict" (the tile and the text of the page disagree: no number is told).
`annotate` puts them on the results at READ time (cases.case_dict), by the page's address and the tile's label, so "Read the case
pages again" can never lose them. All 90 pages were read by hand on 22 Dec (METRO_HANDOFF.md, P13, lists every combined or unclear one).

A page that is not in RESULTS: a page of ONE service ties its numbers to that service; a page of both ties them to nothing
("unknown"), so its sentence carries no number until its results are added here.
"""
from __future__ import annotations

SEO, PPC, BOTH, UNKNOWN, OTHER = "seo", "ppc", "both", "unknown", "other"

# {page slug: {tile label (lower case): (service, metric or None = the plain reading of the label, kind or None = by the value)}}
RESULTS: dict[str, dict[str, tuple]] = {
    # ── the six pages that report SEO and Google Ads together
    "seo-ta-google-ads-dlya-poslug-z-dekoruvannya-tary": {               # 7: glass bottle printing
        "sessions": (SEO, "organic sessions", None), "conversions": (PPC, None, "absolute"), "cost per conversion": (PPC, None, "absolute")},
    "kompleksnyj-marketyng-dlya-vyrobnyka-parfumovanyh-": {              # 13: home fragrance ("Results. PPC"); the traffic tile says no channel
        "conversions": (PPC, None, None), "revenue": (PPC, "ad revenue", None), "traffic": (UNKNOWN, None, "absolute")},
    "comprehensive-marketing-seo-ppc-for-an-insurance-c": {              # 14: car insurance; "PPC promotion results" = the ad account
        "traffic (visits/month)": (SEO, "organic traffic", "absolute"), "top 10 requests": (SEO, None, "absolute"), "conversions": (PPC, None, None)},
    "comprehensive-marketing-for-a-cosmetics-store": {                   # 18: cosmetics store
        "traffic": (SEO, "organic traffic", None), "conversions": (PPC, None, None), "income": (SEO, "organic revenue", None)},
    "poshukovij-marketing-dlja-virobnika-parfumovanih-v": {              # 44: home fragrance, the older page
        "income": (PPC, "ad revenue", None), "seo-traffic": (SEO, "organic traffic", "absolute"), "website visibility": (SEO, None, "absolute")},
    "kompleksne-prosuvannia-irlandskoho-pabu-u-shvejtsa": {              # 56: Irish pub: three channels, each its own absolute number
        "seo": (SEO, None, "absolute"), "ppc": (PPC, None, "absolute"), "smm": (OTHER, None, "absolute")},
    # ── one-service pages whose tile says something else than it seems
    "kontekst-mahazynu-kompiuternoi-tekhniky-z-ievropy": {"advertising income": (PPC, "ad revenue", None)},                   # 42
    "google-ads-dlia-mahazyna-dytiachykh-tovariv": {"advertising income": (PPC, "ad revenue", None)},                         # 45
    "kontekstnaja-reklama-s-nulja-dlja-magazina-alkogol": {"roas": (PPC, "ROAS", "absolute")},          # 61: 67 UAH back per 10 spent
    "google-shopping-setting-up-for-an-online-store": {"transactions": (PPC, "orders", "share")},       # 87: 16% of all orders came from it
    "ppc-for-an-online-store-of-bags-and-accessories": {                                                # 89: from web push, not the ads
        "transactions": (OTHER, "orders", "absolute"), "new users": (OTHER, "new visitors", "absolute")},
    "google-ads-for-an-online-tire-store-marangoni": {"conversions": (PPC, None, "conflict")},          # 71: tile +253%, text "16 times"
    "seo-promotion-for-an-online-games-boosting-website": {"growth since the start of work": (SEO, None, "conflict")},     # 64: text says 1.5x
}


def slug_of(url: str | None) -> str:
    return str(url or "").rstrip("/").rsplit("/", 1)[-1]


def _entry(url: str | None) -> dict[str, tuple]:
    s = slug_of(url)
    if not s:
        return {}
    return RESULTS.get(s) or next((v for k, v in RESULTS.items() if len(k) >= 40 and s.startswith(k)), {})


def annotate(url: str | None, results: list[dict], own: set[str]) -> list[dict]:
    """The page's results, each with its service, metric and kind. `own` = the services of the page (cases.case_services). Pure."""
    known = _entry(url)
    mine = own & {SEO, PPC}
    default = next(iter(mine)) if len(mine) == 1 else UNKNOWN
    out = []
    for r in results or []:
        if not isinstance(r, dict):
            continue
        svc, metric, kind = known.get(str(r.get("label") or "").strip().lower(), (r.get("service") or default, r.get("metric"), r.get("kind")))
        value = str(r.get("value") or "").strip()
        out.append({**r, "service": svc, "metric": metric, "kind": kind or ("growth" if value.startswith("+") else "absolute")})
    return out
