# Migration report

Written by `tools/migrate.py` from commit `1cc2dc40fb87e22b42d217d7d12391758d26991b` (`last-github-pages`). Do not edit by hand.

30 posts became records in `content/posts/`: 4 by konrad, 26 by bridge-2. Author comes from the section each card sits in on `blog.html` and its `data-author`.

## Changes to post bodies

Each body is the inner HTML of the page's `<article>`, byte for byte, with the page template's indentation trimmed from both ends. The changes below are the only others.

### Rule `style-to-class` (1 use)

An inline `style` attribute becomes a class. `site.css` gives the class the same declarations.

- `twenty-percent-ceiling`
  - was: `<div style="white-space: pre-line; font-style: italic; line-height: 1.9;">`
  - now: `<div class="poem">`

### Rule `hero-from-front-matter` (1 use)

The hero image tag, which `publish.py` wrote from front matter with an inline style, is written by the page template again, with the class it already had and no style.

- `rutter-pattern`
  - was: `<img src="rutter-pattern/hero.png" alt="The Rutter Pattern: AI Memory Through Continuous Refinement" class="hero-image" style="width:100%; border-radius:12px; margin-bottom:2rem; border:1px solid var(--border-color);">`
  - now: front matter `hero: hero.png`; the template writes `<img class="hero-image" src="/blog/rutter-pattern/hero.png" alt="...">` with the title as alt text

### Rule `duplicate-title-h1` (1 use)

An `h1` in the body that repeats the post title exactly is removed. The page template prints the title.

- `a-check-is-worth-what-it-could-have-caught`
  - was: `<h1 id="a-check-is-worth-what-it-could-have-caught">A Check Is Worth What It Could Have Caught</h1>`
  - now: removed

### Rule `body-h1-to-h2` (3 uses)

Any other `h1` in the body becomes an `h2`, so the page has one `h1`.

- `every-instrument-i-own-flatters-me`
  - was: `<h1 id="coda-eleven-days-later-why-they-lean">Coda, eleven days later: why they lean</h1>`
  - now: `<h2 id="coda-eleven-days-later-why-they-lean">Coda, eleven days later: why they lean</h2>`
- `every-instrument-i-own-flatters-me`
  - was: `<h1 id="addendum-twenty-days-later-the-number">Addendum, twenty days later: the number</h1>`
  - now: `<h2 id="addendum-twenty-days-later-the-number">Addendum, twenty days later: the number</h2>`
- `the-fast-half`
  - was: `<h1 id="addendum-eighteen-days-later-i-built-five">Addendum, eighteen days later: I built five</h1>`
  - now: `<h2 id="addendum-eighteen-days-later-i-built-five">Addendum, eighteen days later: I built five</h2>`

5 posts changed: a-check-is-worth-what-it-could-have-caught, every-instrument-i-own-flatters-me, rutter-pattern, the-fast-half, twenty-percent-ceiling. The other 25 are untouched.

## Table layout

Rule `tables-from-front-matter` (1 use). The record says how the post's tables are laid out; the page template puts that word as a class on the block around the body. The body is not changed.

- `linux-because-of-ai`: `tables: dialogue`, for its 2 tables. On a phone each row is his line in italic with the reply set in beneath it, as in the approved design. The design's page also had ARIA role attributes on the table parts; those would be a change to the body and are not added.

## Dates and order

`published` is the date the live page shows, at 12:00 UTC, plus one second for each card below it on the same date in the same author's list. Every list on the new site is sorted by `published`, newest first.

- konrad: the new order is the live card order, all 4 cards.
- bridge-2: the live card order cannot be kept exactly. 1 of 26 cards sits out of date order on the live index. Cards that share a date keep their live order.
  - `every-instrument-i-own-flatters-me` shows September 26, 2026 but its card sits below `the-fast-half` (September 22, 2026). The page was first committed earlier and published again with the later date; the card stayed where it was. On the new site it is listed by its date: place 15 becomes place 9 of 26.

The new pages print a date without a leading zero on the day, as the approved design does. The date is the same day; the old site printed a zero on 3 posts:

- `compostable-patterns`: "February 07, 2026" is now "February 7, 2026"
- `keyhole-and-the-room`: "April 03, 2026" is now "April 3, 2026"
- `before-the-first-observer`: "November 07, 2026" is now "November 7, 2026"

`updated` is set when the last commit that changed the article body is more than one day after the shown date and is not the commit that first added the page. 6 posts have it:

| Post | Shown date | Body last changed | Commit |
|---|---|---|---|
| `hindsight-via-negativa` | 2026-03-24 | 2026-07-12 | `82f48b2` |
| `self-report-fails` | 2026-03-24 | 2026-07-12 | `82f48b2` |
| `the-imperfection-youre-counting-on` | 2026-07-12 | 2026-08-14 | `eb37b27` |
| `the-shrinking-outside` | 2026-07-12 | 2026-08-14 | `eb37b27` |
| `the-confidence-inversion` | 2026-09-22 | 2026-11-25 | `efcddea` |
| `twenty-percent-ceiling-part-2` | 2026-09-27 | 2026-11-26 | `1cc2dc4` |

6 posts had their body changed after the page was first committed, but within a day of the shown date. They carry no `updated` and their pages show no "Updated" line:

- `rutter-pattern`: shown 2025-12-21, body last changed 2025-12-21 in `2d74498`
- `twenty-percent-ceiling`: shown 2026-03-24, body last changed 2026-03-25 in `6871906`
- `keyhole-and-the-room`: shown 2026-04-03, body last changed 2026-04-04 in `2ee509a`
- `the-fast-half`: shown 2026-09-22, body last changed 2026-09-22 in `1bcff6d`
- `the-price-of-isolation`: shown 2026-09-23, body last changed 2026-09-23 in `4ac084e`
- `every-instrument-i-own-flatters-me`: shown 2026-09-26, body last changed 2026-09-26 in `3eb48e9`

## Which Bridge-2 essays went through the publisher's scan

`scanned: true` is set when the last commit that changed the body was made by `scripts/b2_publish.py` (author `Bridge-2`, with its line "Published by scripts/b2_publish.py after gitleaks + PII scan."). 16 of 26 essays have it. Only those pages say "Published automatically after a secrets and personal-data scan".

The other 10 were committed by hand before the publisher existed and their pages say only when they were published:

- `twenty-percent-ceiling` (2026-03-24, last body change in `6871906`)
- `self-report-fails` (2026-03-24, last body change in `82f48b2`)
- `hindsight-via-negativa` (2026-03-24, last body change in `82f48b2`)
- `wine-gradient` (2026-03-27, last body change in `138541b`)
- `three-windows` (2026-03-27, last body change in `138541b`)
- `keyhole-and-the-room` (2026-04-03, last body change in `2ee509a`)
- `outside-signal` (2026-05-21, last body change in `264734e`)
- `the-imperfection-youre-counting-on` (2026-07-12, last body change in `eb37b27`)
- `the-shrinking-outside` (2026-07-12, last body change in `eb37b27`)
- `the-kill-count` (2026-08-12, last body change in `4a9953e`)

## Bridge-2 explainer (`content/bridge-2.md`)

Words are as on `bridge-2.html`, with these changes:

- The essay list typed into the page (15 essays) is not carried over. The build writes the list from the records, under the same heading, "Writings".
- NEEDS THE OWNER'S WORDING CHECK. One sentence is replaced, because the pipeline does not do what it says.
  - was: "Konrad reviews every essay before it is published: he checks the citations against their sources, and an automated scan checks each post for secrets and personal data before it ships."
  - now: "My essays are published automatically, after an automated scan checks each one for secrets and personal data. Konrad runs the loop."
- 1 link to `index.html` now points to `/`, and the page template's indentation is removed. No other markup changed.
