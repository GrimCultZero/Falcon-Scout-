# -*- coding: utf-8 -*-
"""Metro P4d (METRO_TASK.md, 1 Dec 2026): the voice pass, messages that breathe, the case line, the agency wave without a tip email,
the model's angle note as a note. A SCRATCH database, SYNTHETIC companies and people; no network, no model (every model answer is a
stand-in).

Pinned:
  A. every [check] of the voice pass catches its AI-tell example (staged scenes, "not just X but Y", softeners more than once per
     chain, the word list, facts about how their website is organised, tidy moral endings, inflated claims about us), and Oleh's
     APPROVED Brad example and the Eric shapes pass; code adds no softener and keeps at most one per chain;
  C. the paragraph splitter: an 80-word block becomes 3-4 paragraphs with the same words; a URL, a quote and "Dr. Smith" are never
     cut; a short message is left alone; apply_rules makes every message breathe;
  D. the case line: LinkedIn gets "<case title>: <url>" like the emails; a pointer sentence or a line ending with a colon is caught;
  B. the agency wave: no tip email; Email 3 carries a SECOND, different matching case (never the same case twice in a wave), with
     none the next unused fact, with none of those a callback; the niche line keeps its tip; a lesson in the agency Email 3 is
     caught; a number there is checked (no longer "numbers free");
  E. the model's angle note is a NOTE (chain_notes): it does not make a chain "Do not send as is"; real chain checks still block;
     recheck_all (CHECKS_VERSION 2) changes no text and no approval.
Run: python tests/metro/test_metro_p4d.py
"""
import json
import os
import re
import sys
import tempfile
from datetime import datetime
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p4d-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import chaincheck as cc             # noqa: E402
from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import writing as w                 # noqa: E402

mdb.set_engine(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
DAY = datetime(2026, 12, 1, 12, 0, 0)


def rules(body, job="hook", channel="email", subject="Google Ads for Acme clients", segment="agency", company="Acme"):
    t = {"job": job, "channel": channel, "subject": subject if channel == "email" and job in ("hook", "value", "value4") else None,
         "reply": job in ("approach", "close"), "body": body, "company": company, "segment": segment}
    return {f["rule"] for f in w.lint_message(t)}


def mail(*paras):
    return "Hi Zak,\n\n" + "\n\n".join(paras) + "\n\nArtem"


OK = "Saw that most of Acme's clients are home services."

# ═════════════ A. the voice pass: each AI-tell is caught ═════════════
for scene in ["When a pipe bursts or a roof starts leaking, the homeowner googles the nearest plumber.",
              "Picture a dentist on a Monday morning with an empty chair.",
              "Imagine a law firm that wakes up to ten new leads.",
              "The moment a homeowner needs a roofer, they search on their phone.",
              "Whenever a patient feels pain, they search for an emergency dentist."]:
    check("staged_scene" in rules(mail(OK, scene)), f'staged scene caught: "{scene[:50]}..."')
check("staged_scene" not in rules(mail(OK, "When a client asks about Google today, how do you handle it?")),
      "a plain question starting 'When a client asks ..., how' is not a scene (the FIREBELLY question)")
check("staged_scene" not in rules(mail(OK, "That's the bigger picture for us.")), "'the bigger picture' is not a staged scene")
for c in ["It's not just about clicks but about calls.", "It's less about the ads and more about the follow-up.",
          "It isn't the budget, it's the targeting.", "This is not a volume problem, it's a quality one.", "It's not about the clicks."]:
    check("contrast" in rules(mail(OK, c)), f'contrast figure caught: "{c}"')
for m in ["The plumber who shows up first wins, and that's the one that gets the call.", "That matters: search is where they decide.",
          "Here's how it would work: you send one account.", "Here's the thing about search."]:
    check("moral" in rules(mail(OK, m)), f'tidy moral / announcer caught: "{m[:40]}"')
WORDS = ["crucial", "vital", "robust", "streamline", "elevate", "unlock", "tailored", "seamless", "leverage", "navigate", "landscape",
         "game-changer", "don't hesitate", "I'd love to", "excited to", "moreover", "furthermore", "it's worth noting", "that said"]
for word in WORDS:
    got = rules(mail(OK, f"Search is {word} here, we think."))
    check(bool(got & {"ai_word", "banned"}), f'word list: "{word}" is caught ({sorted(got & {"ai_word", "banned"})})')
check("ai_word" not in rules(mail("Saw that your clients include landscape design firms.")), "'landscape design' (a client trade) is not the AI word")
for s_ in ["Your family law SEO case study sits under Paid Media, next to a Google Ads one for ecommerce.",
           "Your HVAC page is listed under Services in your menu.", "The case studies are in the footer.",
           "Your blog section sits next to a case study page."]:
    check("site_layout" in rules(mail(s_)), f'a fact about their site\'s organisation caught: "{s_[:50]}"')
check("site_layout" not in rules(mail("Law firms usually want Google Ads running next to it, and that's the part we can take off your plate.")),
      "'running next to it' (Eric's shape) is not a site-layout fact")
for x in ["We've run Google Ads for a lot of home-service businesses.", "We've helped many agencies like yours.",
          "We work with dozens of law firms."]:
    check("inflated" in rules(mail(OK, x)), f'inflated claim caught: "{x}"')
check("inflated" not in rules(mail(OK, "We can take as many accounts as you need.")), "'as many as' is not an inflated claim")

# softeners: at most once per chain; code adds none and strips the extra ones
tw = [{"step": 1, "job": "hook", "channel": "email", "subject": "Google Ads for Acme clients", "reply": False,
       "body": mail(OK, "Just curious, how do you handle search today?")},
      {"step": 2, "job": "approach", "channel": "email", "subject": None, "reply": True,
       "body": mail("Your clients are busy in winter.", "Out of curiosity, which account takes the most time?")}]
lw = w.lint_wave(tw, names=["Zak", "Acme"])
check(any(c["rule"] == "softeners" for c in lw["chain"]), "two softeners in one chain are caught (once per chain at most)")
done = w.apply_rules([dict(x, body=x["body"]) for x in tw], first="Zak", company="Acme")
check("Just curious, how" in done[0]["body"] and "Out of curiosity" not in done[1]["body"] and "Which account takes the most time?" in done[1]["body"],
      "apply_rules keeps the first softener and takes the later one out (capital kept)")
plain = w.apply_rules([{"step": 1, "job": "hook", "channel": "email", "subject": "x y", "reply": False, "body": mail(OK, "How do you handle search today?")}],
                      first="Zak", company="Acme")[0]["body"]
check("How do you handle search today?" in plain and "So I wanted to ask" not in plain and not w.SOFTENER_ANY.search(plain),
      "code adds no softener and no 'So I wanted to ask:' bridge (most questions plain)")
check(not any(c["rule"] == "softeners" for c in w.lint_wave(done, names=["Zak", "Acme"])["chain"]), "after apply_rules the chain passes the softener check")

# Oleh's approved Brad example and the Eric shapes pass every message check
brad = rules(w.BRAD_EXAMPLE, company="NetConnect", subject="Google Ads for NetConnect clients")
check(brad == set(), f"Oleh's APPROVED Brad example passes as the hook email ({sorted(brad)})")
eric_a = rules(w.ERIC_APPROACH_EXAMPLE, job="approach", company="Digital Neighbor")
check(eric_a == set(), f"the Eric approach shape passes ({sorted(eric_a)})")
eric_c = rules(w.ERIC_CASE2_EXAMPLE, job="value", company="Digital Neighbor", subject="Another law firm project")
check(eric_c == set(), f"the Eric Email 3 shape (second case) passes as the agency value email ({sorted(eric_c)})")
brad_li = rules("Hi Brad,\n\n" + "\n\n".join(w.split_email(w.BRAD_EXAMPLE)), job="li_hook", channel="linkedin", company="NetConnect")
check(brad_li == set(), f"the Brad shape passes as a LinkedIn L2 too ({sorted(brad_li)})")
check(not cc.check_touch({"step": 1, "job": "hook", "channel": "email", "subject": "Google Ads for NetConnect clients", "body": w.BRAD_EXAMPLE,
                          "hook_ids": []}, lead_first="Brad", hooks={}, used_elsewhere=set(), segment="agency", allowed_numbers=set()),
      "the Brad example passes chaincheck too (no 'we could take' sales hint any more)")
pr_style = w.style_rules_text()
check(w.BRAD_EXAMPLE.split("\n\n")[1] in pr_style and "Hi Eric," in pr_style and "Hi Dana," in pr_style and "NEVER copy" in pr_style,
      "the prompt carries the Brad example and the Eric shapes as STYLE MODELS (never copied)")
for rule_txt in ["THEY ARE THE EXPERTS", "No staged scenes", "not just X but Y", "at most ONCE in the whole chain", "crucial, vital, robust",
                 "how their website is organised", "never \"a lot of\"", "SHORT PARAGRAPHS"]:
    check(rule_txt in pr_style, f"the prompt states the rule: {rule_txt}")

# ═════════════ C. messages breathe ═════════════
BLOCK = ("Saw that most of Acme's clients are roofers and plumbers across Ohio and Michigan, which is a busy corner of home services "
         "this time of year. We've run Google Ads for repair and home-service businesses, often behind other agencies' names, and "
         "those accounts stay steady until a storm comes through. If search ever gets more than your team can carry, we could take it "
         "on under your name. How do you handle it when several of those clients want more at the same time?")
n_words = len(BLOCK.split())
parts = w.breathe([BLOCK])
check(76 <= n_words <= 84 and 3 <= len(parts) <= 4, f"an {n_words}-word block becomes {len(parts)} paragraphs")
check(" ".join(parts).split() == BLOCK.split(), "the same words, in the same order (only blank lines added)")
check(parts[-1].startswith("How do you handle") and w.OFFER_RX.search(parts[-2]) and parts[-2].startswith("If search ever"),
      "the split is before the offer sentence and before the final question")
check(all(len(p.split()) <= w.PARA_MAX for p in parts), "no paragraph over 45 words")
URLB = ("We wrote up a project at https://itforce.ua/en/cases/roofing-ppc/. It started small and grew over a season with more locations, more "
        "campaigns and more calls each month for the owner. The same pattern held for the second roofer we took on, which surprised us. "
        "Dr. Smith's clinic was the other one, and we liked working with them a lot. Then the winter came and the calls went up again for all of them.")
pu = w.breathe([URLB])
check(any("https://itforce.ua/en/cases/roofing-ppc/." in p for p in pu) and len(pu) >= 2, f"a URL is never split ({len(pu)} parts)")
check(not any(p.endswith("Dr.") for p in pu), "never split after 'Dr.'")
Q = 'Your site says "We fix it fast. We fix it right." and the reviews agree. ' * 4
pq = w.breathe([Q.strip()])
check(all(p.count('"') % 2 == 0 for p in pq), "never split inside a quotation")
check(w.breathe(["Short one. Another short one."]) == ["Short one. Another short one."], "a short paragraph is left alone")
br = w.apply_rules([{"step": 2, "job": "li_hook", "channel": "linkedin", "subject": None, "body": "Hi Zak,\n\n" + BLOCK}], first="Zak", company="Acme")[0]
check(br["body"].count("\n\n") >= 3 and br["body"].startswith("Hi Zak,\n\n"), "apply_rules makes the LinkedIn L2 breathe")
check("paragraph" in rules(mail(" ".join(["word"] * 65) + ".")), "a paragraph still over 60 words (one long sentence or a hand edit) is flagged")

# ═════════════ D. the case line ═════════════
case = {"id": 1, "title": "Google Ads for a law firm", "url": "https://itforce.ua/en/cases/law-ppc/"}
li_body = ch._with_case("Hi Zak,\n\nText.", "linkedin", case)
check(li_body.endswith("Text.\n\nhttps://itforce.ua/en/cases/law-ppc/"), "P9 Part B 9: LinkedIn gets the address on its own last line")
check(ch._with_case("Hi Zak,\n\nText.\n\nArtem", "email", case).endswith("\n\nGoogle Ads for a law firm: https://itforce.ua/en/cases/law-ppc/"),
      "the email keeps the same line under the signature")
check("case_pointer" in rules("Hi Zak,\n\nYour clients are law firms.\n\nFor your legal clients:", job="li_hook", channel="linkedin"),
      "a lead-in line ending with a colon is caught (the old 'For your legal clients:' + URL two lines below)")
for ptr in ["Another legal project of ours, below.", "Below is one close to what your clients need.", "Here's one from our side."]:
    check("case_pointer" in rules(mail(OK, ptr), job="approach"), f'a pointer to the case line is caught: "{ptr}"')

# ═════════════ synthetic data ═════════════
SCAN = {"ok": True, "version": 2, "domain": "x.example", "services": ["SEO", "Web Design", "Social Media", "Branding", "Content"],
        "industries": ["Home Services"], "niches": {"home services": 9}, "title": "Acme", "h1": "We grow local brands"}
with S() as s:
    camp = mdb.MetroCampaign(name="Agency P4d", type="agency", status="active", brief_json="{}")
    niche = mdb.MetroCampaign(name="Niche P4d", type="niche", status="active", brief_json="{}")
    s.add_all([camp, niche])
    s.flush()

    def company(name):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=f"{name.lower()}.example",
                             website_scan_json=json.dumps(dict(SCAN, domain=f"{name.lower()}.example")), website_scan_at=DAY)
        s.add(c)
        s.flush()
        return c

    def lead(name, comp, cid, **kw):
        l = mdb.MetroLead(campaign_id=cid, company_id=comp.id, full_name=name, first_name=name.split()[0], last_name=name.split()[-1],
                          title="Founder", company_name=comp.name, status="new", persona_score=70, persona_verdict="keep", fit_score=70,
                          profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}", source_file="t.csv", created_at=DAY,
                          email=f"{name.split()[0].lower()}@{comp.domain}", email_status="domain_ok", email_type="business", **kw)
        s.add(l)
        s.flush()
        return l.id

    def hooks(comp, cid, n=4):
        # P8 Part G 3: client facts only (their logos and case studies); the service gap and the menu only shape the angle
        for fact, kind, path in [("They publish a case study for a plumbing company.", "case_study", "website.case_studies"),
                                 ("Most of their client logos are home services: roofers, plumbers and HVAC companies.", "clients_niche", "website.client_logos"),
                                 ("They publish a case study for a regional roofing company.", "case_study", "website.case_studies"),
                                 ("Their team grew to 12 people this year.", "team_size", "linkedhelper.company.size"),     # P9: a badge or an
                                 ("Their founder moved the agency's focus to home services this year.", "founder_background", "person.summary")][:n]:  # age has no bridge
            s.add(mdb.MetroHook(company_id=comp.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=cid,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-11-30"}])))
    a1, a2, a3, a4 = company("Roofline"), company("Pipework"), company("Ductly"), company("Nicheco")
    ann = lead("Ann Roof", a1, camp.id)                              # not connected: the email wave (3 facts -> 3 emails)
    bob = lead("Bob Pipe", a2, camp.id, invite_status="connected")   # connected: LinkedIn first, then the email wave
    cat = lead("Cat Duct", a3, camp.id)
    nik = lead("Nik Niche", a4, niche.id)
    hooks(a1, camp.id, 3)
    hooks(a2, camp.id, 5)                                            # P6: both waves need 2 facts each (L2, L3; E1, E2)
    hooks(a3, camp.id, 4)
    hooks(a4, niche.id, 3)
    for url, title in [("https://itforce.ua/en/cases/hvac-ppc/", "Google Ads for an HVAC and plumbing company"),
                       ("https://itforce.ua/en/cases/fridge-ppc/", "Google Ads for a refrigerator repair service"),
                       ("https://itforce.ua/en/cases/roof-ppc/", "Google Ads for a roofing contractor")]:
        s.add(mdb.MetroCaseLink(url=url, title=title, industry_tags="Household services, Local business", service_tags="PPC contextual advertising", country="USA"))
    s.commit()
    CAMP, NICHE, A3 = camp.id, niche.id, a3.id


def stand_in(calls=None, angle="ok"):
    def m(prompt, **kw):
        if calls is not None:
            calls.append(prompt)
        first = re.search(r"THE PERSON: (\w+)", prompt).group(1)
        jobs = re.findall(r'^  (?:L\d \(job "(li_hook|li_close)"|(hook|approach|value|close) \()', prompt, re.M)
        out = []
        for j in [a_ or b_ for a_, b_ in jobs]:
            if j == "li_hook":
                out.append({"job": j, "subject": None, "body": f"Hi {first},\n\nYour plumbing work is the kind of trade account we know well. Google Ads brings in "
                            "the urgent calls for local trades, in our experience. If a client wants it, we can take it on under your name. How do you handle it when one asks?"})
            elif j == "li_close":
                out.append({"job": j, "subject": None, "body": f"Hi {first},\n\nYour roofing case study is the kind of account we take on. If "
                            "search comes up for a roofing client, we can take it on. Worth a word?"})     # P9: the offer once per wave
            elif j == "hook":
                out.append({"job": j, "subject": "Google Ads for your home service clients", "body": (
                    f"Hi {first},\n\nSaw that most of your client logos are home services: roofers, plumbers and HVAC companies. We've run Google Ads "
                    "for repair businesses. Those accounts are quiet, then busy all at once. If search ever gets more than your team can carry, "
                    "we could take it on under your name. Which of those clients asks about ads most often?\n\nArtem")})
            elif j == "approach":
                out.append({"job": j, "subject": None, "body": (
                    f"Hi {first},\n\nYour roofing case study shows the kind of client we'd work for.\n\nYour clients only ever hear from you. Send us one account you're stretched on and we'll scope it.\n\nArtem")})   # P9: one call to action
            elif j == "value":
                if "SECOND case of ours" in prompt:
                    body = (f"Hi {first},\n\nOne more thought on your home service clients."      # P9: code puts THE case sentence in
                            f"\n\nIf a client ever needs more than your team has hours for, I'm here.\n\nArtem")
                elif "practical Google Ads or SEO tip" in prompt:
                    body = (f"Hi {first},\n\nOne tip for a clinic: split brand and treatment searches into their own campaigns, so the budget goes "
                            f"where the bookings are.\n\nIf it helps, I'm around.\n\nArtem")
                else:
                    body = f"Hi {first},\n\nYour team keeps growing with those clients.\n\nIf search ever comes up, I'm here.\n\nArtem"
                out.append({"job": j, "subject": "One more for your clients", "body": body})
            elif j == "close":
                out.append({"job": j, "subject": None, "body": f"Hi {first},\n\nComing back to your growing team: if a client needs search, I'm around.\n\nArtem"})
        return json.dumps({"angle_check": {"verdict": angle, "note": "the roofing case may already include Google Ads" if angle == "flag" else "none"},
                           "touches": out})
    return m


# ═════════════ B. the agency wave: no tip, Email 3 = the second case ═════════════
calls = []
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, ann), s.get(mdb.MetroCampaign, CAMP), ask=stand_in(calls))
    v = ch.chain_view(s, s.get(mdb.MetroLead, ann))
by = {t["job"]: t for t in v["touches"]}
check(r["written"] and [t["job"] for t in v["touches"]] == ["hook", "approach", "value"], f"ann: the agency email wave ({[t['job'] for t in v['touches']]})")
pr = calls[0]
check("practical Google Ads or SEO tip" not in pr and "SECOND case of ours" in pr, "the agency prompt has no tip job; Email 3 is the second case")
check(by["approach"]["case"] and by["value"]["case"] and by["approach"]["case"]["id"] != by["value"]["case"]["id"],
      f"Email 3 carries a DIFFERENT matching case ({by['approach']['case']['title']} / {by['value']['case']['title']})")
check(by["value"]["variant"] == "case2" and by["value"]["body"].rstrip().endswith(by["value"]["case"]["url"])
      and f"{by['value']['case']['title']}: {by['value']['case']['url']}" in by["value"]["body"], "the case line '<title>: <url>' stands under Email 3")
check(sum(1 for t in v["touches"] if t["case"]) == 2, "at most one case link per email, never the same case twice in the wave")
print("   flags:", [(t["step"], [f["text"] for f in t["checks"]]) for t in v["touches"] if t["checks"]], v["notes"].get("chain_flags"))
check(v["notes"]["ok"] and v["status"]["state"] == "written", f"the agency wave passes every check ({v['status']['label']})")
check(all(t["body"].count("\n\n") >= 3 for t in v["touches"]), "every email breathes (greeting, paragraphs, sign-off)")
hook_paras = w.split_email(by["hook"]["text"])
check(len(hook_paras) >= 3 and hook_paras[-1].endswith("?") and all(len(p.split()) <= w.PARA_MAX for p in hook_paras),
      f"the hook email was split by code into {len(hook_paras)} short paragraphs, the question alone")
check("delivery_hint" not in pr and ("this one, in your own words, and no other" in pr) and "Brad" in pr,
      "P8 Part G 1: the approach gets ONE rotated delivery detail per lead; the prompt carries the examples")

# connected (LinkedIn first + email wave): three matching cases = L2, the approach and Email 3 each a different one
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, bob), s.get(mdb.MetroCampaign, CAMP), ask=stand_in())
    v = ch.chain_view(s, s.get(mdb.MetroLead, bob))
cids = [t["case"]["id"] for t in v["touches"] if t["case"]]
li2 = next(t for t in v["touches"] if t["job"] == "li_hook")
check(len(cids) == 3 and len(set(cids)) == 3, f"bob: L2, the approach and Email 3 carry three different cases ({cids})")
check(li2["body"].rstrip().endswith(f"\n\n{li2['case']['url']}") and not w._li_paras(li2["text"])[-1].endswith(":"),
      "P9 Part B 9: the LinkedIn L2 case address is on its own last line, with no lead-in line")
print("   flags:", [(t["step"], [f["text"] for f in t["checks"]]) for t in v["touches"] if t["checks"]], v["notes"].get("chain_flags"))
check(v["notes"]["ok"], f"bob's two waves pass every check ({v['status']['label']})")

# no second case left: Email 3 is a short follow-up on the next unused fact (then a callback)
with S() as s:
    for c in s.query(mdb.MetroCaseLink).filter(mdb.MetroCaseLink.url.in_(["https://itforce.ua/en/cases/fridge-ppc/", "https://itforce.ua/en/cases/roof-ppc/"])).all():
        s.delete(c)
    s.commit()
    ctx = ch.wave_context(s, s.get(mdb.MetroLead, cat), s.get(mdb.MetroCampaign, CAMP))
check(ctx["value_kind"] == "fact" and "value" in ctx["fact_for"] and ctx["fact_for"]["value"].kind == "team_size",
      f"one case only: Email 3 takes the next unused fact ({ctx['value_kind']})")
with S() as s:
    for h in s.query(mdb.MetroHook).filter(mdb.MetroHook.company_id == A3, (mdb.MetroHook.kind == "team_size") | mdb.MetroHook.fact.like("%plumbing company%")).all():
        s.delete(h)
    s.commit()
    ctx = ch.wave_context(s, s.get(mdb.MetroLead, cat), s.get(mdb.MetroCampaign, CAMP))
    prompt_cb = ch.build_prompt(s, s.get(mdb.MetroLead, cat), s.get(mdb.MetroCampaign, CAMP), ctx)
check(ctx["value_kind"] == "callback" and "comes back to the angle in new words" in prompt_cb, "no case and no fact left: a callback to the angle")

# a fact about how their site is organised is never recited (Eric's approach fact on the copy: "filed under Paid Media")
lay = mdb.MetroHook(id=901, fact="They publish a Family law SEO case study filed under Paid Media alongside a Google ads case study.",
                    kind="case_study", source_field="website.case_studies", scope="company")
okh = mdb.MetroHook(id=902, fact="Their case studies include Shopify development and ecommerce SEO work.", kind="case_study",
                    source_field="website.case_studies", scope="company")
check([h.id for h in ch.usable_facts([lay, okh])] == [902], "a site-layout fact is not a usable fact (never recited)")

# the niche line keeps the tip
with S() as s:
    ctx = ch.wave_context(s, s.get(mdb.MetroLead, nik), s.get(mdb.MetroCampaign, NICHE))
    prompt_n = ch.build_prompt(s, s.get(mdb.MetroLead, nik), s.get(mdb.MetroCampaign, NICHE), ctx)
check(ctx["value_kind"] is None and "One practical tip for THEIR business" in prompt_n, "the NICHE line keeps its tip email (P6 Part B: a tip + the mini-audit)")
check("lesson" in rules(mail("One tip: add negatives like jobs and salary to every campaign."), job="value", segment="agency")
      and "lesson" not in rules(mail("One tip: add negatives like jobs and salary to every campaign."), job="value", segment="niche"),
      "a lesson in the AGENCY Email 3 is caught; the niche tip is allowed")
check("number" in {f["rule"] for f in cc.check_touch({"step": 3, "job": "value", "channel": "email", "subject": "x y", "body": mail("That account grew 40 percent."),
                                                      "hook_ids": []}, lead_first="Zak", hooks={}, used_elsewhere=set(), segment="agency", allowed_numbers=set())},
      "a number in the agency Email 3 is checked (an invented result), no longer 'numbers free'")
check("Then the CASE sentence given in the message's CASE line, word for word" in w.agency_value_job("case2", "X")
      and "Here's another one of ours" in w.agency_value_job("case2", "X"),
      "P8 Part B / P9: the Email 3 job names the case once, in THE case sentence, never first; never 'Here's another one of ours'")

# ═════════════ E. the angle note is a note ═════════════
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, ann), s.get(mdb.MetroCampaign, CAMP), ask=stand_in(angle="flag"))
    v = ch.chain_view(s, s.get(mdb.MetroLead, ann))
check(v["notes"].get("chain_notes") and v["notes"]["chain_notes"][0]["rule"] == "angle" and not any(f["rule"] == "angle" for f in v["notes"]["chain_flags"]),
      "the model's 'a fact may contradict the angle' is a NOTE (chain_notes), not a chain flag")
print("   flags:", [(t["step"], [f["text"] for f in t["checks"]]) for t in v["touches"] if t["checks"]], v["notes"].get("chain_flags"))
check(v["status"]["state"] == "written" and v["notes"]["ok"], f"the note alone does not make the chain 'Do not send as is' ({v['status']['label']})")
with S() as s:
    ch.approve(s, s.get(mdb.MetroLead, ann))
    approved = s.get(mdb.MetroLead, ann).chain_approved_at is not None
check(approved, "a chain with only the angle note can be approved (no Send anyway needed)")
with S() as s:                     # a real chain check still blocks
    ems = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == bob, mdb.MetroTouch.channel == "email").order_by(mdb.MetroTouch.step).all()
    changed = {ems[0].id, ems[1].id}
    before = {x.id: (x.body, x.approved_at) for x in s.query(mdb.MetroTouch).all()}
    ems[0].body = ems[0].body.replace("Which of those clients", "Just curious, which of those clients")
    ems[1].body = ems[1].body.replace("Send us one account", "Out of curiosity, send us one account")   # P9: the approach has one call to action
    s.commit()
    res = ch.recheck(s, s.get(mdb.MetroLead, bob), s.get(mdb.MetroCampaign, CAMP))
    s.commit()
check(not res["ok"], "a real check (two softeners) still blocks the chain")
with S() as s:
    s.add(mdb.MetroSetting(key="chain_checks_version", value="1")) if s.get(mdb.MetroSetting, "chain_checks_version") is None else None
    s.commit()
    out = ch.recheck_all(s)
    after = {x.id: (x.body, x.approved_at) for x in s.query(mdb.MetroTouch).all()}
check(ch.CHECKS_VERSION >= 2 and out["leads"] >= 2 and all(after[k] == before[k] for k in before if k not in changed),
      f"recheck_all (CHECKS_VERSION 2): no text and no approval changed ({out})")

print("\nall passed" if bad == 0 else f"\n{bad} FAILED")
sys.exit(1 if bad else 0)
