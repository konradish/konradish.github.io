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

The gate takes about a minute. Most of that is the tests of the two publishing doors, which run made-up posts through them in scratch folders. `uv run pytest -m "not doors and not migration"` leaves those out and takes a few seconds; use it for work that does not touch publishing.

## Where things live

| Path | What it is |
|---|---|
| `content/posts/<slug>.md` | One record for each post: front matter, then the body |
| `content/home.yaml` | The words on the home page, and the name, role and links used on every page |
| `content/bridge-2.md` | The Bridge-2 explainer at `/bridge-2` |
| `templates/` | Jinja2 templates: one frame, the home page, the writing index, a post in two treatments, the explainer, the 404 page, the feed, the site map |
| `static/` | Copied into `dist/` whole: the stylesheet, fonts, favicons, the resume files, the one post image, and `_headers` |
| `build.py` | The build |
| `wrangler.jsonc` | Cloudflare config: serve `dist/` as static files |
| `tests/` | The gate, and a one-time migration proof. `tests/konrad-posts.txt` lists the posts Konrad Odell wrote |
| `scripts/` | The two publishing doors and the release steps they share. See [Publishing](#publishing) |
| `tools/` | `addresses.py` and `migrate.py`, both tied to the move off GitHub Pages; `door_proof.py` and its report `door-proof.md` |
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
- `hero`: an image file name. The file lives at `static/blog/<slug>/<hero>`.
- `scanned: true`: the essay went through the publisher's secrets and personal-data scan. Only then does its page say so. For `bridge-2` only.
- `tables: dialogue`: the post's tables are a dialogue, with what he said in the first column and the reply in the second. On a phone each reply is set in beneath his line. The body is not changed; the page puts a class on the block around it.

The file name is the slug, and the page is `/blog/<slug>`.

In a Markdown body a level-1 heading is written as a level-2 heading, and one that only repeats the title is left out. The page prints the title as its one `h1`.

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
4. Builds `master` plus the post, and scans what that build adds to the first: new files whole, and the added lines of changed files. Bridge-2's door scans for personal data, the private deny list and secrets; yours scans for secrets.
5. Refuses a post that would add or change anything but its own page, share image and image folder, the pages that list posts, and the list of other posts at the foot of each post page.
6. Runs the gate on the tree with the post. A failure now is the post's fault.
7. Commits only the record and the image folder (and, for your posts, the line in `tests/konrad-posts.txt`), pushes, and waits until the page answers with the new text. Only then does it say the post is live. Before the commit it compares what git has staged with the tree it built and gated, file by file, and stops if they differ. A picture in a folder that `.gitignore` names, such as `out/` or `build/`, is committed like any other.

Bridge-2's door also keeps every check the old publisher made on the dropped file itself. Its inbox belongs to a jailed agent, so it never follows a symbolic link there, and it scans and publishes its own copy of the image folder, which may hold picture files only (png, jpg, jpeg, gif, webp, avif). It announces in the `#bridge` chat: `PUBLISHED`, `UPDATED` for a revision, `REJECTED` with the reasons in a file, `PARKED` when the essay is not at fault, or `PUSHED` when the page did not answer within ten minutes. A file dropped again that would change nothing is skipped without a word. It writes each essay into its state file before the push, so a run that is killed after pushing is finished by the next run, which announces the essay once.

Your door reads only the text above a publish boundary: a line that is nothing but an HTML comment with the words `PUBLISH BOUNDARY`. It prints how many lines it left out. A wiki-link above the boundary stops it.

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

## What stops the build

The build names the file and stops when:

- a record has a missing or unknown field
- `author` is anything but `konrad` or `bridge-2`
- two records have the same slug
- a built page has an inline `style` attribute, a `<style>` element, an inline script or an inline event handler
- a built page loads a picture, script, stylesheet, frame or media file from a host the policy does not name
- a built page has a `<base>` element or a `<meta http-equiv="refresh">`

The fourth and fifth rules exist because `static/_headers` sends a Content-Security-Policy: styles and scripts from files only, and files from this site only. The build reads the policy from that file, so a host allowed there is allowed in a post. A JSON-LD block is the one `<script>` element allowed, because it is data. A link to another site is not a load and is always fine.

The last rule covers what that policy lets through. Either element takes a reader off the page with no click, and a browser obeys both inside a post body.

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

Nothing here is live: visitors still get `master` from GitHub Pages. The build and the gate are on GitHub as the branch `rebuild`, pushed on 2026-11-29 for a first build on Cloudflare. The two publishing doors, the commits after `de820fc`, are not pushed. Later steps change these:

- **Hosting.** The site is not on Cloudflare. `wrangler.jsonc` has no routes and no domain. `CNAME` is still here for GitHub Pages and is not part of `dist/`.
- **The publisher.** The two doors under `scripts/` are written for this tree and have run in scratch folders only: the tests, `--selftest` and `tools/door-proof.md`. Neither has touched the real inbox, the real remote or the chat. The scheduled publisher still writes Bridge-2 essays to `master` with the old script. Do not run the new ones for real before the cutover; `docs/cutover.md` has the steps.
- **Resume tooling.** `package.json` and the PDF script under `scripts/` still read and write `resume.json` and `resume.pdf` at the repo root. The files now live in `static/`.
- **Migration tools.** Run `tools/migrate.py` once more at the cutover, then delete it with `tests/test_migration.py`.
- **Checks against the real host.** The redirects, the 404 page and the headers are checked against `wrangler dev` only. Whether Cloudflare adds its analytics script to these pages is not checked.
- **The one heavy picture.** `static/blog/rutter-pattern/hero.png` is the file the old site served: 981,755 bytes, and a JPEG under a `.png` name. The gate names that post as the one page over 200 KB.
