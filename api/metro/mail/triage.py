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
  4. reply        anything else from the person: a real reply; `tag` is DevScout's triage (interested, question, follow_up_later,
                  not_interested, wrong_person, unclear; TRIAGE_VERSION 3 since P11 Part B) for the CRM card; plus review / left_company /
                  points_elsewhere / in_house.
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
               r"not relevant", r"not (a )?(fit|needed|required)", r"(we|we've) (are )?(all set|covered)", r"we already (have|work|use|got)", r"\bdon'?t need\b",
               r"\bdo not need\b", r"\bno need\b", r"\bno [a-z]{1,15} (needed|necessary|required)\b", r"please (remove|take) me", r"\bunsubscribe\b",
               r"stop (contacting|e-?mailing|messaging|writing)", r"(do not|don'?t|please don'?t) (contact|e-?mail|message|call|phone)"],
        "de": [r"^(nein|nee)[.! ]*$", r"kein interesse", r"nicht interessiert", r"kein bedarf", r"danke,? nein", r"nein,? danke", r"brauchen wir nicht",
               r"haben wir (bereits|schon)", r"bitte (entfernen|streichen|loschen)", r"keine weiteren (mails|nachrichten|e-?mails)", r"nicht relevant", r"nicht (mehr )?kontaktieren"],
        "fr": [r"^(non)[.! ]*$", r"pas interesse", r"aucun interet", r"non,? merci", r"pas de besoin", r"nous avons deja", r"pas pertinent", r"ne nous contactez plus",
               r"retirez-moi", r"desabonner|desinscrire"],
        "it": [r"^(no)[.! ]*$", r"non siamo interessati", r"non sono interessat[oa]", r"non (ci )?interessa", r"nessun interesse", r"no,? grazie", r"non ci serve",
               r"abbiamo gia", r"non rilevante", r"non contattarmi|non ci contatti", r"cancellami|rimuovimi"],
        "es": [r"^(no)[.! ]*$", r"no nos interesa", r"no me interesa", r"sin interes", r"no,? gracias", r"no necesitamos", r"ya tenemos", r"no es relevante",
               r"no me contacten|no nos contacte", r"eliminame|darme de baja"],
    },
    # P11 Part B (DevScout item 36a, 11 Dec 2026): the person we wrote to LEFT the company. A signal, not the end: the rest is read too.
    "left_company": {
        "en": [r"no longer (works|working|with|at|employed|part of)\b", r"(has|have|had) (since )?left (the company|us|our company|the team|the business|the firm|[a-z]+ (company|team|group))",
               r"\bleft (the|our) (company|team|organi[sz]ation|business|firm)\b",
               r"(?:^|[.!?,;] )[a-z]+ (has )?left\b(?! (you|a|an|me|it|this|that|my|your|his|her|them|the (message|voicemail|note)))",
               r"\b(has|have) moved on (from|to)\b", r"\bis no longer (here|with us|at)\b"],
        "de": [r"nicht mehr (bei|im unternehmen|in der firma|tatig|fur uns|in unserem)", r"hat (das unternehmen|die firma|uns) verlassen", r"ist (aus dem unternehmen )?ausgeschieden"],
        "fr": [r"n'est plus (dans|chez|au sein|avec|parmi)", r"a quitte (la societe|l'entreprise|notre|nous)"],
        "it": [r"non (lavora|e) piu (qui|presso|in|con)", r"ha lasciato (l'azienda|la societa|la nostra|il nostro)"],
        "es": [r"ya no trabaja", r"ya no (esta|forma parte)", r"ha dejado la empresa", r"dejo la empresa"],
    },
    # 36a: after a wrong-person / left-company signal these POINT to someone else ("please contact Mark"): then Wrong person stays the tag.
    "points_elsewhere": {
        "en": [r"\b(please|kindly|you can|you could|you should|you may|you might want to|feel free to|best to|better to|happy to have you)( [a-z]+)? (contact|reach out to|speak (to|with)|talk to|get in touch with|write to|e-?mail|ask)\b",
               r"\b(contact|reach out to|speak (to|with)|talk to|get in touch with|write to|e-?mail|ask) (my|our|his|her|their) (colleague|manager|team|department|boss|successor|replacement|head of)",
               r"\b(contact|reach out to|speak (to|with)|talk to|write to|e-?mail|ask) (him|her|them)\b",
               r"\bwho (to|you should|you could|you can) (ask|contact|talk to|speak (to|with)|reach out to)\b", r"forward(ed)? (this|your)",
               r"\bis (now )?(responsible|in charge|handling|the right person|the best person)\b"],
        "de": [r"wenden sie sich an", r"kontaktieren sie", r"leite (ich )?(das|ihre).{0,30}weiter", r"mein(e|en)? kolleg", r"zustandig ist"],
        "fr": [r"contacter", r"adressez-vous", r"mon collegue|ma collegue", r"transmets"],
        "it": [r"si rivolga", r"contatti", r"collega", r"inoltro"],
        "es": [r"contacte", r"dirijase", r"companer[oa]", r"reenvio"],
    },
    # 36a: "don't need it AT THE MOMENT" is a soft no, unless a HARD no is in the same reply.
    "need_later": {
        "en": [r"(don'?t|do not|doesn'?t|does not|won'?t|will not) (really |currently |yet )?need [^.!?]{0,70}\b(at the moment|for now|right now|at this time|at present|currently|for the time being|this year)\b",
               r"\b(at the moment|for now|right now|at this time|currently|for the time being),? (we |i )?(don'?t|do not) (really )?need\b",
               r"\bno need [^.!?]{0,40}\b(for now|at the moment|right now|at this time|currently)\b", r"\bnot needed (at the moment|for now|right now|at this time|currently)\b"],
        "de": [r"brauchen (wir |ich )?[^.!?]{0,40}(derzeit|aktuell|momentan|im moment|zurzeit) (nicht|kein)", r"(derzeit|aktuell|momentan|im moment|zurzeit) (keinen|kein) bedarf"],
        "fr": [r"(pas|aucun) besoin [^.!?]{0,40}(pour le moment|actuellement|en ce moment|pour l'instant)"],
        "it": [r"non (ne )?abbiamo bisogno [^.!?]{0,40}(al momento|per ora|attualmente)"],
        "es": [r"no necesitamos [^.!?]{0,40}(por ahora|de momento|en este momento|actualmente)"],
    },
    # DevScout item 39a (14 Dec 2026): "we have our in-house team (for now)" = a no; the timing words around it do not make it a soft no.
    "in_house": {
        "en": [r"\b(we|we've|we have|we've got|we got|we already have) (got )?(our own|an?|our) (internal |dedicated |own )?(in[- ]?house|internal) (\w+ ){0,3}(team|teams|development|developers|engineers|engineering|department|resources|staff|capabilit\w*)",
               r"\b(our own|an?|our) in[- ]?house (\w+ ){0,3}(team|teams|development|developers|engineers|engineering|department|resources|staff)",
               r"\b(we )?(do|does|handle|handles|develop|build|keep) (it|this|that|all|everything|development|software|our software|the work|these|such (work|projects))( \w+){0,2} in[- ]?house\b",
               r"\b(handled|done|developed|built|covered|managed) (internally|in[- ]?house)\b",
               r"\bwe (currently |already |now |still |do )?have our own (\w+ ){0,3}(team|developers|engineers|engineering|department|people)\b",
               r"\b(not|aren'?t|are not|don'?t|do not) (using|use|work with|working with|need|looking for|hire|hiring) (any )?(external |outside |third[- ]party )?(contractors|outsourc\w*|external (partners?|vendors?|teams?|resources|developers)|vendors|agencies)",
               r"\b(everything|all) (is )?(done|handled) (internally|in[- ]?house)\b"],
        "de": [r"(eigene[sn]?|interne[sn]?) (entwicklungs)?(team|abteilung|entwickler|entwicklung)", r"machen wir (alles )?(selbst|intern|inhouse)", r"intern (gelost|abgedeckt|entwickelt)"],
        "fr": [r"equipe (interne|de developpement interne)", r"en interne", r"nos propres (developpeurs|equipes|ingenieurs)"],
        "it": [r"team interno", r"internamente", r"i nostri sviluppatori"],
        "es": [r"equipo (interno|propio)", r"internamente", r"nuestros propios (desarrolladores|ingenieros)"],
    },
    # a SOFT no (DevScout 1 Dec 2026): timing words. A hard no in the same reply wins. Metro had these inside not_interested until P11 Part B.
    "follow_up_later": {
        "en": [r"\bnot (right )?now\b", r"not at the moment", r"not at this time", r"\bat this time\b", r"not a priority",
               r"not (needed|a fit|looking|interested) (for )?(now|right now|at the moment)", r"no (need|plans?) (right now|for now|at the moment)", r"not looking",
               r"no budget", r"budget (is )?(tight|frozen|closed)", r"maybe (later|next (year|quarter|month|week))", r"\bnext (year|quarter|month)\b",
               r"later (this|in the) (year|month)", r"in a few (months|weeks)", r"reach out (again )?(later|next|in)", r"circle back (later|next|in)",
               r"check back (later|next|in)", r"another time", r"not (at )?(the )?(right|good) time"],
        "de": [r"\b(derzeit|aktuell|momentan|zurzeit|im moment|im augenblick) nicht\b", r"kein budget", r"spater (wieder|noch einmal|nochmal)", r"nachstes (jahr|quartal)",
               r"im moment kein", r"derzeit kein"],
        "fr": [r"pas (pour le moment|maintenant|le moment|actuellement)", r"plus tard", r"pas de budget", r"l'an prochain|l'annee prochaine|trimestre prochain", r"pour le moment"],
        "it": [r"non ora", r"non al momento", r"per ora no", r"piu avanti", r"senza budget|nessun budget", r"l'anno prossimo|prossimo trimestre"],
        "es": [r"ahora no", r"por ahora no", r"no es el momento", r"en este momento no", r"mas adelante", r"sin presupuesto", r"el ano que viene|proximo (ano|trimestre)"],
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


TRIAGE_VERSION = 3          # P11 Part B: DevScout's TRIAGE_VERSION 3 (36a left company is a signal; need_later; 39a in-house). Stored replies are re-read once.
TAG_LABEL = {"interested": "Interested", "question": "Question", "follow_up_later": "Not interested at the time - follow up",
             "not_interested": "Not interested", "wrong_person": "Wrong person", "auto_reply": "Auto-reply", "unclear": "Unclear"}
# "ask Maria", "contact Mr. Smith": a verb + a capitalised name (DevScout POINT_TO_NAME; Python has no \p{Lu}, so Latin letters with accents)
POINT_TO_NAME = re.compile(r"\b(?:contact|reach out to|speak (?:to|with)|talk to|get in touch with|write to|e-?mail|ask|an|a|contactez|contatti|contacte(?: con| a)?)\s+"
                           r"(?:my colleague |our colleague |meine[nr]? (?:kollegin|kollegen) |(?:herrn?|frau|mr\.?|ms\.?|mrs\.?) )?[A-ZÀ-ÖØ-Þ][a-zß-öø-ÿ]+")


def _cut(text: str, keys) -> str:
    t = text
    for k in keys:
        for rx in _C[k]:
            t = rx.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def _hard_no(t: str) -> bool:
    return any(rx.search(t) for rx in _OPT)


def _read_rest(t: str, after_wrong: bool = False) -> dict:
    """DevScout readRest: the rules after the auto-reply and wrong-person steps. After a wrong-person cut only a no, a soft no, a STRONG
    ask or a "?" count as something else said (a weak word like "call" does not)."""
    r = {"tag": "unclear", "matched": None, "review": False, "need": None, "in_house": None}
    if not t:
        return r
    ih = _hit(_C["in_house"], t)
    if ih:
        strong = _hit(_C["interested_strong"], _cut(t, ("in_house", "not_interested", "follow_up_later", "need_later")))
        if strong:
            return {**r, "tag": "unclear", "matched": f"{ih} / {strong}", "review": True, "in_house": ih}
        return {**r, "tag": "not_interested", "matched": ih, "in_house": ih}
    need = _hit(_C["need_later"], t)
    no = _hit(_C["not_interested"], t)
    if no and not (need and not _hard_no(t)):
        strong = _hit(_C["interested_strong"], _cut(t, ("not_interested",)))
        if strong:
            return {**r, "tag": "unclear", "matched": f"{no} / {strong}", "review": True}
        return {**r, "tag": "not_interested", "matched": no}
    soft = need or _hit(_C["follow_up_later"], t)
    if soft:
        strong = _hit(_C["interested_strong"], _cut(t, ("follow_up_later", "need_later")))
        if strong:
            return {**r, "tag": "unclear", "matched": f"{soft} / {strong}", "review": True, "need": need}
        return {**r, "tag": "follow_up_later", "matched": soft, "need": need}
    strong = _hit(_C["interested_strong"], t)
    if strong:
        return {**r, "tag": "interested", "matched": strong}
    if after_wrong:
        return {**r, "tag": "question", "matched": "?"} if "?" in t else r
    weak = _hit(_C["interested_weak"], t)
    if weak:
        return {**r, "tag": "interested", "matched": weak}
    if "?" in t:
        return {**r, "tag": "question", "matched": "?"}
    q = _hit(_C["question_words"], t)
    return {**r, "tag": "question", "matched": q} if q else r


def triage_reply(text: str) -> dict:
    """DevScout triageReply (TRIAGE_VERSION 3) -> {tag, matched, review, left_company, left_hit, wrong_hit, points_elsewhere, need, in_house}.
    A wrong-person / left-company phrase is a SIGNAL: the rest of the text decides (flagged review) unless they point to someone else."""
    t = normalize(text)
    none = {"left_company": False, "left_hit": None, "wrong_hit": None, "points_elsewhere": None}
    if not t:
        return {"tag": "unclear", "matched": None, "review": False, "need": None, "in_house": None, **none}
    auto = _hit(_C["auto_reply"], t)
    if auto:
        return {"tag": "auto_reply", "matched": auto, "review": False, "need": None, "in_house": None, **none}
    left = _hit(_C["left_company"], t)
    wrong = _hit(_C["wrong_person"], t) or left
    if wrong:
        m = POINT_TO_NAME.search(str(text or "").replace("\u2019", "'"))
        pointer = _hit(_C["points_elsewhere"], t) or (m.group(0) if m else None)
        r = _read_rest(_cut(t, ("wrong_person", "left_company")), after_wrong=True)
        said = r["tag"] != "unclear" or r["review"]
        sig = {"left_company": bool(left), "left_hit": left, "wrong_hit": wrong, "points_elsewhere": pointer}
        if said and not pointer:
            return {**r, "matched": f"{wrong} / {r['matched']}", "review": True, **sig}
        return {**r, "tag": "wrong_person", "matched": wrong, "review": said, **sig}
    return {**_read_rest(t), **none}


def triage_tag(text: str) -> tuple[str, str | None]:
    """The tag and the phrase that decided it (kept for older callers)."""
    r = triage_reply(text)
    return r["tag"], r["matched"]


def changed_since_v2(text: str) -> bool:
    """Could TRIAGE_VERSION 3 have changed a reply stored under Metro's older rules? (DevScout changedSinceV1/V2, plus the soft-no split)"""
    r = triage_reply(text)
    return bool(r["in_house"] or r["wrong_hit"] or r["need"] or r["tag"] == "follow_up_later")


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
    r = triage_reply(fresh_text(text) or own_words)
    return {"kind": "reply", "why": r["matched"] or "a message from the person", "tag": r["tag"], "code": None, "failed_address": None,
            "review": r["review"], "left_company": r["left_company"], "points_elsewhere": r["points_elsewhere"], "in_house": r["in_house"]}
