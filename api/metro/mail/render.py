"""The email as it goes out. PURE (no database, no network, no clock unless passed in).

P5 item 7 (Oleh, 1 Dec; METRO_PLAN 32): the case is a HYPERLINK on natural words inside the message, not a bare URL under the
signature. Every email is multipart/alternative:
  * text/plain: the message as written, with the case sentence "Here's a similar case: <natural title> (<url>)." in it;
  * text/html: the same words, minimal (paragraphs only: no images, no styling, no tracking, no unsubscribe pixel), the natural
    title an <a href> to the case page.
The chain writer stores an email the P4d way (the model's text, then the line "<case title>: <url>" that CODE appended). This module
turns that line into the sentence, so drafts written before P5 get the link too and the model never writes a URL. When the model's
own text already names the case (the agency Email 3: "One more from our side ... <case title>"), that phrase becomes the anchor and
no sentence is added. LinkedIn messages are not built here: LinkedIn cannot carry a hyperlink, it keeps "<case title>: <url>".
"""
from __future__ import annotations

import html
import re
import uuid
from email.message import EmailMessage
from email.utils import format_datetime, formataddr, make_msgid
from datetime import datetime, timezone

ADDRESS = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")
A_OPEN, A_CLOSE = "\x02", "\x03"          # the anchor phrase, while the text is being built
LEADIN = {"value": "Here's another one of ours: ", "value4": "Here's another one of ours: "}
LEADIN_DEFAULT = "Here's a similar case: "
# words that keep their capital in a natural title: brands, services, places after "in"
KEEP_CAPS = {"google", "ads", "seo", "ppc", "smm", "meta", "facebook", "instagram", "tiktok", "shopify", "youtube", "linkedin", "amazon",
             "usa", "us", "uk", "eu", "it", "b2b", "nft", "crm", "ai", "pmax", "horoshop", "woocommerce", "wordpress", "ukraine", "canada",
             "australia", "switzerland", "israel", "spain", "poland", "germany", "kharkiv", "kyiv", "barcelona", "europe", "america",
             "irish", "american", "canadian", "british", "european", "ukrainian", "swiss", "australian", "german", "polish", "spanish"}


def valid_address(a: str | None) -> bool:
    a = str(a or "").strip()
    return bool(a) and len(a) <= 254 and "\n" not in a and "\r" not in a and bool(ADDRESS.match(a))


def header_safe(v: str | None) -> bool:
    return "\r" not in str(v or "") and "\n" not in str(v or "")


def natural_title(title: str) -> str:
    """A case page title as words inside a sentence: "Google Ads for a Household Refrigerator Repair Service" ->
    "Google Ads for a household refrigerator repair service" (brands, services and places keep their capitals)."""
    words = str(title or "").strip().rstrip(".").split()
    out, after_in = [], False
    for i, w in enumerate(words):
        core = re.sub(r"[^\w-]", "", w)
        if i == 0 or after_in or core.lower() in KEEP_CAPS or (core.isupper() and len(core) > 1) or not core[:1].isupper():
            out.append(w)
        else:
            out.append(w[0].lower() + w[1:])
        if w.lower() in ("in", "from") and i > 0:
            after_in = True
        elif after_in and not core[:1].isupper():
            after_in = False
    return " ".join(out)


def split_case_line(body: str, case: dict | None) -> str:
    """The body without the case line code appended ("<title>: <url>" or the bare URL as its own last paragraph)."""
    text = str(body or "").replace("\r\n", "\n").rstrip()
    if not case or not case.get("url"):
        return text
    paras = text.split("\n\n")
    if paras and case["url"] in paras[-1] and len(paras[-1].split()) <= 30 and "\n" not in paras[-1].strip():
        return "\n\n".join(paras[:-1]).rstrip()
    return text


def _is_signoff(p: str) -> bool:
    p = p.strip()
    return bool(p) and "\n" not in p and len(p.split()) <= 4 and not p.endswith(("?", ".", "!", ":"))


def with_case(text: str, case: dict | None, job: str | None = None) -> str:
    """Put the case into the message as an anchor phrase (marked A_OPEN ... A_CLOSE). Pure."""
    if not case or not case.get("url"):
        return text
    title = str(case.get("title") or "").strip()
    nat = natural_title(title)
    # P8 Part F 1: the message names the case in its stored English description (the link goes on those words); the title and
    # its natural form are found too (drafts written before P8)
    for phrase in (str(case.get("description") or "").strip(), title, nat):
        if phrase:
            m = re.search(re.escape(phrase), text, re.I)
            if m:                              # the model named the case itself: that phrase is the link
                return text[:m.start()] + A_OPEN + text[m.start():m.end()] + A_CLOSE + text[m.end():]
    paras = text.split("\n\n")
    # a draft that does not name its case gets the old lead-in sentence (P5); the P8 chain check flags it ("case_wording")
    sentence = (LEADIN.get(job or "", LEADIN_DEFAULT)) + A_OPEN + (str(case.get("description") or "").strip() or nat) + A_CLOSE + "."
    at = len(paras)
    if paras and _is_signoff(paras[-1]):
        at -= 1                                # before the sign-off
        if at >= 2 and paras[at - 1].rstrip().endswith("?"):
            at -= 1                            # and before the closing question, so the question stays last
    paras.insert(max(1, at), sentence)
    return "\n\n".join(paras)


def apply_signature(text: str, signature: str | None) -> str:
    """The signature from Settings replaces the one-line sign-off ("Artem") the chain ends with; with no sign-off it is added."""
    sig = str(signature or "").replace("\r\n", "\n").strip()
    if not sig:
        return text
    paras = text.rstrip().split("\n\n")
    if paras and _is_signoff(paras[-1]):
        paras = paras[:-1]
    return "\n\n".join(paras + [sig])


def render(body: str, case: dict | None = None, *, job: str | None = None, signature: str | None = None) -> tuple[str, str]:
    """(plain text, html) of one email."""
    marked = apply_signature(with_case(split_case_line(body, case), case, job), signature)
    url = (case or {}).get("url") or ""
    plain = marked.replace(A_OPEN, "").replace(A_CLOSE, f" ({url})" if url else "")
    out = []
    for p in marked.split("\n\n"):
        h = html.escape(p, quote=True)
        if url:
            h = h.replace(A_OPEN, f'<a href="{html.escape(url, quote=True)}">').replace(A_CLOSE, "</a>")
        out.append("<p>" + h.replace("\n", "<br>\n") + "</p>")
    doc = "<!DOCTYPE html>\n<html><body>\n" + "\n".join(out) + "\n</body></html>\n"
    return plain, doc


def preview_segments(body: str, case: dict | None = None, *, job: str | None = None, signature: str | None = None) -> list[dict]:
    """The email for the review card as it will look: [{"text"} | {"link", "href"}], paragraphs split by {"br": 2}."""
    marked = apply_signature(with_case(split_case_line(body, case), case, job), signature)
    segs: list[dict] = []
    for part in re.split(f"({A_OPEN}[^{A_CLOSE}]*{A_CLOSE})", marked):
        if part.startswith(A_OPEN):
            segs.append({"link": part[1:-1], "href": (case or {}).get("url")})
        elif part:
            segs.append({"text": part})
    return segs


def new_message_id(from_addr: str) -> str:
    dom = (from_addr.split("@")[-1] if "@" in from_addr else "localhost").strip().lower() or "localhost"
    return make_msgid(idstring=uuid.uuid4().hex[:16], domain=dom)


def reply_subject(root_subject: str) -> str:
    s = re.sub(r"^\s*((re|fwd?|aw)\s*:\s*)+", "", str(root_subject or ""), flags=re.I).strip()
    return f"Re: {s}" if s else "Re:"


def build_message(*, from_addr: str, from_name: str | None, to_addr: str, subject: str, plain: str, html_doc: str,
                  message_id: str, in_reply_to: str | None = None, references: list[str] | None = None,
                  now: datetime | None = None) -> EmailMessage:
    """RFC 5322 message: multipart/alternative (text/plain first, then text/html), own Message-ID, threading headers."""
    for v in (from_addr, to_addr, subject, from_name or "", message_id, in_reply_to or ""):
        if not header_safe(v):
            raise ValueError("a header holds a line break (header injection)")
    m = EmailMessage()
    m["From"] = formataddr((from_name, from_addr)) if from_name else from_addr
    m["To"] = to_addr
    m["Subject"] = subject
    m["Date"] = format_datetime(now or datetime.now(timezone.utc))
    m["Message-ID"] = message_id
    if in_reply_to:
        m["In-Reply-To"] = in_reply_to
        m["References"] = " ".join(dict.fromkeys([*(references or []), in_reply_to]))
    m["MIME-Version"] = "1.0"
    m.set_content(plain, subtype="plain", charset="utf-8")
    m.add_alternative(html_doc, subtype="html", charset="utf-8")
    return m
