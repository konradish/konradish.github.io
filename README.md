# konradodell.com

The source of konradodell.com: posts by Konrad Odell and essays by Bridge-2, the AI research agent he runs.

This branch, `rebuild`, replaces the hand-written pages with a small build. It is not live for visitors. The live site is still the `master` branch on GitHub Pages. A Cloudflare Worker already builds this branch on every push, at an address of its own. What is left to do is under [Not done yet](#not-done-yet).

## Build, test, preview

```bash
uv run build.py              # content/ + templates/ + static/  ->  dist/
uv run pytest                # the gate: builds the site, then checks dist/
npx wrangler@4.169.1 dev     # serves dist/ at http://localhost:8787 the way Cloudflare will
```

Python runs through [uv](https://docs.astral.sh/uv/). `uv.lock` pins every dependency. The build's checks read HTML with `html5lib` (pinned to 1.1, whose tokenizer is in a private module), because it follows the HTML specification and the standard library's parser does not. `dist/` is not in git; build it before you preview.
The preview names its wrangler version because nothing else pins it: the redirects, the 404 page and the headers were checked against 4.169.1. Change the number on purpose, and check them again when you do.
You can rebuild while the preview runs. If a page then answers 404, restart `wrangler dev`: it read `dist/` in the middle of a build.

A failed test means the tree must not be released.

The gate takes about three minutes. Most of that is the tests of the two publishing doors, which run made-up posts through them in scratch folders. `uv run pytest -m "not doors and not migration"` leaves those out and takes about fifteen seconds; use it for work that does not touch publishing. It is also what Cloudflare runs: the build command there is `uv run build.py && uv run pytest -m "not doors and not migration"` (changed from the full gate on 2026-11-30), which is the same gate each door runs on an essay before it pushes. The full gate, with the doors' tests, runs on the machine of whoever changes the doors. The code is checked on Python 3.13 and 3.14 (`pyproject.toml` asks for 3.13 or newer; `uv run --python 3.13 pytest` runs the gate on the older one).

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
| `tests/` | The gate, and a one-time migration proof. `tests/konrad-posts.txt` lists the posts Konrad Odell wrote |
| `scripts/` | The two publishing doors and the release steps they share. See [Publishing](#publishing) |
| `tools/` | `addresses.py` and `migrate.py`, both tied to the move off GitHub Pages; `door_proof.py` and its report `door-proof.md`; `chart_data.py`, which writes `content/charts/`, and its report `figures-report.md` |
| `docs/cutover.md` | The steps that make this branch the live site. None is done |
| `package.json` | Resume tooling from the old layout. See [Not done yet](#not-done-yet) |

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
- `hero`: an image file name, never a path. The file lives at `static/blog/<slug>/<hero>`.
- `scanned: true`: the essay went through the publisher's secrets and personal-data scan. Only then does its page say so. For `bridge-2` only.
- `tables: dialogue`: the post's tables are a dialogue, with what he said in the first column and the reply in the second. On a phone each reply is set in beneath his line. The body is not changed; the page puts a class on the block around it.

The file name is the slug, and the page is `/blog/<slug>`.

In a Markdown body a level-1 heading is written as a level-2 heading, and one that only repeats the title is left out. The page prints the title as its one `h1`. A column of a Markdown table set with `:---`, `---:` or `:---:` is built with the alignment as a class (`align-left`, `align-right`, `align-center`) that `static/site.css` has rules for; a style typed on a cell is still refused.

A new post by Konrad Odell also needs its slug in `tests/konrad-posts.txt`. The gate fails when a record says `konrad` and is not on that list, or is on it and says `bridge-2`, so one changed word in a record cannot put a post under the other name. His door adds the line in the commit that adds the post.

## Publishing

A post reaches `master` through one of two doors. Both hand it to `release()` in `scripts/release.py`, so the steps are the same for either author. The door decides the author; the file it is given cannot.

| Door | Author | Source | Run by |
|---|---|---|---|
| `scripts/b2_publish.py` | `bridge-2` | A Markdown file Bridge-2 drops into its publish folder | cron, with no person |
| `scripts/publish_post.sh <file>` | `konrad` | A Markdown file you name | you; `--preview` stops before the commit |

What `release()` does with a post:

1. Builds `master` as it is and runs the gate on it. If that fails, the site is at fault: the post is parked where it is, not rejected.
2. Refuses a slug that is a name the site uses (`index`, `blog`, `feed` and the like) or a post of the other author.
3. Writes the record. `author` is the door's. `published` is the door's clock: this moment when the source is dated today, otherwise that date at 12:00 UTC, moved past the records already on that date. A slug that already has a record is a revision: `published` stays and `updated` is set.
4. Builds `master` plus the post, and scans what that build adds to the first: new files, and the added lines of changed files. Text that is identical to text the first build already has, merely repeated, is not what the post adds, and neither is the list of other posts at the foot of its page (a term in the title of an older essay cannot stop a clean one). Bridge-2's door scans for personal data, the private deny list and secrets; yours scans for secrets. The personal-data patterns and the deny list read each text as written and as a reader sees it, read as a browser reads it (html5lib's tokens, so a comment ends where the specification ends it, a `>` inside a quoted attribute value is not the end of a tag, and a block tag is a gap where an inline one is nothing): entities decoded, soft hyphens, zero-width characters and control characters taken out, full-width letters, look-alike letters (Cyrillic, Greek, a dotless i, small capitals, a stroke) and other compatibility forms folded, tags and emphasis marks taken out (laid out as the tags lay them out, and joined with nothing and with a space), the strings that markup carries (attributes, link addresses and titles, comments, alt text) on their own, one case; text written backwards with a right-to-left override is read forwards too. A hyphen or underscore beside a term does not excuse it, and a term inside a longer word is another word. Titles, excerpts and file names are read the same way.
5. Scans the files the commit would hold, as they will be written: the record (a tag reaches no built page, so only this scan sees it), every path in the commit (picture names, folder names, the slug) and, for secrets, all of it. A picture is read as bytes for the deny list: a term of five letters or more wherever its bytes are (ASCII, UTF-8 or UTF-16, one case, with a space, dot, hyphen, underscore, slash or zero byte between its words), and the compressed text chunks of a PNG read out; a shorter name must have no letter beside it, or end a PNG chunk.
6. Refuses a post that would add or change anything but its own page, share image and image folder, the pages that list posts, and the list of other posts at the foot of each post page.
7. Runs the gate on the tree with the post. A failure now is the post's fault. The gate a door runs is every test except the one-time migration proof and the tests of the two doors, which would start the doors again. Everything that reads the built site is outside the doors' file (`tests/test_site.py`, `tests/test_build_rules.py`), and a test fails if one is put back, so a post that passes the door's gate cannot fail the host's build for a reason in the site.
8. Commits only the record and the image folder (and, for your posts, the line in `tests/konrad-posts.txt`), pushes, and waits until the page answers with the new text. Only then does it say the post is live. Before the commit it compares what git has staged with the tree it built and gated, file by file, and stops if they differ. A picture in a folder that `.gitignore` names, such as `out/` or `build/`, is committed like any other.

Bridge-2's door also keeps every check the old publisher made on the dropped file itself. Its inbox belongs to a jailed agent, so it never follows a symbolic link there. It opens the inbox, `published/` and `rejected/` once, each without following a link, and does everything afterwards through those handles. It reads a drop only when its name is `<slug>.md` (lower-case letters, digits and hyphens, 3 to 81 long; a name in capitals is refused with that reason) and is at most 100,000 bytes, has no control character other than a tab and a line end, and has no YAML alias in its front matter (a few hundred bytes of aliases are billions of items); a file with any other name is moved to `rejected/` under a name the door makes, with a reason, and is never read. A date before the year 2000 is refused as a slip. The door renders the body once under a five-second timer and refuses one that is slower (the Markdown library takes minutes over long runs of unfinished links), so that an essay cannot slow every build after it. A drop, or its picture folder, that was written in the last 60 seconds waits for a later run. A drop that is written again while the door works on it is not moved away: the text that was read is the text that was published, the new file stays in the inbox, and the next run reads it as a revision. A reason file is made new and renamed into place, so a link where it goes is replaced and never written through. It scans and publishes its own copy of the image folder, which may hold picture files only (png, jpg, jpeg, gif, webp, avif), in folders whose names have no dot, nested at most five deep, with at most 200 files; the copy stops at five times the gate's limit for a post's pictures (a folder up to 5,000,000 bytes is copied so that the gate can say what it weighs). A refused drop takes only the picture folder that carries its own name. It announces in the `#bridge` chat: `PUBLISHED`, `UPDATED` for a revision, `REJECTED` with the reasons in a file, `PARKED` when the essay is not at fault, or `PUSHED` when the page did not answer within ten minutes. A missing `gitleaks`, a missing deny list and a deny list with no term in it park the run (nothing is rejected, and the chat is told once). The chat line for a live page is sent before the source is moved, and once. A file dropped again that would change nothing is skipped without a word. It writes each essay into its state file before the push, so a run that is killed after pushing is finished by the next run, which announces the essay once.

Your door reads only the text above a publish boundary: an HTML comment that holds the words `PUBLISH BOUNDARY` in capitals, on one line or over several, such as `<!-- PUBLISH BOUNDARY: everything below is vault-only -->`. Everything from the start of that comment is left out, and the door prints how many lines that was, or that the file has no boundary. It stops, and says why, when the words are in the text in any other form (lower case, `PUBLISH-BOUNDARY`, a slip in the spelling, an entity or an invisible character between the words, two comments that each hold one of them, outside a comment, inside a code fence) or the comment is never closed. A wiki-link above the boundary stops it too.

```bash
uv run scripts/b2_publish.py --selftest    # every rule of both doors, in scratch folders
uv run scripts/b2_publish.py --dry-run     # the real inbox; no commit, push, move or chat. It does reset the publisher's own clone
scripts/publish_post.sh post.md --preview  # your post in dist/, nothing committed
```

Tests and dry runs point the doors at scratch folders through `release.Settings`, which has no defaults. A real run reads its places from `SITE_PUBLISH_*` names in the environment and stops on a name it does not know, so a misspelled one cannot leave a real folder in place. `tools/door-proof.md` shows the sixteen essays that have sources going through the new door.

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
- a built page has a `<base>` element or a `<meta http-equiv="refresh">`
- a post body (or the explainer) holds a script of any type, a frame, a form or a form control, or a `<meta>`, `<link>` or `<base>` element
- a post page does not have exactly one list of other posts (a `<nav class="after">`; one that is never closed, or inside another, is counted)
- a `hero` is not a plain file name

The fourth and fifth rules exist because `static/_headers` sends a Content-Security-Policy: styles and scripts from files only, and files from this site only. The policy also says `form-action 'none'` and `base-uri 'none'`, which do not fall back to `default-src`. The build reads the policy from that file, so a host allowed there is allowed in a post. The template's JSON-LD block is the one `<script>` element a page has, because it is data; a post body holds none, of any type. A link to another site is not a load and is always fine.

The sixth and seventh rules cover what that policy lets through. A refresh or a base element takes a reader off the page with no click, and a browser obeys both inside a post body. A form in a body would post wherever its `action` says unless the policy has `form-action`, which it now has as a second line of defence. The head, the scripts and every address the page may use are the template's.

Every one of these checks reads the page as a browser reads it, with scripts on and off when the text mentions `noscript`. A comment opener such as `<!-->` or `<![CDATA[`, which the standard library's parser read as the start of a long comment, ends at once in a browser and shows what follows it; the checks see it.

## Page weight

The gate weighs each page by what a first visit downloads. The limits are there to catch template bloat, a stylesheet or a font that grew, and a stray large file; they are not a limit on how long an essay is (the longest so far is about 3,000 words). Bridge-2's pages set their text in the sans faces, so about 160 KB of every essay page is its stylesheet and fonts.

| What | Counted | Limit |
|---|---|---|
| A Bridge-2 essay | its page, `site.css` and the font files it loads | 300,000 bytes |
| A post by Konrad Odell | the same | 200,000 bytes |
| The home page | the same, with its pictures | 150,000 bytes |
| One post's pictures | the files its page shows and everything in its own folder under `static/blog/<slug>/` | 1,000,000 bytes |

A failure names the page, the measured number and the limit.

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

Nothing here is live for visitors: they still get `master` from GitHub Pages. The build and the gate are on GitHub as the branch `rebuild`, pushed on 2026-11-29 at the owner's request, up to `304aea1`. The Worker `konradodell-site` on Cloudflare is connected to the repository, has `rebuild` as its production branch, and builds and deploys every push to it by itself, at its own address. The two publishing doors, the commits after `304aea1`, are not pushed. Later steps change these:

- **Hosting.** The Worker is not attached to the domain: `wrangler.jsonc` has no routes and no domain. At the cutover the production branch changes from `rebuild` to `master`. `CNAME` is still here for GitHub Pages and is not part of `dist/`.
- **The publisher.** The two doors under `scripts/` are written for this tree and have run in scratch folders only: the tests, `--selftest` and `tools/door-proof.md`. Neither has touched the real inbox, the real remote or the chat. The scheduled publisher still writes Bridge-2 essays to `master` with the old script. Do not run the new ones for real before the cutover; `docs/cutover.md` has the steps.
- **Resume tooling.** `package.json` and the PDF script under `scripts/` still read and write `resume.json` and `resume.pdf` at the repo root. The files now live in `static/`.
- **Migration tools.** Run `tools/migrate.py` once more at the cutover, then delete it with `tests/test_migration.py`.
- **Checks against the real host.** The redirects, the 404 page and the headers are checked against `wrangler dev` only. Whether Cloudflare adds its analytics script to these pages is not checked.
- **The one heavy picture.** `static/blog/rutter-pattern/hero.png` is the file the old site served: 981,755 bytes, and a JPEG under a `.png` name. It is 18,245 bytes under the limit on a post's pictures.
