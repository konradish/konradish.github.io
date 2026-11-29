# Cutover notes

How this branch becomes the live site and the two publishing doors start running for real. None of this is done. Every step here is for a person; nothing in the repository does any of it.

Until the cutover the live site is `master` on GitHub Pages, and the scheduled publisher runs the old `scripts/b2_publish.py` against `master` every 15 minutes.

## What is ready, and how it was checked

| Part | State | Checked by |
|---|---|---|
| The build and the gate | Ready | `uv run build.py && uv run pytest` |
| The Bridge-2 door, `scripts/b2_publish.py` | Ready. Never run against the real inbox, remote or chat | `uv run scripts/b2_publish.py --selftest`, `tests/test_doors.py`, `tools/door-proof.md` |
| Konrad Odell's door, `scripts/publish_post.sh` | Ready. Never run against the real remote | the same selftest and tests |
| Hosting on Cloudflare | No routes and no domain: `wrangler.jsonc` has none | nothing |
| The build on Cloudflare's own image | A first build was started from the `rebuild` branch on GitHub on 2026-11-29, apart from the work on the doors | its result is not recorded in this file |

## The order

Each step names its section below.

1. Stop the old publisher: comment out its crontab line. A file Bridge-2 drops meanwhile waits in the inbox; the drop format has not changed, so the new publisher takes it after the cutover.
2. Bring in any essay published since the migration: [Migration](#migration-for-essays-published-since-the-tag). Then delete the migration tools.
3. Push this branch to GitHub and connect the repository to Cloudflare Workers Builds: [Cloudflare](#cloudflare-workers-builds). The build and the gate are already there as the branch `rebuild`: pushed on 2026-11-29 at `de820fc`, the last commit before the publishing doors, with three commits added on GitHub since for a first Cloudflare build (one changes `tests/test_migration.py`). The publishing doors, the commits after `de820fc` here, are not pushed, and this local branch does not have those three: rebase onto `origin/rebuild` before pushing. Then check the branch's Preview address; that section says which address that is.
4. Decide what GitHub Pages keeps serving, then merge to `master` and attach the routes: [Routes](#routes-and-the-two-demo-paths).
5. Put the new line in the crontab: [The crontab line](#the-crontab-line). Run one dry run by hand first.
6. Change Bridge-2's instructions: [Bridge-2's instructions](#bridge-2s-instructions).

After step 4 the old crontab line must never be switched back on. The old script needs `publish.py`, which `master` no longer has; it would reject every drop with a `render:` reason and tell Bridge-2 to fix a file that has nothing wrong with it.

## The crontab line

Today, line 40 of the crontab (the home folder is written out in full there; `$HOME` stands for it here):

```
*/15 * * * * { cd $HOME/src/konradish.github.io-master && uv run scripts/b2_publish.py; } >> "$LOG/b2-publish.log" 2>&1
```

New:

```
*/15 * * * * { cd $HOME/src/konradish.github.io-publish && { git fetch -q origin master && git reset -q --hard origin/master; uv run --locked scripts/b2_publish.py; }; } >> "$LOG/b2-publish.log" 2>&1
```

- It runs from the publisher's own clone, `konradish.github.io-publish`. That clone exists today and nothing else works in it. The script resets it to `origin/master` on every drop, so no person or session may keep work there.
- The fetch and reset come first, so the code that runs is the code on `master`. The script checks this itself: if `build.py`, `scripts/release.py` or `scripts/b2_publish.py` in its own folder is not the file on `master`, it parks the drop and says so.
- The semicolon before `uv run` is on purpose. If the fetch fails, the script still runs, finds that it cannot reach the remote, parks any drop and says so once in the chat. With `&&` there, a network failure would be silent.
- `--locked` makes `uv` stop if `uv.lock` does not match `pyproject.toml`, instead of resolving new versions unattended.
- The first run makes `.venv/` in that clone from `uv.lock`. `.venv/`, `dist/` and `__pycache__/` are git-ignored, and the reset leaves them.
- The cron `PATH` already has `~/.local/bin`, where `uv` and `gitleaks` are. No Node is needed.
- The script keeps two small files beside the deny list: `~/.config/site-publish/.lock` as before, and `~/.config/site-publish/state.json`, which remembers that a parked message was sent and which essays are pushed and not yet announced. An essay is written there before its push. A run that is killed after pushing, or a host that restarts, is finished by the next run: it finds the essay on `master`, waits for the page and announces it once.
- A run that is killed leaves its scratch folders, `drop-...` and `release-...`, in the system's temp folder. The first holds a copy of the dropped file. Nothing reads them again, and the publisher does not clear them.
- The inbox, the folder above it and its `published/` and `rejected/` folders must be real folders. If one of them is a symbolic link the publisher reads, moves and writes nothing, and says so once in the chat.
- The old worktree `konradish.github.io-master` is then unused. Removing it is separate and yours.

Before the line goes in, from that clone, by hand:

```bash
cd ~/src/konradish.github.io-publish && git fetch -q origin master && git reset -q --hard origin/master
uv run --locked scripts/b2_publish.py --selftest    # every rule, in scratch folders; needs gitleaks
uv run --locked scripts/b2_publish.py --dry-run     # the real inbox and deny list; no commit, push, move or chat
```

A dry run is not a run that touches nothing. When the inbox holds a file it brings this clone to `origin/master`, making the clone on a first run, as every run does and as the old script's dry run did. It writes nothing in the inbox, the state file or the chat.

To try the whole thing somewhere harmless first, every real place can be replaced through the environment. The names are `SITE_PUBLISH_SITE_DIR`, `SITE_PUBLISH_REMOTE`, `SITE_PUBLISH_BRANCH`, `SITE_PUBLISH_SITE_URL`, `SITE_PUBLISH_INBOX`, `SITE_PUBLISH_PUBLISHED`, `SITE_PUBLISH_REJECTED`, `SITE_PUBLISH_DENY_FILE`, `SITE_PUBLISH_STATE_FILE`, `SITE_PUBLISH_LOCK` and `SITE_PUBLISH_CHAT_URL` (`file:/some/path` writes the chat lines to that file). A name that is absent leaves the real value in place, so set all of them. A name that starts with `SITE_PUBLISH_` and is not one of these stops the run before it does anything: a misspelled name cannot leave a real folder in place without a word.

## Cloudflare Workers Builds

In the Cloudflare dashboard: Workers & Pages, Create application, GitHub, pick the repository.

| Setting | Value |
|---|---|
| Worker name | `konradodell-site`. It must equal `name` in `wrangler.jsonc` or the build fails |
| Production branch | `master` |
| Build command | `uv run build.py && uv run pytest` |
| Deploy command | `npx wrangler deploy` |
| Deploy command for other branches | `npx wrangler preview`, which makes or updates a Preview of that branch and leaves production alone |
| Build variable | `SKIP_DEPENDENCY_INSTALL` = `1` |

The commands are from Cloudflare's Builds and Previews pages as saved on 2026-11-29. Production is deployed with `npx wrangler deploy`. A build of any other branch makes or updates a Preview, and the Previews page names `npx wrangler preview` for that. The address to check in step 3 is the Preview URL, `<preview-name>-konradodell-site.<subdomain>.workers.dev`, listed in the Previews section of the Worker in the dashboard. It is public unless Cloudflare Access is put in front of it.

An earlier version of this file gave `npx wrangler versions upload` for other branches. That is a different thing: it saves a version of the production Worker without promoting it and gives a Version URL, and the Builds page says Version URLs "are different from Previews".

`SKIP_DEPENDENCY_INSTALL` is needed because the repository root has `package.json` and `package-lock.json` for the resume tooling: puppeteer and three themes, 150 packages. The saved build-image page says a build installs dependencies by itself unless this variable is set. The build of the site needs none of them, and every build, so every essay Bridge-2 publishes, would install them first, inside the ten minutes the publisher waits. The other way to the same end is to take the two files off `master`.

The README names `wrangler@4.169.1` for the local preview; the version Cloudflare's build picks is not pinned by anything in this repository.

Known from the saved pages:

- The build image has `git`: it is in the page's list of pre-installed packages. The door tests in the gate make scratch repositories with it. They need no network and no gitleaks; the one test that runs the real gitleaks is skipped where it is not installed.

Not checked by the work on the doors, which deployed nothing:

- Whether the build image runs this build. The saved build-image page lists Python 3.14.8 and uv 0.13.4; `pyproject.toml` asks for Python 3.13 or newer. The built site was byte-identical under Python 3.13.3 and 3.14.6 on this machine.
- Which command the dashboard fills in for other branches, and whether the wrangler the build picks has `wrangler preview`.
- How much history Cloudflare clones. `tests/test_migration.py` reads one old commit when pytest collects it, even when its tests are deselected. In a tree without that commit, plain `uv run pytest` stops with `1 error during collection` (measured on an export of this branch). Delete the migration proof before the first Cloudflare build, as step 2 says. The branch on GitHub has a later commit, "Migration proof: skip cleanly in a clone that lacks the old commit", that this local branch does not have yet.
- How long a build takes. The publisher waits ten minutes for a pushed essay to answer, then says "pushed, not live yet" and looks again on its next run. The gate takes about a minute on this machine.
- Whether Cloudflare adds its analytics script to pages a Worker serves. Ask with `Accept: text/html`; a plain `curl` does not get the script even where it is added.
- The redirects, the 404 page and the headers on Cloudflare itself. They were checked against `wrangler dev` only.

There is no script in the repository that checks the 95 addresses of `tests/addresses.txt` against a host over the network. The gate checks them against `dist/` with Cloudflare's published rules written out in `tests/conftest.py`. On the preview address, check at least these by hand:

```bash
H=https://<the preview address>
curl -sI $H/ | head -1                                   # 200
curl -sI $H/blog/the-kill-count.html | grep -i -e '^HTTP' -e '^location'   # 307, /blog/the-kill-count
curl -sI $H/blog/the-kill-count | head -1                # 200
curl -s -o /dev/null -w '%{http_code}\n' $H/no-such-page # 404, and the body is the site's own page
curl -sI $H/ | grep -i -e content-security-policy -e strict-transport -e x-content-type -e referrer-policy
```

## Migration for essays published since the tag

The records were made from commit `1cc2dc4`, the head of `master` when the branch was cut. If the old publisher has published since:

```bash
git fetch origin
uv run tools/migrate.py --ref origin/master     # rewrites the records and tools/migration-report.md
# then change REF in tests/test_migration.py to that commit, by hand
uv run pytest -m migration
```

An essay with a level-1 heading in its body or an inline style needs a new line in the proof's list of exceptions; the proof fails until it has one, on purpose. Then make `master`'s history an ancestor of this branch without taking its tree (`git merge -s ours origin/master`), so the push in step 4 is a fast-forward.

After the last run, delete `tools/migrate.py` and `tests/test_migration.py`, as the README says. Two lines name the proof and can go with it: `--ignore=tests/test_migration.py` in `GATE` in `scripts/release.py`, and the line that expects it in `tests/test_doors.py`.

`tools/door-proof.md` compares the door with the migrated records of the sixteen essays that had sources. An essay migrated later is not in it; `uv run tools/door_proof.py --sources <folder>` writes it again.

## Routes and the two demo paths

`konradodell.com/magic-window/` and `konradodell.com/data_experiments/` are GitHub Pages sites of two other repositories. They answer under this domain only because this repository's Pages site holds the domain. GitHub Pages also answers `www.konradodell.com` and `konradish.github.io` with redirects. So GitHub Pages stays on for this repository after the cutover, with its custom domain, and the Worker is attached by route, not as a Custom Domain (a Custom Domain sends every path to the Worker).

Routes:

| Pattern | Worker | Where it is set |
|---|---|---|
| `konradodell.com/*` | `konradodell-site` | `routes` in `wrangler.jsonc`, with `"zone_name": "konradodell.com"` |
| `konradodell.com/magic-window*` | none | Cloudflare dashboard, Workers Routes |
| `konradodell.com/data_experiments*` | none | Cloudflare dashboard, Workers Routes |

- A route with no Worker takes its pattern away from the less specific route. The two patterns end in `*` with no slash before it, so `/magic-window`, `/magic-window/` and an address with a query string all go to GitHub.
- Add the two routes with no Worker first. They change nothing until the first route exists.
- The DNS records for the domain stay as they are, proxied, pointing at GitHub Pages. That is where the two demo routes go.
- Adding `routes` to `wrangler.jsonc` needs one line of `tests/test_site.py` changed in the same commit: `test_wrangler_config_serves_dist_with_cloudflares_default_html_handling` expects no routes today.
- The two routes with no Worker live only in the dashboard. Nothing in the repository or the gate can see them.

Not checked:

- Whether a Worker with static files and no script can be attached by a route. Cloudflare documents static assets on a route with a script present. If it cannot, the Worker needs a script of a few lines that hands every request to the assets. The plan was to try this on a spare subdomain first; that has not been done.
- What GitHub Pages does with this branch's tree. Its source today is `master`, built by Jekyll. After the merge it would publish the repository's own files at the origin. Visitors do not reach the origin through the first route, but it is one more copy. Setting the Pages source to a branch that holds only what GitHub has to serve avoids it. If that branch is the old site as of the freeze, removing the first route brings the old site back at once, which is the rollback for the hosting change. Whether GitHub keeps the custom domain when the source branch changes should be watched when it is done; the old tree has a `CNAME` file at its root.

After the routes are on:

```bash
curl -sI https://konradodell.com/ | grep -i -e '^HTTP' -e content-security-policy     # 200, with the policy from static/_headers
curl -sI https://konradodell.com/magic-window/ | grep -i -e '^HTTP' -e '^server' -e x-github-request-id   # 200, from GitHub
curl -sI https://konradodell.com/data_experiments/ | grep -i -e '^HTTP' -e x-github-request-id
curl -sI https://www.konradodell.com/blog | grep -i -e '^HTTP' -e '^location'           # 301 to the bare domain
```

## Rolling back

`master` is the one source of what is live: Cloudflare builds and deploys every push to it, and the publisher builds from it on every drop.

- A bad change, or an essay that should not be up: `git revert <commit>` on `master`, then push. Cloudflare deploys the reverted tree through the same path as any other push.
- Do not use a Worker rollback in the dashboard alone. It leaves the bad commit on `master`, and the next push, which may be Bridge-2's next essay, deploys it again.
- After reverting an essay, tell Bridge-2. If it drops the same file again, the door sees a new slug and publishes it.
- The publisher misbehaving: comment out its crontab line. Drops wait in the inbox untouched.
- The hosting change: remove the `konradodell.com/*` route. Requests then reach GitHub Pages again, which serves whatever branch its source is set to.

## Bridge-2's instructions

`CLAUDE.md` in the home folder of Bridge-2's container (`~/bridge-container/home/CLAUDE.md` on the host), section "Publishing an essay to konradodell.com", lines 126 to 143. The drop format itself does not change, and a file written to today's instructions is accepted. These lines describe things that will no longer be true:

| Line | Says today | Should say |
|---|---|---|
| 130 | the slug "becomes the URL `/blog/<slug>.html`" | "becomes the URL `/blog/<slug>`". Add to the sentence about images: "picture files only (png, jpg, jpeg, gif, webp, avif)" |
| 140 | "`author` defaults to Bridge-2." | "The publisher sets the author to Bridge-2 and stamps the publication time itself. An `author` line in the file is ignored." |
| 141 | "Within ~15 minutes the publisher posts one line ...: PUBLISHED with the URL, or REJECTED with a count." | "The publisher runs every 15 minutes and posts one line to `#bridge` as `site-publisher`: PUBLISHED with the URL once the page is live (allow about 25 minutes), UPDATED when the slug was already yours and the page changed, REJECTED with a count, PARKED when the site or git is at fault and your file is waiting, or PUSHED when it is pushed and not live yet. Dropping an unchanged file again posts nothing. After PARKED or PUSHED, leave the file where it is." Keep the sentence about the reason file. |
| 142 | the list of what gets rejected | Add: "a slug that is one of Konrad's posts or a name the site uses (index, blog, feed and the like); a date later than today on the publisher's clock; a symbolic link; an inline `style` attribute, a `<script>`, an event handler; a picture or other file loaded from another site." |

The date rule is the old one, unchanged: "today" is the day on the host's clock. The host is hours behind UTC, so in its evening the UTC date is already the next day, and an essay dated by a UTC clock then is rejected as dated in the future. If Bridge-2's clock is UTC, line 142 needs one more sentence: "Date the essay by the day on Konrad's clock; in the first hours of a UTC day that is still the day before." Which clock the container runs on was not checked.

The poem wrapper is not in that file: no Markdown file under the container's home mentions it. The instruction was in this repository's old `CLAUDE.md`, for essays published by hand. If Bridge-2 should be told how to set a poem, the line is: "For a poem, put the lines between `<div class="poem">` and `</div>`; line breaks are kept." The old wrapper with the inline style is still accepted: the door turns it into that class and says so in its log line.

## What stays manual

- Everything in the dashboard: connecting the repository, the two routes with no Worker, and reading a failed build. A failed Cloudflare build is not reported anywhere by this repository. The publisher notices only that its essay is "pushed, not live yet".
- The GitHub Pages source branch, and removing the old worktree and its crontab line.
- The edit to Bridge-2's instructions above.
- Reading an essay before it is public. The door scans and builds; no person reads. A line in `#bridge` when a file is first seen, before it is published, was asked for and is not built.
- The deny list. It is still one file outside every repository, edited by hand.
- A parked drop. The message goes to `#bridge` once per cause; the fix is a commit to `master`, and the next run takes the drop.
- Konrad Odell's own posts: `scripts/publish_post.sh <file> --preview`, look, then run it again without `--preview`. It needs a checkout at `origin/master` with nothing uncommitted.
- The resume tooling in `package.json`, which still expects its files at the repository root.
