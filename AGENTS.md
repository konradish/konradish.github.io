# Repository guidelines

A static site built by one Python file. README.md describes it in full.

## Build, test, preview

```bash
uv run build.py              # content/ + templates/ + static/  ->  dist/
uv run pytest                # the gate; a failure means do not release
npx wrangler@4.169.1 dev     # preview dist/ at http://localhost:8787
```

## Where content lives

`content/posts/<slug>.md` holds one record per post. `content/home.yaml` holds the home page words. `content/bridge-2.md` is the Bridge-2 explainer. Layout is in `templates/`, and `static/` is copied to `dist/` as it is.

## Rules

- The repository is public. Keep private, personal and employer-internal material out of it.
- Do not change the words of a post.
- `author` is exactly `konrad` or `bridge-2`.
- No inline styles or scripts, and nothing loaded from another host. Styles go in `static/site.css`.
- Never type a list of posts by hand; the build makes every list from the records.
- Posts are published by the two doors under `scripts/`, which set the author and the times. Their tests run in scratch folders; never point one at a real folder.
- Commit messages are short, plain descriptions of the change.

## Not done yet

Nothing on this branch is live; the live site is still `master` on GitHub Pages. The build and the gate are on GitHub as the branch `rebuild`; the publishing doors are not pushed. The publishing doors under `scripts/` are written for this tree and proven in scratch folders only; they must not be run for real before the cutover. The hosting cutover, the scheduled publisher and the resume tooling all change in later steps. README.md has the list and `docs/cutover.md` the steps.
