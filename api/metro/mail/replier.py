"""WHO wrote a reply. PURE: no database, no network. Ported from DevScout (baba-leada src/utils/replierName.js, item 36b, 11 Dec 2026):
the reply to Jane came from Vincent ("Jane is no longer with our company. I'm Vincent.") and was answered "Hi Jane,".

replier_name(from_name, text, lead_first, company, email) -> {"name", "source", "someone_else", "left_company"}
  name          the replier's first name, or "" when it cannot be told. Never guessed from the address.
  source        "from" (the From display name), "text" (their own words) or ""
  someone_else  the name differs from the lead's first name, or the text says the lead left
Order: 1) the From display name when it is a person (not Sales, Info, Team, the company, an address); 2) the text ("I'm X", "This is X",
"X here", a sign-off name, and the DE/FR/IT/ES forms); 3) "".
"""
from __future__ import annotations

import re
import unicodedata

from .triage import triage_reply


def _fold(s) -> str:
    t = unicodedata.normalize("NFD", str(s or "").strip())
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


ROLE_WORDS = set((
    "sales info information team support contact contacts office admin administrator marketing hr service services noreply no-reply donotreply hello hi "
    "enquiries enquiry inquiries inquiry customer customers client clients accounts account billing finance press media careers jobs recruiting help helpdesk "
    "desk mail email webmaster postmaster mailer daemon reception kontakt vertrieb verkauf einkauf ventas ventes vendite commerciale commercial business bd "
    "partnership partnerships partners procurement purchasing department dept group global international europe usa us america asia china official store "
    "shop company corp inc ltd llc gmbh co the and of global-sales customerservice").split())
NOT_NAMES = set((
    "sorry afraid happy glad interested not out on away currently the a an responsible in with from at back here sure also just still now only unable leaving "
    "writing replying contacting taking looking working reaching responding answering travelling traveling attending going coming based located new part your "
    "our their his her its this that no yes very really pleased delighted thankful grateful available busy aware unsure confused curious head director manager "
    "ceo cto cfo coo cmo vp president founder cofounder co-founder owner engineer lead chief senior junior principal partner assistant "
    "artem oleh oleg falcon "   # our own names: "Hi Artem" is never the replier
    "nicht leider gerne sehr derzeit zurzeit momentan aktuell ab im fur der die das ein eine zustandig desole heureux ravi absent actuellement en le la les un "
    "une responsable spiacente felice lieto assente attualmente il lo gli el los las uno una ausente encantado").split())
SIGNOFF_RE = re.compile(r"^(?:thanks(?: again)?|thank you|many thanks|best(?: regards| wishes)?|kind regards|warm regards|regards|cheers|sincerely|br|brgds|"
                        r"all the best|mit freundlichen gr(?:u|ü)(?:ss|ß)en|freundliche gr(?:u|ü)(?:ss|ß)e|viele gr(?:u|ü)(?:ss|ß)e|beste gr(?:u|ü)(?:ss|ß)e|"
                        r"gr(?:u|ü)(?:ss|ß)e|lg|vg|cordialement|bien (?:a|à) vous|salutations|cordiali saluti|saluti|distinti saluti|saludos(?: cordiales)?|"
                        r"un saludo|atentamente)\b[,.!]?\s*(.*)$", re.I)
UP, LOW = "A-ZÀ-ÖØ-Þ", "a-zß-öø-ÿ"
NAME_WORD = f"[{UP}][{LOW}'\\-]+"
CUES = ["I'm", "I am", "This is", "My name is", "It's", "Ich bin", "Mein Name ist", "Hier ist", "Hier spricht", "Je suis", "Je m'appelle", "Ici", "Sono",
        "Mi chiamo", "Soy", "Me llamo", "Mi nombre es"]


def _cap(w: str) -> str:
    return w[:1].upper() + w[1:].lower() if w else ""


def _co_words(company: str) -> list[str]:
    return [x for x in re.sub(r"[^a-z0-9 ]", " ", _fold(company)).split() if len(x) >= 3]


def as_first_name(word: str, company: str = "") -> str:
    w = re.sub(r"[.,;:!?)]+$", "", str(word or "").strip())
    if not w or re.search(r"[@\d_/\\]", w) or len(w) < 2 or len(w) > 20:
        return ""
    f = _fold(w)
    if f in ROLE_WORDS or f in NOT_NAMES or f in _co_words(company):
        return ""
    return _cap(w)


def person_from_display(display: str | None, company: str = "", email: str = "") -> str:
    """"Vincent Chen" -> "Vincent"; "Sales Team", "Allpowers", an address, "Info" -> ""."""
    d = re.sub(r"<[^>]*>", "", re.sub(r"^[\"']|[\"']$", "", str(display or "").strip())).strip()
    if not d or "@" in d:
        return ""
    if email and _fold(d) == _fold(str(email).split("@")[0]):
        return ""
    d = re.sub(r"\s*[(\[].*?[)\]]\s*", " ", d).strip()
    if "," in d:
        last, _, first = (x.strip() for x in d.partition(","))
        if first and last and " " not in last:
            d = f"{first} {last}"
    words = d.split()
    if not words or len(words) > 4:
        return ""
    if any(re.sub(r"[^a-z-]", "", _fold(w)) in ROLE_WORDS or re.search(r"\d", w) for w in words):
        return ""
    co = re.sub(r"[^a-z0-9 ]", " ", _fold(company)).strip()
    if co and re.sub(r"[^a-z0-9 ]", " ", _fold(d)).strip() == co:
        return ""
    return as_first_name(words[0], company)


def name_from_text(text: str | None, company: str = "") -> str:
    t = str(text or "").replace("\u2018", "'").replace("\u2019", "'").replace("\u02bc", "'")
    if not t:
        return ""
    cues = "|".join(f"[{c[0].upper()}{c[0].lower()}]{re.escape(c[1:])}" for c in CUES)
    for src in (rf"(?<![^\W\d_])(?:{cues})\s+({NAME_WORD})", rf"(?:^|[.!?\n]\s*)({NAME_WORD}) here\b"):
        for m in re.finditer(src, t):
            n = as_first_name(m.group(1), company)
            if n:
                return n
    lines = [x.strip() for x in t.split("\n") if x.strip()]
    for i in range(len(lines) - 1, max(0, len(lines) - 4) - 1, -1):
        m = SIGNOFF_RE.match(lines[i])
        if not m:
            continue
        rest = m.group(1).strip() or (lines[i + 1] if i + 1 < len(lines) else "")
        w = re.match(rf"^({NAME_WORD})(?:\s+{NAME_WORD}){{0,2}}[.!]?$", rest)
        if w:
            n = as_first_name(w.group(1), company)
            if n:
                return n
    if len(lines) > 1:
        last = re.match(rf"^({NAME_WORD})(?:\s+{NAME_WORD})?$", lines[-1])
        if last:
            n = as_first_name(last.group(1), company)
            if n:
                return n
    return ""


def replier_name(*, from_name: str | None = None, text: str | None = None, lead_first: str | None = None, company: str = "",
                 email: str = "") -> dict:
    left = bool(triage_reply(text or "")["left_company"])
    name = person_from_display(from_name, company, email)
    source = "from" if name else ""
    if not name:
        name = name_from_text(text, company)
        source = "text" if name else ""
    first = (str(lead_first or "").split() or [""])[0]
    differs = bool(name and first and _fold(name) != _fold(first))
    return {"name": name, "source": source, "someone_else": differs or left, "left_company": left}


def greeting_name(who: dict, lead_first: str | None = None) -> str:
    """The name to greet: the replier when someone else answered (or "" -> "Hi,"), else the lead's first name. Never the lead's name then."""
    if who.get("someone_else"):
        return who.get("name") or ""
    return who.get("name") or (str(lead_first or "").split() or [""])[0]
