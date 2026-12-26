"""
Translate the pages that are written once, in English: the puzzle packs,
the stroke-order page and the 404 page.

The English sits in the page sources. src/i18n/<lang>.json maps each piece
of English text to its translation, one entry per run of text between tags,
and per alt text or label. A key with {} in it matches any text there, and
the pieces it matches are looked up in turn.

Nothing falls back to English quietly. A line that has changed or is new
stops the build and is listed, so a translated page cannot end up half in
English. Names that stay the same everywhere are in KEEP.
"""
import html
import io
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

KEEP = {"Mind Quests", "Kanjidoku", "Kanjidoku © 2026 Mind Quests",
        "The Menu", "The Trip", "The Seasons", "The Manga"}
LEVEL = re.compile(r"N[1-5]$")
PRICE = re.compile(r"(?:US)?[$€£]\s?[\d.,]+$|[\d.,]+\s?(?:USD|EUR|€)$")


class Translator:
    def __init__(self, lang, keep=()):
        with io.open(os.path.join(HERE, "i18n", lang + ".json"), encoding="utf-8") as f:
            self.table = json.load(f)
        self.lang = lang
        self.keep = KEEP | set(keep)
        self.missing = []
        self.patterns = []
        for key, value in self.table.items():
            if "{}" in key:
                rx = "(.+?)".join(re.escape(p) for p in key.split("{}"))
                self.patterns.append((key.count("{}"), re.compile(rx + "$", re.S), value))
        # the pattern with the most blanks is the most specific
        self.patterns.sort(key=lambda p: -p[0])

    def lookup(self, text):
        if text in self.table:
            return self.table[text]
        if text in self.keep or LEVEL.match(text) or PRICE.match(text):
            return text
        if not re.search(r"[A-Za-z]", html.unescape(text)):
            # figures only: most of Europe writes the decimal with a comma
            if self.lang != "ja" and re.match(r"\d+\.\d+$", text):
                return text.replace(".", ",")
            return text
        for _, rx, value in self.patterns:
            m = rx.match(text)
            if not m:
                continue
            parts = [self.part(g) for g in m.groups()]
            used = {int(n) for n in re.findall(r"\{(\d)\}", value)} or range(len(parts))
            if all(parts[n] is not None for n in used):
                return value.format(*parts)
        return None

    def part(self, text):
        """A piece inside a longer line. Titles drop their question mark there."""
        done = self.lookup(text)
        if done is None and text + "?" in self.table:
            done = self.table[text + "?"].rstrip("?？\u00a0 ").lstrip("¿")
        return done

    def text(self, english):
        """One string, whitespace around it left alone."""
        core = english.strip()
        if not core:
            return english
        done = self.lookup(core)
        if done is None:
            self.missing.append(core)
            return english
        return english.replace(core, done)

    def markup(self, source):
        out = []
        for piece in re.split(r"(<[^>]+>)", source):
            if piece.startswith("<"):
                out.append(re.sub(r'\b(alt|aria-label|title)="([^"]+)"',
                                  lambda m: '%s="%s"' % (m.group(1), self.text(m.group(2))), piece))
            else:
                out.append(self.text(piece))
        return "".join(out)

    def check(self, page):
        if self.missing:
            raise SystemExit("%s: no %s translation in src/i18n/%s.json for:\n  %s"
                             % (page, self.lang, self.lang, "\n  ".join(dict.fromkeys(self.missing))))
