"""P7 Part C: the FIXED wordings of the mini-audit draft (METRO_PLAN Phase 6 item 3), kept in ONE file so the team can edit them
without touching code. audit.py fills the "found" lines with STORED values only; the "why" and "quick win" lines are fixed per
finding type and carry no numbers (no invented figure ever reaches a client). The P4d voice rules apply (writing.lint_message is
run over every line here by tests/metro/test_metro_p7c.py): plain words, no hype, no staged scenes, no tidy morals, one point each.

Each finding type:
  found  - the line under "What we found"; {placeholders} come from the stored fact named in audit.py
  why    - "Why it matters", in plain words
  win    - the quick win (the 3 with the lowest rank are picked); None = never a quick win
  rank   - order of the quick wins (lower first)
"""

FINDINGS = {
    "ads_no_tag": {
        "found": "Google Ads Transparency lists {ads} for {target}, and no Google Ads tag or Tag Manager was found on the pages we read.",
        "why": "Ads without a conversion tag are bid on clicks, not on the people who call or book.",
        "win": "Add the Google Ads conversion tag, or import the analytics key events, so bidding learns from real leads.",
        "rank": 1,
    },
    "no_analytics": {
        "found": "No Google Analytics 4 or Tag Manager code was found on the pages we read ({pages}).",
        "why": "Without analytics nobody can tell which visits turn into calls or bookings, so ad and SEO spend is judged by feel.",
        "win": "Install Google Analytics 4 through Tag Manager and mark calls, forms and bookings as key events.",
        "rank": 2,
    },
    "slow_mobile": {
        "found": "PageSpeed gives the home page a mobile score of {score}{lcp}.",
        "why": "A slow mobile page loses visitors before they reach the phone number, and paid clicks are charged all the same.",
        "win": "Compress the largest images and defer the scripts on the main landing page, then measure again.",
        "rank": 3,
    },
    "no_booking": {
        "found": "No contact form, booking tool or call-to-action button was found on the pages we read ({pages}).",
        "why": "A visitor who is ready to act needs one obvious next step on the page.",
        "win": "Put one clear booking or call button at the top of the main pages.",
        "rank": 4,
    },
    "no_gbp": {
        "found": "No Google Business Profile was found for {target}.",
        "why": "For a local search the map and the profile are usually seen before the website.",
        "win": "Claim or create the Business Profile with the right category, hours, phone and photos.",
        "rank": 5,
    },
    "gbp_unclaimed": {
        "found": "The Google Business Profile \"{name}\" does not look claimed.",
        "why": "On an unclaimed profile the owner cannot answer reviews, and anyone can suggest edits.",
        "win": "Claim the profile and check its category, hours and phone.",
        "rank": 6,
    },
    "low_rating": {
        "found": "Google shows a rating of {rating} from {reviews} for \"{name}\".",
        "why": "People compare the stars with the businesses next to yours on the map before they click.",
        "win": "Reply to the critical reviews and fix the issue they keep naming.",
        "rank": 7,
    },
    "few_reviews": {
        "found": "Google shows {reviews} for \"{name}\" (rating {rating}).",
        "why": "People compare the review count with the businesses next to yours on the map.",
        "win": "Ask each happy customer for a review right after the job, with a direct link.",
        "rank": 8,
    },
    "no_search_ads": {
        "found": "Google Ads Transparency shows no ads for {target}.",
        "why": "Someone searching for this service right now sees other businesses first in the paid results.",
        "win": "Test a small search campaign on the phrases that bring calls, with a tight area and schedule.",
        "rank": 9,
    },
    "no_meta_description": {
        "found": "The home page has no meta description.",
        "why": "Google then writes the text under your result itself, from whatever it finds on the page.",
        "win": "Write a one-line description for the home page and each main service page.",
        "rank": 10,
    },
    "no_location_pages": {
        "found": "No page about a town or area served was found ({service_pages} service pages read).",
        "why": "A search with a town name is matched with a page about that town.",
        "win": "Add a page for each main town or area you serve, with real details for each one.",
        "rank": 11,
    },
    "stale_blog": {
        "found": "The newest dated blog post we found is from {newest}.",
        "why": "Fresh pages that answer customers' questions give search more ways to find the business.",
        "win": "Answer one common customer question a month in a short post.",
        "rank": 12,
    },
    "no_blog": {
        "found": "No blog or articles section was found on the site.",
        "why": "Pages that answer customers' questions give search more ways to find the business.",
        "win": "Answer one common customer question a month in a short post.",
        "rank": 13,
    },
    "hiring_ppc": {
        "found": "LinkedIn Jobs lists an opening: {title}.",
        "why": "A new hire starts faster with clean tracking and a clear account history.",
        "win": None,
        "rank": 99,
    },
}

# Facts that are worth a line under "What we found" but are not a gap (no why, no quick win).
INFO = {
    "ads_running": "Google Ads Transparency lists {ads} for {target}.",
    "gbp_ok": "Google Business Profile \"{name}\": rating {rating} from {reviews}.",
    "fast_mobile": "PageSpeed gives the home page a mobile score of {score}{lcp}.",
    "analytics_found": "Found on the pages we read: {tags}.",
}

# "Check by hand before sending": always on the list (the scan cannot see these).
BY_HAND = {
    "ahrefs": "Ahrefs: organic keywords, the traffic trend and backlinks (Metro has no Ahrefs reading for them).",
    "ahrefs_stored": "Ahrefs: Metro has a reading; check the numbers again on the day you send.",
    "pagespeed": "Page speed: run PageSpeed Insights on the home page and the main landing page.",
    "pagespeed_stored": "Page speed: run PageSpeed Insights again on the day you send (the score moves from day to day).",
    "search_console": "Search Console: impressions, clicks and queries, if they give us access.",
    "live_site": "Open the live site and check every line above against it before sending.",
}

NOT_CHECKED = "Not checked yet"
NO_WINS = "No quick win yet: nothing we checked shows a gap. Go through the by-hand checks first."
