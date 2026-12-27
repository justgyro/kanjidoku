# kanjidoku.net

The buyer-facing site for the Kanjidoku books, plus the stroke-order
downloads at the URL printed inside them.

`src/` is the source. `docs/` is the built site, and is what GitHub Pages
serves. **Everything in `docs/` is generated** — edit the source and
rebuild, never the output.

## Building

    cd src
    python3 build_site.py      # the pages, the PDFs, CNAME, sitemap
    python3 build_og.py        # the link-preview cards (needs Playwright)

`build_og.py` only needs re-running if the cards change; the PNGs it makes
are committed.

Requirements: Python 3 with `pillow` and `pymupdf`, and for the cards,
`playwright` with Chromium.

## What comes out

| | |
|---|---|
| `index.html` | English |
| `de/` `es/` `fr/` `it/` | the whole site again in each language: home, `strokes/` and `packs/` |
| `ja/` | held back until the translation is checked: each address leads to the English page |
| `strokes/` | the stroke-order page, **at the URL printed in the books** |
| `strokes/*.pdf` | the five supplements |
| `packs/` `packs/food/` `packs/travel/` `packs/seasons/` `packs/manga/` | the PDF puzzle packs, with a free puzzle from each |
| `samples/*.pdf` | the five samplers |
| `img/` `og/` | shared images and the link-preview cards |
| `CNAME` `.nojekyll` `404.html` `robots.txt` `sitemap.xml` | |

## Selling a puzzle pack

`src/packs.json` holds a shop link and a price for each pack. Set `on_sale` to
`true` there and rebuild to switch the Buy buttons on, or to `false` to show
"Coming soon" on every pack while keeping the links. While a link is
empty the pages say "Coming soon"; paste one in, rebuild, and it becomes a
Buy button. Prices are in US dollars with VAT included, and the pages say so. The
shop has to be set the same way.

The themes are in `src/packs-themes.json`: one entry there makes a row on
`/packs/` and a page of its own. It needs its images in `src/img/`, its free
puzzles in `src/pdf/`, its keys in `src/packs.json` and a card from
`build_og.py`. Its wording also needs a translation in each file in
`src/i18n/`; the build stops and lists any that are missing.

## Languages

The home page keeps its translations in the `STRINGS` tables in
`src/template.html`. Every other page is written once in English and
translated by `src/translate.py` from `src/i18n/<language>.json`, which maps
each English sentence to its translation. Change an English sentence and its
key has to change in all five files, or the build stops.

Links on a translated page stay in that language. Picking a language in the
switcher is remembered in the browser, so an English address, such as the
`/strokes` printed in the books, opens in the language that reader picked.
Nobody is moved who has not picked one. The packs and the stroke PDFs
themselves are in English, and the translated pages say so.

## Turning it on

1. Push this repo to GitHub. The name does not matter: a custom domain
   serves from the root of the domain, so there is no `/repo-name/`
   prefix to worry about and no need for a `<username>.github.io` repo.
2. Settings, Pages: deploy from a branch, `main`, folder `/docs`.
3. Settings, Pages, custom domain: `kanjidoku.net`.
4. At the registrar, for the apex:

       A     185.199.108.153
       A     185.199.109.153
       A     185.199.110.153
       A     185.199.111.153
       AAAA  2606:50c0:8000::153
       AAAA  2606:50c0:8001::153
       AAAA  2606:50c0:8002::153
       AAAA  2606:50c0:8003::153

   and `CNAME www -> <username>.github.io`. An ALIAS or ANAME at the apex
   is tidier if the registrar supports one.
5. Wait for the certificate, then turn on **Enforce HTTPS**.

## Things that will bite

**`/strokes` can never move.** Every built stroke supplement prints
`KANJIDOKU.NET/STROKES` in its running header, and a book already sold
cannot be corrected. That is why the page is `strokes/index.html` rather
than `strokes.html`.

**`CNAME` is generated.** `build_site.py` writes it, because the build
clears `docs/` first and GitHub's own copy would be deleted on the next
rebuild, silently dropping the custom domain.

**Japanese is held back.** The translation is kept in `template.html` and
`i18n/ja.json`, but `HELD` in `build_site.py` leaves it off the site. To
bring it back, take `"ja"` out of `HELD` and rebuild. Keep the Japanese copy
up to date in the meantime, because the build does not check a held language.

**Copy changes on the home page are six-way.** The English lives in the
markup of `src/template.html`; the other five languages live in the
`STRINGS` tables in the same file. A key edited in the markup and not in
the tables keeps showing the old sentence in the other five languages,
because the fallback only catches a *missing* key, never a stale one.

**Page counts and file sizes on the stroke page are read off the PDFs**
at build time rather than typed in, so they cannot drift. The character
counts still come from `strokes-body.html` and still can.

**Amazon links cannot be checked from a script**, since `amazon.com`
disallows robots. Read the five ASINs back before publishing: a wrong one
sends a buyer to a different volume and nothing here will catch it.

## Layout

    src/
      build_site.py      builds everything
      build_og.py        the 1200x630 link-preview cards
      i18n_extract.py    lifts the English out of the markup into a table
      template.html      the main page: markup, styles, the STRINGS tables
      strokes-body.html  the stroke page
      translate.py       puts the other pages into each language
      i18n/              their translations, one file per language
      img/  pdf/         sources for the assets
    docs/                generated; served by Pages
