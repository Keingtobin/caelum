#!/usr/bin/env bash
set -euo pipefail

# Everything lives in main() so bash parses the whole file before running it.
# The git merge below can replace this script mid-run.
main() {
    local repo_dir state_dir state_file signers_file target verification head deployed
    repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/caelum"
    state_file="$state_dir/deployed"
    signers_file="${XDG_CONFIG_HOME:-$HOME/.config}/caelum/allowed_signers"

    cd "$repo_dir"
    git fetch --quiet origin main
    target="$(git rev-parse FETCH_HEAD)"

    if ! verification="$(git -c gpg.ssh.allowedSignersFile="$signers_file" \
        -c gpg.minTrustLevel=fully verify-commit "$target" 2>&1)"; then
        echo "Refusing to deploy $target: not signed by a key in $signers_file" >&2
        echo "$verification" >&2
        return 1
    fi

    git merge --ff-only --quiet "$target"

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
