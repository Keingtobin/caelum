#!/usr/bin/env bash
set -euo pipefail

github_repo="Keingtobin/caelum"

signed_by_trusted_key() {
    local commit="$1" signers_file="$2" verification
    if ! verification="$(git -c gpg.ssh.allowedSignersFile="$signers_file" \
        -c gpg.minTrustLevel=fully verify-commit "$commit" 2>&1)"; then
        echo "Refusing to deploy $commit: not signed by a key in $signers_file" >&2
        echo "$verification" >&2
        return 1
    fi
}

passed_tests() {
    local commit="$1" runs
    local url="https://api.github.com/repos/$github_repo/actions/workflows/ci.yml/runs"
    runs="$(curl --fail --silent --show-error --max-time 20 \
        "$url?head_sha=$commit&branch=main&event=push&status=success&per_page=1")" || return 1
    grep -Eq '"total_count": *[1-9]' <<< "$runs"
}

# Everything lives in functions so bash parses the whole file before running
# it. The git merge below can replace this script mid-run.
main() {
    local repo_dir state_dir state_file signers_file target deployed
    repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/caelum"
    state_file="$state_dir/deployed"
    signers_file="${XDG_CONFIG_HOME:-$HOME/.config}/caelum/allowed_signers"

    cd "$repo_dir"
    git fetch --quiet origin main
    target="$(git rev-parse FETCH_HEAD)"
    signed_by_trusted_key "$target" "$signers_file" || return 1

    deployed="$(cat "$state_file" 2>/dev/null || true)"
    if [[ "$target" == "$deployed" ]]; then
        return 0
    fi

    if ! passed_tests "$target"; then
        echo "Waiting to deploy $target: its tests have not passed on GitHub"
        return 0
    fi

    echo "Deploying $target (previously ${deployed:-none})"
    git merge --ff-only --quiet "$target"
    docker compose build
    docker compose run --rm --build migrate
    docker compose up -d --remove-orphans --wait --wait-timeout 120

    mkdir -p "$state_dir"
    echo "$target" > "$state_file"
    echo "Deployed $target"
}

main "$@"
