"""The inbox sweep (METRO_TASK P5 A4; DevScout mailSweep.js, replyTriage.js, autoReply.js): IMAP, read-only, every 15 minutes while
the app runs and on the "Check the inbox" button. Each new INBOX message is classified (triage.classify) and matched to a lead:
first by In-Reply-To / References against the Message-IDs we stored, then by the sender's address.

  * a real REPLY stops every channel for that company (accounts.stop_company) and creates / updates the company's CRM card;
  * an AUTO-REPLY (out of office ...) is recorded and stops nothing;
  * a HARD BOUNCE (5.x.x) suppresses that ADDRESS only (hard, scope address), never the company; the address is marked invalid;
    a soft bounce or a report without a code is recorded and acted on by nobody (DevScout: wording never decides a bounce);
  * an OPT-OUT ("remove me", "not interested", "unsubscribe" ... five languages) puts the person on the hard suppression list
    (address, profile, member id), stops the company, and gets NO CRM card.
A reply to one of Oleh's TEST sends (to his own address) is ignored: a test never stops a real lead. Each message is handled once
(its Message-ID in metro_replies). `record_inbound` is shared with the LinkedIn reply check (Part B).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from sqlalchemy.orm import Session

from .. import accounts
from ..db import MetroLead, MetroReply, MetroSendLog, MetroSender, MetroTouch, get_engine, utcnow
from ..suppression import add_entries
from . import mailboxes, triage
from . import transport as tr

MSGID_RX = re.compile(r"<[^<>\s]+@[^<>\s]+>")
HOT = re.compile(r"\b(call|meeting|meet|zoom|teams|demo|schedule|estimate|quote|proposal|pricing|prices?|budget)\b", re.I)


def _text_of(msg: EmailMessage) -> str:
    parts = []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ct = part.get_content_type()
        if part.is_multipart():
            continue
        try:
            if ct in ("text/plain", "message/delivery-status") or ct.startswith("text/rfc822"):
                payload = part.get_payload(decode=True)
                parts.append(payload.decode(part.get_content_charset() or "utf-8", "replace") if isinstance(payload, bytes) else str(part.get_payload()))
            elif ct == "text/html" and not any(p.get_content_type() == "text/plain" for p in msg.walk()):
                payload = part.get_payload(decode=True) or b""
                parts.append(re.sub(r"<[^>]+>", " ", payload.decode(part.get_content_charset() or "utf-8", "replace")))
        except Exception:                                   # noqa: BLE001 - a broken part is skipped, never fatal
            continue
    for part in msg.walk() if msg.is_multipart() else []:   # delivery-status sub-headers are message parts on some servers
        if part.get_content_type() == "message/delivery-status":
            for sub in part.get_payload() if isinstance(part.get_payload(), list) else []:
                parts.append("\n".join(f"{k}: {v}" for k, v in sub.items()))
        if part.get_content_type() == "message/rfc822":
            for sub in part.get_payload() if isinstance(part.get_payload(), list) else []:
                parts.append("\n".join(f"{k}: {v}" for k, v in sub.items() if k.lower() in ("message-id", "to", "subject")))
    return "\n".join(parts)


def parse(msg: EmailMessage) -> dict:
    headers = {k.lower(): str(v) for k, v in msg.items()}
    refs = MSGID_RX.findall(" ".join([headers.get("in-reply-to", ""), headers.get("references", "")]))
    try:
        at = parsedate_to_datetime(headers.get("date", "")).astimezone().replace(tzinfo=None) if headers.get("date") else None
    except (TypeError, ValueError):
        at = None
    return {"from": headers.get("from", ""), "from_addr": parseaddr(headers.get("from", ""))[1].lower(), "subject": headers.get("subject", ""),
            "headers": headers, "content_type": headers.get("content-type", msg.get_content_type()), "text": _text_of(msg),
            "message_id": (MSGID_RX.findall(headers.get("message-id", "")) or [None])[0], "refs": refs, "at": at}


def _lead_by_message_ids(s: Session, ids: list[str]) -> tuple[MetroLead | None, bool]:
    """(lead, is_test): the lead whose email we sent with one of these Message-IDs."""
    for mid in reversed(ids):
        t = s.query(MetroTouch).filter(MetroTouch.message_id == mid).first()
        if t is not None:
            return s.get(MetroLead, t.lead_id), False
        lg = s.query(MetroSendLog).filter(MetroSendLog.message_id == mid, MetroSendLog.channel == "email").first()
        if lg is not None:
            return (s.get(MetroLead, lg.lead_id) if lg.lead_id else None), lg.idempotency_key.startswith("emailtest:")
    return None, False


def _lead_by_address(s: Session, addr: str) -> MetroLead | None:
    if not addr:
        return None
    rows = s.query(MetroLead).filter(MetroLead.email.ilike(addr)).all()
    sent = [l for l in rows if s.query(MetroTouch.id).filter(MetroTouch.lead_id == l.id, MetroTouch.channel == "email",
                                                              MetroTouch.status.in_(("sent", "unconfirmed"))).first()]
    return (sent or rows or [None])[0]


def suggest_temperature(tag: str | None, text: str) -> str:
    if tag == "interested" and HOT.search(text or ""):
        return "hot"
    if tag in ("interested", "question"):
        return "warm"
    return "cold"


def record_inbound(s: Session, lead: MetroLead, *, channel: str, kind: str, message_id: str | None = None, snippet: str = "",
                   tag: str | None = None, received_at: datetime | None = None, detail: str = "", from_name: str | None = None,
                   from_addr: str | None = None) -> dict:
    """Store one inbound event and act on it (see the module docstring). Returns what it did. Idempotent by message_id."""
    if message_id and s.query(MetroReply.id).filter(MetroReply.message_id == message_id, MetroReply.channel == channel).first():
        return {"duplicate": True}
    did: dict = {"lead_id": lead.id, "kind": kind}
    stopped = None
    extra: dict = {}
    if kind == "reply":
        stopped = accounts.stop_company(s, lead, f"replied by {channel}")
        # P11 Part B (DevScout 36a/36b/36d/39): the triage's signals and who wrote it, read from the stored text (every caller)
        from .. import crm
        from . import replier
        tr = triage.triage_reply(snippet)
        tag = tag or tr["tag"]
        who = replier.replier_name(from_name=from_name, text=snippet, lead_first=lead.first_name or (lead.full_name or "").split(" ")[0],
                                   company=getattr(lead, "company_name", "") or "", email=from_addr or lead.email or "")
        extra = {"review": tr["review"], "left_company": tr["left_company"], "points_elsewhere": tr["points_elsewhere"],
                 "in_house": tr["in_house"], "replier": who, "from_name": from_name, "triage_version": triage.TRIAGE_VERSION}
        at = received_at or utcnow()
        if crm.is_no(tag, tr["points_elsewhere"], tr["left_company"], None if not who.get("someone_else") else who):
            # DevScout 39: a no (or a wrong person with no new contact) makes no card; an untouched card is archived, a touched one asks
            did["crm_no"] = crm.on_no(s, lead, at) or "none"
        else:
            # P6 Part E: one card per company (crm.on_reply): made, moved from Prospect to Replied, or brought back from the archive;
            # Oleh's temperature, next step and notes are never touched
            c = crm.on_reply(s, lead, channel=channel, at=at, snippet=snippet, tag=tag, suggested=suggest_temperature(tag, snippet))
            s.flush()
            crm.reply_extras(s, c, lead, tag=tag, at=at, who=who, points=tr["points_elsewhere"], left_company=tr["left_company"],
                             from_addr=from_addr)
            did["crm_card"] = True
    elif kind == "opt_out":
        stopped = accounts.stop_company(s, lead, f"opted out by {channel}")
        from .. import crm
        if crm.on_opt_out(s, lead):                        # no card ever; a Prospect / earlier card is archived, history kept
            did["crm_card_archived"] = True
        entries = [{"kind": "email", "value": lead.email, "reason": f"opt-out ({channel})"}] if lead.email else []
        if lead.profile_url:
            entries.append({"kind": "profile_url", "value": lead.profile_url, "reason": f"opt-out ({channel})"})
        if lead.member_id:
            entries.append({"kind": "member_id", "value": lead.member_id, "reason": f"opt-out ({channel})"})
        if entries:
            add_entries(s, entries, source=f"metro {channel} opt-out", strength="hard")
            _harden(s, entries)
        did["suppressed"] = len(entries)
    elif kind == "bounce":
        if lead.email:
            ent = [{"kind": "email", "value": lead.email, "reason": f"hard bounce {detail}".strip()}]
            # P11 Part B (DevScout 35b): "Message blocked" = the receiving server refuses us: the whole DOMAIN stops, every campaign
            from . import bounces
            bk = bounces.bounce_kind(snippet)
            dom = bounces.company_stop_domain(bk, lead.email)
            if dom:
                ent.append({"kind": "domain", "value": dom, "reason": "domain blocks our mail (Message blocked)"})
                did["domain_stopped"] = dom
            add_entries(s, ent, source="metro bounce", strength="hard")
            _harden(s, ent)
            lead.email_status = "invalid"
            did["suppressed_address"] = lead.email
            did["bounce_kind"] = bk
    s.add(MetroReply(lead_id=lead.id, channel=channel, kind=kind, received_at=received_at or utcnow(), message_id=message_id,
                     snippet=(snippet or "")[:1000], stopped_json=__import__("json").dumps({**(stopped or {}), "tag": tag, "detail": detail, **extra}, ensure_ascii=False)))
    s.flush()
    if stopped:
        did["stopped"] = stopped
    return did


def _harden(s: Session, entries: list[dict]) -> None:
    """An entry that was already there as SOFT ("previously contacted") becomes hard: an opt-out or a bounce is never-contact."""
    from ..db import MetroSuppression
    from ..suppression import normalize
    for e in entries:
        v = normalize(e["kind"], e.get("value"))
        for r in s.query(MetroSuppression).filter(MetroSuppression.kind == e["kind"], MetroSuppression.value == v).all():
            if (r.strength or "hard") != "hard":
                r.strength, r.reason = "hard", e.get("reason") or r.reason


def sweep_mailbox(s: Session, m: MetroSender, *, transport=None, now: datetime | None = None) -> dict:
    cfg = mailboxes.config(m)
    pw = mailboxes.password(m.id)
    if not pw:
        return {"mailbox": cfg.get("address"), "skipped": "no password"}
    t = transport or tr.FACTORY(cfg, pw)
    first = s.query(MetroSendLog.attempted_at).filter(MetroSendLog.sender_id == m.id).order_by(MetroSendLog.attempted_at).first()
    since_dt = (first[0] if first else (now or utcnow())) - timedelta(days=1)
    got = t.fetch_new(last_uid=int(cfg.get("sweep_uid") or 0), uidvalidity=cfg.get("sweep_uidvalidity"), since=since_dt.strftime("%d-%b-%Y"))
    own = (cfg.get("address") or "").lower()
    tests = set(mailboxes.test_addresses(cfg))
    counts = {"messages": 0, "reply": 0, "auto_reply": 0, "bounce": 0, "bounce_soft": 0, "opt_out": 0, "not_ours": 0, "test": 0}
    for _uid, msg in got["messages"]:
        counts["messages"] += 1
        p = parse(msg)
        if p["from_addr"] == own:
            continue
        c = triage.classify(p, own_address=own)
        ids = p["refs"] + (MSGID_RX.findall(p["text"]) if c["kind"] in ("bounce", "bounce_soft") else [])
        lead, is_test = _lead_by_message_ids(s, ids)
        if is_test or (lead is None and p["from_addr"] in tests):
            counts["test"] += 1
            continue
        if lead is None:
            lead = _lead_by_address(s, c.get("failed_address") if c["kind"] in ("bounce", "bounce_soft") else p["from_addr"])
        if lead is None:
            counts["not_ours"] += 1
            continue
        kind = c["kind"]
        if kind == "bounce_soft":
            r = record_inbound(s, lead, channel="email", kind="bounce_soft", message_id=p["message_id"], snippet=p["text"][:400],
                               received_at=p["at"], detail=c.get("code") or "")
        else:
            r = record_inbound(s, lead, channel="email", kind=kind, message_id=p["message_id"],
                               snippet=triage.fresh_text(p["text"])[:600] if kind != "bounce" else p["text"][:1000],
                               tag=c.get("tag"), received_at=p["at"], detail=c.get("code") or c.get("why") or "",
                               from_name=parseaddr(p["from"])[0] or None, from_addr=p["from_addr"])
        if not r.get("duplicate"):
            counts[kind] = counts.get(kind, 0) + 1
    mailboxes.put_state(m, sweep_uid=got["last_uid"], sweep_uidvalidity=got["uidvalidity"],
                        last_sweep=(now or utcnow()).isoformat(), last_sweep_result=counts)
    s.commit()
    return {"mailbox": own, **counts}


def sweep_all(*, source: str = "button") -> dict:
    out = []
    with Session(get_engine()) as s:
        for m in mailboxes.mailboxes(s, active_only=True):
            try:
                out.append(sweep_mailbox(s, m))
            except Exception as e:                          # noqa: BLE001 - one mailbox failing is reported, the rest go on
                s.rollback()
                out.append({"mailbox": mailboxes.config(m).get("address"), "error": f"{type(e).__name__}: {e}"[:300]})
    return {"source": source, "mailboxes": out}
