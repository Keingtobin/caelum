#!/usr/bin/env bash
set -euo pipefail

deploy_script="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/deploy.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

export HOME="$work/home"
unset XDG_CONFIG_HOME XDG_STATE_HOME
export GIT_CONFIG_NOSYSTEM=1
signers="$HOME/.config/caelum/allowed_signers"
docker_log="$work/docker.log"
failures=0

create_fake_docker() {
    mkdir -p "$work/bin"
    printf '#!/usr/bin/env bash\necho "$*" >> "%s"\n' "$docker_log" > "$work/bin/docker"
    chmod +x "$work/bin/docker"
    export PATH="$work/bin:$PATH"
}

create_repos() {
    mkdir -p "$HOME"
    git config --global user.name test
    git config --global user.email test@example.com
    git config --global init.defaultBranch main
    git config --global gpg.format ssh

    ssh-keygen -q -t ed25519 -N '' -f "$work/trusted"
    ssh-keygen -q -t ed25519 -N '' -f "$work/stranger"
    mkdir -p "$(dirname "$signers")"
    echo "owner namespaces=\"git\" $(cat "$work/trusted.pub")" > "$signers"

    git init --quiet --bare "$work/origin.git"
    git clone --quiet "$work/origin.git" "$work/dev" 2>/dev/null
    mkdir "$work/dev/deploy"
    cp "$deploy_script" "$work/dev/deploy/deploy.sh"
    git -C "$work/dev" add .
    push_commit trusted
    git clone --quiet "$work/origin.git" "$work/server"
}

push_commit() {
    local key="$1"
    local sign=(--no-gpg-sign)
    [[ "$key" == none ]] || sign=("--gpg-sign=$work/$key")
    git -C "$work/dev" commit --quiet --allow-empty "${sign[@]}" -m "signed by $key"
    git -C "$work/dev" push --quiet origin main
}

run_deploy() {
    : > "$docker_log"
    bash "$work/server/deploy/deploy.sh" > "$work/output" 2>&1
}

server_head() {
    git -C "$work/server" rev-parse HEAD
}

report() {
    local result="$1" name="$2"
    echo "$result: $name"
    if [[ "$result" == FAIL ]]; then
        failures=$((failures + 1))
        sed 's/^/    /' "$work/output"
    fi
}

expect_deployed() {
    local name="$1"
    if run_deploy && [[ -s "$docker_log" ]] &&
        [[ "$(server_head)" == "$(git -C "$work/dev" rev-parse HEAD)" ]]; then
        report PASS "$name"
    else
        report FAIL "$name"
    fi
}

expect_refused() {
    local name="$1" before
    before="$(server_head)"
    if ! run_deploy && [[ ! -s "$docker_log" ]] &&
        [[ "$(server_head)" == "$before" ]] &&
        grep -q 'Refusing to deploy' "$work/output"; then
        report PASS "$name"
    else
        report FAIL "$name"
    fi
}

expect_nothing_to_do() {
    local name="$1"
    if run_deploy && [[ ! -s "$docker_log" ]]; then
        report PASS "$name"
    else
        report FAIL "$name"
    fi
}

create_fake_docker
create_repos

expect_deployed "first deploy of a trusted commit"
expect_nothing_to_do "same commit is not deployed twice"

push_commit none
expect_refused "unsigned commit"

push_commit stranger
expect_refused "commit signed by an unknown key"

push_commit trusted
expect_deployed "trusted commit on top of refused ones"

push_commit trusted
mv "$signers" "$signers.bak"
expect_refused "allowed_signers file is missing"
mv "$signers.bak" "$signers"
expect_deployed "deploys again once allowed_signers is back"

if [[ "$failures" -gt 0 ]]; then
    echo "$failures failed"
    exit 1
fi
echo "All passed"
