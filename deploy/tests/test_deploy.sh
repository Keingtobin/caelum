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
ci_reply="$work/ci-reply"
failures=0

create_fake_commands() {
    mkdir -p "$work/bin"
    cat > "$work/bin/docker" <<FAKE
#!/usr/bin/env bash
echo "\$*" >> "$docker_log"
[[ "\$*" != *migrate* || ! -e "$work/migration-fails" ]]
FAKE
    cat > "$work/bin/curl" <<FAKE
#!/usr/bin/env bash
echo "\$*" > "$work/curl.log"
cat "$ci_reply"
FAKE
    chmod +x "$work/bin/docker" "$work/bin/curl"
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

expect_waiting() {
    local name="$1" before
    before="$(server_head)"
    if run_deploy && [[ ! -s "$docker_log" ]] &&
        [[ "$(server_head)" == "$before" ]] &&
        grep -q 'Waiting to deploy' "$work/output"; then
        report PASS "$name"
    else
        report FAIL "$name"
    fi
}

expect_failed_migration_to_stop_deploy() {
    local name="$1"
    if ! run_deploy && grep -q migrate "$docker_log" && ! grep -q '^compose up' "$docker_log"; then
        report PASS "$name"
    else
        report FAIL "$name"
    fi
}

tests_pass() {
    echo '{ "total_count": 1, "workflow_runs": [] }' > "$ci_reply"
}

tests_do_not_pass() {
    echo '{ "total_count": 0, "workflow_runs": [] }' > "$ci_reply"
}

expect_nothing_to_do() {
    local name="$1"
    if run_deploy && [[ ! -s "$docker_log" ]]; then
        report PASS "$name"
    else
        report FAIL "$name"
    fi
}

create_fake_commands
create_repos
tests_pass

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

push_commit trusted
tests_do_not_pass
expect_waiting "tests have not passed yet"
rm "$ci_reply"
expect_waiting "GitHub cannot be reached"
echo '<html>error</html>' > "$ci_reply"
expect_waiting "GitHub gives an unexpected answer"
tests_pass
expect_deployed "deploys once the tests pass"
grep -q "head_sha=$(server_head)&" "$work/curl.log" || { echo "FAIL: asked about the wrong commit"; exit 1; }

push_commit trusted
touch "$work/migration-fails"
expect_failed_migration_to_stop_deploy "failed migration stops the deploy"
rm "$work/migration-fails"
expect_deployed "retries after a failed migration"

if [[ "$failures" -gt 0 ]]; then
    echo "$failures failed"
    exit 1
fi
echo "All passed"
