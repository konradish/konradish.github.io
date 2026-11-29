#!/usr/bin/env bash
# Publish one of my own posts: build, gate, commit, push, and wait until it is live.
#
#   scripts/publish_post.sh path/to/post.md             # publish
#   scripts/publish_post.sh path/to/post.md --preview   # stop before the commit, with dist/ built
#   scripts/publish_post.sh path/to/post.md --dry-run   # build and check only, touches nothing
#   scripts/publish_post.sh path/to/post.md --discard   # take a preview's files out again
#
# The work is in scripts/publish_post.py; read its first lines for the rules.
set -euo pipefail

post="$(realpath "${1:?usage: scripts/publish_post.sh path/to/post.md [--preview|--dry-run|--discard]}")"
shift
cd "$(dirname "$0")/.."
exec uv run -q scripts/publish_post.py "$post" "$@"
