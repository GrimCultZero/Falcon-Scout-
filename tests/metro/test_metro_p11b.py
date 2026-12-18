# -*- coding: utf-8 -*-
"""Metro P11 Part B, Replies and CRM (METRO_TASK.md, 18 Dec 2026): DevScout items 36a, 36b, 36d, 36e and 39 ported. A SCRATCH database,
SYNTHETIC leads and texts, no browser, no network.

Pinned:
  * 36a triage v3: a left-company / wrong-person phrase is a signal, the rest decides (review); pointing elsewhere keeps Wrong person;
    "don't need ... at the moment" is a soft no (follow_up_later) unless a hard no is in the same reply; "not now" is a soft no;
  * 39a: "we have our in-house team (for now)" is not_interested;
  * 36b: who wrote it: the From display name when it is a person, else the text ("I'm Vincent", a sign-off); never a role or the company;
  * 36d: a reply that says the lead left adds the note and a suggested contact; a soft no gets a next step in 180 days;
  * 39: a no (or a wrong person with no new contact) makes NO card; an untouched card is archived, a touched one asks Archive / Keep;
  * 36e: stored replies are re-read once when TRIAGE_VERSION changes; hand marks never.
Run: python tests/metro/test_metro_p11b.py
"""
import json
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))

from sqlalchemy import create_engine           # noqa: E402
from sqlalchemy.orm import Session             # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)


tmp = Path(tempfile.mkdtemp(prefix="metro-p11b-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import crm                          # noqa: E402
from metro.mail import replier, sweep, triage  # noqa: E402

mdb.set_engine(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = mdb.utcnow()

# ── 36a / 39a: the triage ──
T = triage.triage_reply
VINCENT = "Jane is no longer with our company. I'm Vincent. We don't need this kind of service at the moment.\nBest regards,\nVincent"
r = T(VINCENT)
check(r["tag"] == "follow_up_later" and r["review"] and r["left_company"], f"left company + 'don't need ... at the moment' = soft no, review ({r['tag']})")
r = T("Jane has left the company.")
check(r["tag"] == "wrong_person" and r["left_company"] and not r["review"], "only 'left the company' = Wrong person, left_company")
r = T("I'm not the right person, please contact Maria in marketing.")
check(r["tag"] == "wrong_person" and r["points_elsewhere"], "pointing elsewhere keeps Wrong person")
r = T("I'm not the right person, maybe later ask Maria")
check(r["tag"] == "wrong_person" and r["review"], "pointing elsewhere + something else said = Wrong person, flagged review")
check(T("We have our in-house team for now.")["tag"] == "not_interested", "39a: in-house (for now) = not interested")
check(T("We do everything in-house.")["tag"] == "not_interested", "39a: 'we do everything in-house' = not interested")
check(T("Not right now, maybe next quarter.")["tag"] == "follow_up_later", "'not right now' = soft no")
check(T("We don't need this at the moment, not interested.")["tag"] == "not_interested", "a hard no beside 'at the moment' wins")
check(T("No thanks, but send me the deck")["tag"] == "unclear", "a no + a strong ask = unclear (review)")
check(T("Sounds interesting, send me the case study")["tag"] == "interested", "a strong ask = interested")
check(T("What do you charge?")["tag"] == "question", "a question")
check(triage.classify({"from": "x@y.test", "subject": "Re: hi", "text": "Not interested, remove me."})["kind"] == "opt_out", "a hard no is still an opt-out")
c = triage.classify({"from": "x@y.test", "subject": "Re: hi", "text": VINCENT})
check(c["kind"] == "reply" and c["left_company"] and c["review"], "classify carries left_company and review")
check(triage.TAG_LABEL["follow_up_later"] == "Not interested at the time - follow up", "DevScout's soft-no words")

# ── 36b: who wrote it ──
W = replier.replier_name
w = W(from_name=None, text=VINCENT, lead_first="Jane", company="Allpowers")
check(w["name"] == "Vincent" and w["source"] == "text" and w["someone_else"], f"'I'm Vincent' read from the text ({w})")
check(W(from_name="Vincent Chen", text="Thanks", lead_first="Jane")["name"] == "Vincent", "From display name")
check(W(from_name="Chen, Vincent", text="", lead_first="Jane")["name"] == "Vincent", "'Last, First' display")
check(W(from_name="Sales Team", text="Thanks", lead_first="Jane")["name"] == "", "a role name is not a person")
check(W(from_name="Allpowers", text="", lead_first="Jane", company="Allpowers")["name"] == "", "the company is not a person")
check(W(from_name="sales6@allpowers.com", text="", lead_first="Jane")["name"] == "", "never from the address")
check(W(from_name="Jane Marketing", text="Sounds good", lead_first="Jane")["someone_else"] is False, "the lead herself is not someone else")
check(W(text="Thanks for reaching out.\n\nBest,\nMarco", lead_first="Jane")["name"] == "Marco", "a sign-off name")
check(W(text="Hi Artem, sorry, not for us.", lead_first="Jane")["name"] == "", "our own name is never the replier")
check(replier.greeting_name(w, "Jane") == "Vincent", "greet the replier, never the lead, when someone else wrote")


# ── 39 / 36d: the card ──
def mk_lead(s, camp, name, company):
    co = mdb.MetroCompany(name=company, name_key=company.lower(), domain=f"{company.split()[0].lower()}.test")
    s.add(co)
    s.flush()
    first = name.split()[0]
    l = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name=name, first_name=first, company_name=company, status="new",
                      source_file="t.csv", created_at=NOW, current_cycle=1, invite_status="connected", account_role="primary",
                      email=f"{first.lower()}@{co.domain}", email_status="domain_ok", email_type="business")
    s.add(l)
    s.flush()
    return l


with S() as s:
    camp = mdb.MetroCampaign(name="Agency 1", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    L = {k: mk_lead(s, camp, n, co).id for k, n, co in [("jane", "Jane Marketing", "Allpowers Inc"), ("no", "Nora North", "North Co"),
                                                        ("touched", "Tom Touch", "Touch Co"), ("soft", "Sam Soft", "Soft Co"),
                                                        ("wrong", "Will Wrong", "Wrong Co"), ("int", "Ivy Int", "Int Co"),
                                                        ("old", "Olga Old", "Old Co")]}
    CAMP = camp.id
    s.commit()


def inbound(lid, text, from_name=None, from_addr=None, mid=None):
    with S() as s:
        lead = s.get(mdb.MetroLead, lid)
        c = triage.classify({"from": from_addr or lead.email, "subject": "Re: hi", "text": text})
        r = sweep.record_inbound(s, lead, channel="email", kind=c["kind"], message_id=mid or f"<{lid}-{len(text)}@t>", snippet=text,
                                 tag=c.get("tag"), received_at=NOW, from_name=from_name, from_addr=from_addr or lead.email)
        s.commit()
        return r


def card(lid):
    with S() as s:
        c = crm.card_for(s, s.get(mdb.MetroLead, lid))
        return None if c is None else {**crm.card_row(s, c), "notes_list": crm._notes(c), "next_step": c.next_step, "next_due": c.next_due}


r = inbound(L["jane"], VINCENT, from_name="Allpowers Sales", from_addr="sales6@allpowers.test")
c = card(L["jane"])
check(r.get("crm_card") and c and c["tag"] == "follow_up_later", "the soft no from someone else makes a card")
check(any(n["text"] == "Jane left the company (reply from Vincent, " + f"{NOW.day} {NOW.strftime('%b %Y')})" for n in c["notes_list"]),
      f"36d: the left-company note ({[n['text'] for n in c['notes_list']]})")
check(c["suggested_contact"] and c["suggested_contact"]["name"] == "Vincent" and c["suggested_contact"]["email"] == "sales6@allpowers.test",
      f"36d: Vincent is the suggested contact ({c['suggested_contact']})")
check(c["next_step"] == crm.SOFT_NO_STEP and c["next_due"] == (mdb.datetime.fromisoformat(crm.kyiv_today()) + timedelta(days=180)).date().isoformat()
      if hasattr(mdb, "datetime") else c["next_step"] == crm.SOFT_NO_STEP, "a soft no gets 'write again' in 180 days")
with S() as s:
    lead = s.get(mdb.MetroLead, L["jane"])
    check(lead.email_status == "domain_ok" and not lead.suppressed_reason, "36d: the lead's address is not marked bounced or excluded")
    rp = s.query(mdb.MetroReply).filter(mdb.MetroReply.lead_id == L["jane"]).one()
    meta = json.loads(rp.stopped_json)
    check(meta["replier"]["name"] == "Vincent" and meta["left_company"] and meta["triage_version"] == 3, "the reply row keeps who wrote it and the signals")

r = inbound(L["no"], "We have our in-house team for now, thanks.")
check(r.get("crm_no") and card(L["no"]) is None, "39: a no makes NO card")
with S() as s:
    check(s.get(mdb.MetroLead, L["no"]).stopped_reason, "39: the no still stops the company")

r = inbound(L["wrong"], "Wrong person, sorry.")
check(card(L["wrong"]) is None, "39: a wrong person with no new contact makes no card")

r = inbound(L["int"], "Sounds interesting, send me the case study please.")
c = card(L["int"])
check(c and c["tag"] == "interested" and c["suggested"] in ("warm", "hot"), "an interested reply makes a card as before")

# an untouched card (Prospect) gets archived by a no; a touched one asks
with S() as s:
    s.add(mdb.MetroCrmCard(lead_id=L["old"], company_id=s.get(mdb.MetroLead, L["old"]).company_id, campaign_id=CAMP, stage="prospect"))
    s.add(mdb.MetroCrmCard(lead_id=L["touched"], company_id=s.get(mdb.MetroLead, L["touched"]).company_id, campaign_id=CAMP, stage="prospect",
                           temperature="warm"))
    s.commit()
inbound(L["old"], "We already work with an agency.")
c = card(L["old"])
check(c["archived"] and c["archived_reason"] == crm.NO_ARCHIVED, "39: an untouched card is archived ('Removed: their answer was a no')")
inbound(L["touched"], "We do everything in-house.")
c = card(L["touched"])
check(not c["archived"] and c["ask_archive"], "39: a card Oleh touched asks 'Their answer was a no: archive?'")
with S() as s:
    cc = crm.card_for(s, s.get(mdb.MetroLead, L["touched"]))
    crm.update(s, cc, {"after_no": "keep"})
    s.commit()
check(not card(L["touched"])["ask_archive"] and not card(L["touched"])["archived"], "Keep clears the question")
with S() as s:
    cc = crm.card_for(s, s.get(mdb.MetroLead, L["touched"]))
    cc.no_answer_at = NOW
    crm.update(s, cc, {"after_no": "archive"})
    s.commit()
check(card(L["touched"])["archived"], "Archive archives it")
try:
    with S() as s:
        crm.update(s, crm.card_for(s, s.get(mdb.MetroLead, L["touched"])), {"after_no": "maybe"})
    check(False, "a bad after_no is refused")
except ValueError:
    check(True, "a bad after_no is refused")

# ── 36e: stored replies re-read once ──
with S() as s:
    lead = s.get(mdb.MetroLead, L["soft"])
    s.add(mdb.MetroCrmCard(lead_id=lead.id, company_id=lead.company_id, campaign_id=CAMP, stage="replied", last_reply_at=NOW,
                           triage_tag="not_interested", temperature_suggested="cold"))
    s.add(mdb.MetroReply(lead_id=lead.id, channel="email", kind="reply", received_at=NOW, message_id="<old@t>",
                         snippet="Not right now, maybe next quarter.", stopped_json=json.dumps({"tag": "not_interested"})))
    s.add(mdb.MetroReply(lead_id=lead.id, channel="email", kind="reply", received_at=NOW - timedelta(days=3), message_id="hand:abc",
                         snippet="Not right now", stopped_json=json.dumps({"tag": "reply"})))
    mdb.put_setting(s, "triage_version", 0)
    s.commit()
r1 = mdb.p11_retriage(eng)
r2 = mdb.p11_retriage(eng)
with S() as s:
    rp = s.query(mdb.MetroReply).filter(mdb.MetroReply.message_id == "<old@t>").one()
    hand = s.query(mdb.MetroReply).filter(mdb.MetroReply.message_id == "hand:abc").one()
    cc = crm.card_for(s, s.get(mdb.MetroLead, L["soft"]))
    check(json.loads(rp.stopped_json)["tag"] == "follow_up_later" and json.loads(rp.stopped_json)["retriaged_from"] == "not_interested",
          "36e: a stored 'not right now' becomes a soft no")
    check(json.loads(hand.stopped_json)["tag"] == "reply", "36e: a hand mark is never re-read")
    check(cc.triage_tag == "follow_up_later" and not cc.archived, "36e: the card of the newest reply gets the new tag")
    check(r1 and r1["changed"] >= 1 and r2 is None, f"36e: runs once per TRIAGE_VERSION ({r1}, {r2})")

# ── DevScout 57: a step already sent (by hand too) is never written over by an "unconfirmed" result ──
from metro import liwizard as lw               # noqa: E402
with S() as s:
    t = mdb.MetroTouch(lead_id=L["int"], cycle=1, step=1, channel="linkedin", body="Hi", day=0, status="sent", sent_at=NOW)
    s.add(t)
    s.flush()
    it = {"touch_id": t.id, "status": "SENDING"}
    lw._set_unconfirmed(s, None, it, "not found in Messages")
    check(t.status == "sent" and it["status"] == "SENT" and "already marked sent" in it["detail"], "57: UNCONFIRMED never overwrites a sent step")
    s.rollback()

# ── P10 trial fix (19 Dec, Tim): the agency's shortened name keeps its capitals in a subject ──
from metro import writing as mw                # noqa: E402
r = mw.apply_rules([{"step": 3, "channel": "email", "job": "close", "subject": "Last note for right rudder", "body": "Hi Tim,\n\nClosing the loop.\n\nArtem"}],
                   first="Tim", company="Right Rudder Marketing")
subj = (r[0] if isinstance(r, list) else r["touches"][0])["subject"]
check(subj == "Last note for Right Rudder", f"a shortened company name stays capitalised in the subject ({subj})")
check(mw.subject_case("Organic growth for your clients", {"Growth Marketing"}) == "Organic growth for your clients", "a single word of the name is not capitalised alone")

b = mw.place_ending("Hi Onur,\n\nWe can take on part of that SEO.\n\nGlad to help whenever it suits you.\n\nArtem", "email",
                    "Glad to help whenever it suits you. I can send a couple of case studies.", first="Onur")
check(b.count("Glad to help whenever it suits you.") == 1 and "We can take on part of that SEO." in b, f"the ending line is never doubled ({b!r})")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
