"""One-off Hunter.io test (28 Nov 2026): finds work emails for the shortlisted leads that have no business email.
Reads HUNTER_API_KEY from .env (never printed). Reads/writes only files in 'Claude outputs'; never touches the DB."""
import csv, json, urllib.request, urllib.parse, urllib.error, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
key = [l.split('=', 1)[1].strip().strip('"') for l in open(root / '.env', encoding='utf-8-sig') if l.startswith('HUNTER_API_KEY=')][0]
rows = list(csv.DictReader(open(root / 'Claude outputs' / 'Apollo test - 24 shortlisted.csv', encoding='utf-8')))
PERSONAL = ('gmail', 'googlemail', 'outlook', 'live.com', 'me.com', 'yahoo', 'hotmail', 'icloud')
biz = lambda e: bool(e) and not any(d in e.lower() for d in PERSONAL)
out = []
for r in rows:
    if biz(r['Email we have']) or not r['Last Name'] or r['First Name'].lower() == 'atak' or r['Last Name'].endswith('.'):
        continue
    q = urllib.parse.urlencode({'domain': r['Website'], 'first_name': r['First Name'], 'last_name': r['Last Name']})
    req = urllib.request.Request('https://api.hunter.io/v2/email-finder?' + q, headers={'X-API-KEY': key})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=30)).get('data', {}) or {}
        em, sc, st = d.get('email'), d.get('score'), (d.get('verification') or {}).get('status')
    except urllib.error.HTTPError as e:
        em, sc, st = None, None, f'HTTP {e.code}'
    out.append([r['First Name'], r['Last Name'], r['Company'], r['Website'], r['Email we have'], em or '', sc or '', st or ''])
    print(f"{r['First Name']} {r['Last Name']:<12} | {r['Company']:<26} | {em or '-'} {sc or ''} {st or ''}")
with open(root / 'Claude outputs' / 'Hunter test results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['First', 'Last', 'Company', 'Website', 'Email we had', 'Hunter email', 'Score', 'Verification']); w.writerows(out)
print(f"\nDone: {sum(1 for o in out if o[5])} of {len(out)} found. Saved to Claude outputs\\Hunter test results.csv")
