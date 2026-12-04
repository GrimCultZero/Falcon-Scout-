"""SMTP and IMAP for one mailbox (smtplib / imaplib from the standard library; no new dependency, no paid service).

`security`: "ssl" (SMTP 465 / IMAP 993, the usual for hosting mailboxes such as Ukraine.com.ua), "starttls" (587 / 143), or "none"
(only for a local fake server in tests). The password is handed in by the caller (mailboxes.password), never stored or logged here.

A send is split so the caller can tell "not sent" from "maybe sent" (DevScout's "crash mid-send = unconfirmed, never retried"):
  * NotSent  - refused or failed before the server took the message (connect, login, MAIL, RCPT, or a 4xx / 5xx answer to DATA);
  * Unsure   - the connection broke while the message was being handed over or before the server confirmed it.
"""
from __future__ import annotations

import email
import imaplib
import re
import smtplib
import socket
import ssl
import time
from email import policy
from email.message import EmailMessage

TIMEOUT = 30


class MailError(Exception):
    pass


class NotSent(MailError):
    """Definitely not sent: safe to report as failed (a later run may try again)."""


class Unsure(MailError):
    """Maybe sent: recorded as UNCONFIRMED and never retried."""


def _clean(e: Exception) -> str:
    return re.sub(r"\s+", " ", f"{type(e).__name__}: {e}")[:300]


class Transport:
    def __init__(self, cfg: dict, password: str | None):
        self.cfg = cfg
        self.password = password or ""

    # ── SMTP ──
    def _smtp(self) -> smtplib.SMTP:
        host, port, sec = self.cfg.get("smtp_host"), int(self.cfg.get("smtp_port") or 465), self.cfg.get("smtp_security") or "ssl"
        if sec == "ssl":
            s = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT, context=ssl.create_default_context())
        else:
            s = smtplib.SMTP(host, port, timeout=TIMEOUT)
            if sec == "starttls":
                s.starttls(context=ssl.create_default_context())
        s.ehlo_or_helo_if_needed()
        user = self.cfg.get("username") or self.cfg.get("address")
        if self.password and (sec != "none" or s.has_extn("auth")):
            s.login(user, self.password)
        return s

    def send(self, msg: EmailMessage, from_addr: str, to_addr: str) -> str:
        """Hand the message over. Returns the server's answer to DATA. Raises NotSent or Unsure."""
        try:
            s = self._smtp()
        except (smtplib.SMTPException, OSError, socket.timeout) as e:
            raise NotSent(f"could not log in to the SMTP server ({_clean(e)})") from None
        try:
            code, resp = s.mail(from_addr)
            if code != 250:
                raise NotSent(f"the server refused the sender ({code} {resp!r})")
            code, resp = s.rcpt(to_addr)
            if code not in (250, 251):
                raise NotSent(f"the server refused the recipient ({code} {resp!r})")
            try:
                code, resp = s.data(msg.as_bytes(policy=policy.SMTP))
            except smtplib.SMTPDataError as e:
                raise NotSent(f"the server refused the message ({e.smtp_code} {e.smtp_error!r})") from None
            except (smtplib.SMTPServerDisconnected, OSError, socket.timeout) as e:
                raise Unsure(f"the connection broke while the message was handed over ({_clean(e)})") from None
            if code != 250:
                raise NotSent(f"the server refused the message ({code} {resp!r})")
            return resp.decode("utf-8", "replace") if isinstance(resp, bytes) else str(resp)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused) as e:
            raise NotSent(f"refused ({_clean(e)})") from None
        except (smtplib.SMTPServerDisconnected, smtplib.SMTPException, OSError, socket.timeout) as e:
            if isinstance(e, (NotSent, Unsure)):
                raise
            raise NotSent(f"SMTP error before the message was handed over ({_clean(e)})") from None
        finally:
            try:
                s.quit()
            except Exception:                               # noqa: BLE001 - closing a broken connection
                pass

    # ── IMAP ──
    def _imap(self) -> imaplib.IMAP4:
        host, port, sec = self.cfg.get("imap_host"), int(self.cfg.get("imap_port") or 993), self.cfg.get("imap_security") or "ssl"
        if sec == "ssl":
            m = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=TIMEOUT)
        else:
            m = imaplib.IMAP4(host, port, timeout=TIMEOUT)
            if sec == "starttls":
                m.starttls(ssl_context=ssl.create_default_context())
        m.login(self.cfg.get("username") or self.cfg.get("address"), self.password)
        return m

    @staticmethod
    def _sent_folder(m: imaplib.IMAP4, configured: str | None) -> str:
        if configured:
            return configured
        typ, data = m.list()
        names = []
        for raw in data or []:
            line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            mm = re.match(r'\((?P<flags>[^)]*)\)\s+"?(?P<sep>[^"\s]*)"?\s+(?P<name>.+)$', line)
            if not mm:
                continue
            name = mm.group("name").strip().strip('"')
            if "\\sent" in mm.group("flags").lower():
                return name
            names.append(name)
        for want in ("Sent", "INBOX.Sent", "Sent Items", "Sent Messages", "INBOX/Sent"):
            for n in names:
                if n.lower() == want.lower():
                    return n
        return "Sent"

    def append_sent(self, msg: EmailMessage) -> str:
        """A copy in the Sent folder (IMAP APPEND, marked read). Returns the folder used. Raises MailError."""
        try:
            m = self._imap()
        except (imaplib.IMAP4.error, OSError, socket.timeout) as e:
            raise MailError(f"IMAP login failed ({_clean(e)})") from None
        try:
            folder = self._sent_folder(m, self.cfg.get("sent_folder"))
            typ, data = m.append(_q(folder), r"(\Seen)", imaplib.Time2Internaldate(time.time()), msg.as_bytes(policy=policy.SMTP))
            if typ != "OK":
                raise MailError(f"the server refused the copy to {folder} ({data!r})")
            return folder
        except (imaplib.IMAP4.error, OSError, socket.timeout) as e:
            raise MailError(f"the copy to Sent failed ({_clean(e)})") from None
        finally:
            try:
                m.logout()
            except Exception:                               # noqa: BLE001
                pass

    def fetch_new(self, *, last_uid: int = 0, uidvalidity: str | None = None, since: str | None = None, limit: int = 200) -> dict:
        """New INBOX messages, read-only (BODY.PEEK: nothing is marked read). {"uidvalidity", "last_uid", "messages": [EmailMessage]}.
        `since` (DD-Mon-YYYY) bounds the first look; a changed UIDVALIDITY starts again from `since`."""
        m = self._imap()
        try:
            typ, data = m.select("INBOX", readonly=True)
            if typ != "OK":
                raise MailError(f"cannot open INBOX ({data!r})")
            uv = None
            typ, resp = m.response("UIDVALIDITY")
            if resp and resp[0]:
                uv = resp[0].decode() if isinstance(resp[0], bytes) else str(resp[0])
            if uidvalidity and uv and uv != uidvalidity:
                last_uid = 0
            if last_uid:
                typ, data = m.uid("SEARCH", None, f"UID {last_uid + 1}:*")
            elif since:
                typ, data = m.uid("SEARCH", None, "SINCE", since)
            else:
                typ, data = m.uid("SEARCH", None, "ALL")
            uids = sorted(int(x) for x in (data[0].split() if data and data[0] else []) if int(x) > last_uid)[:limit]
            out = []
            for uid in uids:
                typ, fd = m.uid("FETCH", str(uid), "(BODY.PEEK[])")
                raw = next((part[1] for part in fd or [] if isinstance(part, tuple) and len(part) > 1), None)
                if raw:
                    out.append((uid, email.message_from_bytes(raw, policy=policy.default)))
            return {"uidvalidity": uv, "last_uid": max([last_uid, *uids]) if uids else last_uid, "messages": out}
        finally:
            try:
                m.logout()
            except Exception:                               # noqa: BLE001
                pass

    @staticmethod
    def _folders(m: imaplib.IMAP4) -> list[tuple[str, str]]:
        typ, data = m.list()
        out = []
        for raw in data or []:
            line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            mm = re.match(r'\((?P<flags>[^)]*)\)\s+"?(?P<sep>[^"\s]*)"?\s+(?P<name>.+)$', line)
            if mm:
                out.append((mm.group("name").strip().strip('"'), mm.group("flags")))
        return out

    def find_message(self, message_id: str) -> dict:
        """P7 Part B: where a message (by its Message-ID) sits in this mailbox, read-only. INBOX first, then the other folders
        (Sent, Drafts, Trash and Gmail's All Mail are skipped). {"folder", "flags", "auth"} with the Authentication-Results
        header(s); {"folder": None} when it is nowhere. Raises MailError when the mailbox cannot be read."""
        mid = str(message_id or "").strip()
        if not mid or '"' in mid or "\r" in mid or "\n" in mid:
            raise MailError("not a Message-ID")
        try:
            m = self._imap()
        except (imaplib.IMAP4.error, OSError, socket.timeout) as e:
            raise MailError(f"IMAP login failed ({_clean(e)})") from None
        try:
            folders = self._folders(m)
            skip = ("\\sent", "\\drafts", "\\trash", "\\all", "\\noselect", "\\flagged", "\\important")
            order = [f for f in folders if f[0].upper() == "INBOX"] + [f for f in folders if f[0].upper() != "INBOX"
                                                                        and not any(x in f[1].lower() for x in skip)]
            if not order:
                order = [("INBOX", "")]
            for name, flags in order:
                typ, _ = m.select(_q(name), readonly=True)
                if typ != "OK":
                    continue
                typ, data = m.uid("SEARCH", None, "HEADER", "Message-ID", f'"{mid}"')
                uids = data[0].split() if typ == "OK" and data and data[0] else []
                if not uids:
                    continue
                typ, fd = m.uid("FETCH", uids[-1].decode() if isinstance(uids[-1], bytes) else str(uids[-1]),
                                "(BODY.PEEK[HEADER.FIELDS (AUTHENTICATION-RESULTS)])")
                raw = next((part[1] for part in fd or [] if isinstance(part, tuple) and len(part) > 1), b"")
                hdr = email.message_from_bytes(raw or b"", policy=policy.default)
                auth = " ; ".join(str(v) for v in (hdr.get_all("Authentication-Results") or []))
                return {"folder": name, "flags": flags, "auth": auth or None}
            return {"folder": None}
        except (imaplib.IMAP4.error, OSError, socket.timeout) as e:
            raise MailError(f"reading the check mailbox failed ({_clean(e)})") from None
        finally:
            try:
                m.logout()
            except Exception:                               # noqa: BLE001
                pass

    def test_connection(self) -> dict:
        """SMTP login + IMAP login, no send. {"smtp": "ok" | error, "imap": "ok" | error, "sent_folder"}."""
        out = {}
        try:
            s = self._smtp()
            s.noop()
            s.quit()
            out["smtp"] = "ok"
        except Exception as e:                              # noqa: BLE001 - shown to Oleh as the reason
            out["smtp"] = _clean(e)
        try:
            m = self._imap()
            out["sent_folder"] = self._sent_folder(m, self.cfg.get("sent_folder"))
            m.logout()
            out["imap"] = "ok"
        except Exception as e:                              # noqa: BLE001
            out["imap"] = _clean(e)
        return out


def _q(folder: str) -> str:
    return folder if re.match(r"^[\w.\-/]+$", folder) else '"' + folder.replace('"', '\\"') + '"'


# Tests and the scratch run replace this to point every mailbox at a fake server or a recorder.
FACTORY = Transport
