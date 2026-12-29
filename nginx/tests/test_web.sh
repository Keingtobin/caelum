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

expect "health check is not public" "^HTTP/1.1 404" "$(headers_of /api/health)"

# Sends a quick burst, with a different path each time because nginx makes
# requests for the same uncached page wait for each other.
count_refused() {
    local address_pattern="$1" number
    for number in {1..60}; do
        printf "next\nurl = %s/api/burst-%s\nheader = \"CF-Connecting-IP: %s\"\nhead\nsilent\noutput = /dev/null\nwrite-out = \"%%{http_code}\\\\n\"\n" \
            "$site" "$number" "${address_pattern//N/$number}"
    done | curl --silent --max-time 60 --parallel --parallel-max 60 --config - | grep -c 429 || true
}

expect_refusals() {
    local name="$1" expected="$2" refused
    refused="$(count_refused "$3")"
    if [[ "$expected" == some && "$refused" -gt 0 || "$expected" == none && "$refused" -eq 0 ]]; then
        echo "PASS: $name"
    else
        echo "FAIL: $name ($refused of 60 refused)"
        return 1
    fi
}

burst_checks=()
expect_refusals "one IPv4 visitor is rate limited" some 192.0.2.1 &
burst_checks+=($!)
expect_refusals "different IPv4 visitors are limited separately" none 198.51.100.N &
burst_checks+=($!)
expect_refusals "one IPv6 /64 is limited as one visitor" some 2001:db8:1:2:3:4:5:N &
burst_checks+=($!)
expect_refusals "a shortened IPv6 /64 is limited as one visitor" some 2001:db8:3::N &
burst_checks+=($!)
expect_refusals "different IPv6 /64s are limited separately" none 2001:db8:4:N::1 &
burst_checks+=($!)

for check in "${burst_checks[@]}"; do
    wait "$check" || failures=$((failures + 1))
done

main_script="$(curl --silent "$site/" | grep -oE '/assets/[^"]+\.js' | head -n 1)"
worker="$(curl --silent "$site$main_script" | grep -oE '/assets/maplibre-gl-worker-[A-Za-z0-9_-]+\.mjs' | head -n 1)"
for script in "$main_script" "$worker"; do
    expect "$script is served as JavaScript" '^content-type: application/javascript' "$(headers_of "$script")"
    expect "$script keeps its security headers" '^x-content-type-options: nosniff' "$(headers_of "$script")"
done

exit "$((failures > 0))"
