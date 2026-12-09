#!/usr/bin/env python3
"""Importe dans la maquette V1 le contenu publié sur q-leap.eu (dépôt Q-LEAP/q-leap-website) :
articles de blog, fiches formation, études de cas, offres d'emploi, pages de services et
politique de confidentialité, en FR et en EN, aux mêmes adresses que le site en ligne.

Sortie : content/items.json (une entrée par page) et content/redirects.json (toutes les autres
adresses du site en ligne -> page cible), + copie des images et PDF utilisés dans docs/assets/.
Usage : python3 tools/import_live.py ~/q-leap-website"""
import ast
import html as H
import json
import os
import re
import shutil
import sys
from urllib.parse import urljoin, urlparse, unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import extract, text  # noqa: E402

SITE = os.path.abspath(os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/q-leap-website"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
END = ["<footer", '<div class="sidebar', 'id="comments"', "<div id='jp-relatedposts'", 'class="nav-links"',
       'class="awsm-job-form', "awsm-job-specification-wrapper"]


def read(path):
    with open(os.path.join(SITE, path.strip("/"), "index.html"), encoding="utf-8") as f:
        return f.read()


def fixer(path):
    base = "https://q-leap.eu/" + path.strip("/") + "/"

    def fix(u):
        u = H.unescape(u).strip()
        if re.match(r"^(mailto|tel|data|javascript):", u, re.I):
            return u
        u = urljoin(base, u)
        p = urlparse(u)
        if p.netloc in ("q-leap.eu", "www.q-leap.eu", ""):
            return p.path + ("?" + p.query if p.query else "") + ("#" + p.fragment if p.fragment else "")
        return u
    return fix


def meta(page, name):
    m = re.search(r'<meta (?:name|property)="%s" content="([^"]*)"' % re.escape(name), page)
    return H.unescape(m.group(1)).strip() if m else ""


def title_of(page):
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    return re.sub(r"\s+[-–|]\s+Q-Leap\s*$", "", H.unescape(m.group(1)).strip()) if m else ""


def alternates(page):
    return {l: urlparse(u).path for l, u in re.findall(r'<link rel="alternate" hreflang="(fr|en)" href="([^"]+)"', page)}


def is_redirect(path):
    try:
        return 'http-equiv="refresh"' in read(path)[:3000]
    except FileNotFoundError:
        return False


def redirect_target(path):
    m = re.search(r'http-equiv="refresh" content="0;\s*url=([^"]+)"', read(path)[:3000])
    return fixer(path)(m.group(1)) if m else None


def lang_of(path):
    return "en" if path.startswith("/en/") or path == "/en/" else "fr"


def clean_body(body):
    body = re.sub(r'<img [^>]*alt="Icon"[^>]*>', "", body)                      # pictos des offres d'emploi
    body = re.sub(r'<img [^>]*src="[^"]*\.svg"[^>]*>', "", body)                # pictos décoratifs
    body = re.sub(r"<p>\s*(?:Our services|Nos services|software testing services|Added value|Valeur ajoutée|"
                  r"Tools &amp; methods|Outils &amp; méthodes|CASE STUDIES|ÉTUDES DE CAS|rejoignez-nous|join us)\s*</p>",
                  "", body, flags=re.I)
    return body.strip()


ITEMS = []


def add(kind, path, page, body, **extra):
    alt = alternates(page)
    item = {"kind": kind, "lang": lang_of(path), "path": path,
            "alt": {k: v for k, v in alt.items() if v != path},
            "title": extra.pop("title", None) or title_of(page),
            "description": extra.pop("description", None) or meta(page, "description"),
            "image": extra.pop("image", None) or urlparse(meta(page, "og:image")).path,
            "body": clean_body(body)}
    item.update(extra)
    ITEMS.append(item)


# ------------------------------------------------------------------ blog
for lang in ("fr", "en"):
    folder = os.path.join(SITE, "content/blog", lang)
    for name in sorted(os.listdir(folder)):
        post = json.load(open(os.path.join(folder, name), encoding="utf-8"))
        if post.get("status", "published") == "draft":
            continue
        slug = name[:-5]
        path = ("/en/" if lang == "en" else "/") + slug + "/"
        page = read(path)
        if post.get("layout") == "simple" and post.get("body"):
            body = re.sub(r'(src|href)="/?assets/', r'\1="/assets/', post["body"])
            body = extract("<div x>" + body + "</div>", "<div x", [], fixer(path))
        else:
            body = extract(page, 'data-elementor-type="wp-post"', END, fixer(path))
        cats = post.get("categories") or []
        if isinstance(cats, str):
            cats = ast.literal_eval(cats)
        img = (post.get("image") or "").lstrip("/")
        add("post", path, page, body, title=post["title"], description=post.get("description") or "",
            image=("/" + img) if img else "", date=post["date"], categories=cats,
            modified=(post.get("modified") or "")[:10])

# ------------------------------------------------------------------ formations
for name in sorted(os.listdir(os.path.join(SITE, "content/trainings"))):
    d = json.load(open(os.path.join(SITE, "content/trainings", name), encoding="utf-8"))
    if d.get("status") != "published":
        continue
    paths = {"fr": f"/trainings/{d['fr']['slug']}/", "en": f"/en/trainings/{d['en']['slug']}/"}
    for lang in ("fr", "en"):
        t = d[lang]
        page = read(paths[lang])
        sessions = t.get("sessions") or []
        if isinstance(sessions, str):
            sessions = ast.literal_eval(sessions)
        img = (d.get("imageEn" if lang == "en" else "image") or {}).get("social") or ""
        body = extract("<div x>" + (t.get("description") or "") + (t.get("details") or "") + "</div>", "<div x", [], fixer(paths[lang]))
        ITEMS.append({"kind": "training", "lang": lang, "path": paths[lang],
                      "alt": {("en" if lang == "fr" else "fr"): paths["en" if lang == "fr" else "fr"]},
                      "title": t["title"], "description": meta(page, "description") or text(body)[:155],
                      "image": "/" + img if img else "", "body": clean_body(body), "order": d.get("order", 99),
                      "price": t.get("price", ""), "duration": t.get("duration", ""), "languages": t.get("languages", ""),
                      "format": t.get("format", ""), "certificate": t.get("certificate", ""),
                      "programPdf": ("/" + t["programPdf"]) if t.get("programPdf") else "",
                      "syllabusPdf": ("/" + t["syllabusPdf"]) if t.get("syllabusPdf") else "",
                      "sessions": [{"start": s["start"], "end": s["end"], "format": s.get("format", ""),
                                    "language": s.get("language", "")} for s in sessions]})

# ------------------------------------------------------------------ études de cas, offres, services, confidentialité
for lang_dir in ("portfolio", "en/portfolio"):
    for slug in sorted(os.listdir(os.path.join(SITE, lang_dir))):
        path = f"/{lang_dir}/{slug}/"
        if not os.path.exists(os.path.join(SITE, lang_dir, slug, "index.html")) or is_redirect(path):
            continue
        page = read(path)
        add("case", path, page, extract(page, 'data-elementor-type="wp-post"', END, fixer(path)))

JOBS = {"fr": re.findall(r'href="\.\./jobs/([^"/]+)/"', read("/join-us/")),
        "en": re.findall(r'href="\.\./\.\./en/jobs/([^"/]+)/"', read("/en/career/"))}
for lang, slugs in JOBS.items():
    for slug in dict.fromkeys(slugs + (["candidature-spontanee"] if lang == "fr" else ["unsolicited-application"])):
        path = ("/en" if lang == "en" else "") + f"/jobs/{slug}/"
        if is_redirect(path):
            continue
        page = read(path)
        spec = re.findall(r'class="awsm-job-specification-term[^"]*">([^<]+)<', page)
        add("job", path, page, extract(page, "awsm-job-entry-content", END, fixer(path)),
            specs=[H.unescape(s).strip() for s in spec])

PAGES = ["/automatisation-des-tests/", "/test-performance-testing/", "/test-dexperience-utilisateur-ux/",
         "/tests-uat-user-acceptance-testing/", "/q-leap-factory/", "/data-protection-notice/",
         "/en/test-automation/", "/en/performance-testing/", "/en/user-experience-ux-testing/",
         "/en/uat-user-acceptance-testing/", "/en/q-leap-factory/", "/en/privacy-policy/"]
for path in PAGES:
    page = read(path)
    add("legal" if "privacy" in path or "protection" in path else "service", path, page,
        extract(page, 'data-elementor-type="wp-page"', END, fixer(path)))

# ------------------------------------------------------------------ fichiers utilisés
used = set()
for it in ITEMS:
    for u in re.findall(r'(?:src|href)="(/assets/[^"#?]+)"', it["body"]) + [it.get("image") or "", it.get("programPdf") or "", it.get("syllabusPdf") or ""]:
        if u.startswith("/assets/"):
            used.add(unquote(u))
missing, size = [], 0
for u in sorted(used):
    src, dst = os.path.join(SITE, u.lstrip("/")), os.path.join(DOCS, u.lstrip("/"))
    if not os.path.isfile(src):
        missing.append(u)
        continue
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
        shutil.copy2(src, dst)
    size += os.path.getsize(src)

os.makedirs(os.path.join(ROOT, "content"), exist_ok=True)
ITEMS.sort(key=lambda i: (i["kind"], i["path"]))
json.dump(ITEMS, open(os.path.join(ROOT, "content/items.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ------------------------------------------------------------------ toutes les adresses du site en ligne
live = []
for dirpath, dirs, files in os.walk(SITE):
    dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("assets", "tools", "content", "docs", "node_modules", "wp-content")]
    if "index.html" in files:
        live.append("/" + os.path.relpath(dirpath, SITE).replace(os.sep, "/").strip(".") + "/")
live = sorted(p.replace("//", "/") for p in live)
redirects = {}
for p in live:
    redirects[p] = redirect_target(p) if is_redirect(p) else None
json.dump(redirects, open(os.path.join(ROOT, "content/live-urls.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

from collections import Counter
print(Counter((i["kind"], i["lang"]) for i in ITEMS))
print(f"{len(used)} fichiers, {size / 1e6:.1f} Mo ; manquants : {missing[:10]} ({len(missing)})")
print(f"{len(live)} adresses en ligne, dont {sum(1 for v in redirects.values() if v)} redirections")
empty = [i["path"] for i in ITEMS if len(text(i["body"])) < 200]
print("corps courts :", empty)
