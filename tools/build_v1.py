#!/usr/bin/env python3
"""Génère la V1 bilingue de la maquette aux adresses du site en ligne q-leap.eu :
FR à la racine, EN sous /en/, avec les pages de la maquette (pages/ EN, pages-fr/ FR), le contenu
importé du site en ligne (content/items.json : blog, formations, études de cas, offres, services,
confidentialité), le SEO (canonical, hreflang, Open Graph, JSON-LD, sitemap, llms.txt) et une page
de redirection pour chaque autre adresse du site en ligne ou de l'ancienne maquette.
Lancé par build.py."""
import datetime as dt
import html
import json
import os
import pathlib
import re
import shutil
from urllib.parse import quote

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"
SITE = "https://q-leap.eu"
PREVIEW = True  # maquette : noindex partout et robots.txt Disallow ; passer à False à la mise en ligne
TODAY = dt.date.today().isoformat()
LANGS = ("fr", "en")
SVG = {n: (OUT / "assets/img" / f"{n}.svg").read_text() for n in ("wordmark", "q", "logo-full", "qbot", "qguard")}

# pages de la maquette : chemin de la maquette (meta "path") -> adresses du site en ligne
PROTO = {"": ("/", "/en/"), "testing/": ("/testing-service/", "/en/testing/"),
         "accessibility/": ("/tests-daccessibilite/", "/en/accessibility-testing/"),
         "training/": ("/training/", "/en/training/"),
         "training/istqb-quiz/": ("/istqb-certification-test-pratique-en-ligne/", "/en/istqb-certification-online-practice-test/"),
         "products/": ("/innovations/", "/en/innovations/"), "references/": ("/our-references/", "/en/references/"),
         "events/": ("/our-events/", "/en/our-events/"), "about/": ("/about-us/", "/en/about-us/"),
         "careers/": ("/join-us/", "/en/career/"), "contact/": ("/contact/", "/en/contact/"),
         "blog/": ("/blog/", "/en/blog/")}

T = {
    "fr": {"locale": "fr_FR", "home": "Accueil", "skip": "Aller au contenu", "nav": {
        "testing": "Tests", "accessibility": "Accessibilité", "training": "Formations", "products": "Produits",
        "about": "À propos", "careers": "Carrière", "contact": "Contact"},
        "switch": ("EN", "English version"), "blog": "Blog", "blog_title": "Actualités et articles",
        "blog_lead": "Actualités de Q-Leap, retours d'expérience et articles sur le test logiciel, l'accessibilité et les certifications ISTQB.",
        "blog_desc": "Blog de Q-Leap : actualités, événements, retours d'expérience et articles sur le test logiciel, l'automatisation, l'accessibilité et l'ISTQB.",
        "read": "Lire l'article", "case": "Étude de cas", "cases": "Études de cas", "cases_lead": "Des projets menés pour nos clients, du besoin au résultat.",
        "job": "Offre d'emploi", "apply": "Postuler", "apply_subject": "Candidature : ", "jobs_back": "Toutes les offres",
        "service": "Nos services", "legal": "Informations légales", "more": "En savoir plus",
        "price": "Prix", "duration": "Durée", "languages": "Langues", "certificate": "Certification", "format": "Format",
        "sessions": "Prochaines sessions", "no_session": "Prochaines dates sur demande.", "book": "Réserver",
        "book_body": "Nombre de participants : \nSociété : \nFacture au nom de la société (oui/non) : \nNom : ",
        "program": "Programme (PDF)", "syllabus": "Syllabus (PDF)", "ask": "Demander les dates", "from_to": ("Du ", " au "),
        "on_request": "Prix sur demande", "days": "jours", "levels": {"Foundation": "Fondation", "Advanced": "Avancé", "Other": "Autre"},
        "training_eyebrow": "Formation", "catalogue": "Catalogue des formations", "published": "Publié le",
        "redirect": "Cette page a déménagé.", "redirect_link": "Continuer vers la nouvelle page"},
    "en": {"locale": "en_GB", "home": "Home", "skip": "Skip to content", "nav": {
        "testing": "Testing", "accessibility": "Accessibility", "training": "Training", "products": "Products",
        "about": "About", "careers": "Careers", "contact": "Contact"},
        "switch": ("FR", "Version française"), "blog": "Blog", "blog_title": "News and articles",
        "blog_lead": "Q-Leap news, project feedback and articles about software testing, accessibility and ISTQB certification.",
        "blog_desc": "Q-Leap blog: company news, events, project feedback and articles about software testing, test automation, accessibility and ISTQB certification.",
        "read": "Read the article", "case": "Case study", "cases": "Case studies", "cases_lead": "Projects delivered for our clients, from need to result.",
        "job": "Job offer", "apply": "Apply", "apply_subject": "Application: ", "jobs_back": "All open positions",
        "service": "Our services", "legal": "Legal information", "more": "Learn more",
        "price": "Price", "duration": "Duration", "languages": "Languages", "certificate": "Certification", "format": "Format",
        "sessions": "Next sessions", "no_session": "Next dates on request.", "book": "Book",
        "book_body": "Number of participants: \nCompany: \nCompany invoice (yes/no): \nName: ",
        "program": "Programme (PDF)", "syllabus": "Syllabus (PDF)", "ask": "Ask for dates", "from_to": ("", " to "),
        "on_request": "Price on request", "days": "days", "levels": {"Foundation": "Foundation", "Advanced": "Advanced", "Other": "Other"},
        "training_eyebrow": "Training", "catalogue": "Training catalogue", "published": "Published on",
        "redirect": "This page has moved.", "redirect_link": "Continue to the new page"},
}
NAV = ["testing", "accessibility", "training", "products", "about", "careers"]
NAV_PATH = {"testing": "testing/", "accessibility": "accessibility/", "training": "training/", "products": "products/",
            "about": "about/", "careers": "careers/", "contact": "contact/"}
CTA = {
    "fr": {"default": ("Contact", "Que faut-il tester <em>en premier ?</em>", "/contact/", "Parler à un testeur"),
           "training": ("Formations", "Quelle certification <em>pour la suite ?</em>", "mailto:training@q-leap.eu", "Écrire à l'équipe formation"),
           "careers": ("Carrière", "Envie de tester <em>avec nous ?</em>", "/contact/?intent=job", "Envoyer votre candidature"),
           "products": ("Démo", "Envie de le voir <em>sur vos tests ?</em>", "/contact/?intent=product", "Demander une démo")},
    "en": {"default": ("Contact", "What should we test <em>first?</em>", "/contact/", "Talk to a tester"),
           "training": ("Training", "Which certification <em>is next?</em>", "mailto:training@q-leap.eu", "Ask the training team"),
           "careers": ("Careers", "Want to test <em>with us?</em>", "/contact/?intent=job", "Send your application"),
           "products": ("Demo", "Want to see it <em>on your tests?</em>", "/contact/?intent=product", "Ask for a demo")},
}
ORG = {
    "@type": ["Organization", "ProfessionalService"], "@id": SITE + "/#org", "name": "Q-LEAP SA", "alternateName": "Q-Leap",
    "url": SITE + "/", "logo": SITE + "/assets/img/logo-full.svg", "image": SITE + "/assets/img/og-default.jpg",
    "email": "contact@q-leap.eu", "telephone": "+352 20 21 17", "foundingDate": "2012",
    "address": {"@type": "PostalAddress", "streetAddress": "10B rue des Mérovingiens", "postalCode": "L-8070",
                "addressLocality": "Bertrange", "addressCountry": "LU"},
    "areaServed": ["LU", "BE", "FR", "DE"], "sameAs": ["https://www.linkedin.com/company/3037496/", "https://www.facebook.com/QLeapSa",
                                                       "https://q-bot.eu", "https://q-guard.app"],
    "knowsAbout": ["Software testing", "Test automation", "Performance testing", "Accessibility testing", "WCAG", "RGAA",
                   "European Accessibility Act", "User acceptance testing", "ISTQB certification training"],
}
SUMMARY_EN = {
    "ai-augmented-test-automation-training": "Hands-on training: over 2 days, 95% hands-on, learn how to build and maintain your automated tests with AI.",
    "istqb-certified-tester-finance-testing": "The ISTQB® Certified Tester Finance Testing (CT-FT) certification is aimed at testing and quality professionals working for banks, insurers, payment providers, fintechs or regulators.",
}


def esc(s):
    return html.escape(s or "", quote=True)


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def clip(s, n=155):
    s = text(s)
    if len(s) <= n:
        return s
    cut = s[: n - 1].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def svg(name, cls="", label=None):
    s = SVG[name]
    attrs = f' class="{cls}"' if cls else ""
    attrs += f' role="img" aria-label="{label}"' if label else ' aria-hidden="true" focusable="false"'
    return s.replace("<svg ", f"<svg{attrs} ", 1)


def expand(body):
    def rep(m):
        p = m.group(1).split(":")
        return svg(p[0], p[1] if len(p) > 1 else "", p[2] if len(p) > 2 else None)
    return re.sub(r"\{\{svg:([^}]+)\}\}", rep, body)


def first_sentence(s, limit=230):
    s = text(s)
    m = re.match(r"(.+?[.!?])(\s|$)", s)
    s = (m.group(1) if m else s).strip()
    return clip(s, limit)


def price_num(p):
    d = re.sub(r"[^\d.,]", "", (p or "").split("€")[0])
    d = re.sub(r"[.,]00$", "", d).replace(".", "").replace(",", "")
    return int(d) if d else None


def fmt_price(n, lang):
    if not n:
        return T[lang]["on_request"]
    return f"{n:,}".replace(",", " ") + " € HT" if lang == "fr" else f"€{n:,} excl. VAT"


MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


LOGO_NAMES = {"selenium": "Selenium", "ranorex": "Ranorex", "soapui": "SoapUI", "cucumber": "Cucumber",
              "2024/01/2.png": "Ranorex", "2024/01/1-1.png": "SoapUI", "2023/12/9.png": "Cucumber",
              "2023/12/8.png": "Appium", "2023/12/6.png": "Xray", "jira": "Jira", "design-sans-titre-4.png": "WAVE",
              "2023/12/9-2.png": "Apache JMeter", "axe-logo": "axe"}


def tidy_prose(body):
    """Restes de la mise en page Elementor du site en ligne, retirés à l'affichage :
    sous-titre en minuscules collé sous un titre, titres de sections restées vides (carrousels
    non repris), suites de petites images (logos) mises en rangée."""
    # « services de test logiciels » : court paragraphe en minuscules juste sous un titre
    body = re.sub(r"(</h[2-4]>)\s*<p>\s*([a-zà-ÿ][^<.]{0,40})\s*</p>",
                  lambda m: m.group(1) if len(m.group(2).split()) <= 5 else m.group(0), body)
    body = re.sub(r"^\s*<p>\s*([a-zà-ÿ][^<.]{0,40})\s*</p>", lambda m: "" if len(m.group(1).split()) <= 5 else m.group(0), body)
    # titre suivi directement d'un titre de même niveau ou plus haut : section vide
    for _ in range(3):
        body = re.sub(r"(<h([2-4])[^>]*>(?:(?!</h\2>).)*</h\2>)\s*(?=<h([2-4])[^>]*>)",
                      lambda m: "" if int(m.group(3)) <= int(m.group(2)) else m.group(1), body, flags=re.S)
    # adresse e-mail écrite comme un lien sans adresse : <a>contact@q-leap.eu</a>
    body = re.sub(r"<a(?: [^>]*)?>\s*([\w.+-]+@[\w-]+(?:\.[\w-]+)+)\s*</a>", lambda m: m.group(0) if "href=" in m.group(0) else f'<a href="mailto:{m.group(1)}">{m.group(1)}</a>', body)
    # lien sans texte autour d'une seule image décorative (logos liés à la page elle-même) : on garde l'image
    body = re.sub(r'<a [^>]*>\s*(<img [^>]*alt=""[^>]*>)\s*</a>', r"\1", body)
    # suites d'au moins deux petites images (≤ 320 px) : une rangée de logos
    def row(m):
        imgs = re.findall(r"<img[^>]*>", m.group(0))
        out = []
        for im in imgs:
            src = re.search(r'src="([^"]+)"', im).group(1).lower()
            name = next((v for k, v in LOGO_NAMES.items() if k in src), "")
            out.append(im.replace('alt=""', f'alt="{name}"') if name else im)
        return '<div class="logo-row">' + "".join(out) + "</div>"
    small = r'<img[^>]*\bwidth="(?:[1-9]\d|[12]\d\d|3[01]\d|320)"[^>]*>'
    body = re.sub(rf"(?:{small}\s*){{2,}}", row, body)
    return body


def fmt_date(iso, lang):
    d = dt.date.fromisoformat(iso[:10])
    if lang == "fr":
        return f"{d.day}{'er' if d.day == 1 else ''} {MONTHS_FR[d.month - 1]} {d.year}"
    return f"{d.day} {d.strftime('%B')} {d.year}"


# ------------------------------------------------------------------ registre des pages
class Page:
    def __init__(self, lang, path, title, desc, body, kind="page", nav="", alt=None, image="", crumbs=None,
                 ld=None, og_type="website", css=None, js=None, cta="default", modified=None, dark=False, bodyclass=""):
        self.__dict__.update(locals())
        del self.__dict__["self"]


PAGES = {}  # path -> Page


def add(page):
    assert page.path not in PAGES, page.path
    PAGES[page.path] = page


def proto_path(key, lang):
    return PROTO[key][0 if lang == "fr" else 1]


def lang_home(lang):
    return "/" if lang == "fr" else "/en/"


# ------------------------------------------------------------------ données
ITEMS = json.loads((ROOT / "content/items.json").read_text())
BY_PATH = {i["path"]: i for i in ITEMS}


def items(kind, lang):
    return [i for i in ITEMS if i["kind"] == kind and i["lang"] == lang]


def org_of(title):
    for o in ("IQBBA", "IREB", "TMMi", "ISTQB"):
        if o.lower() in title.lower():
            return o
    return "Q-Leap"


def level_of(title):
    t = title.lower()
    return "Foundation" if ("foundation" in t or "fondation" in t) else "Advanced" if ("advanced" in t or "avancé" in t) else "Other"


def courses(lang):
    out = []
    for i in items("training", lang):
        slug = i["path"].rstrip("/").rsplit("/", 1)[1]
        out.append({"title": i["title"], "slug": slug, "path": i["path"], "organisation": org_of(i["title"]),
                    "level": level_of(i["title"] if lang == "en" else BY_PATH[i["alt"]["en"]]["title"]),
                    "duration_days": int(re.search(r"\d+", i["duration"] or "0").group() or 0) or None,
                    "price_eur_ex_vat": price_num(i["price"]),
                    "summary": (SUMMARY_EN.get(slug) if lang == "en" else None) or first_sentence(i["body"] or i["description"]),
                    "item": i})
    return sorted(out, key=lambda c: c["title"].lower())


def sessions(lang):
    fmt_map = {"Live Virtual Classroom, Onsite": "Classe virtuelle ou présentiel" if lang == "fr" else "Live virtual classroom or onsite"}
    lang_map = {"FRANÇAIS": "Français" if lang == "fr" else "French", "ANGLAIS": "Anglais" if lang == "fr" else "English"}
    out = []
    for c in courses(lang):
        for s in c["item"]["sessions"]:
            out.append({"title": c["title"], "slug": c["slug"], "start": s["start"], "end": s["end"],
                        "price_eur_ex_vat": c["price_eur_ex_vat"], "format": fmt_map.get(s["format"], s["format"]) or None,
                        "language": lang_map.get((s["language"] or "").upper()) or None})
    return sorted(out, key=lambda s: (s["start"], s["title"]))


# ------------------------------------------------------------------ liens
def local_url(href, lang):
    """Adresse de la maquette (/about/…) ou du site en ligne (https://q-leap.eu/…) -> adresse dans la langue de la page."""
    m = re.match(r"^(?:https?://(?:www\.)?q-leap\.eu)?(/[^\"#?]*)?([?#][^\"]*)?$", href)
    if not m or not href or href.startswith("//"):
        return href
    absolute = href.startswith("http")
    if absolute and not m.group(1):  # « https://q-leap.eu » tout court : le vrai site, voulu tel quel
        return href
    path, tail = m.group(1) or "/", m.group(2) or ""
    key = path.strip("/")
    key = key + "/" if key else ""
    if not absolute and key in PROTO:
        return proto_path(key, lang) + tail
    target = path if path.endswith("/") or "." in path.rsplit("/", 1)[-1] else path + "/"
    if target in BY_PATH or target in PAGES:
        item = BY_PATH.get(target)
        if item and item["lang"] != lang and item["alt"].get(lang):
            target = item["alt"][lang]
        return target + tail
    for k, (fr, en) in PROTO.items():
        if target in (fr, en):
            return (fr if lang == "fr" else en) + tail
    return href


def relink(body, lang):
    return re.sub(r'href="([^"]*)"', lambda m: f'href="{local_url(html.unescape(m.group(1)), lang).replace("&", "&amp;")}"'
                  if not m.group(1).startswith(("mailto:", "tel:")) else m.group(0), body)


# ------------------------------------------------------------------ gabarit
def nav_html(lang, active):
    li = []
    for k in NAV:
        cur = ' aria-current="page"' if k == active else ""
        li.append(f'<li><a href="{proto_path(NAV_PATH[k], lang)}"{cur}>{T[lang]["nav"][k]}</a></li>')
    return "\n".join(li)


def panel_html(lang, active):
    li = []
    for n, k in enumerate(NAV + ["contact"], 1):
        cur = ' aria-current="page"' if k == active else ""
        li.append(f'<li><a href="{proto_path(NAV_PATH[k], lang)}"{cur}><small>{n:02d}</small>{T[lang]["nav"][k]}</a></li>')
    return "\n".join(li)


def partial(lang, name, **ctx):
    t = (ROOT / ("partials-fr" if lang == "fr" else "partials") / name).read_text()
    for k, v in ctx.items():
        t = t.replace("{{" + k + "}}", v)
    return t


def header(page):
    lang = page.lang
    other = "en" if lang == "fr" else "fr"
    alt = page.alt.get(other) or lang_home(other)
    code, label = T[lang]["switch"]
    h = partial(lang, "header.html", hdrclass="on-dark" if page.dark else "", logo=svg("wordmark", "", "Q-LEAP, " + T[lang]["home"].lower()),
                nav=nav_html(lang, page.nav), panel=panel_html(lang, page.nav))
    # Les deux langues, la langue de la page en évidence (pas un lien) : on lit « FR | EN » sur
    # une page française avec FR actif, et non la seule langue vers laquelle on basculerait.
    cur = f'<span class="lang-cur" aria-current="true">{lang.upper()}</span>'
    link = f'<a href="{alt}" hreflang="{other}" lang="{other}" aria-label="{label}">{other.upper()}</a>'
    pair = cur + link if lang == "fr" else link + cur
    switch = f'<p class="lang-switch" role="group" aria-label="{"Langue" if lang == "fr" else "Language"}">{pair}</p>'
    h = h.replace('href="/"', f'href="{lang_home(lang)}"', 1)
    # relink() ramène chaque lien vers la langue de la page : le sélecteur de langue est donc
    # ajouté après, sinon « FR » sur une page anglaise pointait vers /en/.
    h = relink(h, lang)
    h = h.replace('</ul>\n      <a class="btn"', '</ul>\n      ' + switch + '\n      <a class="btn"', 1)
    h = h.replace('<div class="panel-foot">', f'<div class="panel-foot">\n    {switch}', 1)
    return h


def footer(page):
    lang = page.lang
    e, t, href, b = CTA[lang].get(page.cta, CTA[lang]["default"])
    f = partial(lang, "footer.html", ctaEyebrow=e, ctaTitle=t, ctaHref=href, ctaBtn=b)
    f = re.sub(r'(<li><a href="/events/">[^<]*</a></li>)', r'\1\n          <li><a href="/blog/">Blog</a></li>', f, count=1)
    return relink(expand(f), lang)


def head_ld(page):
    graph = [ORG, {"@type": "WebSite", "@id": SITE + "/#website", "url": SITE + "/", "name": "Q-Leap",
                   "inLanguage": ["fr", "en"], "publisher": {"@id": SITE + "/#org"}}]
    web = {"@type": "WebPage", "@id": SITE + page.path + "#webpage", "url": SITE + page.path, "name": page.title,
           "description": page.desc, "inLanguage": page.lang, "isPartOf": {"@id": SITE + "/#website"},
           "about": {"@id": SITE + "/#org"}}
    if page.image:
        web["primaryImageOfPage"] = SITE + page.image
    if page.crumbs:
        web["breadcrumb"] = {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": n, "name": name, "item": SITE + url} for n, (name, url) in enumerate(page.crumbs, 1)]}
    graph.append(web)
    graph += page.ld or []
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")


def render(page):
    lang = page.lang
    other = "en" if lang == "fr" else "fr"
    url = SITE + page.path
    alts = {lang: page.path, **{k: v for k, v in page.alt.items() if v}}
    hreflang = "".join(f'\n<link rel="alternate" hreflang="{l}" href="{SITE}{p}">' for l, p in sorted(alts.items()))
    if "fr" in alts:
        hreflang += f'\n<link rel="alternate" hreflang="x-default" href="{SITE}{alts["fr"]}">'
    image = SITE + (page.image or "/assets/img/og-default.jpg")
    css = "".join(f'\n<link rel="stylesheet" href="/assets/css/{c}">' for c in (page.css or []))
    js = "".join(f'\n<script src="{s}" defer></script>' for s in (page.js or []))
    title = page.title if "Q-Leap" in page.title else f"{page.title} | Q-Leap"
    body_main = page.body
    if page.crumbs and 'class="crumbs"' not in body_main:
        pass
    doc = f"""<!doctype html>
<html lang="{lang}" class="no-js">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(page.desc)}">
<meta name="robots" content="{'noindex, nofollow' if PREVIEW else 'index, follow, max-image-preview:large'}">
<link rel="canonical" href="{url}">{hreflang}
<meta property="og:type" content="{page.og_type}">
<meta property="og:site_name" content="Q-Leap">
<meta property="og:locale" content="{T[lang]['locale']}">
<meta property="og:locale:alternate" content="{T[other]['locale']}">
<meta property="og:title" content="{esc(page.title)}">
<meta property="og:description" content="{esc(page.desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{esc(image)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#ffffff">
<link rel="icon" href="/assets/img/q.svg" type="image/svg+xml">
<link rel="preload" href="/assets/fonts/roboto-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/css/site.css">{css}
<script>document.documentElement.classList.replace('no-js','js');if(!matchMedia('(prefers-reduced-motion: reduce)').matches)document.documentElement.classList.add('motion');</script>
<script src="/assets/js/site.js" defer></script>{js}
<script type="application/ld+json">{head_ld(page)}</script>
</head>
<body class="{page.bodyclass}">
<a class="skip" href="#main">{T[lang]['skip']}</a>
{header(page)}
<main id="main" tabindex="-1">
{body_main}
</main>
{footer(page)}
</body>
</html>
"""
    return doc


_versions = {}


def asset_version(rel_path):
    if rel_path not in _versions:
        import hashlib
        f = OUT / rel_path
        _versions[rel_path] = hashlib.sha1(f.read_bytes()).hexdigest()[:8] if f.exists() else "0"
    return _versions[rel_path]


NNBSP, NBSP = "\u202f", "\u00a0"


def typo_text(t, lang):
    """Typographie du texte affiché : tiret entre deux mots, espace après ®, ponctuation française."""
    t = re.sub(r"(?<=\S) - (?=\S)", NBSP + "– ", t)
    t = re.sub(r"®(?=[A-Za-zÀ-ÿ])", "® ", t)
    if lang == "fr":
        # pas dans une entité HTML (&amp; &#39;) : le point-virgule en fait partie
        t = re.sub(r"(&#?\w+)?(?<=[\wÀ-ÿ»)])[ \u00a0]?([?!;])(?=\s|$)", lambda m: m.group(0) if m.group(1) and m.group(2) == ";" else (m.group(1) or "") + NNBSP + m.group(2), t)
        t = re.sub(r"(?<=[\wÀ-ÿ»)]) ?:(?=\s)", NBSP + ":", t)
    return t


def typo_html(doc, lang):
    out, pos = [], 0
    # texte entre les balises, hors <script>, <style>, <pre>, <code>, <textarea>
    for m in re.finditer(r"<(script|style|pre|code|textarea)\b.*?</\1>|<[^>]+>", doc, flags=re.S):
        out.append(typo_text(doc[pos:m.start()], lang)); out.append(m.group(0)); pos = m.end()
    out.append(typo_text(doc[pos:], lang))
    return "".join(out)


def write(path, doc):
    dest = OUT / path.lstrip("/") / "index.html" if path.endswith("/") else OUT / path.lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    depth = len(dest.relative_to(OUT).parts) - 1
    rel = "../" * depth or "./"
    # ?v=<empreinte> sur les CSS et JS du site : un fichier modifié est rechargé partout, sans cache périmé
    doc = re.sub(r'((?:href|src)="/assets/(?:css|js)/[^"?]+\.(?:css|js))"', lambda m: f'{m.group(1)}?v={asset_version(m.group(1).split("=", 1)[1][2:])}"', doc)
    doc = re.sub(r'((?:href|src|poster|data-src|srcset)=")/(?!/)', r"\1" + rel, doc)
    lang_dir = "en/" if path.startswith("/en/") else ""
    doc = re.sub(r'(<a class="link"[^>]*>)((?:(?!</a>).)*?)</a>', lambda m: m.group(0) if 'class="arw"' in m.group(2) else f'{m.group(1)}{m.group(2)} <span class="arw" aria-hidden="true"></span></a>', doc, flags=re.S)
    m = re.search(r'<html lang="(\w+)"', doc)
    if m:
        doc = typo_html(doc, m.group(1))
    doc = doc.replace("<head>", f"<head>\n<script>window.QBASE='{rel}';window.QHOME='{rel}{lang_dir}'</script>", 1)
    dest.write_text(doc)


# ------------------------------------------------------------------ fabrique des pages
def phead(lang, crumbs, eyebrow, title, lead="", extra=""):
    cr = "".join(f'<li><a href="{u}">{esc(n)}</a></li>' for n, u in crumbs[:-1]) + f'<li aria-current="page">{esc(crumbs[-1][0])}</li>'
    lead_html = f'<p class="lead">{lead}</p>' if lead else ""
    return (f'<section class="phead phead--article"><div class="wrap"><ol class="crumbs" aria-label="{"Fil d’Ariane" if lang == "fr" else "Breadcrumb"}">{cr}</ol>'
            f'<p class="eyebrow">{esc(eyebrow)}</p><h1 class="h1 h1--long">{esc(title)}</h1>{lead_html}{extra}</div>{svg("q", "phead-q")}</section>')


def section(inner, soft=False, cls="section--article"):
    return f'<section class="section {"soft" if soft else ""} {cls}"><div class="wrap">{inner}</div></section>'


def catalogue_rows(lang, idx="num"):
    out = []
    for c in courses(lang):
        subj = quote(("Prochaines dates : " if lang == "fr" else "Next dates: ") + c["title"], safe="/")
        cap = f'{T[lang]["levels"][c["level"]]} · {c["duration_days"]} {T[lang]["days"]} · {fmt_price(c["price_eur_ex_vat"], lang)}'
        out.append(f'<li id="{c["slug"]}" class="row course" data-level="{c["level"]}" data-organisation="{c["organisation"]}">'
                   f'<span class="{idx}">{esc(c["organisation"])}</span><div><h3 class="h4"><a href="{c["path"]}">{esc(c["title"])}</a></h3>'
                   f'<span class="caption">{cap} · <a class="ask" href="mailto:training@q-leap.eu?subject={subj}">{T[lang]["ask"]}</a></span></div>'
                   f'<p>{esc(c["summary"])}</p></li>')
    return "".join(out)


def course_ld(c, lang, with_sessions=True):
    i = c["item"]
    ld = {"@type": "Course", "@id": SITE + c["path"] + "#course", "name": c["title"], "description": clip(i["description"] or c["summary"], 300),
          "url": SITE + c["path"], "inLanguage": lang, "provider": {"@id": SITE + "/#org"},
          "educationalCredentialAwarded": i.get("certificate") or None}
    if c["price_eur_ex_vat"]:
        ld["offers"] = {"@type": "Offer", "price": str(c["price_eur_ex_vat"]), "priceCurrency": "EUR", "category": "Paid",
                        "url": SITE + c["path"], "priceSpecification": {"@type": "PriceSpecification", "valueAddedTaxIncluded": False}}
    if with_sessions:
        inst = []
        for s in i["sessions"]:
            inst.append({"@type": "CourseInstance", "courseMode": ["Online", "Onsite"] if "Onsite" in (s["format"] or "") else "Blended",
                         "startDate": s["start"], "endDate": s["end"],
                         "location": {"@type": "Place", "name": "Q-Leap", "address": ORG["address"]}})
        if inst:
            ld["hasCourseInstance"] = inst
        elif c["duration_days"]:
            ld["hasCourseInstance"] = {"@type": "CourseInstance", "courseMode": "Blended", "courseWorkload": f"P{c['duration_days']}D"}
    return {k: v for k, v in ld.items() if v}


def proto_pages():
    for lang in LANGS:
        src = ROOT / ("pages-fr" if lang == "fr" else "pages")
        for f in sorted(src.glob("*.html")):
            raw = f.read_text()
            m = re.match(r"\s*<!--meta\s+(\{.*?\})\s*-->", raw, re.S)
            meta = json.loads(m.group(1))
            body = expand(raw[m.end():])
            key = meta.get("path", "")
            if key == "404":
                path = "/404.html" if lang == "fr" else "/en/404.html"
                alt = {}
            else:
                path = proto_path(key, lang)
                other = "en" if lang == "fr" else "fr"
                alt = {other: proto_path(key, other)}
            if key == "training/":
                body = re.sub(r'(<ul class="rows">)<li id=.*?</li>(</ul>)', lambda mm: mm.group(1) + catalogue_rows(lang) + mm.group(2), body, count=1, flags=re.S)
                body = re.sub(r'<script type="application/ld\+json">.*?</script>', "", body, flags=re.S)
                body = body.replace("https://q-leap.eu/en/training/", proto_path("training/", lang) + "#catalogue-pdf")
            if key == "testing/":
                for anchor, (fr, en) in {"automation": ("/automatisation-des-tests/", "/en/test-automation/"),
                                         "performance": ("/test-performance-testing/", "/en/performance-testing/"),
                                         "uat": ("/tests-uat-user-acceptance-testing/", "/en/uat-user-acceptance-testing/"),
                                         "ux": ("/test-dexperience-utilisateur-ux/", "/en/user-experience-ux-testing/"),
                                         "factory": ("/q-leap-factory/", "/en/q-leap-factory/")}.items():
                    link = f' <a class="link" href="{fr if lang == "fr" else en}">{T[lang]["more"]} <span class="arw" aria-hidden="true"></span></a>'
                    body = re.sub(r'(<li class="row" id="%s">.*?)(</p>)(</li>)' % anchor, lambda mm: mm.group(1) + '<br>' + link.strip() + mm.group(2) + mm.group(3), body, count=1, flags=re.S)
            if key == "references/":
                rows = "".join(f'<li class="row"><span class="num">{n:02d}</span><h3><a href="{i["path"]}">{esc(i["title"])}</a></h3><p>{esc(clip(i["description"], 180))}</p></li>'
                               for n, i in enumerate(sorted(items("case", lang), key=lambda i: i["title"]), 1))
                body += section(f'<p class="eyebrow">{T[lang]["cases"]}</p><h2 class="h2">{T[lang]["cases"]}</h2>'
                                f'<p class="measure">{T[lang]["cases_lead"]}</p><ul class="rows section-content">{rows}</ul>', soft=True)
            body = relink(body, lang)
            css = meta.get("css", [])
            js = [("/assets/js/" + s.rsplit("/", 1)[1]) if s.startswith("/assets/") else s for s in meta.get("js", [])]
            ld = []
            if key == "training/":
                ld = [{"@type": "ItemList", "name": T[lang]["catalogue"], "itemListElement": [
                    {"@type": "ListItem", "position": n, "item": course_ld(c, lang, with_sessions=False)} for n, c in enumerate(courses(lang), 1)]}]
            if key == "events/":
                ev = json.loads((OUT / "assets/data/events.json").read_text())
                ld = [{"@type": "Event", "name": e["title"], "startDate": e["date"], "url": e["url"], "eventStatus": "https://schema.org/EventScheduled",
                       "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "organizer": {"@id": SITE + "/#org"},
                       "location": {"@type": "Place", "name": "Luxembourg", "address": {"@type": "PostalAddress", "addressCountry": "LU"}}}
                      for e in ev if e["date"] >= TODAY]
            crumbs = None if key in ("", "404") else [(T[lang]["home"], lang_home(lang)), (re.sub(r"\s*\|.*$", "", meta["title"]), path)]
            add(Page(lang, path, meta["title"], meta["desc"], body, nav=meta.get("nav", ""), alt=alt, crumbs=crumbs, ld=ld,
                     css=css, js=js, cta=meta.get("nav", "default"), dark=meta.get("darkHero", False), bodyclass=meta.get("bodyClass", "")))


def article_pages():
    for i in ITEMS:
        lang, kind = i["lang"], i["kind"]
        t = T[lang]
        if i["path"] in PAGES:  # la page de la maquette reprend cette adresse (quiz ISTQB)
            continue
        home = (t["home"], lang_home(lang))
        body_html = tidy_prose(relink(i["body"], lang))
        ld, extra, cta, nav = [], "", "default", ""
        if kind == "post":
            cat = (i.get("categories") or [""])[0]
            crumbs = [home, (t["blog"], proto_path("blog/", lang)), (i["title"], i["path"])]
            eyebrow = " · ".join(x for x in (cat, fmt_date(i["date"], lang)) if x)
            fig = f'<figure class="prose-hero"><img src="{i["image"]}" alt="" loading="eager"></figure>' if i.get("image") else ""
            ld = [{"@type": "BlogPosting", "headline": i["title"][:110], "description": i["description"], "datePublished": i["date"],
                   "dateModified": i.get("modified") or i["date"], "inLanguage": lang, "mainEntityOfPage": SITE + i["path"],
                   "author": {"@id": SITE + "/#org"}, "publisher": {"@id": SITE + "/#org"},
                   **({"image": SITE + i["image"]} if i.get("image") else {})}]
            main = phead(lang, crumbs, eyebrow, i["title"]) + section(fig + f'<div class="prose">{body_html}</div>')
            og = "article"
        elif kind == "training":
            c = next(c for c in courses(lang) if c["path"] == i["path"])
            nav, cta = "training", "training"
            crumbs = [home, (t["nav"]["training"], proto_path("training/", lang)), (i["title"], i["path"])]
            facts = [(t["price"], fmt_price(c["price_eur_ex_vat"], lang)), (t["duration"], f'{c["duration_days"]} {t["days"]}' if c["duration_days"] else ""),
                     (t["languages"], i["languages"]), (t["certificate"], i["certificate"]), (t["format"], i["format"])]
            dl = "".join(f"<div><dt>{k}</dt><dd>{esc(v)}</dd></div>" for k, v in facts if v)
            rows = []
            for s in sorted(i["sessions"], key=lambda s: s["start"]):
                if s["start"] < TODAY:
                    continue
                dates = f'{t["from_to"][0]}{fmt_date(s["start"], lang)}{t["from_to"][1]}{fmt_date(s["end"], lang)}'
                subj = quote(f'{i["title"]} | {dates}', safe="")
                fmt_s = {"Live Virtual Classroom, Onsite": "Classe virtuelle ou présentiel" if lang == "fr" else "Live virtual classroom or onsite"}.get(s["format"], s["format"])
                dm, yr = fmt_date(s["start"], lang).rsplit(" ", 1)
                rows.append(f'<li><time datetime="{s["start"]}" class="session-date">{dm}<small>{yr}</small></time><div><p>{dates}'
                            f'{" · " + esc(fmt_s) if fmt_s else ""}</p><a class="btn" href="mailto:training@q-leap.eu?subject={subj}&amp;body={quote(t["book_body"], safe="")}">{t["book"]}</a></div></li>')
            sess = f'<ul class="session-list">{"".join(rows)}</ul>' if rows else f'<p>{t["no_session"]} <a href="mailto:training@q-leap.eu">training@q-leap.eu</a></p>'
            pdfs = "".join(f'<a class="link" href="{p}">{lbl} <span class="arw" aria-hidden="true"></span></a>' for p, lbl in ((i["programPdf"], t["program"]), (i["syllabusPdf"], t["syllabus"])) if p)
            main = (phead(lang, crumbs, f'{t["training_eyebrow"]} · {c["organisation"]}', i["title"], esc(c["summary"]), f'<dl class="facts-dl">{dl}</dl>')
                    + section(f'<p class="eyebrow">{t["sessions"]}</p><h2 class="h2">{t["sessions"]}</h2><div class="section-content">{sess}</div>', cls="section--article sessions")
                    + section(f'<div class="prose">{body_html}</div>' + (f'<p class="pdfs">{pdfs}</p>' if pdfs else ""), soft=True))
            ld = [course_ld(c, lang)]
            og = "website"
        elif kind == "job":
            nav, cta = "careers", "careers"
            crumbs = [home, (t["nav"]["careers"], proto_path("careers/", lang)), (i["title"], i["path"])]
            subj = quote(t["apply_subject"] + i["title"], safe="")
            apply = (f'<p class="job-apply"><a class="btn" href="mailto:contact@q-leap.eu?subject={subj}">{t["apply"]}</a> '
                     f'<a class="link" href="{proto_path("careers/", lang)}">{t["jobs_back"]} <span class="arw" aria-hidden="true"></span></a></p>')
            main = phead(lang, crumbs, t["job"] + (" · " + " · ".join(i.get("specs") or []) if i.get("specs") else ""), i["title"]) + section(f'<div class="prose">{body_html}</div>{apply}')
            og = "website"
        elif kind == "case":
            nav = "about"
            crumbs = [home, (t["cases"], proto_path("references/", lang)), (i["title"], i["path"])]
            main = phead(lang, crumbs, t["case"], i["title"]) + section(f'<div class="prose">{body_html}</div>')
            ld = [{"@type": "Article", "headline": i["title"][:110], "description": i["description"], "inLanguage": lang,
                   "author": {"@id": SITE + "/#org"}, "publisher": {"@id": SITE + "/#org"}, "mainEntityOfPage": SITE + i["path"]}]
            og = "article"
        else:  # service, legal
            nav = "testing" if kind == "service" else ""
            parent = (t["nav"]["testing"], proto_path("testing/", lang)) if kind == "service" else None
            crumbs = [home] + ([parent] if parent else []) + [(i["title"], i["path"])]
            main = phead(lang, crumbs, t["service"] if kind == "service" else t["legal"], i["title"]) + section(f'<div class="prose">{body_html}</div>')
            if kind == "service":
                ld = [{"@type": "Service", "name": i["title"], "description": i["description"], "provider": {"@id": SITE + "/#org"},
                       "areaServed": "LU", "url": SITE + i["path"]}]
            og = "website"
        desc = i["description"] or clip(i["body"])
        if len(desc) < 110:
            desc = clip(desc + " " + text(i["body"]), 155)
        add(Page(lang, i["path"], i["title"], clip(desc, 158), main, kind=kind, nav=nav, alt=dict(i["alt"]), image=i.get("image") or "",
                 crumbs=crumbs, ld=ld, og_type=og, css=["pages.css"], cta=cta, modified=i.get("modified") or i.get("date")))


def blog_pages():
    for lang in LANGS:
        t = T[lang]
        path = proto_path("blog/", lang)
        posts = sorted(items("post", lang), key=lambda i: i["date"], reverse=True)
        rows = "".join(f'<li class="row post-row"><span class="num">{i["date"][:4]}</span><h3><a href="{i["path"]}">{esc(i["title"])}</a></h3>'
                       f'<p><span class="caption">{fmt_date(i["date"], lang)}{" · " + esc(i["categories"][0]) if i.get("categories") else ""}</span><br>{esc(clip(i["description"], 200))}</p></li>'
                       for i in posts)
        crumbs = [(t["home"], lang_home(lang)), (t["blog"], path)]
        body = phead(lang, crumbs, t["blog"], t["blog_title"], esc(t["blog_lead"])) + section(f'<ul class="rows">{rows}</ul>')
        ld = [{"@type": "Blog", "name": t["blog_title"], "url": SITE + path, "publisher": {"@id": SITE + "/#org"},
               "blogPost": [{"@type": "BlogPosting", "headline": i["title"][:110], "url": SITE + i["path"], "datePublished": i["date"]} for i in posts[:20]]}]
        add(Page(lang, path, t["blog_title"] + " | Q-Leap", t["blog_desc"], body, kind="blog", alt={("en" if lang == "fr" else "fr"): proto_path("blog/", "en" if lang == "fr" else "fr")},
                 crumbs=crumbs, ld=ld, css=["pages.css"]))


# ------------------------------------------------------------------ redirections
def redirect_doc(src, target, lang):
    t = T[lang]
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<title>{t['redirect']}</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{SITE}{target}">
<meta http-equiv="refresh" content="0; url={target}">
<script>location.replace({json.dumps(target)}+location.hash)</script>
</head>
<body><p>{t['redirect']} <a href="{target}">{t['redirect_link']}</a></p></body>
</html>
"""


def redirects():
    live = json.loads((ROOT / "content/live-urls.json").read_text())
    RULES = {"/calendrier-formation/": "/training/#sessions", "/en/training-calendar/": "/en/training/#sessions",
             "/trainings/": "/training/", "/en/trainings/": "/en/training/", "/jobs/": "/join-us/", "/en/jobs/": "/en/career/",
             "/portfolio/": "/our-references/", "/en/portfolio/": "/en/references/", "/news/": "/blog/", "/en/news/": "/en/blog/",
             "/actualites/": "/blog/", "/testing/": "/testing-service/", "/en/testing-service/": "/en/testing/"}
    old_proto = {"/" + k: proto_path(k, "en") for k in PROTO if k}  # anciennes adresses de la maquette (en anglais)
    out = {}

    def resolve(p, seen=0):
        if p in PAGES or p.split("#")[0] in PAGES:
            return p
        if p in RULES:
            return RULES[p]
        if seen < 6 and live.get(p):
            return resolve(live[p].split("?")[0], seen + 1)
        for prefix, target in (("/en/trainings/", "/en/training/"), ("/trainings/", "/training/"), ("/en/jobs/", "/en/career/"),
                               ("/jobs/", "/join-us/"), ("/en/portfolio/", "/en/references/"), ("/portfolio/", "/our-references/"),
                               ("/en/", "/en/")):
            if p.startswith(prefix):
                return target
        return "/"
    for p in list(live) + list(old_proto):
        if p in PAGES:
            continue
        target = old_proto.get(p) or resolve(p)
        out[p] = target
    return out


# ------------------------------------------------------------------ sitemap, robots, llms.txt
def sitemap():
    urls = []
    for p in sorted(PAGES.values(), key=lambda p: p.path):
        if p.path.endswith(".html"):
            continue
        alts = {p.lang: p.path, **p.alt}
        links = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{SITE}{quote(u)}"/>' for l, u in sorted(alts.items()))
        if "fr" in alts:
            links += f'<xhtml:link rel="alternate" hreflang="x-default" href="{SITE}{quote(alts["fr"])}"/>'
        lastmod = (p.modified or TODAY)[:10]
        urls.append(f"<url><loc>{SITE}{quote(p.path)}</loc><lastmod>{lastmod}</lastmod>{links}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(urls) + "\n</urlset>\n")


def llms():
    def ln(p):
        pg = PAGES[p]
        return f"- [{re.sub(r' [|] Q-Leap$', '', pg.title)}]({SITE}{p}): {pg.desc}"
    main = [proto_path(k, l) for l in ("en", "fr") for k in ("", "testing/", "accessibility/", "training/", "products/", "references/", "about/", "careers/", "contact/")]
    out = ["# Q-Leap", "",
           "> Q-LEAP SA is a software testing company based in Bertrange, Luxembourg, since 2012: functional, performance, "
           "accessibility (WCAG, RGAA, European Accessibility Act), UAT and UX testing, test automation, the Q-Leap Factory "
           "(on-demand testing from our office), ISTQB-accredited training (GASQ official exam centre), and two tools built "
           "in-house: Q-Bot (two-factor authentication test automation on a real phone, https://q-bot.eu) and Q-Guard "
           "(tests generated from real user journeys, https://q-guard.app). The site is in French (root) and English (/en/).", "",
           "Contact: contact@q-leap.eu, training@q-leap.eu, +352 20 21 17, 10B rue des Mérovingiens, L-8070 Bertrange, Luxembourg.", "",
           "## Main pages", *[ln(p) for p in main], "",
           "## Training courses (English)", *[ln(c["path"]) for c in courses("en")], "",
           "## Formations (français)", *[ln(c["path"]) for c in courses("fr")], "",
           "## Case studies", *[ln(i["path"]) for i in sorted(items("case", "en"), key=lambda i: i["title"])], "",
           "## Optional", f"- [Blog (EN)]({SITE}/en/blog/): news and articles", f"- [Blog (FR)]({SITE}/blog/): actualités et articles",
           f"- [Sitemap]({SITE}/sitemap.xml)", ""]
    return "\n".join(out)


def og_default():
    dst = OUT / "assets/img/og-default.jpg"
    if dst.exists():
        return
    from PIL import Image
    im = Image.open(OUT / "assets/img/qleap-equipe-bureau.jpg").convert("RGB")
    w, h = im.size
    r = 1200 / 630
    if w / h > r:
        nw = int(h * r)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w / r)
        im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    im.resize((1200, 630), Image.LANCZOS).save(dst, quality=82, optimize=True, progressive=True)


def share_images():
    """Open Graph : LinkedIn et Facebook n'affichent pas le WebP ni l'AVIF : copie JPEG."""
    from PIL import Image
    for p in PAGES.values():
        if p.image and p.image.lower().endswith((".webp", ".avif")):
            src = OUT / p.image.lstrip("/")
            dst = OUT / "assets/share" / (pathlib.Path(p.image).stem + ".jpg")
            if src.exists() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                Image.open(src).convert("RGB").save(dst, quality=82, optimize=True)
            if dst.exists():
                p.image = "/" + str(dst.relative_to(OUT))


def main():
    og_default()
    data = OUT / "assets/data"
    for lang in LANGS:
        suf = ".fr" if lang == "fr" else ""
        nice = lambda rows: [{k: typo_text(v, lang) if k == "title" and isinstance(v, str) else v for k, v in r.items()} for r in rows]
        (data / f"sessions{suf}.json").write_text(json.dumps(nice(sessions(lang)), ensure_ascii=False, indent=2) + "\n")
        (data / f"courses{suf}.json").write_text(json.dumps(nice([{k: v for k, v in c.items() if k != "item"} for c in courses(lang)]), ensure_ascii=False, indent=2) + "\n")
    proto_pages()
    blog_pages()
    article_pages()
    # liens vers des pages importées ajoutés après coup (les pages de la maquette citent le site en ligne)
    for p in PAGES.values():
        p.body = relink(p.body, p.lang)
    share_images()
    red = redirects()
    for p in PAGES.values():  # liens internes qui passeraient par une redirection : cible directe
        def direct(m, lang=p.lang):
            target = red.get(m.group(1), m.group(1))
            item = BY_PATH.get(target)  # article de l'autre langue alors que celle de la page existe
            if item and item["lang"] != lang and item["alt"].get(lang):
                target = item["alt"][lang]
            return f'href="{target}{m.group(2) or ""}"' if target != m.group(1) else m.group(0)
        p.body = re.sub(r'href="(/[^"#?]*)([#?][^"]*)?"', direct, p.body)
    for p in PAGES.values():
        write(p.path, render(p))
    for src, target in red.items():
        lang = "en" if src.startswith("/en/") else "fr"
        dest = OUT / src.lstrip("/") / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        depth = len(dest.relative_to(OUT).parts) - 1
        rel = ("../" * depth or "./") + target.lstrip("/")
        dest.write_text(redirect_doc(src, rel, lang).replace(f'<link rel="canonical" href="{SITE}{rel}">', f'<link rel="canonical" href="{SITE}{target}">'))
    (ROOT / "content/redirects.json").write_text(json.dumps(red, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    (OUT / "_redirects").write_text("".join(f"{s} {t} 301\n" for s, t in sorted(red.items())))
    (OUT / "sitemap.xml").write_text(sitemap())
    (OUT / "llms.txt").write_text(llms())
    robots = ("# Maquette : rien n'est indexé. À la mise en ligne : Allow: / (PREVIEW = False dans tools/build_v1.py)\nUser-agent: *\nDisallow: /\n"
              if PREVIEW else "User-agent: *\nAllow: /\n") + f"\nSitemap: {SITE}/sitemap.xml\n"
    (OUT / "robots.txt").write_text(robots)
    print(f"V1 : {len(PAGES)} pages, {len(red)} redirections")


if __name__ == "__main__":
    main()
