"""What an inbound message is. PURE: no database, no network. Ported from DevScout (baba-leada src/utils/replyKeywords.js,
replyTriage.js, autoReply.js, mailSweep.js); the keyword lists are DevScout's, five languages (en, de, fr, it, es), plus the
Ukrainian / Russian auto-reply subjects autoReply.js carries.

classify(msg) -> {"kind": "bounce" | "bounce_soft" | "auto_reply" | "opt_out" | "reply", "why", "tag", "failed_address", "code"}
  1. bounce       a delivery report (mailer-daemon / postmaster, or a delivery-status part). HARD only on a 5.x.x status (or a 5xx
                  reply code); 4.x.x or no code = "bounce_soft", reported and NOT acted on (DevScout's rule: subject wording never
                  decides a bounce). The failed address comes from the report's Final-Recipient / Original-Recipient line.
  2. auto_reply   an automatic message (headers Auto-Submitted / X-Autoreply / Precedence ..., a no-reply sender, an out-of-office
                  subject, two out-of-office phrases in the body, or one of DevScout's auto-reply keywords). Never a reply.
  3. opt_out      a hard no or "remove me / unsubscribe" (DevScout's OPT_OUT_HARD). A soft "not now" is NOT an opt-out.
  4. reply        anything else from the person: a real reply; `tag` is DevScout's triage (interested, question, not_interested,
                  wrong_person, unclear) for the CRM card's temperature suggestion.
`msg`: {"from", "subject", "text", "headers": {lowercase name: value}, "content_type"}.
"""
from __future__ import annotations

import re
import unicodedata

DAYS = {
    "en": "monday|tuesday|wednesday|thursday|friday|tomorrow|next week",
    "de": "montag|dienstag|mittwoch|donnerstag|freitag|morgen|nachste woche",
    "fr": "lundi|mardi|mercredi|jeudi|vendredi|demain|semaine prochaine",
    "it": "lunedi|martedi|mercoledi|giovedi|venerdi|domani|prossima settimana",
    "es": "lunes|martes|miercoles|jueves|viernes|manana|proxima semana",
}
KEYWORDS = {
    "auto_reply": {
        "en": [r"out of (the )?office", r"automatic(ally generated)? (reply|response)", r"\bauto-?reply\b", r"\bautoreply\b", r"this is an automated",
               r"i am (currently )?(away|out of (the )?office|on (annual |maternity |parental |sick )?leave)",
               r"i'?m (currently )?(away|out of (the )?office|on (annual |maternity |parental |sick )?leave)", r"limited access to (my )?(e-?mail|inbox)",
               r"will (be )?(back|return|respond|reply) (on|after|from) ", r"do not reply to this (e-?mail|message)"],
        "de": [r"abwesenheitsnotiz", r"abwesenheitsmeldung", r"\babwesenheit\b", r"automatische antwort", r"bin (derzeit |zurzeit |momentan )?nicht im (buro|haus)",
               r"bin (derzeit |zurzeit |momentan )?(im urlaub|abwesend|nicht erreichbar)", r"ausser haus", r"bin (ab|vom|bis) .{0,30}(wieder )?(erreichbar|im buro|zuruck)"],
        "fr": [r"reponse automatique", r"message d'absence", r"je suis (actuellement )?(absent|en conges|hors du bureau)", r"hors du bureau", r"en conges jusqu",
               r"de retour (le|a partir|des)"],
        "it": [r"risposta automatica", r"messaggio automatico", r"fuori sede", r"fuori ufficio", r"sono (attualmente )?(assente|in ferie)", r"in ferie fino"],
        "es": [r"respuesta automatica", r"mensaje automatico", r"fuera de la oficina", r"estoy (de vacaciones|ausente|fuera)", r"de vacaciones hasta", r"regresare el"],
    },
    "wrong_person": {
        "en": [r"wrong person", r"not the (right|correct) (person|contact)", r"(you('ve| have) )?(reached|contacted) the wrong",
               r"i('m| am) not (the )?(right person|responsible|in charge)", r"not (my|the) (area|department|responsibility|remit)",
               r"no longer (works|working|with|at) (here|the company|us|[a-z]+)", r"(has|have) left the company",
               r"please (contact|reach out to|speak to|get in touch with) [^.]{0,60}(instead|rather)", r"you (should|might want to) (contact|speak to|reach out to|talk to)",
               r"forward(ed)? (this|your (e-?mail|message)) to", r"wrong (e-?mail|address)"],
        "de": [r"falsche[rn]? (ansprechpartner|person|adresse)", r"nicht (der|die) richtige", r"nicht zustandig", r"nicht mehr (bei|im unternehmen|in der firma|tatig)",
               r"hat (das unternehmen|die firma) verlassen", r"bitte wenden sie sich an", r"leite (ich )?(das|ihre).{0,30}weiter"],
        "fr": [r"pas la bonne personne", r"mauvaise personne", r"n'est plus (dans|chez|au sein)", r"a quitte (la societe|l'entreprise)", r"vous devriez contacter",
               r"adressez-vous a", r"je ne suis pas (la personne|responsable|en charge)"],
        "it": [r"non sono la persona giusta", r"persona sbagliata", r"non (lavora|e) piu (qui|presso|in)", r"ha lasciato l'azienda", r"non sono (io )?(il |la )?responsabile",
               r"si rivolga a", r"contatti (il|la|i miei)"],
        "es": [r"no soy la persona", r"persona equivocada", r"ya no trabaja", r"ha dejado la empresa", r"no soy (el |la )?responsable", r"contacte (con|a) ", r"dirijase a"],
    },
    "not_interested": {
        "en": [r"^(no|nope|no\.|not really)[.! ]*$", r"not interested", r"\bno interest\b", r"we('re| are) not interested", r"\bno,? thanks?\b", r"\bno,? thank you\b",
               r"\bnot (right )?now\b", r"not at the moment", r"not at this time", r"not a priority", r"not relevant", r"not (a )?(fit|needed|required)",
               r"(we|we've) (are )?(all set|covered)", r"we already (have|work|use|got)", r"\bdon'?t need\b", r"\bdo not need\b", r"\bno need\b", r"not looking",
               r"no budget", r"\bno [a-z]{1,15} (needed|necessary|required)\b", r"maybe (later|next (year|quarter|month))", r"reach out (again )?(later|next)",
               r"please (remove|take) me", r"\bunsubscribe\b", r"stop (contacting|e-?mailing|messaging|writing)",
               r"(do not|don'?t|please don'?t) (contact|e-?mail|message|call|phone)"],
        "de": [r"^(nein|nee)[.! ]*$", r"kein interesse", r"nicht interessiert", r"kein bedarf", r"danke,? nein", r"nein,? danke",
               r"\b(derzeit|aktuell|momentan|zurzeit|im moment|im augenblick) nicht\b", r"brauchen wir nicht", r"haben wir (bereits|schon)",
               r"bitte (entfernen|streichen|loschen)", r"keine weiteren (mails|nachrichten|e-?mails)", r"nicht relevant", r"kein budget", r"nicht (mehr )?kontaktieren"],
        "fr": [r"^(non)[.! ]*$", r"pas interesse", r"aucun interet", r"pas (pour le moment|maintenant|le moment|actuellement)", r"non,? merci", r"pas de besoin",
               r"nous avons deja", r"pas pertinent", r"ne nous contactez plus", r"retirez-moi", r"desabonner|desinscrire"],
        "it": [r"^(no)[.! ]*$", r"non siamo interessati", r"non sono interessat[oa]", r"non (ci )?interessa", r"nessun interesse", r"no,? grazie", r"non ora",
               r"non al momento", r"per ora no", r"non ci serve", r"abbiamo gia", r"non rilevante", r"non contattarmi|non ci contatti", r"cancellami|rimuovimi"],
        "es": [r"^(no)[.! ]*$", r"no nos interesa", r"no me interesa", r"sin interes", r"no,? gracias", r"ahora no", r"por ahora no", r"no es el momento",
               r"en este momento no", r"no necesitamos", r"ya tenemos", r"no es relevante", r"no me contacten|no nos contacte", r"eliminame|darme de baja"],
    },
    "interested_strong": {
        "en": [r"send (me|us|over) (some |the |more |your |any )?(info|information|details|deck|presentation|pricing|quote|case|brochure|portfolio|examples|material)",
               r"(more|further|additional) (info|information|details)", r"tell (me|us) more", r"sounds (interesting|good|great|promising)",
               r"(i|we)('d| would) (be )?(interested|love|like|happy)", r"(i am|i'm|we are|we're) (very |quite |also )?interested",
               r"let'?s (talk|chat|connect|schedule|set up|jump on|have a call|catch up)", r"happy to (chat|talk|connect|jump|have a call|discuss|meet|learn)",
               r"(schedule|book|set up|arrange|plan) (a |an |the )?(call|meeting|time|demo|slot|chat)", r"(how|what) about (" + DAYS["en"] + r"|\d)",
               r"(monday|tuesday|wednesday|thursday|friday) (at|around|after|before|morning|afternoon)",
               r"(i am|i'm|we are|we're) (free|available) (on|at|next|this|tomorrow|" + DAYS["en"] + ")", r"(calendly|cal\.com|meet\.google|teams\.microsoft|zoom\.us)",
               r"(can|could) you (send|share)", r"please (send|share)", r"i(?:'d| would) like to (learn|know|hear|see|discuss)"],
        "de": [r"(schicken|senden) sie (mir|uns)", r"(schick|send) (mir|uns) (doch |bitte )?(mal )?", r"mehr (informationen|infos|details)", r"weitere (informationen|infos|details)",
               r"klingt (interessant|gut|spannend)", r"(haben|hatten) (wir |ich )?interesse", r"bin interessiert", r"sind interessiert", r"interessiert (mich|uns)",
               r"lassen sie uns", r"gerne (telefonieren|sprechen|austauschen|ein gesprach|einen termin)", r"passt (es )?(ihnen|dir|euch)",
               r"(" + DAYS["de"] + r") (um|ab|gegen|vormittag|nachmittag)", r"konnen sie (mir|uns) .{0,40}(schicken|senden|zeigen|zukommen)"],
        "fr": [r"envoyez-(moi|nous)", r"plus d'informations", r"plus de details", r"(ca|cela) (m'|nous )?interesse", r"(je suis|nous sommes) interesse", r"parlons-en",
               r"on peut (en parler|s.appeler|se parler)", r"pouvez-vous (m'|nous )?(envoyer|transmettre)", r"(" + DAYS["fr"] + r") (a|vers|matin|apres-midi)",
               r"disponible (le|ce|demain|" + DAYS["fr"] + ")"],
        "it": [r"inviami|inviateci|mandami|mandateci", r"maggiori informazioni|piu informazioni|piu dettagli", r"(mi|ci) interessa", r"(sono|siamo) interessat[oi]",
               r"sentiamoci", r"possiamo (sentirci|parlare|fissare|sentire)", r"puoi (inviare|mandare)|potete (inviare|mandare)",
               r"(" + DAYS["it"] + r") (alle|verso|mattina|pomeriggio)", r"disponibile (il|domani|" + DAYS["it"] + ")"],
        "es": [r"enviame|enviadme|envieme|mandame", r"mas informacion|mas detalles", r"(me|nos) interesa", r"(estoy|estamos) interesad[oa]s?", r"hablemos",
               r"podemos (hablar|quedar|agendar)", r"puedes (enviar|mandar)|pueden (enviar|mandar)", r"(" + DAYS["es"] + r") (a las|por la|temprano|tarde)",
               r"disponible (el|manana|" + DAYS["es"] + ")"],
    },
    "interested_weak": {
        "en": [r"\b(call|chat|meeting|demo|intro|catch-?up)\b", r"\b(pricing|prices|quote|rates|cost|brochure|references|portfolio)\b", r"case stud(y|ies)"],
        "de": [r"\b(termin|telefonat|gesprach|call|meeting|demo|vorstellung)\b", r"\b(preise|preis|angebot|referenzen|kosten)\b"],
        "fr": [r"\b(appel|rendez-vous|reunion|demo|echange)\b", r"\b(tarifs?|devis|references|prix)\b"],
        "it": [r"\b(chiamata|appuntamento|riunione|demo|incontro)\b", r"\b(preventivo|listino|prezzi|prezzo|referenze)\b"],
        "es": [r"\b(llamada|reunion|cita|demo|videollamada)\b", r"\b(presupuesto|precios?|tarifas?|referencias)\b"],
    },
    "question_words": {
        "en": [r"^(what|how|who|why|when|where|which|could you|can you|do you|does|is it|are you)\b"],
        "de": [r"^(was|wie|wer|warum|wann|wo|welche[rsn]?|konnen sie|haben sie|ist das|sind sie)\b"],
        "fr": [r"^(que|quoi|comment|qui|pourquoi|quand|ou|quel(le)?s?|pouvez-vous|avez-vous|est-ce)\b"],
        "it": [r"^(che cosa|cosa|come|chi|perche|quando|dove|quale|quali|potete|avete|puoi)\b"],
        "es": [r"^(que|como|quien|por que|porque|cuando|donde|cual|cuales|pueden|tienen|puedes)\b"],
    },
}
OPT_OUT_HARD = [r"not interested", r"\bno interest\b", r"we('re| are) not interested", r"\bno,? thanks?\b", r"\bno,? thank you\b", r"remove me",
                r"take me off", r"unsubscribe", r"(do not|don't|stop) (contact|email|message|write)", r"not relevant", r"kein interesse",
                r"nicht interessiert", r"nein,? danke", r"bitte (entfernen|streichen|keine)", r"pas interess", r"non,? merci", r"ne nous contactez plus",
                r"retirez-moi", r"non (ci )?interessa", r"non siamo interessati", r"no,? grazie", r"no (me|nos) interesa", r"no,? gracias",
                r"desabonner|desinscrire", r"cancellami|rimuovimi", r"darme de baja|eliminame"]
AUTO_HEADERS = (("auto-submitted", lambda v: bool(v) and v.strip().lower() != "no"), ("x-autoreply", bool), ("x-autorespond", bool),
                ("precedence", lambda v: bool(re.search(r"auto_reply|bulk|junk", v or "", re.I))), ("x-auto-response-suppress", bool))
AUTO_SENDER = re.compile(r"(^|[<\s])(no-?reply|do-?not-?reply)@", re.I)
DAEMON_SENDER = re.compile(r"(^|[<\s\"])(mailer-daemon|postmaster)@|mail delivery (subsystem|system)", re.I)
AUTO_SUBJECT = re.compile(r"automatic reply|auto-?reply|out of office|\bOOO\b|vacation|\baway\b|автовідповідь|автоматична відповідь|автоответ|"
                          r"автоматический ответ|не в офісі|вне офиса|abwesenheit|réponse automatique|reponse automatique|respuesta automática|"
                          r"respuesta automatica|risposta automatica|autosvar", re.I)
AUTO_BODY = [re.compile(x, re.I) for x in (r"out of (the )?office", r"i will be back", r"limited access to (my )?email", r"thank you for your email",
                                            r"this is an automated", r"i'?m currently away", r"(will|'ll) (respond|reply) (to everything )?when i (return|'m back)",
                                            r"away from email")]
BOUNCE_SUBJECT = re.compile(r"undeliverable|undelivered mail|delivery status notification|failure notice|returned to sender|could not be delivered|"
                            r"delivery (has )?failed|mail delivery failed|unzustellbar|non remis", re.I)
STATUS_RE = re.compile(r"\b([45])\.(\d{1,3})\.(\d{1,3})\b")
REPLY_CODE_RE = re.compile(r"\b([45])\d{2}[\s-]")
RECIPIENT_RE = re.compile(r"^(?:final|original)-recipient\s*:\s*(?:rfc822\s*;)?\s*<?([^\s<>;]+@[^\s<>;]+?)>?\s*$", re.I | re.M)
ADDR_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def normalize(text: str | None) -> str:
    t = unicodedata.normalize("NFD", str(text or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("ß", "ss").replace("’", "'").replace("‘", "'").replace("ʼ", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", t.lower()).strip()


_C = {k: [re.compile(x, re.I) for lang in v.values() for x in lang] for k, v in KEYWORDS.items()}
_OPT = [re.compile(x, re.I) for x in OPT_OUT_HARD]


def _hit(lst, text):
    for rx in lst:
        m = rx.search(text)
        if m:
            return m.group(0)
    return None


def fresh_text(text: str | None) -> str:
    """The person's own words: quoted history ("> ...", "On ... wrote:", "-----Original Message-----") cut off."""
    out = []
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if re.match(r"^(on .{0,120} wrote:|am .{0,120} schrieb .{0,60}:|le .{0,120} a écrit\s*:|-{2,}\s*original message\s*-{2,}|from:\s.+@)", s, re.I):
            break
        if s.startswith(">"):
            continue
        out.append(line)
    return "\n".join(out).strip()


def triage_tag(text: str) -> tuple[str, str | None]:
    """DevScout's triage of a real reply: (tag, the phrase that decided it)."""
    t = normalize(text)
    if not t:
        return "unclear", None
    w = _hit(_C["wrong_person"], t)
    if w:
        return "wrong_person", w
    no = _hit(_C["not_interested"], t)
    if no:
        rest = t
        for rx in _C["not_interested"]:
            rest = rx.sub(" ", rest)
        strong = _hit(_C["interested_strong"], re.sub(r"\s+", " ", rest))
        return ("unclear", f"{no} / {strong}") if strong else ("not_interested", no)
    s = _hit(_C["interested_strong"], t) or _hit(_C["interested_weak"], t)
    if s:
        return "interested", s
    if "?" in t:
        return "question", "?"
    q = _hit(_C["question_words"], t)
    return ("question", q) if q else ("unclear", None)


def classify_bounce(text: str) -> dict:
    s = str(text or "")
    m = STATUS_RE.search(s)
    if m:
        return {"hard": m.group(1) == "5", "code": m.group(0)}
    m = REPLY_CODE_RE.search(s)
    if m:
        return {"hard": m.group(1) == "5", "code": m.group(0).strip()}
    return {"hard": False, "code": None}


def is_report(msg: dict) -> bool:
    ct = str(msg.get("content_type") or "")
    return bool(DAEMON_SENDER.search(str(msg.get("from") or "")) or re.search(r"delivery-status|report-type=delivery-status", ct, re.I)
                or (BOUNCE_SUBJECT.search(str(msg.get("subject") or "")) and STATUS_RE.search(str(msg.get("text") or ""))))


def failed_address(text: str, own: str | None = None) -> str | None:
    m = RECIPIENT_RE.search(str(text or ""))
    if m:
        return m.group(1).strip().rstrip(".").lower()
    for a in ADDR_RE.findall(str(text or "")):
        al = a.lower()
        if own and al == own.lower():
            continue
        if not re.match(r"(mailer-daemon|postmaster|no-?reply)@", al):
            return al
    return None


def auto_signals(msg: dict) -> list[str]:
    h = {str(k).lower(): str(v) for k, v in (msg.get("headers") or {}).items()}
    sig = [f"header:{k}" for k, test in AUTO_HEADERS if test(h.get(k) or "")]
    if sig:
        return sig
    if AUTO_SENDER.search(str(msg.get("from") or "")):
        return ["sender"]
    if AUTO_SUBJECT.search(str(msg.get("subject") or "")):
        return ["subject"]
    body = str(msg.get("text") or "")
    n = sum(1 for rx in AUTO_BODY if rx.search(body))
    if n >= 2:
        return [f"body:{n}"]
    kw = _hit(_C["auto_reply"], normalize(fresh_text(body)))
    return [f"keyword:{kw}"] if kw else []


def classify(msg: dict, *, own_address: str | None = None) -> dict:
    """One inbound message. See the module docstring for the order."""
    text = str(msg.get("text") or "")
    if is_report(msg):
        b = classify_bounce(text)
        return {"kind": "bounce" if b["hard"] else "bounce_soft", "code": b["code"], "failed_address": failed_address(text, own_address),
                "why": (f"delivery report, status {b['code']}" if b["code"] else "delivery report without a status code (not acted on)"), "tag": None}
    sig = auto_signals(msg)
    if sig:
        return {"kind": "auto_reply", "why": ", ".join(sig), "tag": "auto_reply", "code": None, "failed_address": None}
    own_words = normalize(fresh_text(text) + " " + re.sub(r"^\s*((re|aw|sv|fwd?)\s*:\s*)+", "", str(msg.get("subject") or ""), flags=re.I))
    o = _hit(_OPT, normalize(fresh_text(text)))
    if o:
        return {"kind": "opt_out", "why": f'opt-out: "{o}"', "tag": "not_interested", "code": None, "failed_address": None}
    tag, why = triage_tag(fresh_text(text) or own_words)
    return {"kind": "reply", "why": why or "a message from the person", "tag": tag, "code": None, "failed_address": None}
