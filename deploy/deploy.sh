#!/usr/bin/env bash
set -euo pipefail

# Everything lives in main() so bash parses the whole file before running it.
# The git pull below can replace this script mid-run.
main() {
    local repo_dir state_dir state_file head deployed
    repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/caelum"
    state_file="$state_dir/deployed"

    cd "$repo_dir"
    git pull --ff-only --quiet

    head="$(git rev-parse HEAD)"
    deployed="$(cat "$state_file" 2>/dev/null || true)"

    if [[ "$head" == "$deployed" ]]; then
        return 0
    fi

    echo "Deploying $head (previously ${deployed:-none})"
    docker compose up -d --build --remove-orphans

    mkdir -p "$state_dir"
    echo "$head" > "$state_file"
    echo "Deployed $head"
}

main "$@"
