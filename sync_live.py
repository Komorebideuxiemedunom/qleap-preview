#!/usr/bin/env python3
"""Synchronise la maquette qleap-preview avec le contenu en ligne de q-leap.eu
(formations, sessions, offre d'emploi). Usage: sync_live.py <preview_repo> <q-leap-website>"""
import json, re, sys, html, pathlib, ast
from urllib.parse import quote

PREV, SITE = map(pathlib.Path, sys.argv[1:3])

def strip(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()

def first_sentence(s):
    s = strip(s).replace("\n", " ")
    m = re.match(r"(.+?[.!?])(\s|$)", s)
    return (m.group(1) if m else s).strip()

def price(p):
    d = re.sub(r"[^\d.,]", "", (p or "").split("€")[0])
    d = re.sub(r"[.,]00$", "", d).replace(".", "").replace(",", "")
    return int(d) if d else None

def days(d):
    m = re.search(r"\d+", d or "")
    return int(m.group()) if m else None

def as_list(v):
    if isinstance(v, list): return v
    if not v: return []
    try: return json.loads(v)
    except Exception: return ast.literal_eval(v)

def org(title):
    for o in ("IQBBA", "IREB", "TMMi", "ISTQB"):
        if o.lower() in title.lower(): return o
    return "Q-Leap"

def level(title):
    t = title.lower()
    if "foundation" in t: return "Foundation"
    if "advanced" in t: return "Advanced"
    return "Other"

SUMMARY = {  # première phrase trop courte ou trop longue sur le site en ligne
    "ai-augmented-test-automation-training": "Hands-on training: over 2 days, 95% hands-on, learn how to build and maintain your automated tests with AI.",
    "istqb-certified-tester-finance-testing": "The ISTQB® Certified Tester Finance Testing (CT-FT) certification is aimed at testing and quality professionals working for banks, insurers, payment providers, fintechs or regulators.",
}
FMT = {"Live Virtual Classroom, Onsite": "Live virtual classroom or onsite"}
LANG = {"FRANÇAIS": "French", "ANGLAIS": "English", "ENGLISH": "English"}

courses, sessions = [], []
for f in sorted((SITE / "content/trainings").glob("*.json")):
    d = json.loads(f.read_text())
    if d.get("status") != "published": continue
    e = d["en"]
    c = {"title": e["title"], "slug": e["slug"], "organisation": org(e["title"]), "level": level(e["title"]),
         "duration_days": days(e["duration"]), "price_eur_ex_vat": price(e["price"]),
         "summary": SUMMARY.get(e["slug"]) or first_sentence(e["description"]),
         "url": f"https://q-leap.eu/en/trainings/{e['slug']}/"}
    courses.append(c)
    for s in as_list(e.get("sessions")):
        sessions.append({"title": c["title"], "slug": c["slug"], "start": s["start"], "end": s["end"],
                         "price_eur_ex_vat": c["price_eur_ex_vat"],
                         "format": FMT.get(s.get("format"), s.get("format")) or None,
                         "language": LANG.get((s.get("language") or "").upper()) or None})
courses.sort(key=lambda c: c["title"].lower())
sessions.sort(key=lambda s: (s["start"], s["title"]))

data = PREV / "docs/assets/data"
(data / "courses.json").write_text(json.dumps(courses, ensure_ascii=False, indent=2) + "\n")
(data / "sessions.json").write_text(json.dumps(sessions, ensure_ascii=False, indent=2) + "\n")

def caption(c):
    p = f"€{c['price_eur_ex_vat']:,} excl. VAT" if c["price_eur_ex_vat"] else "Price on request"
    return f"{c['level']} · {c['duration_days']} days · {p}"

def rows(idx_cls):
    out = []
    for c in courses:
        subj = quote("Next dates: " + c["title"], safe="/")
        out.append(f'<li id="{c["slug"]}" class="row course" data-level="{c["level"]}" data-organisation="{c["organisation"]}">'
                   f'<span class="{idx_cls}">{html.escape(c["organisation"])}</span><div><h3 class="h4"><a href="{c["url"]}">{html.escape(c["title"], quote=False)}</a></h3>'
                   f'<span class="caption">{caption(c)} · <a class="ask" href="mailto:training@q-leap.eu?subject={subj}">Ask for dates</a></span></div>'
                   f'<p>{html.escape(c["summary"], quote=False)}</p></li>')
    return "".join(out)

def jsonld():
    g = [{"@type": "Course", "name": c["title"], "description": c["summary"],
          "provider": {"@type": "Organization", "name": "Q-LEAP SA", "sameAs": "https://q-leap.eu/"},
          "offers": {"@type": "Offer", "price": str(c["price_eur_ex_vat"]), "priceCurrency": "EUR", "category": "Paid",
                     "priceSpecification": {"@type": "PriceSpecification", "valueAddedTaxIncluded": False},
                     "url": c["url"]}} for c in courses if c["price_eur_ex_vat"]]
    return '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": g}, ensure_ascii=False) + "</script>"

orgs = sorted({c["organisation"] for c in courses}, key=str.lower)
org_opts = '<option value="">All organisations</option>' + "".join(f"<option>{o}</option>" for o in orgs)

for page, idx in (("pages/training.html", "num"), ("pages-v2/training.html", "idx")):
    p = PREV / page; h = p.read_text()
    h, n1 = re.subn(r'(<ul class="rows">)<li id=.*?</li>(</ul>)', lambda m: m.group(1) + rows(idx) + m.group(2), h, count=1, flags=re.S)
    h, n2 = re.subn(r'<script type="application/ld\+json">\{"@context": "https://schema.org", "@graph": \[\{"@type": "Course".*?</script>', lambda m: jsonld(), h, count=1, flags=re.S)
    h, n3 = re.subn(r'<option value="">All organisations</option>(<option>[^<]*</option>)+', org_opts, h, count=1)
    assert (n1, n2, n3) == (1, 1, 1), (page, n1, n2, n3)
    p.write_text(h)

# Offre d'emploi présente sur /en/career/ mais absente de la maquette
JOB, JOBURL = "Test Automation Expert (M/F)", "https://q-leap.eu/en/jobs/test-automation-expert/"
q = lambda s: quote(s, safe="/")
p = PREV / "pages/careers.html"; h = p.read_text()
if JOBURL not in h:
    li = (f'<li class="row job"><span class="num">07</span><div><h3>{JOB}</h3><p>CDI · Luxembourg</p><p><a class="btn" '
          f'href="mailto:contact@q-leap.eu?subject={q("Application: " + JOB)}">Apply</a> <a class="link" href="{JOBURL}">Full job description</a></p></div></li>')
    anchor = 'test-analyst-m-f/">Full job description</a></p></div></li>'
    assert h.count(anchor) == 1; h = h.replace(anchor, anchor + li); p.write_text(h)
p = PREV / "pages-v2/careers.html"; h = p.read_text()
if JOBURL not in h:
    body = q(f"Hello,\n\nI am applying for: {JOB}\n\nCV attached: yes\nAvailable from:\nLinkedIn or portfolio:\n\nName:")
    row = (f'<div class="b-row"><span class="b-gate">CDI</span><span class="b-dest">{JOB}<br><a class="job-detail" href="{JOBURL}">Full job description</a></span>'
           f'<span class="b-info">Luxembourg</span><a class="b-stat" href="mailto:contact@q-leap.eu?subject={q("Application: " + JOB)}&amp;body={body}">Apply</a></div>')
    m = re.search(r'<div class="b-row"><span class="b-gate">CDI</span><span class="b-dest">Test Analyst \(M/F\).*?>Apply</a></div>', h, flags=re.S)
    assert m; h = h[:m.end()] + row + h[m.end():]; p.write_text(h)

print(len(courses), "courses,", len(sessions), "sessions,", "orgs:", orgs)
for c in courses: print(" ", c["organisation"], c["level"], c["duration_days"], c["price_eur_ex_vat"], c["title"])
