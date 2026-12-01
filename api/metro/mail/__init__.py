"""Metro's Email Wizard (METRO_TASK.md P5 Part A; METRO_PLAN Phase 4): IMAP/SMTP sending with DevScout's safety model ported to
Python (baba-leada gmail-sender.js, gmail-scheduler.js, mailSweep.js, replyTriage.js, replyKeywords.js, autoReply.js).

  render.py     pure: the email as it goes out (plain text + a minimal HTML part with the case as a hyperlink), Message-ID, threading
  triage.py     pure: what an inbound message is (a reply, an auto-reply, a hard / soft bounce, an opt-out), five languages
  journal.py    the send journal OUTSIDE the database, written with fsync before every send: a damaged or missing one refuses
  transport.py  the real SMTP / IMAP client (smtplib, imaplib); tests point it at a local fake server
  mailboxes.py  mailboxes = metro_senders rows of kind "email"; the password lives in .env only
  sender.py     what may be sent (the plan with a reason for every skip) and the send run (test mode, caps, gaps, stop at the first error)
  schedule.py   "Schedule at <Kyiv time>": a snapshot, skipped when the chain changed; runs only while the app runs
  sweep.py      the inbox sweep: replies stop the company, bounces suppress the address, opt-outs suppress the person
Nothing here sends by itself: a send is a button press with a confirm, or a schedule Oleh set.
"""
