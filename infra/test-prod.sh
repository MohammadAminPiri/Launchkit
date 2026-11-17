#!/usr/bin/env bash
# Builds the PRODUCTION images, runs them behind Caddy on https://localhost:8443 and
# checks what unit tests cannot: the real proxy, headers, logs and client IPs.
#
#   bash infra/test-prod.sh            (needs Docker, Node, and Playwright's chromium)
#
# It uses its own project name, volumes and a throwaway env file, so it touches
# neither the development stack nor a real deployment. Everything is removed at the end.
set -euo pipefail
cd "$(dirname "$0")/.."

URL=https://localhost:8443
export ENV_FILE="$(mktemp)"
cat > "$ENV_FILE" <<EOF
SECRET_KEY=$(openssl rand -hex 32)
APP_URL=$URL
POSTGRES_PASSWORD=$(openssl rand -hex 16)
SMTP_HOST=mailpit
SMTP_PORT=1025
EMAIL_FROM=LaunchKit <no-reply@localhost>
AUTH_RATE_LIMIT=1000/minute
PRO_PRICE_DISPLAY=€9 / month
EOF

dc() { docker compose -p launchkit-prodtest --env-file "$ENV_FILE" -f infra/compose.prod.yaml -f infra/compose.test.yaml "$@"; }
cleanup() { docker rm -f lk-client-a lk-client-b >/dev/null 2>&1 || true; dc down -v --remove-orphans >/dev/null 2>&1 || true; rm -f "$ENV_FILE"; }
trap cleanup EXIT

step() { printf '\n== %s\n' "$1"; }
fail() { echo "FAIL: $1" >&2; exit 1; }
wait_for_api() {
  for _ in $(seq 60); do curl -skf "$URL/api/health" >/dev/null && return; sleep 2; done
  dc logs --tail 40; fail "stack did not come up"
}

step "build and start the production stack"
dc up -d --build
wait_for_api

step "security headers"
web_headers=$(curl -skI "$URL/login")
api_headers=$(curl -skI "$URL/api/health")
for header in "strict-transport-security: max-age=31536000" "x-content-type-options: nosniff" \
  "x-frame-options: DENY" "referrer-policy: strict-origin-when-cross-origin" \
  "content-security-policy: default-src 'self'"; do
  grep -qi "$header" <<<"$web_headers" || fail "web response lacks: $header"
done
grep -qi "content-security-policy: default-src 'none'" <<<"$api_headers" || fail "API response lacks its CSP"
grep -qi "^server:" <<<"$web_headers" && fail "Server header is exposed"
[ "$(curl -sk -o /dev/null -w '%{http_code}' "$URL/api/docs")" = 404 ] || fail "API docs are reachable in production"
head -c 2000000 /dev/zero > "$ENV_FILE.big"
big=$(curl -sk -o /dev/null -w '%{http_code}' -X POST "$URL/api/stripe/webhook" --data-binary "@$ENV_FILE.big")
rm -f "$ENV_FILE.big"
[ "$big" = 413 ] || fail "a 2 MB request body was not refused (got $big)"
echo ok

step "browser tests against the production build (also fails on any CSP violation)"
(cd apps/web && BASE_URL=$URL MAILPIT_URL=http://localhost:8026 npx playwright test)

step "no query strings or credentials in any log"
curl -sk -o /dev/null -X POST "$URL/api/auth/login?password=CANARY-api-query" -H 'Content-Type: application/json' -d '{}'
curl -sk -o /dev/null "$URL/verify-email?token=CANARY-page-query"
curl -sk -o /dev/null "$URL/login" -H 'Referer: https://elsewhere.example/?q=CANARY-referer' -H 'Cookie: access_token=CANARY-cookie'
sleep 2
dc logs --no-color caddy api web > "$ENV_FILE.logs" 2>&1
grep -q '"uri":"/verify-email"' "$ENV_FILE.logs" || fail "expected Caddy access log lines were not found"
if grep -n "CANARY" "$ENV_FILE.logs"; then rm -f "$ENV_FILE.logs"; fail "a secret marker reached the logs"; fi
rm -f "$ENV_FILE.logs"
echo ok

step "rate limit is per client IP, and the client cannot choose its IP"
sed -i.bak 's|^AUTH_RATE_LIMIT=.*|AUTH_RATE_LIMIT=10/minute|' "$ENV_FILE" && rm -f "$ENV_FILE.bak"
dc up -d api
wait_for_api
# Two long-lived containers = two clients with different IP addresses.
for client in lk-client-a lk-client-b; do
  docker run -d --name "$client" --network launchkit-prodtest_edge --entrypoint sleep curlimages/curl:8.23.0 300 >/dev/null
done
login() { # login <client> [extra curl args] -> HTTP status
  local client=$1; shift
  docker exec "$client" curl -sk -o /dev/null -w '%{http_code}' --connect-to localhost:8443:caddy:8443 \
    -X POST "$URL/api/auth/login" -H 'Content-Type: application/json' \
    -d '{"email":"nobody@example.com","password":"wrong password"}' "$@"
}
codes=""; for _ in $(seq 11); do codes+="$(login lk-client-a) "; done
echo "client A, 11 attempts: $codes"
[ "$codes" = "401 401 401 401 401 401 401 401 401 401 429 " ] || fail "expected ten 401 then 429"
spoofed=$(login lk-client-a -H 'X-Forwarded-For: 203.0.113.9')
echo "client A again, pretending to be another IP: $spoofed"
[ "$spoofed" = 429 ] || fail "a forged X-Forwarded-For escaped the rate limit"
other=$(login lk-client-b)
echo "client B, first attempt: $other"
[ "$other" = 401 ] || fail "client B was limited by client A's attempts"

step "idle connections between Caddy and the API survive (keep-alive rule)"
for gap in 5 5 31; do
  sleep "$gap"
  code=$(curl -sk -o /dev/null -w '%{http_code}' -X POST "$URL/api/auth/logout")
  [ "$code" = 204 ] || fail "POST after ${gap}s idle returned $code"
done
echo ok

printf '\nAll production stack checks passed.\n'
