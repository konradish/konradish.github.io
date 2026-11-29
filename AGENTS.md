# Repository guidelines

A static site built by one Python file. README.md describes it in full.

## Build, test, preview

```bash
uv run build.py              # content/ + templates/ + static/  ->  dist/
uv run pytest                # the gate; a failure means do not release
npx wrangler@4.169.1 dev     # preview dist/ at http://localhost:8787
```

## Where content lives

`content/posts/<slug>.md` holds one record per post. `content/home.yaml` holds the home page words. `content/bridge-2.md` is the Bridge-2 explainer. `content/charts/` holds the numbers behind the home page charts; `tools/chart_data.py` writes it, so do not edit it by hand. Layout is in `templates/`, and `static/` is copied to `dist/` as it is.

## Rules

- The repository is public. Keep private, personal and employer-internal material out of it.
- Do not change the words of a post.
- `author` is exactly `konrad` or `bridge-2`.
- No inline styles or scripts, and nothing loaded from another host. Styles go in `static/site.css`.
- Never type a list of posts by hand; the build makes every list from the records.
- Commit messages are short, plain descriptions of the change.

## Not done yet

Nothing on this branch is pushed or deployed; the live site is still `master` on GitHub Pages. The hosting cutover, the publisher scripts under `scripts/` (they still target the old layout and must not be run from this branch), the scheduled publisher and the resume tooling all change in later steps. README.md has the list.
