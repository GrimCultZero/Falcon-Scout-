"""A local FAKE SMTP + IMAP server for Metro's Email Wizard tests (P5). Nothing leaves the machine: it listens on 127.0.0.1 only,
stores what it receives in memory and serves an INBOX the test fills. Enough of each protocol for smtplib / imaplib:
  SMTP: EHLO/HELO, AUTH PLAIN/LOGIN, MAIL, RCPT, DATA, RSET, NOOP, QUIT. Knobs: refuse_rcpt (set of addresses -> 550),
        break_in_data (close the connection after DATA's body, before the 250: the "maybe sent" case).
  IMAP: CAPABILITY, LOGIN, LIST, SELECT / EXAMINE (UIDVALIDITY), APPEND (literal), UID SEARCH, UID FETCH (BODY.PEEK[]), NOOP, LOGOUT.
"""
from __future__ import annotations

import base64
import re
import socketserver
import threading


class State:
    def __init__(self, user="artem@itforce.test", password="s3cret pass", accept_any=False):
        self.user, self.password, self.accept_any = user, password, accept_any
        self.sent: list[dict] = []          # {"from", "to", "data": bytes}
        self.appended: list[dict] = []      # {"folder", "data": bytes}
        self.inbox: list[bytes] = []        # raw messages; UID = index + 1
        self.refuse_rcpt: set[str] = set()
        self.break_in_data = False
        self.uidvalidity = 77
        self.logins = 0


class _SMTP(socketserver.StreamRequestHandler):
    def w(self, line):
        self.wfile.write((line + "\r\n").encode())
        self.wfile.flush()

    def handle(self):
        st: State = self.server.state
        self.w("220 fake.smtp ready")
        mail_from, rcpts, authed = None, [], False
        while True:
            raw = self.rfile.readline()
            if not raw:
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            cmd = line.split(" ", 1)[0].upper()
            arg = line[len(cmd):].strip()
            if cmd in ("EHLO", "HELO"):
                self.wfile.write(b"250-fake.smtp\r\n250-AUTH PLAIN LOGIN\r\n250 8BITMIME\r\n")
                self.wfile.flush()
            elif cmd == "AUTH":
                parts = arg.split()
                if parts[0].upper() == "PLAIN":
                    tok = parts[1] if len(parts) > 1 else None
                    if tok is None:
                        self.w("334 ")
                        tok = self.rfile.readline().decode().strip()
                    _z, u, p = base64.b64decode(tok).decode().split("\x00")
                else:
                    self.w("334 VXNlcm5hbWU6")
                    u = base64.b64decode(self.rfile.readline().strip()).decode()
                    self.w("334 UGFzc3dvcmQ6")
                    p = base64.b64decode(self.rfile.readline().strip()).decode()
                if st.accept_any or (u == st.user and p == st.password):
                    authed = True
                    st.logins += 1
                    self.w("235 ok")
                else:
                    self.w("535 bad credentials")
            elif cmd == "MAIL":
                if not authed:
                    self.w("530 auth first")
                    continue
                mail_from, rcpts = re.search(r"<([^>]*)>", arg).group(1), []
                self.w("250 ok")
            elif cmd == "RCPT":
                a = re.search(r"<([^>]*)>", arg).group(1)
                if a.lower() in st.refuse_rcpt:
                    self.w("550 5.1.1 no such user")
                else:
                    rcpts.append(a)
                    self.w("250 ok")
            elif cmd == "DATA":
                self.w("354 go ahead")
                buf = []
                while True:
                    l = self.rfile.readline()
                    if l in (b".\r\n", b".\n", b""):
                        break
                    buf.append(l[1:] if l.startswith(b"..") else l)
                if st.break_in_data:
                    st.sent.append({"from": mail_from, "to": rcpts, "data": b"".join(buf), "unconfirmed": True})
                    return                              # connection drops before the 250
                st.sent.append({"from": mail_from, "to": rcpts, "data": b"".join(buf)})
                self.w("250 2.0.0 queued")
            elif cmd == "RSET":
                mail_from, rcpts = None, []
                self.w("250 ok")
            elif cmd == "NOOP":
                self.w("250 ok")
            elif cmd == "QUIT":
                self.w("221 bye")
                return
            else:
                self.w("502 not implemented")


class _IMAP(socketserver.StreamRequestHandler):
    def w(self, line):
        self.wfile.write((line + "\r\n").encode())
        self.wfile.flush()

    def handle(self):
        st: State = self.server.state
        self.w("* OK fake imap ready")
        while True:
            raw = self.rfile.readline()
            if not raw:
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            parts = line.split(" ", 2)
            if len(parts) < 2:
                continue
            tag, cmd, rest = parts[0], parts[1].upper(), (parts[2] if len(parts) > 2 else "")
            if cmd == "CAPABILITY":
                self.w("* CAPABILITY IMAP4rev1 AUTH=PLAIN")
                self.w(f"{tag} OK done")
            elif cmd == "LOGIN":
                m = re.match(r'"?([^"\s]+)"?\s+"?(.*?)"?$', rest)
                u, p = m.group(1), m.group(2).replace('\\"', '"').replace("\\\\", "\\")
                if st.accept_any or (u == st.user and p == st.password):
                    st.logins += 1
                    self.w(f"{tag} OK logged in")
                else:
                    self.w(f"{tag} NO bad credentials")
            elif cmd == "LIST":
                self.w('* LIST (\\HasNoChildren) "." INBOX')
                self.w('* LIST (\\HasNoChildren \\Sent) "." INBOX.Sent')
                self.w(f"{tag} OK done")
            elif cmd in ("SELECT", "EXAMINE"):
                self.w(f"* {len(st.inbox)} EXISTS")
                self.w(f"* OK [UIDVALIDITY {st.uidvalidity}] ok")
                self.w(f"{tag} OK [{'READ-ONLY' if cmd == 'EXAMINE' else 'READ-WRITE'}] done")
            elif cmd == "APPEND":
                m = re.search(r"\{(\d+)\}$", rest)
                n = int(m.group(1))
                folder = rest.split(" ", 1)[0].strip('"')
                self.w("+ Ready")
                data = self.rfile.read(n)
                self.rfile.readline()
                st.appended.append({"folder": folder, "data": data})
                self.w(f"{tag} OK APPEND completed")
            elif cmd == "UID":
                sub, args = (rest.split(" ", 1) + [""])[:2]
                if sub.upper() == "SEARCH":
                    m = re.search(r"UID (\d+):\*", args)
                    lo = int(m.group(1)) if m else 1
                    uids = [str(i + 1) for i in range(len(st.inbox)) if i + 1 >= lo]
                    if m and not uids and st.inbox:
                        uids = [str(len(st.inbox))]      # RFC 3501: n:* always matches the last message
                    self.w("* SEARCH " + " ".join(uids))
                    self.w(f"{tag} OK done")
                elif sub.upper() == "FETCH":
                    uid = int(args.split(" ", 1)[0])
                    data = st.inbox[uid - 1]
                    self.wfile.write(f"* {uid} FETCH (UID {uid} BODY[] {{{len(data)}}}\r\n".encode() + data + b")\r\n")
                    self.w(f"{tag} OK done")
                else:
                    self.w(f"{tag} BAD")
            elif cmd == "NOOP":
                self.w(f"{tag} OK")
            elif cmd == "LOGOUT":
                self.w("* BYE")
                self.w(f"{tag} OK")
                return
            else:
                self.w(f"{tag} BAD unknown")


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start(state: State | None = None) -> tuple[State, dict]:
    """Start both servers on free ports of 127.0.0.1. Returns (state, mailbox config for metro.mail)."""
    st = state or State()
    smtp = _Server(("127.0.0.1", 0), _SMTP)
    imap = _Server(("127.0.0.1", 0), _IMAP)
    smtp.state = imap.state = st
    for srv in (smtp, imap):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg = {"address": st.user, "username": st.user, "smtp_host": "127.0.0.1", "smtp_port": smtp.server_address[1], "smtp_security": "none",
           "imap_host": "127.0.0.1", "imap_port": imap.server_address[1], "imap_security": "none"}
    st._servers = (smtp, imap)
    return st, cfg
