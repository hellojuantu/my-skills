#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname "$0")" && pwd -P)
repo_dir=$(CDPATH= cd -- "$script_dir/../../../.." && pwd -P)
exec python3 "$repo_dir/skills.py" install t3 --legacy-codex-links "$@"
