#!/bin/bash
# One-off Brevo setup for the quiz relay: creates the contact attributes (QUIZ_POSTE, QUIZ_SCORE,
# QUIZ_DATE, QUIZ_LANGUE, QUIZ_OFFRES) and the list « Quiz ISTQB – maquette », then writes the
# list id and the account's name attributes into wrangler.toml. Run it yourself: it asks for the
# Brevo API key (or takes it from $BREVO_API_KEY), which is only kept in this shell's memory.
set -euo pipefail
cd "$(dirname "$0")"
KEY=${BREVO_API_KEY:-}
[ -n "$KEY" ] || { read -rsp "Clé API Brevo (non affichée) : " KEY; echo; }
api() { curl -sS -H "api-key: $KEY" -H 'Content-Type: application/json' -H 'Accept: application/json' "$@"; }

attrs=$(api https://api.brevo.com/v3/contacts/attributes)
for spec in QUIZ_POSTE:text QUIZ_SCORE:float QUIZ_DATE:date QUIZ_LANGUE:text QUIZ_OFFRES:boolean; do
  name=${spec%%:*}; type=${spec##*:}
  if grep -q "\"name\":\"$name\"" <<<"$attrs"; then echo "attribut $name : déjà là"
  else api -X POST "https://api.brevo.com/v3/contacts/attributes/normal/$name" -d "{\"type\":\"$type\"}" >/dev/null && echo "attribut $name : créé"; fi
done
if grep -q '"name":"PRENOM"' <<<"$attrs"; then NAMES="PRENOM,NOM"; else NAMES="FIRSTNAME,LASTNAME"; fi
echo "attributs de nom : $NAMES"

LIST="Quiz ISTQB – maquette"
id=$(api 'https://api.brevo.com/v3/contacts/lists?limit=50' | python3 -c "import json,sys;print(next((str(l['id']) for l in json.load(sys.stdin).get('lists',[]) if l['name']==sys.argv[1]),''))" "$LIST")
if [ -z "$id" ]; then
  folder=$(api 'https://api.brevo.com/v3/contacts/folders?limit=1' | python3 -c "import json,sys;print(json.load(sys.stdin)['folders'][0]['id'])")
  id=$(api -X POST https://api.brevo.com/v3/contacts/lists -d "{\"name\":\"$LIST\",\"folderId\":$folder}" | python3 -c "import json,sys;print(json.load(sys.stdin)['id'])")
  echo "liste « $LIST » créée : $id"
else echo "liste « $LIST » : déjà là ($id)"; fi

sed -i '' -e "s/^BREVO_LIST_ID = \"[0-9]*\"/BREVO_LIST_ID = \"$id\"/" -e "s/^BREVO_NAME_ATTRS = \"[A-Z,]*\"/BREVO_NAME_ATTRS = \"$NAMES\"/" wrangler.toml
grep -E '^BREVO_(LIST_ID|NAME_ATTRS)' wrangler.toml
echo "Brevo prêt. Étape suivante : tools/quiz-relay/deploy.sh"
