#!/usr/bin/env bash
set -euo pipefail

site="${1:-http://127.0.0.1:8080}"
failures=0

expect() {
    local name="$1" pattern="$2" headers="$3"
    if grep -Eiq "$pattern" <<< "$headers"; then
        echo "PASS: $name"
    else
        echo "FAIL: $name"
        failures=$((failures + 1))
    fi
}

headers_of() {
    curl --silent --head --max-time 10 "$site$1"
}

page="$(headers_of /)"
expect "home page loads" '^HTTP/1.1 200' "$page"
expect "home page has a content security policy" '^content-security-policy: .*frame-ancestors' "$page"
expect "nginx hides its version" $'^server: nginx\r?$' "$page"
expect "unknown pages are not found" '^HTTP/1.1 404' "$(headers_of /missing)"
expect "site stays up without the API" '^HTTP/1.1 50[24]' "$(headers_of /api/alerts)"

main_script="$(curl --silent "$site/" | grep -oE '/assets/[^"]+\.js' | head -n 1)"
worker="$(curl --silent "$site$main_script" | grep -oE '/assets/maplibre-gl-worker-[A-Za-z0-9_-]+\.mjs' | head -n 1)"
for script in "$main_script" "$worker"; do
    expect "$script is served as JavaScript" '^content-type: application/javascript' "$(headers_of "$script")"
    expect "$script keeps its security headers" '^x-content-type-options: nosniff' "$(headers_of "$script")"
done

exit "$((failures > 0))"
