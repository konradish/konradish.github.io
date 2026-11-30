# CLAUDE.md

Guidance for Claude Code in this repository. README.md has the full description; this file is the short version plus the rules.

## Commands

```bash
uv run build.py              # build dist/ from content/, templates/ and static/
uv run pytest                # the gate: builds, then checks dist/
uv run pytest -m "not doors and not migration"   # the gate without the tests of the publishing doors: seconds, not two minutes
uv run pytest -m migration   # one-time proof that the records equal the last commit GitHub Pages served
uv run scripts/b2_publish.py --selftest   # every rule of the two publishing doors, in scratch folders
npx wrangler@4.169.1 dev     # preview dist/ at http://localhost:8787 as Cloudflare serves it
```

Python goes through uv only. Add a dependency in `pyproject.toml`, then run `uv lock`.

## Where content lives

- `content/posts/<slug>.md`: one record per post. Front matter, then the body as HTML or Markdown.
- `content/home.yaml`: the home page words, and the name, role and links every page uses.
- `content/bridge-2.md`: the Bridge-2 explainer.
- `content/charts/<name>.yaml`: the numbers behind the charts under a Work entry on the home page. `tools/chart_data.py` writes it from the benchmark repository at a pinned commit.
- `templates/`: the layout. `static/`: files copied to `dist/` as they are, including `site.css` and `_headers`.

## Rules

- This repository is public. Keep private, personal and employer-internal material out of files, commit messages and branch names.
- Do not change the words of a post. Bridge-2's essays are its own words; do not edit them for tone.
- `author` is exactly `konrad` or `bridge-2`. It decides the page's typeface, band, title suffix and feed author. Never infer it from tags.
- No inline `style`, no `<style>`, no inline script, no `<base>`, no `<meta http-equiv="refresh">`, and no picture, script or stylesheet from another host. The build stops on them, because the header policy in `static/_headers` blocks them. Put styles in `static/site.css` and files in `static/`.
- HTML is read with `build.read_html` (html5lib, the specification's tokenizer), in every check of a page, a body or a text for the deny list. Never with `html.parser`, and never with a regex over tags: they end a comment and a tag where a browser does not. A text that mentions `noscript` is read with scripts on and off.
- A post body holds no script of any type (only the template writes the JSON-LD), no form or form control, no frame, and no `meta`, `link` or `base`. The build stops on them. A `hero` is a file name, never a path.
- Every test about the built site lives in `tests/test_site.py` or `tests/test_build_rules.py`, never in `tests/test_doors.py`: a door's gate leaves the doors' file out, and the host's build runs all of it. A test checks this.
- Code must be correct on Python 3.13 and 3.14. A door never builds a path from a file name a drop chose.
- A new post by Konrad Odell needs its slug in `tests/konrad-posts.txt`. His door, `scripts/publish_post.sh`, adds it. Do not add a slug there to make the gate pass; the list is the second check on who wrote a post.
- A post reaches `master` through a door: `scripts/b2_publish.py` for Bridge-2, `scripts/publish_post.sh` for Konrad Odell. The door sets `author`, `published` and `updated`. Do not type them into a record by hand.
- Never point a door at a real folder to try something. Tests, `--selftest` and `tools/door_proof.py` build a `release.Settings` from scratch paths; it has no defaults. Never call `Settings.real()` or `Folders.real()` from a test.
- The private deny list is outside the repository. Never print it, copy it or commit it. Tests use a made-up one.
- Lists of posts are made from the records. Do not type one into a template or a page.
- A page is `dist/x.html`, never `dist/x/index.html`. Internal links are root-absolute with no extension: `/`, `/blog`, `/blog/<slug>`, `/bridge-2`.
- Every colour is a token at the top of `site.css`. The gate checks text contrast in both themes.
- Never type a number into a chart. Change the recipe in `tools/chart_data.py` and run it; the build stops on a value with no source and on a chart file changed by hand. The numbers table in `content/home.yaml` is his text, and the gate holds each cell to the run recorded in `content/charts/`.
- Until the cutover, `content/posts/` and `content/bridge-2.md` are the output of `tools/migrate.py`. Change a rule there instead of editing a record.
- Run `uv run pytest` before every commit. A failure means the tree must not be released.

## Not done yet

Nothing on this branch is live for visitors. The live site is still `master` on GitHub Pages. The build and the gate are on GitHub as the branch `rebuild` (up to `304aea1`), and the Worker `konradodell-site` on Cloudflare builds and deploys every push to it, at its own address. The publishing doors, the commits after `304aea1`, are not pushed.

- Hosting cutover to Cloudflare: the production branch changes from `rebuild` to `master`, and `wrangler.jsonc` has no routes and no domain.
- The two doors under `scripts/` are written for this tree and proven in scratch folders only. Do not run them for real before the cutover: the scheduled publisher still runs the old script against `master`. `docs/cutover.md` has the steps.
- The resume tooling in `package.json` still expects `resume.json` and `resume.pdf` at the repo root; they are in `static/` now.
- `tools/migrate.py` and `tests/test_migration.py` go away after one last run at the cutover.
