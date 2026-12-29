"""Build the whole kanjidoku.net site from the two page sources.

    python3 build_site.py            ->  ../docs/

Output tree, which is what GitHub Pages serves:

    index.html          English
    es/ it/ ja/         the same page, prerendered
    strokes/            the stroke-order page at the URL printed in the books
    strokes/*.pdf       the five supplements
    packs/              the PDF puzzle packs, one page per theme below it
    packs/*/            a page per theme, and the free puzzle from each pack
    samples/*.pdf       the six samplers
    img/*.webp          shared by every page
    og/*.png            link-preview cards
    CNAME 404.html robots.txt sitemap.xml

Two things differ from the Claude-artifact build this replaces. Images are
files rather than data URIs, because a real server can cache them and the
artifact CSP no longer applies. And each language is a document of its own,
with its language in the markup, so a crawler and a shared link both get the
language they asked for.
"""
import hashlib
import io
import json
import os
import re
import shutil

from PIL import Image

from i18n_extract import extract
from translate import Translator

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "docs")
DOMAIN = "kanjidoku.net"
ORIGIN = "https://" + DOMAIN

ALL_LANGS = ["en", "de", "es", "fr", "it", "ja"]
# Translated but not shown: no switcher link, no sitemap entry, and the old
# addresses lead to the English page. Take a language out of here, rebuild,
# and it is back.
HELD = ["ja"]
LANGS = [c for c in ALL_LANGS if c not in HELD]
PATH = {c: "/" if c == "en" else "/%s/" % c for c in LANGS}

# Page-level copy. Not element copy, so it lives here rather than in the
# markup: a title and a description have no element to hang off.
META = {
    "en": {
        "title": "Kanjidoku — sudoku that leaves you with a word",
        "desc": "Sudoku played with kanji. Fill the grid, read the shaded "
                "cells in order, and they spell a real Japanese word. Four "
                "JLPT levels, Kanadoku and the yearly Kanjidoku 2026, with free sample puzzles and "
                "stroke-order references.",
        "og_alt": "A Kanjidoku grid with three shaded cells spelling 日本語.",
    },
    "es": {
        "title": "Kanjidoku — sudoku que te deja una palabra",
        "desc": "Sudoku jugado con kanji. Completa la cuadrícula, lee las "
                "casillas sombreadas en orden y deletrean una palabra "
                "japonesa real. Cuatro niveles JLPT, Kanadoku y el anual "
                "Kanjidoku 2026, con puzles "
                "de muestra gratis y guías de orden de trazos.",
        "og_alt": "Una cuadrícula de Kanjidoku con tres casillas sombreadas que deletrean 日本語.",
    },
    "it": {
        "title": "Kanjidoku — sudoku che ti lascia una parola",
        "desc": "Sudoku giocato con i kanji. Completa lo schema, leggi le "
                "caselle ombreggiate in ordine e compongono una vera parola "
                "giapponese. Quattro livelli JLPT, Kanadoku e l’annuale "
                "Kanjidoku 2026, con schemi di "
                "prova gratis e guide all'ordine dei tratti.",
        "og_alt": "Uno schema Kanjidoku con tre caselle ombreggiate che compongono 日本語.",
    },
    "ja": {
        "title": "Kanjidoku — 解いたあとに、言葉が残る数独",
        "desc": "漢字で解く数独。盤面を埋め、網かけのマスを番号順に読むと、"
                "実在する日本語の言葉になります。JLPTの四つのレベル、Kanadoku、年刊の Kanjidoku 2026。"
                "無料の見本と筆順の資料もあります。",
        "og_alt": "三つの網かけマスが日本語を綴る Kanjidoku の盤面。",
    },
    "fr": {
        "title": "Kanjidoku — le sudoku qui vous laisse un mot",
        "desc": "Le sudoku joué avec des kanji. Remplissez la grille, lisez les "
                "cases grisées dans l’ordre\u00a0: elles forment un vrai mot "
                "japonais. Quatre niveaux du JLPT, Kanadoku et "
                "l’annuel Kanjidoku 2026, avec des grilles "
                "d’essai gratuites et des guides d’ordre des traits.",
        "og_alt": "Une grille Kanjidoku dont trois cases grisées forment 日本語.",
    },
    "de": {
        "title": "Kanjidoku — Sudoku, das dir ein Wort hinterlässt",
        "desc": "Sudoku mit Kanji. Füll das Raster aus, lies die grauen Felder "
                "der Reihe nach, und sie ergeben ein echtes japanisches Wort. "
                "Vier JLPT-Stufen, Kanadoku und das Jahrbuch Kanjidoku 2026, "
                "mit kostenlosen Leseproben und "
                "Anleitungen zur Strichreihenfolge.",
        "og_alt": "Ein Kanjidoku-Raster, dessen drei graue Felder 日本語 ergeben.",
    },
}

STROKES_META = {
    "title": "Stroke order — Kanjidoku",
    "desc": "Free stroke-order references for every character in the "
            "Kanjidoku books, and every kana in Kanadoku. One PDF per "
            "volume, 8.5 x 11, free to print and to share.",
    "og_alt": "Three characters drawn large with every stroke numbered.",
}

# Shop links and prices live in packs.json, so opening a pack for sale is one
# edit and a rebuild. The themes themselves, words and all, are in
# packs-themes.json. Like the stroke page, these are written in English here
# and translated by translate.py from src/i18n/.
PACKS_META = {
    "title": "Puzzle packs — Kanjidoku",
    "desc": "Themed kanji sudoku as PDF packs, to print at home or solve on "
            "a tablet. Food, travel, the seasons and manga, from beginner to "
            "intermediate, with stroke orders for every kanji.",
    "og_alt": "The cover of The Menu, a pack of 30 kanji sudoku about Japanese food.",
}
LABEL = {"en": "EN", "de": "DE", "es": "ES", "fr": "FR", "it": "IT", "ja": "日本語"}
NAME = {"en": "English", "de": "Deutsch", "es": "Español", "fr": "Français",
        "it": "Italiano", "ja": "日本語"}
OG_LOCALE = {"en": "en_US", "de": "de_DE", "es": "es_ES", "fr": "fr_FR",
             "it": "it_IT", "ja": "ja_JP"}

IMG = {
    "__HERO_V1__": "hero-v1.webp",
    "__COVER_V1__": "cover-v1.webp",
    "__COVER_V2__": "cover-v2.webp",
    "__COVER_V3__": "cover-v3.webp",
    "__COVER_V4__": "cover-v4.webp",
    "__COVER_V5__": "cover-v5.webp",
    "__COVER_Y2026__": "cover-y2026.webp",
    "__PAGE_PUZZLE__": "page-puzzle.webp",
    "__PAGE_SOL__": "page-solutions.webp",
    "__PAGE_INDEX__": "page-index.webp",
    "__PAGE_PRACTICE__": "page-practice.webp",
    "__ROW_THREE__": "row-three.webp",
    "__WORKED__": "strokes-worked.webp",
    "__BODYPAGE__": "strokes-page.webp",
    "__PACK__": "manga-cover-beginner.webp",
}
# the one image above the fold, which must not be lazy
EAGER = {"__HERO_V1__"}

SAMPLERS = {
    "vol1": "kanjidoku-vol1-N5.N4-sampler.pdf",
    "n3": "kanjidoku-vol2-N3-sampler.pdf",
    "n2": "kanjidoku-vol3-N2-sampler.pdf",
    "n1": "kanjidoku-vol4-N1-sampler.pdf",
    "kana": "kanadoku-sampler.pdf",
    "y2026": "kanjidoku-2026-sampler.pdf",
}
SUPPLEMENTS = [
    "kanjidoku-vol1-N5.N4-strokes.pdf",
    "kanjidoku-vol2-N3-strokes.pdf",
    "kanjidoku-vol3-N2-strokes.pdf",
    "kanjidoku-vol4-N1-strokes.pdf",
    "kanadoku-strokes-v2.pdf",
    "kanjidoku-2026-strokes.pdf",
]


# ---------------------------------------------------------------- helpers
def read(p):
    return io.open(os.path.join(HERE, p), encoding="utf-8").read()


def stamp(m):
    """/img/x.webp?v=1a2b3c4d: the address changes with the picture, so no browser keeps an old one."""
    with open(os.path.join(HERE, "img", m.group(1)), "rb") as f:
        return 'src="/img/%s?v=%s"' % (m.group(1), hashlib.sha256(f.read()).hexdigest()[:8])


def write(rel, text):
    text = re.sub(r'src="/img/([^"?]+)"', stamp, text)
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    io.open(p, "w", encoding="utf-8").write(text)
    return p


def once(text, old, new, what):
    n = text.count(old)
    if n != 1:
        raise SystemExit("%s: expected 1 match, found %d\n  %r" % (what, n, old[:90]))
    return text.replace(old, new)


def size(name):
    with Image.open(os.path.join(HERE, "img", name)) as im:
        return im.size


def images(markup):
    """Data-URI tokens become real files, with dimensions so nothing reflows."""
    for token, name in IMG.items():
        if token not in markup:
            continue
        w, h = size(name)
        extra = "" if token in EAGER else ' loading="lazy" decoding="async"'
        markup = re.sub(
            r'<img([^>]*?)src="%s"' % re.escape(token),
            lambda m: '<img%ssrc="/img/%s" width="%d" height="%d"%s'
                      % (m.group(1), name, w, h, extra),
            markup,
        )
    return markup


def cut(text, start, end, what):
    """Remove a block of script, from `start` up to `end` (or to the end)."""
    i = text.index(start)
    j = len(text) if end is None else text.index(end, i)
    if i < 0:
        raise SystemExit("%s: not found" % what)
    return text[:i] + text[j:]


def config(script, name):
    """Read a config object literal out of the page script."""
    i = script.index("const %s = {" % name)
    body = script[script.index("{", i) + 1:script.index("};", i)]
    out = {}
    for m in re.finditer(r'(\w+)\s*:\s*"([^"]*)"', body):
        out[m.group(1)] = m.group(2)
    return out


def buttons(body, script):
    """Write the Buy and sample controls into the markup.

    They used to be built by JS from the AMAZON and SAMPLES tables. That
    left a visitor without JavaScript, and any crawler that does not run
    it, looking at a page with no way to buy anything. The tables are
    known at build time, so the anchors belong in the HTML.
    """
    amazon = config(script, "AMAZON")

    for key in ("vol1", "n3", "n2", "n1", "kana", "y2026"):
        url = (amazon.get(key) or "").strip()
        asin = re.search(r"/dp/(\w+)", url).group(1) if url else None
        if url:
            buy = ('<a class="btn" href="https://www.amazon.com/dp/%s" data-asin="%s" '
                   'target="_blank" rel="noopener" data-i18n="btn.buy">Buy on Amazon</a>'
                   % (asin, asin))
        else:
            buy = ('<span class="pending" data-i18n="btn.soon"><i></i> '
                   "Coming to Amazon</span>")
        # the reviews are all on amazon.com; CSS shows this only on pages whose
        # Buy button goes to a local store
        reviews = (' <a class="reviews" href="https://www.amazon.com/dp/%s" target="_blank" '
                   'rel="noopener" data-i18n="btn.reviews">Read the reviews on Amazon.com</a>'
                   % asin) if asin else ""
        pdf = SAMPLERS.get(key)
        if pdf:
            dl = ('<a class="btn ghost" href="/samples/%s" data-i18n="btn.sample">'
                  "Free sample puzzles</a>" % pdf)
        else:
            dl = '<span class="pending" data-i18n="btn.coming"><i></i> Coming</span>'
        body = once(body, '<div class="actions" data-book="%s"></div>' % key,
                    '<div class="actions" data-book="%s">%s %s%s</div>' % (key, buy, dl, reviews),
                    "actions " + key)

    # the packs are sold from their own pages, so this only leads there
    soon = "" if packs_on_sale() else (
        ' <span class="pending" data-i18n="btn.coming"><i></i> Coming soon</span>')
    body = once(body, '<div class="actions" data-packs></div>',
                '<div class="actions"><a class="btn" href="/packs/" data-page="packs/" data-i18n="packs.btn">'
                "See the puzzle packs</a>%s</div>" % soon, "packs actions")

    # the sampler cards lower down: a button that JS upgraded becomes a link
    def to_link(m):
        key, pdf = m.group("key"), SAMPLERS.get(m.group("key"))
        if not pdf:
            return ('<span class="pending" data-i18n="btn.coming"><i></i> Coming</span>')
        return ('<a class="btn ghost" href="/samples/%s" data-i18n="btn.dl">'
                "Download PDF</a>" % pdf)

    body, n = re.subn(
        r'<button class="btn ghost dl"[^>]*data-key="(?P<key>\w+)"[^>]*>.*?</button>',
        to_link, body)
    if n != len(SAMPLERS):
        raise SystemExit("sampler cards: rewrote %d, expected %d" % (n, len(SAMPLERS)))
    return body


def head(lang, title, desc, url, og_image, og_alt, rel=""):
    """`rel` is the page's path below its language; None means it has no siblings."""
    ln = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        # Pinterest's proof that Guy owns the site; keep it, or the claim can lapse.
        '<meta name="p:domain_verify" content="cebffc42dd4a96407d27914aaed93944"/>',
        "<title>%s</title>" % title,
        '<meta name="description" content="%s">' % desc,
        '<link rel="canonical" href="%s">' % url,
    ]
    if rel is not None:
        for code in LANGS:
            ln.append('<link rel="alternate" hreflang="%s" href="%s%s">'
                      % (code, ORIGIN, PATH[code] + rel))
        ln.append('<link rel="alternate" hreflang="x-default" href="%s/%s">' % (ORIGIN, rel))
        if lang == "en":
            ln.append(remembered(rel))
    ln += [
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Kanjidoku">',
        '<meta property="og:locale" content="%s">' % OG_LOCALE.get(lang, "en_US"),
        '<meta property="og:title" content="%s">' % title,
        '<meta property="og:description" content="%s">' % desc,
        '<meta property="og:url" content="%s">' % url,
        '<meta property="og:image" content="%s%s">' % (ORIGIN, og_image),
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="%s">' % og_alt,
        '<meta name="twitter:card" content="summary_large_image">',
        '<link rel="icon" href="/favicon.ico" sizes="any">',
        '<link rel="icon" href="/favicon-32.png" type="image/png" sizes="32x32">',
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
        '<meta name="theme-color" content="#fcfbf8" media="(prefers-color-scheme: light)">',
        '<meta name="theme-color" content="#141519" media="(prefers-color-scheme: dark)">',
        '<link rel="preconnect" href="https://fonts.googleapis.com">',
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
        'family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400'
        '&family=Zen+Kaku+Gothic+New:wght@400;500;700;900&display=swap">',
    ]
    return "\n".join(ln)


CHOICE = "kanjidoku.choice"


def remembered(rel):
    """On the English pages only: send a reader who picked another language to it.

    Links between pages already carry the language, so this is for arriving
    from outside, by a pin or the address printed in a book. It acts only on
    a language picked in the switcher, never on a guess, and runs in the head
    so the English page does not flash first.
    """
    return ('<script>try{var c=localStorage.getItem("%s"),p=%s[c];'
            'if(p)location.replace(p+"%s"+location.search+location.hash)}catch(e){}</script>'
            % (CHOICE, json.dumps({k: v for k, v in PATH.items() if k != "en"},
                                  separators=(",", ":")), rel))


# pointerdown as well as click, so opening a language in a new tab counts too
REMEMBER_JS = """document.querySelectorAll("#langs a[data-lang]").forEach(function (a) {
  ["pointerdown", "click"].forEach(function (type) {
    a.addEventListener(type, function () {
      try { localStorage.setItem("%s", a.dataset.lang); } catch (e) {}
    });
  });
});""" % CHOICE

# the switcher keeps the reader's place on the smaller pages, which reload
SUBPAGE_JS = REMEMBER_JS + """
document.querySelectorAll("#langs a[data-lang]").forEach(function (a) {
  const plain = a.getAttribute("href");
  a.addEventListener("click", function () { a.href = plain + location.hash; });
});"""


def switcher(lang, rel=""):
    """The language links, each to the same page in that language."""
    nav = ['<nav class="langs" id="langs" aria-label="Language">']
    for code in LANGS:
        nav.append('  <a href="%s" data-lang="%s" hreflang="%s" title="%s"%s>%s</a>'
                   % (PATH[code] + rel, code, code, NAME[code],
                      ' aria-current="page" aria-pressed="true"' if code == lang else "",
                      LABEL[code]))
    nav.append("</nav>")
    return "\n".join(nav)


def switcher_css(css):
    """The template styles buttons; the built pages use links."""
    css = once(css, ".langs button{", ".langs a,\n.langs button{", "switcher css")
    css = once(css, ".langs button:hover{color:var(--ink)}",
               ".langs a{text-decoration:none}\n.langs a:hover,\n.langs button:hover{color:var(--ink)}",
               "switcher hover")
    css = once(css, '.langs button[aria-pressed="true"]',
               '.langs a[aria-pressed="true"],\n.langs button[aria-pressed="true"]',
               "switcher pressed")
    return once(css, ".langs button:focus-visible{",
                ".langs a:focus-visible,\n.langs button:focus-visible{",
                "switcher focus")


def own_language(markup, lang):
    """Point links between pages at the same language, except the switcher's own.

    Files stay where they are.
    """
    return re.sub(r'href="/((?:strokes/|packs/(?:\w+/)?)?)(#[\w-]+)?"(?! data-lang)',
                  lambda m: 'href="%s%s%s"' % (PATH[lang], m.group(1), m.group(2) or ""), markup)


def subpage(lang, rel, meta, og, css, markup, note=None, keep=()):
    """Write one of the smaller pages in one language."""
    title, desc, alt = meta["title"], meta["desc"], meta["og_alt"]
    if lang != "en":
        tr = Translator(lang, keep)
        markup = tr.markup(markup)
        title, desc, alt = tr.text(title), tr.text(desc), tr.text(alt)
        note = '<p class="langnote">%s</p>' % tr.text(note) if note else ""
        tr.check(rel)
    else:
        note = ""
    markup = once(markup, "<!-- langnote -->", note, rel + " language note")
    # after translating, so the names of the languages stay as they are
    markup = once(markup, "<!-- langs -->", switcher(lang, rel), rel + " switcher")
    doc = document(lang, head(lang, title, desc, ORIGIN + PATH[lang] + rel, "/og/" + og, alt, rel),
                   css, own_language(markup, lang), SUBPAGE_JS)
    write((PATH[lang] + rel).lstrip("/") + "index.html", doc)
    return len(doc.encode()) / 1024


def document(lang, head_html, css, body, script):
    return (
        "<!doctype html>\n"
        '<html lang="%s" data-lang="%s">\n<head>\n%s\n<style>\n%s\n</style>\n</head>\n'
        "<body>\n%s\n<script>\n%s\n</script>\n</body>\n</html>\n"
        % (lang, lang, head_html, css.strip(), body.strip(), script.strip())
    )


# ---------------------------------------------------------------- the main page
def build_main():
    src = read("template.html")
    css = src.split("<style>", 1)[1].split("</style>", 1)[0]
    body = src.split("</style>", 1)[1].split("<script>", 1)[0]
    script = src.split("<script>", 1)[1].rsplit("</script>", 1)[0]

    en = extract(body)
    print("  english keys lifted out of the markup:", len(en))

    # ---- the switcher is links rather than buttons built by JS, so a
    # ---- crawler and a no-JS visitor both follow them
    body = once(body, '<nav class="langs" id="langs" aria-label="Language"></nav>',
                switcher("en"), "language nav")
    css = switcher_css(css)

    body = images(body)
    body = buttons(body, script)

    # ---- the download plumbing all goes: the PDFs are files on this domain,
    # ---- so the buttons are plain links written into the markup above
    script = cut(script, "function sampleUrl(key)",
                 "/* ---- language ---- */", "download plumbing")

    # ---- and so does the config it used. AMAZON, SAMPLES and SAMPLE_FILE
    # ---- are read at build time and written into the markup as anchors;
    # ---- leaving them in the page shipped dead code, and the stale Drive
    # ---- URLs in SAMPLES read as though that were still where downloads
    # ---- came from. LANGS goes for the same reason: the switcher is markup.
    for name in ("LANGS", "AMAZON", "SAMPLES", "SAMPLE_FILE"):
        if ("const %s = " % name) not in script:
            continue
        i = script.index("const %s = " % name)
        opener = script[i + len("const %s = " % name)]     # '[' or '{'
        closer = "\n];" if opener == "[" else "\n};"
        script = script[:i] + script[script.index(closer, i) + len(closer):]
    script = cut(script, "/* ---- downloads ------", None, "downloads block")
    for dead in ("  if (typeof refreshDownloadLabels === \"function\") refreshDownloadLabels();\n",):
        script = once(script, dead, "", "dead call")
    body = once(body, '    <p class="dlnote" id="dlnote"></p>\n', "", "dlnote")

    # ---- links to the other pages follow the language on screen, which can
    # ---- change without a reload
    i = script.index("const STROKES = ")
    script = script[:i] + script[script.index("\n", i) + 1:]
    i = script.index("function wireStrokeLinks() {")
    script = script[:i] + '''function wireStrokeLinks() {
  document.querySelectorAll("a[data-strokes]").forEach(function (a) {
    a.href = PATHS[lang] + "strokes/";
  });
  document.querySelectorAll('a[data-page]').forEach(function (a) {
    a.href = PATHS[lang] + a.dataset.page;
  });
}''' + script[script.index("\n}", i) + 2:]
    script = once(script, '  try { localStorage.setItem("kanjidoku.lang", lang); } catch (e) {}\n', "",
                  "language saved on load")

    # ---- the English table, and a fallback that no longer depends on which
    # ---- language the document happened to ship in
    script = once(script, "const STRINGS = {", "const EN_MARKUP = %s;\n\nconst STRINGS = {"
                  % json.dumps(en, ensure_ascii=False, indent=2), "EN_MARKUP")
    for code in HELD:
        i = script.index("\n  %s: {" % code)
        script = script[:i] + script[script.index("\n  }", i) + 4:].lstrip(",")
    # the merge has to come after STRINGS is declared, not before
    script = once(script, "function t(key) {",
                  "Object.assign(STRINGS.en, EN_MARKUP);\n\nfunction t(key) {", "merge en")
    script = once(script, "let lang = \"en\";",
                  'let lang = document.documentElement.getAttribute("data-lang") || "en";',
                  "initial lang")
    script = once(script,
                  "    el.innerHTML = value != null ? value : original.get(el);",
                  "    el.innerHTML = value != null ? value\n"
                  "      : (STRINGS.en[key] != null ? STRINGS.en[key] : original.get(el));",
                  "fallback")

    # ---- switching stays instant, but the address bar keeps up with it
    script = once(script,
                  '  document.querySelectorAll("#langs button").forEach(function (b) {\n'
                  '    b.setAttribute("aria-pressed", String(b.dataset.lang === lang));\n'
                  '  });',
                  '  document.querySelectorAll("#langs [data-lang]").forEach(function (b) {\n'
                  '    b.setAttribute("aria-pressed", String(b.dataset.lang === lang));\n'
                  '  });',
                  "aria-pressed")

    old_nav_js = script[script.index("const langNav = document.getElementById(\"langs\");"):
                        script.index("})();", script.index("const langNav")) + 5]
    script = "const PATHS = %s;\n\n" % json.dumps(PATH, indent=2) + script
    new_nav_js = REMEMBER_JS + '''

/* The links are real: without JS they navigate, and a crawler follows them.
   With JS they swap the text in place and push the sibling URL, so the
   address bar and the language on screen never disagree. */
document.querySelectorAll("#langs a[data-lang]").forEach(function (a) {
  a.addEventListener("click", function (e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    const code = a.dataset.lang;
    applyLang(code);
    try { history.pushState({ lang: code }, "", PATHS[code]); } catch (err) {}
  });
});

window.addEventListener("popstate", function () {
  const here = location.pathname.replace(/\\/+$/, "/") || "/";
  /* Links within the page land here too. If the address names no language,
     leave the one on screen alone. */
  const code = Object.keys(PATHS).find(function (k) { return PATHS[k] === here; });
  if (code) applyLang(code);
});

applyLang(document.documentElement.getAttribute("data-lang") || "en");'''
    script = once(script, old_nav_js, new_nav_js, "switcher js")

    for lang in LANGS:
        m = META[lang]
        url = ORIGIN + PATH[lang]
        doc = document(
            lang,
            head(lang, m["title"], m["desc"], url, "/og/card-%s.png" % lang, m["og_alt"]),
            css, own_language(local_store(localise(body, lang, en, src), lang), lang), script)
        rel = "index.html" if lang == "en" else lang + "/index.html"
        write(rel, doc)
        print("  %-16s %6.1f KB" % (rel, len(doc.encode()) / 1024))


# Buy goes to the reader's own store on these pages; the rest use amazon.com.
# Same list as STORE in template.html, which applies it when the language is
# switched in place.
STORE = {"it": "www.amazon.it", "de": "www.amazon.de", "fr": "www.amazon.fr",
         "ja": "www.amazon.co.jp"}


def local_store(body, lang):
    host = STORE.get(lang)
    if not host:
        return body
    body, n = re.subn(r'href="https://www\.amazon\.com/dp/(\w+)" data-asin=',
                      lambda m: 'href="https://%s/dp/%s" data-asin=' % (host, m.group(1)), body)
    if n != len(SAMPLERS):
        raise SystemExit("local store links for %s: %d, expected %d" % (lang, n, len(SAMPLERS)))
    return body


def localise(body, lang, en, src):
    """Swap the markup into one language, so the document ships ready."""
    if lang == "en":
        return body
    table = json.loads(table_json(src, lang))
    out = body
    # every element carrying the key, not just the first: the buy, sample and
    # download buttons repeat once per book, and they are written by buttons()
    # rather than lifted from the markup, so they are not in `en` either
    for key, value in table.items():
        pat = re.compile(r'(<([a-z0-9]+)[^>]*\bdata-i18n="%s"[^>]*>)(.*?)(</\2>)'
                         % re.escape(key), re.S)
        out, n = pat.subn(lambda m: m.group(1) + value + m.group(4), out)
    return out


def table_json(src, lang):
    """The es / it / ja tables are JS object literals that are already valid JSON."""
    start = src.index('\n  %s: {' % lang)
    end = src.index("\n  }", start) + 4
    block = src[start:end].split("{", 1)[1].rsplit("}", 1)[0]
    return "{" + block.rstrip().rstrip(",") + "}"


def page_count(path, declared):
    """How many pages the PDF really has.

    Preferred over the number typed into strokes-body.html, so the page
    cannot claim a count the file does not have. Both readers are optional,
    though: without either the build still runs and falls back to the
    declared value, loudly, rather than failing.
    """
    try:
        import pymupdf
        return len(pymupdf.open(path)), True
    except ImportError:
        pass
    try:
        from pypdf import PdfReader
        return len(PdfReader(path).pages), True
    except ImportError:
        pass
    return declared, False


def supplement_rows(script):
    """Write the download list into the markup, with pages and size taken
    from the PDFs themselves."""
    block = script[script.index("const SUPPLEMENTS = ["):script.index("\n];")]
    rows = []
    warned = False
    for obj in re.finditer(r"\{(.*?)\}", block, re.S):
        f = dict(re.findall(r'(\w+):\s*"((?:[^"\\]|\\.)*)"', obj.group(1)))
        name = f.get("file", "")
        if not name:
            continue
        path = os.path.join(HERE, "pdf", name)
        declared = int(re.search(r"pages:\s*(\d+)", obj.group(1)).group(1))
        pages, measured = page_count(path, declared)
        if not measured:
            if not warned:
                print("  ! page counts not verified (install pymupdf or pypdf); "
                      "using the numbers written in strokes-body.html")
                warned = True
        elif pages != declared:
            print("  ! %s: strokes-body.html says %d pages, the file has %d "
                  "— using %d" % (name, declared, pages, pages))
        mb = os.path.getsize(path) / 1048576
        rows.append(
            '  <div class="file">\n'
            '    <div class="who">\n'
            '      <span class="lv"><i style="background:%s"></i> %s · %s</span>\n'
            "      <h3>%s characters</h3>\n"
            '      <p class="meta">%d pages · 8.5 × 11</p>\n'
            '      <p class="note">%s</p>\n'
            "    </div>\n"
            '    <div class="size">%.1f MB</div>\n'
            '    <a class="btn" href="/strokes/%s" data-file="%s">Download PDF</a>\n'
            "  </div>"
            % (f["colour"], f["volume"], f["level"],
               re.search(r"chars:\s*(\d+)", obj.group(1)).group(1),
               pages, f["note"], mb, name, name))
    if len(rows) != len(SUPPLEMENTS):
        raise SystemExit("supplements: built %d rows, expected %d" % (len(rows), len(SUPPLEMENTS)))
    return '<div class="files" id="files">\n' + "\n".join(rows) + "\n</div>"


def core_css(css, *sections):
    """The core of the main stylesheet plus the named sections.

    The smaller pages lift these rather than copying them, so they cannot
    drift apart from the main page.
    """
    css = switcher_css(css)
    core = css[:css.index("/* ---------- hero ---------- */")]
    marks = [m.start() for m in re.finditer(r"^/\* -{6,}", css, re.M)] + [len(css)]
    for name in sections:
        s = css.index("/* ---------- %s ---------- */" % name)
        core += css[s:next(m for m in marks if m > s + 10)]
    return core.rstrip()


# ---------------------------------------------------------------- the stroke page
def build_strokes():
    src = read("template.html")
    css = src.split("<style>", 1)[1].split("</style>", 1)[0]
    body = read("strokes-body.html")

    core = core_css(css, "books", "proof", "language")

    page_css = body.split("<style>", 1)[1].split("</style>", 1)[0]
    page_css = page_css.replace("__CORE_CSS__", core)
    markup = body.split("</style>", 1)[1].split("<script>", 1)[0]
    script = body.split("<script>", 1)[1].rsplit("</script>", 1)[0]

    markup = images(markup)
    markup = once(markup, '<div class="files" id="files"></div>',
                  supplement_rows(script), "supplement rows")
    for lang in LANGS:
        kb = subpage(lang, "strokes/", STROKES_META, "card-strokes.png", page_css, markup,
                     note="@strokes-note")
        print("  %-16s %6.1f KB" % ((PATH[lang] + "strokes/").lstrip("/"), kb))


# ---------------------------------------------------------------- the puzzle packs
def packs_config():
    """The shop links and prices. With on_sale false, no link reaches a page."""
    config = json.loads(read("packs.json"))
    on_sale = config.pop("on_sale")
    config.pop("_")
    if not on_sale:
        for entry in config.values():
            entry["url"] = ""
    return config


def packs_themes():
    return json.loads(read("packs-themes.json"))


def packs_on_sale(theme=""):
    """Is any pack of this theme for sale? With no theme, is any pack at all?"""
    return any(v["url"].strip() for k, v in packs_config().items()
               if k.startswith(theme + "_" if theme else ""))


def pack_buttons(markup):
    """Buy buttons for packs that have a shop link, Coming soon for the rest."""
    soon = '<span class="pending"><i></i> Coming soon</span>'
    config = packs_config()

    def buy(m):
        entry = config[m.group(1).lower()]
        url, price = entry["url"].strip(), entry["price"].strip()
        tag = '<span class="price">%s</span> ' % price if price else ""
        if not url:
            return tag + soon
        if not url.startswith("https://"):
            raise SystemExit("packs.json: %s needs an https link" % m.group(1).lower())
        return ('%s<a class="btn" href="%s" target="_blank" rel="noopener">%s</a>'
                % (tag, url, "Buy both" if m.group(1).endswith("_PAIR") else "Buy the PDF"))

    markup = re.sub(r"__BUY_([A-Z_]+?)__", buy, markup)
    return re.sub(r"__STATUS_([A-Z]+)__",
                  lambda m: "" if packs_on_sale(m.group(1).lower()) else soon, markup)


VAT_NOTE = "Prices include VAT where it applies."


def price_note(everything=False):
    """The line about VAT, and on the packs page the two prices before it."""
    config = {k: v["price"].strip() for k, v in packs_config().items()}
    if not any(config.values()):
        return ""
    line = VAT_NOTE
    if everything:
        single = {v for k, v in config.items() if not k.endswith("_pair")}
        pair = {v for k, v in config.items() if k.endswith("_pair")}
        if len(single) != 1 or len(pair) != 1:
            raise SystemExit("packs.json: the packs page needs one price for packs and one for pairs")
        line = "Each pack is %s, or %s for Beginner and Intermediate together. %s" % (
            single.pop(), pair.pop(), VAT_NOTE)
    return '    <p class="pricenote">%s</p>\n' % line


def pack_file(theme, pack, kind, ext="webp"):
    """menu-cover-beginner.webp, or manga-cover.webp for a pack whose id is just pack."""
    level = "" if pack["id"] == "pack" else "-" + pack["id"]
    if kind == "free":
        return "the-%s%s-free-puzzle.pdf" % (theme["img"], level)
    return "%s-%s%s.%s" % (theme["img"], kind, level, ext)


def pack_img(name, alt, cls=""):
    w, h = size(name)
    return ('<img%s src="/img/%s" width="%d" height="%d" loading="lazy" decoding="async" alt="%s">'
            % (' class="%s"' % cls if cls else "", name, w, h, alt))


LADDER = ("n5", "n2", "n1", "n4", "kana")


def theme_row(t):
    """One theme on the /packs/ page."""
    url = "/packs/%s/" % t["key"]
    packs, solo = t["packs"], len(t["packs"]) == 1
    if solo:
        # one cover would leave a hole beside it, so a page from inside joins it
        art = [pack_img(pack_file(t, packs[0], "cover"),
                        "The cover of %s: %s." % (t["title"], t["cover_line"])),
               pack_img(pack_file(t, packs[0], "puzzle"),
                        "A puzzle page from %s." % t["title"])]
        buttons = '<a class="btn" href="%s">See the pack</a>' % url
        aria, free = t["title"], "Try a free puzzle"
    else:
        art = [pack_img(pack_file(t, p, "cover"),
                        "The cover of %s, %s: %s." % (t["title"], p["name"], t["cover_line"]))
               for p in packs]
        buttons = "\n          ".join('<a class="btn" href="%s#%s">%s</a>'
                                      % (url, p["id"], p["name"]) for p in packs)
        aria, free = "%s, the %s packs" % (t["title"], t["key"]), "Try a free puzzle from each"
    return """    <div class="theme" id="%s">
      <a class="duo%s" href="%s" aria-label="%s">
        %s
      </a>
      <div>
        <span class="lv"><i style="background:var(--%s)"></i> %s</span>
        <h3>%s</h3>
        <p class="lede">%s</p>
        <div class="actions">
          %s
          __STATUS_%s__
        </div>
        <p style="margin-top:16px"><a class="inline" href="%s#try">%s</a></p>
      </div>
    </div>
""" % (t["key"], " trio" if len(packs) == 3 else "", url, aria, "\n        ".join(art), t["colour"], t["topic"], t["title"],
       t["card"], buttons, t["key"].upper(), url, free)


# a third level sits beside the pair, which stays Beginner and Intermediate
LEVELS_CLASS = {1: " solo", 3: " three"}


def theme_packs(t):
    solo = len(t["packs"]) == 1
    out = ['    <div class="levels%s">\n' % LEVELS_CLASS.get(len(t["packs"]), "")]
    for p in t["packs"]:
        name = t["title"] if solo else "%s, %s" % (t["title"], p["name"])
        out.append("""      <div class="pack" id="%s">
        %s
        <h3>%s</h3>
        <p class="lede"><strong>%s</strong> %s</p>
        <div class="spec">
          <div><b>30</b><span>Puzzles</span></div>
          <div><b>%d</b><span>Kanji</span></div>
          <div><b>%d</b><span>Pages</span></div>
        </div>
        <div class="actions">__BUY_%s_%s__ <a class="btn ghost" href="#try">Try a puzzle</a></div>
      </div>
""" % (p["id"], pack_img(pack_file(t, p, "cover"), "The cover of %s." % name, "cover"),
       p["name"], p["level"], p["about"], p["kanji"], p["pages"],
       t["key"].upper(), p["id"].upper()))
    out.append("    </div>\n")
    if not solo:
        out.append("""    <div class="pair" id="pair">
      <div><h3>%s</h3><p>Sixty puzzles and sixty different words.</p></div>
      <div class="actions">__BUY_%s_PAIR__</div>
    </div>
""" % ("Beginner and Intermediate" if len(t["packs"]) == 3 else "Both packs", t["key"].upper()))
    out.append(price_note())
    return "".join(out)


def theme_tries(t):
    solo = len(t["packs"]) == 1
    out = ["""    <h2 class="measure">%s</h2>
    <p class="measure lede">%s Put every kanji once in each row, column and heavy-outlined box, then read the shaded cells in number order. Later grids run up to 9×9.</p>
    <div class="levels%s">
""" % (("Not sure of your level? Try one.", "This is the opening puzzle of the pack.", " solo") if solo else
       ("Not sure of your level? Try one of each.",
        "These are the opening puzzles from the %s packs." % ("three" if len(t["packs"]) == 3 else "two"),
        LEVELS_CLASS.get(len(t["packs"]), "")))]
    for p in t["packs"]:
        sheet = pack_img(pack_file(t, p, "puzzle"),
                         "The puzzle page %s: six kanji with readings and meanings above a six "
                         "by six grid, JLPT %s." % (p["puzzle"].rstrip("?"), p["puzzle_level"]), "sheet")
        out.append("""      <div class="try">
        <h3>%s%s</h3>
        %s
        <div class="actions"><a class="btn ghost" href="/packs/%s/%s">Download PDF</a></div>
        <details>
          <summary>Show the answer</summary>
          <div class="answer">
            %s
            <div>
              <p class="word" lang="ja">%s</p>
              <p><span lang="ja">%s</span> %s<br><strong>%s</strong></p>
              <p>%s</p>
            </div>
          </div>
        </details>
      </div>
""" % ("" if solo else p["name"] + ": ", p["puzzle"], sheet, t["key"], pack_file(t, p, "free"),
       pack_img(pack_file(t, p, "answer"), "The solved grid."),
       p["word"], p["kana"], p["romaji"], p["meaning"], p["note"]))
    out.append("    </div>\n")
    return "".join(out)


def theme_page(t):
    chapters = "".join('      <li><i style="background:var(--%s)"></i><b>%s</b><span>%s</span></li>\n'
                       % (c, name, line) for c, (name, line) in zip(LADDER, t["chapters"]))
    shots = [
        ("course", "The opening page of the first %s, %s, listing its six puzzles with their "
                   "sizes and levels." % (t["unit"], t["chapters"][0][0]),
         "Each %s lists its puzzles by size and level" % t["unit"]),
        ("nine", "A puzzle page with nine kanji in the key above a nine by nine grid.",
         "Grids run up to a full 9×9"),
        ("strokes", "A stroke-order page with twelve kanji drawn large, each stroke numbered.",
         "Stroke orders for every kanji, at the back")]
    if "shots" in t:  # a theme's own pages come first, then the stroke orders
        shots[:2] = [tuple(s) for s in t["shots"]]
    pages = "".join("      <figure>%s<figcaption>%s</figcaption></figure>\n"
                    % (pack_img("%s-%s.webp" % (t["img"], kind), alt), caption)
                    for kind, alt, caption in shots)
    body = read("packs-theme-body.html")
    for token, value in (("title", t["title"]), ("strap", t["strap"]), ("lead", t["lead"]),
                         ("intro", t["intro"]), ("units", t["units"]),
                         ("levels_label", {1: "One pack", 3: "Three levels"}.get(len(t["packs"]), "Two levels")),
                         ("packs", theme_packs(t)), ("tries", theme_tries(t)),
                         ("chapters", chapters), ("pages", pages), ("pages_class", " four" if len(shots) == 4 else "")):
        body = body.replace("{%s}" % token, value)
    return body


def build_packs():
    css = read("template.html").split("<style>", 1)[1].split("</style>", 1)[0]
    page_css = (core_css(css, "books", "proof", "language") + "\n\n" + read("packs.css"))
    themes = packs_themes()
    index = read("packs-body.html").replace("{themes}", "".join(map(theme_row, themes)))
    index = index.replace("{prices}", price_note(everything=True))
    jobs = [("packs/", index, PACKS_META, "card-packs.png")]
    for t in themes:
        jobs.append(("packs/%s/" % t["key"], theme_page(t),
                     {"title": t["page_title"], "desc": t["page_desc"],
                      "og_alt": "The cover of %s: %s." % (t["title"], t["cover_line"])},
                     "card-packs-%s.png" % t["key"]))
    # the hidden words are spelled out in romaji, the same in every language
    romaji = [p["romaji"] for t in themes for p in t["packs"]]
    for rel, source, meta, og in jobs:
        markup = pack_buttons(source)
        left = re.findall(r"__[A-Z_]+__|\{[a-z_]+\}", markup)
        if left:
            raise SystemExit("%s: unfilled %s" % (rel, left))
        for lang in LANGS:
            kb = subpage(lang, rel, meta, og, page_css, markup, note="@packs-note", keep=romaji)
            print("  %-19s %6.1f KB" % ((PATH[lang] + rel).lstrip("/"), kb))


# ---------------------------------------------------------------- the rest
def moved(rel):
    """A held language's address: straight on to the same page in English."""
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            "<title>Kanjidoku</title>\n"
            '<link rel="canonical" href="%s/%s">\n'
            '<script>location.replace("/%s"+location.search+location.hash)</script>\n'
            '<meta http-equiv="refresh" content="0; url=/%s">\n</head>\n'
            '<body><p><a href="/%s">This page in English</a></p></body>\n</html>\n'
            % (ORIGIN, rel, rel, rel, rel))


def build_extras():
    write("CNAME", DOMAIN + "\n")
    # Pages runs Jekyll unless told not to, which would swallow any path
    # beginning with an underscore. Nothing here starts with one, but the
    # flag costs a byte and removes a whole class of surprise.
    write(".nojekyll", "")
    write("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % ORIGIN)

    urls = []
    rels = ["", "strokes/", "packs/"] + ["packs/%s/" % t["key"] for t in packs_themes()]
    for code in HELD:
        for rel in rels:
            write("%s/%sindex.html" % (code, rel), moved(rel))
    for rel in rels:
        alts = "".join(
            '\n    <xhtml:link rel="alternate" hreflang="%s" href="%s%s"/>'
            % (c, ORIGIN, PATH[c] + rel) for c in LANGS)
        alts += ('\n    <xhtml:link rel="alternate" hreflang="x-default" href="%s/%s"/>'
                 % (ORIGIN, rel))
        for lang in LANGS:
            urls.append("  <url>\n    <loc>%s%s</loc>%s\n  </url>" % (ORIGIN, PATH[lang] + rel, alts))
    write("sitemap.xml",
          '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
          '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
          + "\n".join(urls) + "\n</urlset>\n")

    css = read("template.html").split("<style>", 1)[1].split("</style>", 1)[0]
    core = css[:css.index("/* ---------- hero ---------- */")]
    # Pages has one 404 for the whole site, so it holds every language and
    # shows the one in the address, or the one the reader picked before
    english = ("Not here", "That page does not exist.",
               'Try <a class="inline" href="/">the books</a>, <a class="inline" href="/packs/">'
               'the puzzle packs</a>, or <a class="inline" href="/strokes/">the stroke-order downloads</a>.')
    lost = {}
    for lang in LANGS:
        table = Translator(lang).table if lang != "en" else {}
        words = english if lang == "en" else (table[english[0]], table[english[1]], table["@404"])
        lost[lang] = [words[0], words[1], own_language(words[2], lang)]
    write("404.html", document(
        "en",
        head("en", "Not here — Kanjidoku",
             "That page does not exist on kanjidoku.net.",
             ORIGIN + "/404.html", "/og/card-en.png",
             META["en"]["og_alt"], rel=None),
        core,
        '<div class="wrap">\n  <header class="masthead">\n'
        '    <div class="topbar"><div class="imprint"><span class="dot"></span> Mind Quests</div></div>\n'
        '    <div><h1>%s</h1>\n    <p class="strap">%s</p></div>\n  </header>\n'
        '  <section><p class="measure" id="try">%s</p></section>\n</div>' % tuple(lost["en"]),
        "const LOST = %s;\n" % json.dumps(lost, ensure_ascii=False, indent=1)
        + """let code = (location.pathname.match(/^\\/(\\w\\w)(?:\\/|$)/) || [])[1];
try { if (!LOST[code]) code = localStorage.getItem("%s"); } catch (e) {}
if (LOST[code] && code !== "en") {
  document.documentElement.lang = code;
  document.documentElement.dataset.lang = code;
  document.querySelector("h1").textContent = LOST[code][0];
  document.querySelector(".strap").textContent = LOST[code][1];
  document.getElementById("try").innerHTML = LOST[code][2];
}""" % CHOICE))

    for folder, names in (("samples", SAMPLERS.values()), ("strokes", SUPPLEMENTS),
                          *(("packs/" + t["key"], [pack_file(t, p, "free") for p in t["packs"]])
                            for t in packs_themes())):
        os.makedirs(os.path.join(OUT, folder), exist_ok=True)
        for name in names:
            shutil.copy2(os.path.join(HERE, "pdf", name),
                         os.path.join(OUT, folder, name))

    # favicons go at the root: browsers ask for /favicon.ico without being told.
    # source-1080.png stays behind; it is the master the others were cut from.
    for name in ("favicon.ico", "favicon-32.png", "apple-touch-icon.png"):
        shutil.copy2(os.path.join(HERE, "icons", name), os.path.join(OUT, name))

    shutil.copytree(os.path.join(HERE, "img"), os.path.join(OUT, "img"),
                    dirs_exist_ok=True)

    cards = os.path.join(HERE, "og")
    if os.path.isdir(cards):
        shutil.copytree(cards, os.path.join(OUT, "og"), dirs_exist_ok=True)
    else:
        print("  ! no src/og: run build_og.py, or link previews will 404")


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    print("main page:")
    build_main()
    print("stroke page:")
    build_strokes()
    print("puzzle packs:")
    build_packs()
    build_extras()
    total = sum(os.path.getsize(os.path.join(r, f))
                for r, _, fs in os.walk(OUT) for f in fs)
    print("site: %.1f MB over %d files"
          % (total / 1048576, sum(len(fs) for _, _, fs in os.walk(OUT))))


if __name__ == "__main__":
    main()
