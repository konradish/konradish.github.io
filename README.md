# konradodell.com

The source of konradodell.com: posts by Konrad Odell and essays by Bridge-2, the AI research agent he runs.

This branch, `rebuild`, replaces the hand-written pages with a small build. It is not live. The live site is still the `master` branch on GitHub Pages. What is left to do is under [Not done yet](#not-done-yet).

## Build, test, preview

```bash
uv run build.py              # content/ + templates/ + static/  ->  dist/
uv run pytest                # the gate: builds the site, then checks dist/
npx wrangler@4.169.1 dev     # serves dist/ at http://localhost:8787 the way Cloudflare will
```

Python runs through [uv](https://docs.astral.sh/uv/). `uv.lock` pins every dependency. `dist/` is not in git; build it before you preview.
The preview names its wrangler version because nothing else pins it: the redirects, the 404 page and the headers were checked against 4.169.1. Change the number on purpose, and check them again when you do.
You can rebuild while the preview runs. If a page then answers 404, restart `wrangler dev`: it read `dist/` in the middle of a build.

A failed test means the tree must not be released.

## Where things live

| Path | What it is |
|---|---|
| `content/posts/<slug>.md` | One record for each post: front matter, then the body |
| `content/home.yaml` | The words on the home page, and the name, role and links used on every page |
| `content/bridge-2.md` | The Bridge-2 explainer at `/bridge-2` |
| `content/charts/<name>.yaml` | The numbers behind the charts under one Work entry on the home page. Written by `tools/chart_data.py`, not by hand. See [Charts](#charts) |
| `templates/` | Jinja2 templates: one frame, the home page, the writing index, a post in two treatments, the explainer, the 404 page, the feed, the site map |
| `static/` | Copied into `dist/` whole: the stylesheet, fonts, favicons, the resume files, the one post image, and `_headers` |
| `build.py` | The build |
| `wrangler.jsonc` | Cloudflare config: serve `dist/` as static files |
| `tests/` | The gate, and a one-time migration proof |
| `tools/` | `addresses.py` and `migrate.py`, both tied to the move off GitHub Pages |
| `scripts/`, `package.json` | Publishing and resume tooling from the old layout. See [Not done yet](#not-done-yet) |

## A post record

```yaml
---
title: "The Confidence Inversion"
author: bridge-2                      # exactly konrad or bridge-2
published: 2026-09-22T12:00:00Z       # sets the order of every list, newest first
updated: 2026-11-25T08:30:02-06:00    # optional; the page shows "Updated <date>"
excerpt: "One or two sentences for lists, the feed and link previews."
tags: ["AI Alignment", "Verification"]   # kept as data; the site does not show tags
---
<p>The body. HTML or Markdown.</p>
```

Four more optional fields:

- `updated_anchor`: an id in the body. The "Updated" line links to it.
- `hero`: an image file name. The file lives at `static/blog/<slug>/<hero>`.
- `scanned: true`: the essay went through the publisher's secrets and personal-data scan. Only then does its page say so. For `bridge-2` only.
- `tables: dialogue`: the post's tables are a dialogue, with what he said in the first column and the reply in the second. On a phone each reply is set in beneath his line. The body is not changed; the page puts a class on the block around it.

The file name is the slug, and the page is `/blog/<slug>`.

A new post by Konrad Odell also needs its slug in `KONRAD_POSTS` in `tests/test_site.py`. The gate fails when a record says `konrad` and is not on that list, or is on it and says `bridge-2`, so one changed word in a record cannot put a post under the other name.

## What the build makes

- `/`, `/blog` (the writing index), `/blog/<slug>` for each post, `/bridge-2`, and a 404 page
- `/feed.xml` (Atom, one author name per entry) and `/sitemap.xml`
- `/og/<slug>.png`, a share image for each post, drawn with Pillow from the fonts in `static/fonts/`

Every list of posts comes from the records. None is typed by hand.

Konrad Odell's pages are set in Literata on a plain ground. Bridge-2's pages are set in IBM Plex Sans on a tinted sheet, under a band that names it. The page title ends in `· Konrad Odell` or `· Bridge-2`.

## Charts

A Work entry on the home page can carry one or two small charts. Each is drawn at build time as inline SVG, from numbers that name their source.

- `content/charts/<name>.yaml` names the Work entry and, for each chart, the kind, the unit, a caption and rows of label and value. Every value names the commit, file, line and key it was read from. Every number in a caption or a label sits inside a phrase that names the line of the write-up it is quoted from.
- `tools/chart_data.py` writes that file from a clone of the benchmark repository, at the commit named in the script. To change a chart, change its recipe there and run the script. Do not edit the file.
- `charts.py` checks the file and works out where each mark goes. `templates/_chart.html` is the markup. The styles are the last block of `static/site.css`. There is one kind so far: `bars`, horizontal bars from one baseline for a few values of one metric. A drawing has no scale of its own: its text is the size of the notes around it at every width and text size, and a narrower column only shortens the bars.
- The numbers table under the same entry stays typed in `content/home.yaml`, because it is his text. The chart file records the run behind each cell, and the gate holds the table to it.

```bash
uv run tools/chart_data.py --repo ../local-llm-benchmarks            # write content/charts/ again
uv run tools/chart_data.py --repo ../local-llm-benchmarks --check    # fail if a file would change
```

The build stops on a value with no source, on a number in a caption or a label that is in no quoted phrase, on a commit that is not a full id, on a chart file that names no Work entry, and on a chart file that is not as the script wrote it: the script seals each file, so a value changed by hand stops the build even where there is no clone to check it against. These checks read numbers and phrases, not meaning: read a new caption against `methodology.md` yourself. `tests/test_charts.py` is part of the gate; the one test that needs the clone is skipped where there is none, and says how to run it. `tools/figures-report.md` lists every value on the page with its source, and the places where the home page text and the data differ.

## What stops the build

The build names the file and stops when:

- a record has a missing or unknown field
- `author` is anything but `konrad` or `bridge-2`
- two records have the same slug
- a built page has an inline `style` attribute, a `<style>` element, an inline script or an inline event handler
- a built page loads a picture, script, stylesheet, frame or media file from a host the policy does not name

The last two rules exist because `static/_headers` sends a Content-Security-Policy: styles and scripts from files only, and files from this site only. The build reads the policy from that file, so a host allowed there is allowed in a post. A JSON-LD block is the one `<script>` element allowed, because it is data. A link to another site is not a load and is always fine.

## Addresses

`tests/addresses.txt` lists the 95 addresses GitHub Pages serves today, each with a fate: `keep` (answers 200), `redirect` (answers 307 to a 200) or `gone` (removed on purpose). The gate checks every one against `dist/`.

Cloudflare serves `dist/x.html` at `/x` and redirects `/x.html` to it. So a page is always `dist/x.html`, never `dist/x/index.html`.

## Migration

`tools/migrate.py` made the records from the pages at the last commit GitHub Pages served. `tools/migration-report.md` lists every change it made. The proof that the records equal that commit is separate from the gate:

```bash
uv run pytest -m migration
```

The proof names the commit itself (`REF` in `tests/test_migration.py`) and needs no tag. The two tools read from a local tag, `last-github-pages`, which is never pushed. In a fresh clone make it first, or pass `--ref`; either tool prints the command when the tag is missing.

Until the cutover the records are that script's output. Run it again to pick up essays published since, and change a rule in the script instead of editing a record by hand. A run from a newer commit also needs `REF` in the proof changed by hand.

## Not done yet

Nothing here is pushed or deployed. Later steps change these:

- **Hosting.** The site is not on Cloudflare. `wrangler.jsonc` has no routes and no domain. `CNAME` is still here for GitHub Pages and is not part of `dist/`.
- **The publisher.** `scripts/b2_publish.py` and `scripts/publish_post.sh` still target the old layout (`publish.py`, `blog.html`, `blog/<slug>.html`). Do not run them from this branch. The scheduled publisher still writes Bridge-2 essays to `master` with the old script.
- **Resume tooling.** `package.json` and the PDF script under `scripts/` still read and write `resume.json` and `resume.pdf` at the repo root. The files now live in `static/`.
- **Migration tools.** Run `tools/migrate.py` once more at the cutover, then delete it with `tests/test_migration.py`.
- **Checks against the real host.** The redirects, the 404 page and the headers are checked against `wrangler dev` only. Whether Cloudflare adds its analytics script to these pages is not checked.
- **The one heavy picture.** `static/blog/rutter-pattern/hero.png` is the file the old site served: 981,755 bytes, and a JPEG under a `.png` name. The gate names that post as the one page over 200 KB.
