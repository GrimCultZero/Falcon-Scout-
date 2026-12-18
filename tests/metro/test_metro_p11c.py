# -*- coding: utf-8 -*-
"""Metro P11 Part B, Email (METRO_TASK.md, 18 Dec 2026): DevScout items 35b, 35c, 35d and 48 ported. A SCRATCH database, SYNTHETIC
people and bounce texts (shaped like DevScout's real formats), no SMTP, no network.

Pinned:
  * 35b: a "Message blocked" bounce stops the whole DOMAIN (every campaign, colleagues held); never a free-mail domain; "Address not
    found" stays the address only;
  * 35c: over the campaign's last 50 people sent, more than 5% hard bounces = a red pre-flight line and the send run is refused;
    exactly 5% passes; test sends never count;
  * 48: "Send anyway (I cleaned the list)" is logged and lets the run start; a NEW bounce stops it again; refused when not over;
  * 35d: amber address warnings (company already bounced, role word, one word that is not the name, more than 2 _ or -, digits only).
Run: python tests/metro/test_metro_p11c.py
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p11c-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro.mail import bounces, sender, sweep  # noqa: E402

mdb.set_engine(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = mdb.utcnow()

BLOCKED = "** Message blocked **\nYour message to ann@aeris.test has been blocked.\n550 5.4.1 Recipient address rejected: Access denied"
NOUSER = "** Address not found **\nYour message wasn't delivered to bob@beta.test because the address couldn't be found.\n550 5.1.1 does not exist"
check(bounces.bounce_kind(BLOCKED) == "blocked", "Message blocked = blocked")
check(bounces.bounce_kind("550 5.7.1 <x@y.test>: Recipient address rejected: User email address is marked as invalid.") == "blocked", "5.7.x = blocked")
check(bounces.bounce_kind(NOUSER) == "nouser", "Address not found = nouser")
check(bounces.bounce_kind("The group you tried to contact (meng) may not exist") == "group", "a Google Group")
check(bounces.bounce_kind("452 4.2.2 mailbox full, try again later") == "temp", "4.x.x = temporary")
check(bounces.company_stop_domain("blocked", "ann@aeris.test") == "aeris.test", "the domain of a blocked bounce")
check(bounces.company_stop_domain("blocked", "ann@gmail.com") == "", "never a free-mail domain")
check(bounces.company_stop_domain("nouser", "bob@beta.test") == "", "Address not found stays the address")

check(bounces.address_shape("12345@x.test") == "the part before @ is only digits", "digits only")
check("more than 2" in bounces.address_shape("wang_sheng-chen_liu@x.test", "Wang", "Liu"), "2 underscores + a hyphen")
check("role" in bounces.address_shape("info@x.test", "Ann", "Alpha"), "a role word")
check("one word" in bounces.address_shape("meng@x.test", "Ann", "Alpha"), "one word that is not the name")
check(bounces.address_shape("ann@x.test", "Ann", "Alpha") == "" and bounces.address_shape("ann.alpha@x.test", "Ann", "Alpha") == "", "normal addresses pass")

with S() as s:
    camp = mdb.MetroCampaign(name="Agency 1", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    ids = []
    for i in range(22):
        dom = "aeris.test" if i < 3 else f"co{i}.test"
        co = s.query(mdb.MetroCompany).filter(mdb.MetroCompany.domain == dom).first()
        if co is None:
            co = mdb.MetroCompany(name=f"Co {dom}", name_key=dom, domain=dom)
            s.add(co)
            s.flush()
        first = ["ann", "amy", "abe"][i] if i < 3 else f"p{i}"
        l = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name=f"{first.title()} Person", first_name=first.title(), status="new",
                          source_file="t.csv", created_at=NOW, current_cycle=1, email=f"{first}@{dom}", email_status="domain_ok", email_type="business")
        s.add(l)
        s.flush()
        ids.append(l.id)
    mc = mdb.MetroMailCampaign(campaign_id=camp.id, name="Agency 1 email", lead_ids_json=json.dumps(ids))
    s.add(mc)
    s.flush()
    MC = mc.id
    for n, lid in enumerate(ids[:20]):                          # 20 people sent (one test send that must not count)
        s.add(mdb.MetroSendLog(idempotency_key=f"email:{lid}:1:1", lead_id=lid, channel="email", outcome="sent",
                               attempted_at=NOW - timedelta(hours=20 - n), finished_at=NOW - timedelta(hours=20 - n)))
    s.add(mdb.MetroSendLog(idempotency_key=f"emailtest:{ids[21]}:1:1:x", lead_id=ids[21], channel="email", outcome="sent", attempted_at=NOW))
    s.commit()
    IDS = ids

# 35b: Ann's "Message blocked" stops aeris.test (Amy and Abe held)
with S() as s:
    ann = s.get(mdb.MetroLead, IDS[0])
    r = sweep.record_inbound(s, ann, channel="email", kind="bounce", message_id="<b1@t>", snippet=BLOCKED, detail="5.4.1", received_at=NOW)
    s.commit()
    check(r.get("domain_stopped") == "aeris.test" and r.get("bounce_kind") == "blocked", f"35b: the domain is stopped ({r})")
    amy = s.get(mdb.MetroLead, IDS[1])
    check(sender.suppression_reason(s, amy, s.get(mdb.MetroCompany, amy.company_id)) is not None, "35b: a colleague at the same domain is held")
    p4 = s.get(mdb.MetroLead, IDS[4])
    check(sender.suppression_reason(s, p4, s.get(mdb.MetroCompany, p4.company_id)) is None, "other companies are not touched")

with S() as s:
    mc = s.get(mdb.MetroMailCampaign, MC)
    br = bounces.bounce_rate(s, mc)
    check(br["total"] == 20 and br["bounced"] == 1 and not br["over"], f"35c: exactly 5% (1 of 20) passes; tests never count ({br['short']})")
    b = s.get(mdb.MetroLead, IDS[5])
    sweep.record_inbound(s, b, channel="email", kind="bounce", message_id="<b2@t>", snippet=NOUSER.replace("bob@beta.test", b.email), detail="5.1.1",
                         received_at=NOW)
    s.commit()
    br = bounces.bounce_rate(s, mc)
    check(br["over"] and br["blocks"] and "2 of 20 bounced (10%)" in br["text"], f"35c: 2 of 20 stops ({br['text']})")
    pf = sender.preflight(s, mc)
    check(any(x.get("key") == "bounce_rate" and x["level"] == "bad" for x in pf["lines"]) and not pf["ok"], "35c: a red pre-flight line, Send off")
    check(s.get(mdb.MetroLead, IDS[6]).email_status == "domain_ok" and not mdb.MetroSuppression.__table__ is None, "the address-only bounce leaves others")

src = (ROOT / "api" / "metro" / "mail" / "sender.py").read_text(encoding="utf-8")
run_src = src[src.index("def run("):src.index("def start_run(")]
check('br = bounces.bounce_rate(s, mc)' in run_src and 'if br["blocks"]:' in run_src and "raise Refused(br[\"text\"]" in run_src,
      "35c: the send run (button and scheduler) is refused when the guard blocks (after the spam-test gate)")
check('bounces.bounce_rate(s, mc)["blocks"]' in run_src[run_src.index("for row in todo"):], "35c: re-read before each email: a bounce during the run stops it")
with S() as s:
    from metro.mail import spamtest
    mc = s.get(mdb.MetroMailCampaign, MC)
    check(bounces.bounce_rate(s, mc)["blocks"], "the guard holds until the override")

# 48: the override
from fastapi.testclient import TestClient      # noqa: E402
from fastapi import FastAPI                     # noqa: E402
from metro.routes_p11 import p11                # noqa: E402
app = FastAPI()
app.include_router(p11, prefix="/metro")
client = TestClient(app)
r = client.post(f"/metro/mail/campaigns/{MC}/bounce-override")
check(r.status_code == 200 and r.json()["bounce_rate"]["overridden"] and not r.json()["bounce_rate"]["blocks"], "48: the override lets sending start")
with S() as s:
    log = mdb.get_setting(s, "bounce_override_log", [])
    check(len(log) == 1 and log[0]["campaign_id"] == MC and log[0]["bounced"] == 2, "48: the override is logged")
    pf = sender.preflight(s, s.get(mdb.MetroMailCampaign, MC))
    check(any(x.get("key") == "bounce_rate" and x["level"] == "warn" and "was pressed" in x["text"] for x in pf["lines"]), "48: the line says it was pressed")
    c = s.get(mdb.MetroLead, IDS[7])
    sweep.record_inbound(s, c, channel="email", kind="bounce", message_id="<b3@t>", snippet=NOUSER.replace("bob@beta.test", c.email), detail="5.1.1",
                         received_at=NOW)
    s.commit()
    check(bounces.bounce_rate(s, s.get(mdb.MetroMailCampaign, MC))["blocks"], "48: a NEW bounce stops sending again")
with S() as s:
    for k in ("bounce_override_" + str(MC),):
        row = s.get(mdb.MetroSetting, k)
        s.delete(row)
    for x in s.query(mdb.MetroReply).filter(mdb.MetroReply.kind == "bounce", mdb.MetroReply.lead_id.in_(IDS[5:8])).all():
        s.delete(x)
    s.commit()
check(client.post(f"/metro/mail/campaigns/{MC}/bounce-override").status_code == 409, "48: refused when the rate is not over 5%")

# 35d: the warnings on rows due now
with S() as s:
    rows = [{"lead_id": IDS[1], "status": "due"}, {"lead_id": IDS[8], "status": "due"}, {"lead_id": IDS[9], "status": "sent"}]
    s.get(mdb.MetroLead, IDS[8]).email = "info@co8.test"
    s.get(mdb.MetroLead, IDS[9]).email = "12345@co9.test"
    s.flush()
    q = bounces.quality(s, rows)
    keys = {x["key"]: x["text"] for x in q}
    check("company_bounced" in keys and "ann@aeris.test" in keys["company_bounced"], "35d: the company already bounced")
    check("address_shape" in keys and "info@" in keys["address_shape"] and "12345" not in keys["address_shape"], "35d: role word; only rows due now")
    check(all(x["level"] == "warn" for x in q), "35d: suggestions only (amber)")
    s.rollback()

# ── 42a: the page's errors on disk ──
os.environ["METRO_CLIENT_LOG"] = str(tmp / "client-errors.local.json")
for i in range(3):
    r = client.post("/metro/client-log", json={"kind": "react", "side": "Metro", "message": f"boom {i}", "stack": "x" * 5000})
check(r.status_code == 200 and r.json()["kept"] == 3, "42a: entries are kept")
rows = json.loads((tmp / "client-errors.local.json").read_text(encoding="utf-8"))
check(len(rows) == 3 and rows[-1]["message"] == "boom 2" and len(rows[0]["stack"]) == 4000, "42a: the file holds them, long fields cut")
import metro.routes_p11 as r11                  # noqa: E402
r11.CLIENT_LOG_MAX = 2
client.post("/metro/client-log", json={"message": "boom 3"})
check(len(json.loads((tmp / "client-errors.local.json").read_text(encoding="utf-8"))) == 2, "42a: only the last N are kept")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
