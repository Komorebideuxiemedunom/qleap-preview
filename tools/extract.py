"""Extraction du contenu éditorial d'une page exportée de q-leap.eu (WordPress + Elementor)
en HTML sémantique propre (h2-h4, p, listes, liens, images, tableaux, citations), sans le
balisage du thème. Utilisé par import_live.py."""
import html as H
import re
from html.parser import HTMLParser

KEEP = {"h1": "h2", "h2": "h2", "h3": "h3", "h4": "h4", "h5": "h4", "h6": "h4", "p": "p", "ul": "ul", "ol": "ol",
        "li": "li", "a": "a", "strong": "strong", "b": "strong", "em": "em", "i": "em", "br": "br",
        "blockquote": "blockquote", "table": "table", "thead": "thead", "tbody": "tbody", "tr": "tr",
        "th": "th", "td": "td", "figure": "figure", "figcaption": "figcaption", "img": "img", "iframe": "iframe",
        "video": "video", "source": "source", "sup": "sup", "sub": "sub", "code": "code", "pre": "pre", "hr": "hr"}
BLOCK = {"h2", "h3", "h4", "p", "ul", "ol", "li", "blockquote", "table", "thead", "tbody", "tr", "th", "td",
         "figure", "figcaption", "iframe", "video", "pre"}
INLINE = {"a", "strong", "em", "br", "sup", "sub", "code"}
VOID = {"br", "img", "source", "hr"}
DROP = {"script", "style", "noscript", "svg", "form", "button", "select", "textarea", "nav", "template", "input", "label"}
# blocs du thème ou d'Elementor qui ne sont pas du contenu
DROP_CLASS = re.compile(r"elementor-hidden-desktop|sharedaddy|jp-relatedposts|post_meta|post_footer|nav-links|"
                        r"sc_layouts_title|breadcrumbs|elementor-widget-button|elementor-widget-spacer|"
                        r"elementor-widget-divider|elementor-icon-box-icon|elementor-widget-icon\b|social|"
                        r"awsm-job-specification-wrapper|awsm-job-form|elementor-widget-shortcode|popup|"
                        r"sc_icons_icon|sc_skills|elementor-counter|wpcf7|nf-form|screen-reader-text|post_featured")


class Clean(HTMLParser):
    def __init__(self, url_fix):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.stack, self.fix = [], 0, [], url_fix
        self.blocks, self.implicit = 0, False  # blocs ouverts ; paragraphe implicite pour le texte nu

    def close_implicit(self):
        if self.implicit:
            self.out.append("</p>")
            self.implicit = False

    def open_implicit(self):
        if not self.blocks and not self.implicit:
            self.out.append("<p>")
            self.implicit = True

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        drop = tag in DROP or DROP_CLASS.search(a.get("class") or "") or a.get("aria-hidden") == "true"
        if self.skip or drop:
            if tag not in VOID:
                self.skip += 1
                self.stack.append(None)
            return
        t = KEEP.get(tag)
        if tag not in VOID:
            self.stack.append(t)
        if not t:
            return
        if t in BLOCK:
            self.close_implicit()
            self.blocks += 1
        elif t in INLINE:
            self.open_implicit()
        keep = ""
        if t == "a" and a.get("href"):
            keep = f' href="{H.escape(self.fix(a["href"]))}"'
            if a["href"].startswith("http") and "q-leap.eu" not in a["href"]:
                keep += ' rel="noopener"'
        if t == "img":
            src = a.get("data-src") or a.get("src") or ""
            if not src or src.startswith("data:"):
                return
            keep = f' src="{H.escape(self.fix(src))}" alt="{H.escape(a.get("alt") or "")}" loading="lazy"'
            for k in ("width", "height"):
                if (a.get(k) or "").isdigit():
                    keep += f' {k}="{a[k]}"'
        if t in ("iframe", "video", "source") and (a.get("src") or a.get("data-src")):
            keep = f' src="{H.escape(self.fix(a.get("data-src") or a["src"]))}"'
            if t == "iframe":
                keep += f' title="{H.escape(a.get("title") or "Video")}" loading="lazy" allowfullscreen'
            if t == "video":
                keep += " controls preload=\"none\""
        if t in ("th", "td"):
            for k in ("colspan", "rowspan"):
                if a.get(k):
                    keep += f' {k}="{H.escape(a[k])}"'
        self.out.append(f"<{t}{keep}>")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack:
            return
        t = self.stack.pop()
        if self.skip:
            if t is None:
                self.skip -= 1
            return
        if t:
            if t in BLOCK:
                self.close_implicit()
                self.blocks -= 1
            self.out.append(f"</{t}>")

    def handle_data(self, d):
        if not self.skip:
            if d.strip():
                self.open_implicit()
            self.out.append(H.escape(d, quote=False))


def tidy(s):
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s)
    for _ in range(4):  # balises vides et liens sans texte
        s = re.sub(r"<(p|h2|h3|h4|li|strong|em|figure|figcaption|blockquote|ul|ol|a)(?: [^>]*)?>\s*(?:&nbsp;| |\s|<br>)*</\1>", "", s)
    s = re.sub(r"(<br>\s*){2,}", "<br>", s)
    s = re.sub(r"<p>\s*<br>", "<p>", s)
    s = re.sub(r"<br>\s*</p>", "</p>", s)
    # blocs consécutifs identiques (doublons Elementor desktop/mobile)
    blocks = re.split(r"(?=<(?:h2|h3|h4|p|ul|ol|figure|table|blockquote)>)", s)
    out = []
    for b in blocks:
        if out and b.strip() and b.strip() == out[-1].strip():
            continue
        out.append(b)
    return "".join(out).strip()


def extract(page, start_marker, end_markers, url_fix):
    i = page.find(start_marker)
    if i < 0:
        return ""
    j = min([k for k in (page.find(m, i) for m in end_markers) if k > 0] or [len(page)])
    c = Clean(url_fix)
    i = page.find(">", i) + 1
    c.feed(page[i:j])
    c.close()
    c.close_implicit()
    return tidy("".join(c.out))


def text(fragment):
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()
