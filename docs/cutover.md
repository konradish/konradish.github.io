# Cutover notes

How this branch becomes the live site and the two publishing doors start running for real. Every step here is for a person; nothing in the repository does any of it.

The Cloudflare side is further along than the rest: the Worker `konradodell-site` already exists, is connected to this repository, and builds and deploys the branch `rebuild` by itself. What is not done is everything that touches visitors: the domain still has no route to the Worker, so the live site is `master` on GitHub Pages, and the scheduled publisher runs the old `scripts/b2_publish.py` against `master` every 15 minutes. That stays true until the steps below.

## What is ready, and how it was checked

| Part | State | Checked by |
|---|---|---|
| The build and the gate | Ready | `uv run build.py && uv run pytest`, about three minutes on this machine, on Python 3.13 and 3.14. Cloudflare runs the lighter `uv run build.py && uv run pytest -m "not doors and not migration"` since 2026-11-30 (see Cloudflare Workers Builds) |
| The Bridge-2 door, `scripts/b2_publish.py` | Ready. Never run against the real inbox, remote or chat | `uv run scripts/b2_publish.py --selftest`, `tests/test_doors.py`, `tools/door-proof.md` |
| Konrad Odell's door, `scripts/publish_post.sh` | Ready. Never run against the real remote | the same selftest and tests |
| The Worker `konradodell-site` on Cloudflare | Connected to `konradish/konradish.github.io`. Production branch `rebuild`. Preview builds off. A push to `rebuild` builds and deploys by itself, checked end to end on 2026-11-29 | the GitHub check "Workers Builds: konradodell-site" on `304aea1`, and the dashboard |
| The build on Cloudflare's image | Passed at `304aea1`, from a shallow clone, with Python 3.14.8 and uv 0.13.4 and no gitleaks. The tests of the two doors, which came later, have not run there yet; they were run in a shallow clone with no gitleaks on the `PATH`, on Python 3.13 and 3.14 | the same check run |
| The domain on Cloudflare | No routes and no domain: `wrangler.jsonc` has none, and nothing in the dashboard routes `konradodell.com` to the Worker | nothing |

### How the branch `rebuild` got to GitHub

The main session pushed `rebuild` to GitHub at the owner's request on 2026-11-29. The reason was Cloudflare: Workers Builds builds a branch of a GitHub repository, so connecting the Worker and trying a build needed one. It holds the build and the gate up to `de820fc`, and three commits added from a scratch clone for the first Cloudflare builds (two empty ones that start a build, and `304aea1`, "Migration proof: skip cleanly in a clone that lacks the old commit"). No commit of the publishing doors is on GitHub yet. A review of the doors noted that a `rebuild` branch had appeared on the remote while it was working; that was this push, made on purpose.

This local branch contains those three commits (it was rebased onto `origin/rebuild`), so a push of it to `rebuild` is a fast-forward. The commit hashes that earlier reviews of the doors quote are the old ones, from before that rebase.

## The order

Each step names its section below. The steps run in this order, and several of them are only safe in it.

1. Stop the old publisher: comment out its crontab line. A file Bridge-2 drops meanwhile waits in the inbox; the drop format has not changed, so the new publisher takes it after the cutover.
2. Bring in any essay published since the migration: [Migration](#migration-for-essays-published-since-the-tag). Then delete the migration tools.
3. Push this branch to `rebuild`: `git fetch origin && git push origin rebuild`. Cloudflare builds and deploys it by itself. Check the deploy as [Cloudflare](#cloudflare-workers-builds) describes, on the Worker's own address. This is the first run of the two doors' tests on Cloudflare's image, and the first install there of `html5lib`, which `uv.lock` now holds.
4. Set GitHub Pages' source to a branch that keeps serving the old site. In the repository's Settings > Pages, Source: Deploy from a branch, and pick that branch (make it first, from the old `master` as it stands, which no publisher is writing to since step 1: `git fetch origin && git push origin origin/master:refs/heads/pages-old`; the old tree has the `CNAME` file Pages needs for the domain, and the root folder is the one to serve). **Do this before step 5 and before step 6.** Left on `master`, Pages would build the new tree with Jekyll after the push to `master`, which has no `index.html` and no `.nojekyll`, and visitors would see what that makes between the push and the routes ([Routes](#routes-and-the-two-demo-paths) says what to watch for in the domain setting).
5. Change the Worker's production branch from `rebuild` to `master` in the dashboard (Settings > Builds).
6. Make `master`'s history an ancestor of this branch and push this branch to `master` ([Migration](#migration-for-essays-published-since-the-tag) has the command). Confirm that GitHub shows a "Workers Builds: konradodell-site" check on the pushed commit.
7. Attach the routes: [Routes](#routes-and-the-two-demo-paths).
8. Change Bridge-2's instructions: [Bridge-2's instructions](#bridge-2s-instructions). **Before step 9**: the instructions list what the new publisher refuses, and the first drops it reads should have been written to them.
9. Put the new line in the crontab: [The crontab line](#the-crontab-line). Run `--selftest` and one dry run by hand first.
10. Fix the places outside this repository that still tell a person to run `publish.py`: [Documents outside the repository](#documents-outside-the-repository).

Step 5 comes before step 6, not after. While `rebuild` is the production branch, a push to `master` starts no build (preview builds are off), so an essay pushed then is never deployed and the door answers `PUSHED, not live yet` on every run.

After step 6 the old crontab line must never be switched back on. The old script needs `publish.py`, which `master` no longer has; it would reject every drop with a `render:` reason and tell Bridge-2 to fix a file that has nothing wrong with it.

## The crontab line

Today, line 40 of the crontab (the home folder is written out in full there; `$HOME` stands for it here):

```
*/15 * * * * { cd $HOME/src/konradish.github.io-master && uv run scripts/b2_publish.py; } >> "$LOG/b2-publish.log" 2>&1
```

New:

```
*/15 * * * * { cd $HOME/src/konradish.github.io-publish && { git fetch -q origin master && git reset -q --hard origin/master; uv run --locked scripts/b2_publish.py; }; } >> "$LOG/b2-publish.log" 2>&1
```

- It runs from the publisher's own clone, `konradish.github.io-publish`. That clone exists today and nothing else works in it. The line resets it to `origin/master` on every run, whether a drop is waiting or not, and the script does the same before it publishes, so no person or session may keep work there.
- The fetch and reset come first, so the code that runs is the code on `master`. The script checks this too, against the right thing: it compares `master`'s copy of `build.py`, `scripts/release.py` and `scripts/b2_publish.py` with the bytes it loaded when it started, not with the files in the clone, which it has just reset to `master` and which therefore always agree. If they differ (the fetch in the line failed and the script's own fetch got a newer `master`), it parks the drop and says so.
- The semicolon before `uv run` is on purpose. If the fetch fails, the script still runs, finds that it cannot reach the remote, parks any drop and says so once in the chat. With `&&` there, a network failure would be silent.
- `--locked` makes `uv` stop if `uv.lock` does not match `pyproject.toml`, instead of resolving new versions unattended.
- `uv` picks CPython 3.14 on this host; `pyproject.toml` asks for 3.13 or newer. The code and the doors' tests are checked on 3.13.3 and 3.14.6. The build image's own default is 3.14.8.
- The first run makes `.venv/` in that clone from `uv.lock`. `.venv/`, `dist/` and `__pycache__/` are git-ignored, and the reset leaves them.
- The cron `PATH` already has `~/.local/bin`, where `uv` and `gitleaks` are. No Node is needed.
- The script keeps two small files beside the deny list: `~/.config/site-publish/.lock` as before, and `~/.config/site-publish/state.json`, which remembers that a parked message was sent and which essays are pushed and not yet announced. An essay is written there before its push, and again when its chat line is sent (`announced`), so that a run that fails to move the source afterwards does not say the line twice. A run that is killed after pushing, or a host that restarts, is finished by the next run: it finds the essay on `master`, waits for the page and announces it once. If the source file has been taken out of the inbox by hand in the meantime, the entry stays in the state file and nobody is told; delete the entry by hand.
- A run that is killed leaves its scratch folders, `drop-...` and `release-...`, in the system's temp folder. The first holds a copy of the dropped file. Nothing reads them again, and the publisher does not clear them.
- The inbox, the folder above it and its `published/` and `rejected/` folders must be real folders. If one of them is a symbolic link the publisher reads, moves and writes nothing, and says so once in the chat.
- A drop is read only when its name is `<slug>.md`, the slug being lower-case letters, digits and hyphens, 3 to 81 long (a name ending in `.MD` is refused with that reason too, not left unseen). Any other name is moved to `rejected/` under a name the publisher makes (words from the old name and a hash) with a reason file, and is never read. A drop is read up to 100,000 bytes; a longer one is refused. A drop, or the picture folder that goes with it, written in the last 60 seconds waits for a later run (a `WAIT` line in the log), because it may be half written.
- A drop that is written again while the publisher is working on it is not moved into `published/` or `rejected/`: what is in the inbox then was never read. The log says `LEFT`, and the next run reads the file as a revision.
- A missing `gitleaks` on the cron `PATH`, a missing deny list and a deny list with no term in it (only comments) each park the run: nothing is rejected, the drops wait, and the chat is told once. Before this a missing `gitleaks` rejected every drop.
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

The repository is already connected. There is nothing to connect, no repository to pick and no Worker to create. What the Worker has now, read by the main session from the dashboard on 2026-11-29 and from the GitHub check on `304aea1`:

| Setting | Now | At the cutover |
|---|---|---|
| Worker name | `konradodell-site`. It must equal `name` in `wrangler.jsonc` or the build fails | the same |
| Repository | `konradish/konradish.github.io` | the same |
| Production branch | `rebuild` | change to `master`, in the dashboard, Settings > Builds |
| Preview builds | off | stay off |
| Root directory | `/` | the same |
| Build command | `uv run build.py && uv run pytest -m "not doors and not migration"`. It was `uv run build.py && uv run pytest` until 2026-11-30, changed in the dashboard (Settings > Builds > Build command) | the same |
| Deploy command | `npx wrangler deploy` | the same |
| Build variable | none | optionally `SKIP_DEPENDENCY_INSTALL` = `1` |

What a push does:

- A push to `rebuild` starts a build and deploys it by itself. **Observed**, end to end, on 2026-11-29.
- A push to any other branch builds nothing, because preview builds are off. **Inferred**, not observed: from the saved Builds page, which says preview builds run for branches that are not the production branch, and from preview builds being off.
- A push to `master` builds nothing either while `master` is not the production branch. **Inferred**, from the same two facts. This is why the order above changes the setting first. After the change a push to `master` should be a production build and deploy, and a push to `rebuild` should build nothing; step 6 says to confirm that on GitHub before anything depends on it.

The two remaining steps for a person, at the cutover:

1. Change the production branch from `rebuild` to `master` (Worker `konradodell-site`, Settings > Builds). Changing it back to `rebuild` is the rollback for this step.
2. Optionally, add the build variable `SKIP_DEPENDENCY_INSTALL` = `1` (Settings > Build > Build variables and secrets). The log of the builds shows Cloudflare running `npm clean-install` for the resume tooling at the repository root before the build command: `package.json` and `package-lock.json` there pull in puppeteer and three themes, 150 packages. The build of the site needs none of them. The saved copy of Cloudflare's build-image page (saved 2026-11-29 in the redesign work folder, `research/cfdocs/workers_ci-cd_builds_build-image.md`; the live page is `developers.cloudflare.com/workers/ci-cd/builds/build-image/`, section "Skip dependency install") names this variable, the values `1` or `true`, and says it disables the automatic dependency install and lets a custom install command run instead. It is not required: the builds pass with the install. It saves that install on every build, and so on every essay, inside the ten minutes the publisher waits. The live page was fetched on 2026-11-29 and is byte for byte the saved page (as Markdown): it says `SKIP_DEPENDENCY_INSTALL` takes `1` or `true`, and that the build image's Python is 3.14.8 (`PYTHON_VERSION` or `.python-version`) and uv 0.13.4. The variable has not been tried on this Worker; if the first build after setting it fails, take the variable off. The other way to the same end is to take the two files off `master`.

The image's default Python, 3.14.8, can be overridden with the build variable `PYTHON_VERSION` or a `.python-version` file (`.gitignore` names that file today, so a file would need to be committed with `git add -f`). Nothing needs it now. It is the lever if a later default breaks the build.

The README names `wrangler@4.169.1` for the local preview; the version Cloudflare's build picks is not pinned by anything in this repository.

### Checking a deploy

1. GitHub: the pushed commit shows a check named `Workers Builds: konradodell-site` with the result of the build and the gate. `gh api repos/konradish/konradish.github.io/commits/<sha>/check-runs --jq '.check_runs[] | {name, conclusion}'`. After step 4 a push to `master` must show this check; if it does not, the production branch is not `master` yet.
2. The dashboard: Workers & Pages, `konradodell-site`, the Deployments tab, "View build history". Each build's log is kept for 90 days. A failed build is not reported anywhere else.
3. The Worker's own address, the one the Worker's page in the dashboard shows (a `workers.dev` address; if the page shows none, the Worker has it switched off). Until the routes exist it is the only address that serves the new site. There is no script in the repository that checks the 95 addresses of `tests/addresses.txt` against a host over the network: the gate checks them against `dist/` with Cloudflare's published rules written out in `tests/conftest.py`. On the Worker's address, check at least these by hand:

```bash
H=https://<the Worker's address>
curl -sI $H/ | head -1                                   # 200
curl -sI $H/blog/the-kill-count.html | grep -i -e '^HTTP' -e '^location'   # 307, /blog/the-kill-count
curl -sI $H/blog/the-kill-count | head -1                # 200
curl -s -o /dev/null -w '%{http_code}\n' $H/no-such-page # 404, and the body is the site's own page
curl -sI $H/ | grep -i -e content-security-policy -e strict-transport -e x-content-type -e referrer-policy
```

The Worker's address is public. Preview builds are off, so no other address is made for a branch. The saved Builds page says preview builds run for branches that are not the production branch; turning them on is not part of any step here.

### What was and was not checked

Known from the saved pages and from the build log:

- The build image has `git`; it is in the page's list of pre-installed packages. The door tests in the gate make scratch repositories with it. They need no network and no gitleaks: the tests that run the real gitleaks are skipped where it is not installed, and the one test that puts it back on the `PATH` checks the rest of its run only where it is. Cloudflare's image has none, and since 2026-11-30 Cloudflare does not run the doors' tests at all (the lighter build command); the real scan is checked by `uv run scripts/b2_publish.py --selftest` on this machine.
- The image runs this build: `304aea1` passed on it. The build runs in a shallow clone, with Python 3.14.8 and uv 0.13.4. The migration proof skips itself in a clone without the old commit (that is what `304aea1` changed); in a full clone, `uv run pytest -m migration` runs it.
- The built site was byte-identical under Python 3.13.3 and 3.14.6 on this machine.

Not checked:

- The tests of the two doors on Cloudflare's image. They came after `304aea1`; step 3 is where they run there first. They need `git` and nothing else outside the repository.
- How long a build takes. The GitHub check on `304aea1` records the same start and end time, so it says nothing; read the duration from the dashboard's build history at step 3. The publisher waits ten minutes for a pushed essay to answer, then says "pushed, not live yet" and looks again on its next run. The gate takes about two minutes here (it grew from one when the doors' rules were added). **Observed on 2026-11-30**, with the full gate: the same commit (`87706dc`) took 6 minutes 2 seconds on `rebuild` and 19 minutes 28 seconds on `master`, against Cloudflare's 20-minute limit, and an earlier build failed after 4 minutes 35 seconds on a test. The cause of the spread was not found; the doors' tests, which make scratch repositories and run `git` many times, are the slowest part and the likeliest to vary on a shared builder. A build that hits the limit would leave a pushed essay undeployed, so the command was changed to the lighter gate on 2026-11-30 (with the owner's yes). It loses nothing for an essay: each door runs that same gate on the tree with the post before it pushes. What it does not run on Cloudflare is the tests of the doors' own code; those run on this machine, in the full gate and in `--selftest`, before a change to a door is pushed. The build time with the lighter command is recorded in the campaign log once seen. If Cloudflare's builder takes more than about eight minutes, every essay is announced `PUSHED` first and `PUBLISHED` fifteen minutes later; `LIVE_WAIT` in `scripts/release.py` is the number to raise then, and `SKIP_DEPENDENCY_INSTALL` the way to shorten the build.
- Whether Cloudflare adds its analytics script to pages a Worker serves. Ask with `Accept: text/html`; a plain `curl` does not get the script even where it is added.
- The redirects, the 404 page and the headers on Cloudflare itself. They were checked against `wrangler dev` only; the curl lines above are how to check them.

## Migration for essays published since the tag

The records were made from commit `1cc2dc4`, the head of `master` when the branch was cut. If the old publisher has published since:

```bash
git fetch origin
uv run tools/migrate.py --ref origin/master     # rewrites the records and tools/migration-report.md
# then change REF in tests/test_migration.py to that commit, by hand
uv run pytest -m migration
```

An essay with a level-1 heading in its body or an inline style needs a new line in the proof's list of exceptions; the proof fails until it has one, on purpose. Then make `master`'s history an ancestor of this branch without taking its tree, so that pushing this branch to `master` is a fast-forward:

```bash
git merge -s ours origin/master
git push origin rebuild:master     # only after the production branch is master: see the order
```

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
- Adding `routes` to `wrangler.jsonc` needs one line of `tests/test_site.py` changed in the same commit: `test_wrangler_config_serves_dist_with_cloudflares_default_html_handling` expects no routes today. The commit that adds them is a push to the production branch, so it builds and deploys by itself.
- The two routes with no Worker live only in the dashboard. Nothing in the repository or the gate can see them.

Not checked:

- Whether a Worker with static files and no script can be attached by a route. Cloudflare documents static assets on a route with a script present. If it cannot, the Worker needs a script of a few lines that hands every request to the assets. The plan was to try this on a spare subdomain first; that has not been done.
- What GitHub Pages does with this branch's tree. Its source today is `master`, built by Jekyll, and the tree has no `.nojekyll` file. After the push to `master` it would try to publish the repository's own files (the README, `content/`, `docs/`) at the origin, and it has no `index.html` at the root. Until the route is on, the push to `master` would change what GitHub Pages serves at the domain. That is why step 4 of the order sets the Pages source to a branch that keeps the old site, before the push. With that branch, removing the first route brings the old site back at once, which is the rollback for the hosting change. Whether GitHub keeps the custom domain when the source branch changes should be watched when it is done; the old tree has a `CNAME` file at its root. This has not been tried.

After the routes are on:

```bash
curl -sI https://konradodell.com/ | grep -i -e '^HTTP' -e content-security-policy     # 200, with the policy from static/_headers
curl -sI https://konradodell.com/magic-window/ | grep -i -e '^HTTP' -e '^server' -e x-github-request-id   # 200, from GitHub
curl -sI https://konradodell.com/data_experiments/ | grep -i -e '^HTTP' -e x-github-request-id
curl -sI https://www.konradodell.com/blog | grep -i -e '^HTTP' -e '^location'           # 301 to the bare domain
```

## Rolling back

Once the production branch is `master`, `master` is the one source of what is live: Cloudflare builds and deploys every push to it, and the publisher builds from it on every drop.

- A bad change, or an essay that should not be up: `git revert <commit>` on `master`, then push. Cloudflare deploys the reverted tree through the same path as any other push.
- Do not use a Worker rollback in the dashboard alone. It leaves the bad commit on `master`, and the next push, which may be Bridge-2's next essay, deploys it again.
- After reverting an essay, tell Bridge-2. If it drops the same file again, the door sees a new slug and publishes it.
- The publisher misbehaving: comment out its crontab line. Drops wait in the inbox untouched.
- The hosting change: remove the `konradodell.com/*` route. Requests then reach GitHub Pages again, which serves whatever branch its source is set to.
- The production branch change: set it back to `rebuild`. Then a push to `master` builds nothing, so stop the publisher first.

## Bridge-2's instructions

`CLAUDE.md` in the home folder of Bridge-2's container (`~/bridge-container/home/CLAUDE.md` on the host), section "Publishing an essay to konradodell.com", lines 126 to 143. The drop format itself does not change, and a file written to today's instructions is accepted. These lines describe things that will no longer be true:

| Line | Says today | Should say |
|---|---|---|
| 130 | the slug "becomes the URL `/blog/<slug>.html`" | "becomes the URL `/blog/<slug>`". Add to the sentence about images: "picture files only (png, jpg, jpeg, gif, webp, avif), in folders whose names have no dot" |
| 140 | "`author` defaults to Bridge-2." | "The publisher sets the author to Bridge-2 and stamps the publication time itself. An `author` line in the file is ignored." |
| 141 | "Within ~15 minutes the publisher posts one line ...: PUBLISHED with the URL, or REJECTED with a count." | "The publisher runs every 15 minutes and posts one line to `#bridge` as `site-publisher`: PUBLISHED with the URL once the page is live (allow about 25 minutes), UPDATED when the slug was already yours and the page changed, REJECTED with a count, PARKED when the site or git is at fault and your file is waiting, or PUSHED when it is pushed and not live yet. Dropping an unchanged file again posts nothing. After PARKED or PUSHED, leave the file where it is." Keep the sentence about the reason file. |
| 142 | the list of what gets rejected | Add: "a file name that is not `<slug>.md` in lower-case letters, digits and hyphens (it is moved aside under another name and not read); a drop over 100,000 bytes; a slug that is one of Konrad's posts or a name the site uses (index, blog, feed and the like); a date later than today on the publisher's clock; a symbolic link; an inline `style` attribute, a script block of any kind (JSON-LD too), a form or form control, a frame, or a `meta`, `link` or `base` element; a picture or other file loaded from another site; a hero that is a path and not a file name; a title, excerpt or tag with a control character in it; a name, address or number from the deny list or the personal-data patterns, however it is written (with an entity, a soft hyphen, a zero-width space, emphasis, a tag, a comment or a link in the middle, or a hyphen beside it), in the text, the front matter, an image name, an image folder name or the metadata of a picture; a control character anywhere in the file (a NUL byte, a backspace; tabs and line ends are fine); a YAML alias (`*name`) in the front matter; a date before the year 2000; an image folder nested more than 5 levels, with more than 200 files or more than 5,000,000 bytes (a post's pictures may weigh 1,000,000 in all); an essay that takes more than 5 seconds to turn into a page (long runs of unfinished links like `[x](` or tags). A file written in the last minute waits for the next run." |

The date rule is the old one, unchanged: "today" is the day on the host's clock. The host is hours behind UTC, so in its evening the UTC date is already the next day, and an essay dated by a UTC clock then is rejected as dated in the future. This has happened: an essay dated 2026-09-26 was refused at 19:15 local time on 2026-09-25 as "in the future". Line 142 needs one more sentence: "Date the essay by the day on Konrad's clock; in the first hours of a UTC day that is still the day before."

The poem wrapper is not in that file: no Markdown file under the container's home mentions it. The instruction was in this repository's old `CLAUDE.md`, for essays published by hand. If Bridge-2 should be told how to set a poem, the line is: "For a poem, put the lines between `<div class="poem">` and `</div>`; line breaks are kept." The old wrapper with the inline style is still accepted: the door turns it into that class and says so in its log line.

## Documents outside the repository

Two places, outside this repository, still tell a person or an agent to run `uv run publish.py` or describe the old publisher. After the cutover `master` has no `publish.py`:

- `~/ObsidianNotes/Projects/Blog/README.md`: the quick reference near the top (lines 9 to 13) and the publish step (lines 60 to 61, and line 75). They should say `scripts/publish_post.sh <file>` from the site checkout, with `--preview` first.
- `~/.claude/skills/infrastructure/REFERENCE.md`: the section "konradodell.com: Cloudflare owns TLS; Bridge-2 publisher" from line 1471. It says the publisher runs from the `-master` worktree and that Pages builds from `master`; both stop being true.

One note in the blog folder carries a publish boundary: `the-shrinking-outside.md`, whose comment starts on line 56 and ends on line 58. The door reads it (it leaves out 9 lines) and the note itself does not need to change.

## Decisions that are yours

- **The reason names the deny-list term.** A refused essay's reason file says which term it matched (`markdown: deny-term -> 'the term'`), and Bridge-2 can read `rejected/`. An agent that wanted to learn the list could do it one term at a time, by dropping essays. This is the old publisher's behaviour and is unchanged. The default stays: the reason says what to change, and the agent is the one that wrote the text. To close it, make the reason in `release.pii_scan` say `deny-term` and give the file and line only; the agent then cannot tell which word to take out. Your call, not the code's.
- **Terms that are inside longer words are not names.** The deny list matches whole words, with a hyphen or an underscore not making a new word. `zebrafish2`, `zebrafishes` and `MyZebrafish` are other words, as `Plantednamesake` is. A match anywhere in a word would stop ordinary text for any short name on the list.
- **A name with punctuation is also read without it.** A term listed as `St. Louis`, `Mary-Ann` or `O'Brien` is found as `St Louis`, `Mary Ann`, `O Brien` and `OBrien` too, and a curly apostrophe is the same as a straight one. A line of the deny list that starts with `#` is a comment, so a term cannot start with one.
- **Short names in pictures.** A name of five letters or more in a picture's bytes is found wherever it sits. A name of three or four letters, which two terms on the list are, is found only with no letter beside it, or at the end of a PNG chunk; the chance of one turning up in the pixels of a picture is too high to match it anywhere.
- **The personal-data patterns** are the old publisher's and still stop ordinary text (`threading.local`, `[[ -f ]]`, `10.2.3.4`). They also miss a ten-digit phone number with no separators, `~/ObsidianNotes`, `/Users/...`, a street address in lower case, a ZIP and a GPS coordinate. Adding or loosening a pattern is a change of what a privacy gate stops, so none was made.

## What stays manual

- Everything in the dashboard: the production branch change, the optional build variable, the two routes with no Worker, and reading a failed build. A failed Cloudflare build is not reported anywhere by this repository. The publisher notices only that its essay is "pushed, not live yet".
- The GitHub Pages source branch, and removing the old worktree and its crontab line.
- The edit to Bridge-2's instructions above, and the two documents outside the repository.
- Reading an essay before it is public. The door scans and builds; no person reads. A line in `#bridge` when a file is first seen, before it is published, was asked for and is not built.
- The deny list. It is still one file outside every repository, edited by hand.
- A parked drop. The message goes to `#bridge` once per cause; the fix is a commit to `master`, and the next run takes the drop.
- Konrad Odell's own posts: `scripts/publish_post.sh <file> --preview`, look, then run it again without `--preview`. It needs a checkout at `origin/master` with nothing uncommitted. A note of his that has a publish boundary is cut at the comment that holds the words `PUBLISH BOUNDARY`; the door says how many lines it left out, or that there is no boundary, and refuses a file where the words are in any other form.
- The resume tooling in `package.json`, which still expects its files at the repository root.
