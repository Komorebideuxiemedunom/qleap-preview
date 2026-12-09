#!/bin/bash
# Deploys the quiz relay on Q-Leap's Cloudflare account (npx wrangler login first).
# First run: creates the D1 database and its table, asks for the Brevo key (Worker secret), creates
# the password of the private results page (Worker secret, shown once: keep it in the password
# manager), deploys, then writes the Worker's address in docs/assets/js/quiz.js (ENDPOINT).
# Later runs only redeploy. Never stores a key or password in the repository.
set -euo pipefail
cd "$(dirname "$0")"
W="npx --yes wrangler@4"

if grep -q 'TO-FILL-BY-DEPLOY-SH' wrangler.toml; then
  id=$($W d1 list --json | python3 -c "import json,sys;print(next((d['uuid'] for d in json.load(sys.stdin) if d['name']=='qleap-quiz-preview'),''))")
  [ -n "$id" ] || id=$($W d1 create qleap-quiz-preview | grep -oE '[0-9a-f]{8}-[0-9a-f-]{27}' | head -1)
  sed -i '' "s/TO-FILL-BY-DEPLOY-SH/$id/" wrangler.toml
  echo "base D1 : $id"
fi
$W d1 execute qleap-quiz-preview --remote --file schema.sql

url=$($W deploy | grep -oE 'https://[a-z0-9.-]+\.workers\.dev' | head -1)
echo "Worker : $url"

secrets=$($W secret list 2>/dev/null || echo '[]')
if ! grep -q BREVO_API_KEY <<<"$secrets"; then
  if [ -n "${BREVO_API_KEY:-}" ]; then printf '%s' "$BREVO_API_KEY" | $W secret put BREVO_API_KEY >/dev/null
  else echo "Clé API Brevo (la même que pour setup-brevo.sh) :"; $W secret put BREVO_API_KEY; fi
  echo "clé Brevo enregistrée dans le Worker"
fi
if ! grep -q ADMIN_PASSWORD <<<"$secrets"; then
  pw=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-24)
  printf '%s' "$pw" | $W secret put ADMIN_PASSWORD >/dev/null
  security add-generic-password -U -s "qleap-quiz-admin" -a "q-leap" -w "$pw" 2>/dev/null && kc=" (aussi rangé dans le Trousseau macOS : qleap-quiz-admin)" || kc=""
  echo; echo "Page privée des résultats : $url/admin"
  echo "Identifiant q-leap, mot de passe $pw$kc"; echo
fi
sed -i '' "s#const ENDPOINT = '[^']*';#const ENDPOINT = '$url/result';#" ../../docs/assets/js/quiz.js
grep -n "const ENDPOINT" ../../docs/assets/js/quiz.js
curl -s "$url/health"; echo
echo "Page privée : $url/admin"
