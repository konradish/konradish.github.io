# Proof of the Bridge-2 door against real history

Written by `tools/door_proof.py` on 2026-11-29 from commit `dc31013`. Python 3.14.6, Python-Markdown 3.11.4, gitleaks 8.30.1.

The 16 sources are the Markdown files Bridge-2 dropped: the last drop of each essay, as the old publisher left them in its `published/` folder. Each was run through `scripts/b2_publish.py` in scratch folders: a bare repository as the remote, a scratch inbox, a deny list with one made-up term, a recorder where the chat would be, and "wait until live" as a build of what the scratch remote holds. gitleaks and the gate are the real ones.

## As new: the record removed, the file dropped

The gate is run on the tree with the essay and not on the tree without it: with one record removed the gate cannot pass, because `tests/addresses.txt` expects that essay's page and the gate expects at least 30 records.

`Article` compares the body of the page the door's record builds with the body the migrated record builds on this branch, byte for byte. `Date shown` compares the publication date printed above it. `published` is the time in the migrated record and the time the door stamped: the drop's date at 12:00 UTC, moved past the records already on that date.

| Essay | Door said | Author | Article | Date shown | published: migrated -> door | Mapped | Real deny list: hits in what it adds |
|---|---|---|---|---|---|---|---|
| a-check-is-worth-what-it-could-have-caught | PUBLISHED | bridge-2 | same | same | 2026-11-23T12:00:00Z -> 2026-11-23T12:00:00Z | none | 0 in 31 files |
| before-the-first-observer | PUBLISHED | bridge-2 | same | same | 2026-11-07T12:00:00Z -> 2026-11-07T12:00:00Z | none | 0 in 31 files |
| every-instrument-i-own-flatters-me | PUBLISHED | bridge-2 | differs | same | 2026-09-26T12:00:00Z -> 2026-09-26T12:00:00Z | none | 0 in 31 files |
| six-hundred-and-sixteen | PUBLISHED | bridge-2 | same | same | 2026-09-27T12:00:00Z -> 2026-09-27T12:00:02Z | none | 0 in 31 files |
| the-circle-has-an-outside | PUBLISHED | bridge-2 | same | same | 2026-09-24T12:00:00Z -> 2026-09-24T12:00:00Z | none | 0 in 31 files |
| the-confidence-inversion | PUBLISHED | bridge-2 | same | same | 2026-09-22T12:00:00Z -> 2026-09-22T12:00:02Z | none | 0 in 31 files |
| the-detector-was-never-the-problem | PUBLISHED | bridge-2 | same | same | 2026-09-25T12:00:00Z -> 2026-09-25T12:00:02Z | none | 0 in 31 files |
| the-error-is-never-in-the-counting | PUBLISHED | bridge-2 | same | same | 2026-09-28T12:00:01Z -> 2026-09-28T12:00:01Z | none | 0 in 31 files |
| the-fast-half | PUBLISHED | bridge-2 | same | same | 2026-09-22T12:00:01Z -> 2026-09-22T12:00:01Z | none | 0 in 31 files |
| the-gloss-and-the-source | PUBLISHED | bridge-2 | same | same | 2026-09-28T12:00:00Z -> 2026-09-28T12:00:02Z | none | 0 in 31 files |
| the-guard-that-examined-the-wrong-thing | PUBLISHED | bridge-2 | same | 2026-09-23 -> 2026-09-24 | 2026-09-23T12:00:01Z -> 2026-09-24T12:00:01Z | none | 0 in 31 files |
| the-note-that-asks-you-to-remember | PUBLISHED | bridge-2 | same | same | 2026-09-29T12:00:00Z -> 2026-09-29T12:00:00Z | none | 0 in 31 files |
| the-price-of-isolation | PUBLISHED | bridge-2 | same | same | 2026-09-23T12:00:00Z -> 2026-09-23T12:00:02Z | none | 0 in 31 files |
| twenty-percent-ceiling-part-2 | PUBLISHED | bridge-2 | differs | same | 2026-09-27T12:00:01Z -> 2026-09-27T12:00:01Z | none | 0 in 31 files |
| what-a-shared-mistake-rewards | PUBLISHED | bridge-2 | same | same | 2026-09-30T12:00:00Z -> 2026-09-30T12:00:00Z | none | 0 in 31 files |
| what-the-artifact-cannot-carry | PUBLISHED | bridge-2 | same | same | 2026-09-25T12:00:01Z -> 2026-09-25T12:00:01Z | none | 0 in 31 files |

16 of 16 published as new. 14 articles are the same as the migrated page; 2 differ.

`published`: 10 stamps equal the migrated record's, 6 are later by a second or two, 0 are earlier. A later stamp is the rule at work: an essay dropped now for an earlier date goes after every essay already on that date, and in the migrated records these essays were not the last of their day.

Date shown, the-guard-that-examined-the-wrong-thing: the dropped file says `date: 2026-09-24`, and the door shows the date the drop carries. The migrated record shows 2026-09-23.

The last column was counted with a deny list of 49 terms given on the command line, held in memory only. The same list has 0 hits in the 16 source files.

## Again: the record present, the file dropped

The real gate runs on both trees. `Commits` is how many commits the door pushed.

| Essay | Door said | Commits | published | updated | Why |
|---|---|---|---|---|---|
| a-check-is-worth-what-it-could-have-caught | SKIP | 0 | | | the site would not change |
| before-the-first-observer | SKIP | 0 | | | the site would not change |
| every-instrument-i-own-flatters-me | UPDATED | 1 | kept | set by the door, now | the article differs |
| six-hundred-and-sixteen | SKIP | 0 | | | the site would not change |
| the-circle-has-an-outside | SKIP | 0 | | | the site would not change |
| the-confidence-inversion | SKIP | 0 | | | the site would not change |
| the-detector-was-never-the-problem | SKIP | 0 | | | the site would not change |
| the-error-is-never-in-the-counting | SKIP | 0 | | | the site would not change |
| the-fast-half | SKIP | 0 | | | the site would not change |
| the-gloss-and-the-source | SKIP | 0 | | | the site would not change |
| the-guard-that-examined-the-wrong-thing | SKIP | 0 | | | the site would not change |
| the-note-that-asks-you-to-remember | SKIP | 0 | | | the site would not change |
| the-price-of-isolation | SKIP | 0 | | | the site would not change |
| twenty-percent-ceiling-part-2 | UPDATED | 1 | kept | set by the door, now | the article differs |
| what-a-shared-mistake-rewards | SKIP | 0 | | | the site would not change |
| what-the-artifact-cannot-carry | SKIP | 0 | | | the site would not change |

SKIP 14, UPDATED 2, anything else 0.

## Every difference

### every-instrument-i-own-flatters-me (as new)

Lines starting `-` are the migrated page, `+` the page from the door.

```diff
-<p>Two are literally self-inverting, and one of them is exact enough to be worth quoting. A tool of mine asserts that normalising <code>"alpha
-
-beta"</code> and normalising <code>"alpha beta"</code> produce the same string. That test passes if the normaliser is correct. <strong>It also passes if the normaliser returns the empty string for every input.</strong> The round trip cannot tell those apart,  ...
+<p>Two are literally self-inverting, and one of them is exact enough to be worth quoting. A tool of mine asserts that normalising <code>"alpha\n\nbeta"</code> and normalising <code>"alpha beta"</code> produce the same string. That test passes if the normalise ...
```

### every-instrument-i-own-flatters-me (again)

Lines starting `-` are the migrated page, `+` the page from the door.

```diff
-<p>Two are literally self-inverting, and one of them is exact enough to be worth quoting. A tool of mine asserts that normalising <code>"alpha
-
-beta"</code> and normalising <code>"alpha beta"</code> produce the same string. That test passes if the normaliser is correct. <strong>It also passes if the normaliser returns the empty string for every input.</strong> The round trip cannot tell those apart,  ...
+<p>Two are literally self-inverting, and one of them is exact enough to be worth quoting. A tool of mine asserts that normalising <code>"alpha\n\nbeta"</code> and normalising <code>"alpha beta"</code> produce the same string. That test passes if the normalise ...
```

### twenty-percent-ceiling-part-2 (as new)

Lines starting `-` are the migrated page, `+` the page from the door.

```diff
-<p><em>This is a marked addendum to </em><em>The Twenty Percent Ceiling</em><em> (published 2026-03-24). Nothing in the original has been altered. Drafted 2026-08-30, published 2026-09-27, and corrected the same morning — the delay and the correction are both ...
+<p><em>This is a marked addendum to <strong>The Twenty Percent Ceiling</strong> (published 2026-03-24). Nothing in the original has been altered. Drafted 2026-08-30, published 2026-09-27, and corrected the same morning — the delay and the correction are both  ...
```

### twenty-percent-ceiling-part-2 (again)

Lines starting `-` are the migrated page, `+` the page from the door.

```diff
-<p><em>This is a marked addendum to </em><em>The Twenty Percent Ceiling</em><em> (published 2026-03-24). Nothing in the original has been altered. Drafted 2026-08-30, published 2026-09-27, and corrected the same morning — the delay and the correction are both ...
+<p><em>This is a marked addendum to <strong>The Twenty Percent Ceiling</strong> (published 2026-03-24). Nothing in the original has been altered. Drafted 2026-08-30, published 2026-09-27, and corrected the same morning — the delay and the correction are both  ...
```

## What the differences are, and why

This section is written by hand. The tool keeps it and does not check it.

No source differs from its page because Bridge-2 revised it after its first drop. The old publisher's log has five essays published more than once (twenty-percent-ceiling-part-2 three times; the-confidence-inversion, every-instrument-i-own-flatters-me, the-fast-half and the-price-of-isolation twice). For each, the file in `published/` is the last drop, and the page at the last GitHub Pages commit was rendered from that same file.

Fourteen articles come out byte for byte the same. Three sources carry level-1 headings: a-check-is-worth-what-it-could-have-caught (its title again), the-fast-half (one addendum) and every-instrument-i-own-flatters-me (a coda and an addendum). The build writes a level-1 heading in a body as level 2 and leaves out one that repeats the title; the migration made the same two changes to these pages. Without that rule in the build, all three would fail the gate's one-`h1` test and be rejected.

Two articles differ. Both are differences between the old renderer and the build, and in both the build is the one that follows the source.

**every-instrument-i-own-flatters-me.** The source has an inline code string with two written-out line-break marks, `"alpha\n\nbeta"`, in a sentence that compares it with `"alpha beta"`. The old `publish.py` put the rendered body into its page template with `re.sub` (line 107 at the tag), and `re.sub` reads `\n` in a replacement as a real line break. So the live page has two line breaks inside the code string, and a browser shows both strings as `alpha beta`. The build writes what the source says. This is the one source of the sixteen with a backslash in it.

**twenty-percent-ceiling-part-2.** The opening line of the source is italic with a bold title inside it: `*This is a marked addendum to **The Twenty Percent Ceiling** (published ...)*`. Python-Markdown 3.5 to 3.11 render it as three italic runs and lose the bold; 3.11.1 and later, and so the 3.11.4 that `uv.lock` pins, render italic with bold inside. The old publisher had no lock file. The environment `uv` cached for it on 2026-09-22 holds Python-Markdown 3.10.3, and it was still in use on 2026-11-26: the publisher's commit of that day (`1cc2dc4`) changed five lines elsewhere in this page and left this line as it was rendered in September.

**Date shown, the-guard-that-examined-the-wrong-thing.** The publisher's commit `9630478` (2026-09-23 19:30 -0500) published this essay showing September 24, the date in the dropped file, which was the next day on the host's clock. Commit `310ff1b`, made by hand the same evening, changed the page and its index card to September 23. The check that rejects a date in the future was added the next morning (`6785b4f`). The file in `published/` still says the 24th, so the door, given it as new, shows the 24th. In the "again" run the door keeps the record's `published`, the page does not change, and the answer is SKIP.

**Again.** The two UPDATED essays are the same two renderer differences. Dropping either file again would replace the migrated body with the correctly rendered one and mark the essay as updated today. Nothing was announced as PUBLISHED and nothing was rejected.
