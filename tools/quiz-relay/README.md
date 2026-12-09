# Quiz ISTQB : identification, corrigé par e-mail, liste Brevo, page privée

Maquette uniquement (komorebideuxiemedunom.github.io/qleap-preview). Séparé du relais de formulaires du site en ligne (Q-LEAP/q-leap-website, tools/forms/relay) : autre Worker, autre base.

## Ce que voit la personne
- Avant la première question : prénom, nom, poste, e-mail, une case obligatoire (enregistrement des résultats, 2 ans) et une case facultative (offres de formation).
- Ces informations et ses scores restent dans son navigateur (localStorage, clé `qleap-quiz`) : à la visite suivante, le formulaire s'affiche déjà rempli, avec ses résultats précédents, sans attendre le serveur. Un lien « Les effacer de cet appareil » les supprime.
- À la fin : son score, puis un e-mail de corrigé (ses erreurs d'abord, avec sa réponse, la bonne réponse et l'explication, puis ses bonnes réponses).

## Ce que reçoit Q-Leap
- Aucun e-mail à l'équipe (choix de Lucas, 09/12) : les résultats se lisent dans la base, via la page privée. `RECIPIENT` ne sert plus que d'adresse de réponse du corrigé.
- Le contact dans la liste Brevo « Quiz ISTQB – maquette », avec QUIZ_POSTE, QUIZ_SCORE, QUIZ_DATE, QUIZ_LANGUE et QUIZ_OFFRES (vrai seulement si la case est cochée : ne cibler que QUIZ_OFFRES = oui dans les campagnes).
- La page privée `<worker>/admin` (identifiant `q-leap`, mot de passe donné par deploy.sh) : participants triés par e-mail, nom et poste affichés, chaque tentative avec sa note et le détail des erreurs, filtre, export CSV (`/admin.csv`).

## Fichiers
- `worker.js` : le service (POST /result, GET /admin, /admin.csv, /health, purge quotidienne à 2 ans). La note est recalculée à partir des réponses et du fichier du quiz publié sur le site, jamais reprise de la page.
- `schema.sql` : la table D1. `wrangler.toml` : réglages (compte Q-Leap épinglé).
- `test.mjs` : `node tools/quiz-relay/test.mjs` (D1 remplacé par SQLite, Brevo simulé, sans compte).
- Côté page : `docs/assets/js/quiz.js` (constante `ENDPOINT`, vide tant que le service n'est pas déployé : le quiz fonctionne alors sans rien envoyer).

## En ligne (09/12/2026)
- Service : https://qleap-quiz-preview.qleapdigital.workers.dev (compte Cloudflare qleapdigital), base D1 `qleap-quiz-preview`.
- Page privée : https://qleap-quiz-preview.qleapdigital.workers.dev/admin, identifiant `q-leap`, mot de passe dans le Trousseau macOS (`qleap-quiz-admin`).
- Clé Brevo : `qleap-quiz` (accès restreint : e-mails transactionnels, contacts, lecture du compte ; expire le 09/12/2027 ou après 90 jours sans usage).
- Le compte Brevo n'accepte les appels API que depuis des adresses autorisées : les serveurs Cloudflare passent, un Mac non. C'est donc le Worker qui crée la liste et les attributs (ensureBrevo, mémorisé dans la table settings) ; setup-brevo.sh ne sert que depuis une adresse autorisée.

## Redéployer
`npx wrangler login` (compte Q-Leap), puis `tools/quiz-relay/deploy.sh` : applique schema.sql, déploie, pose les secrets manquants, écrit l'adresse dans quiz.js.

## Limites et points ouverts
- Pas de vérification de l'adresse e-mail : quelqu'un peut saisir l'adresse d'un autre. Le corrigé envoyé a un contenu fixe (aucun texte libre ne passe), et au-delà de 20 quiz par jour pour une adresse plus aucun e-mail ne part. Si des abus apparaissent : Cloudflare Turnstile.
- Brevo gratuit : 300 e-mails par jour, soit 300 quiz (un corrigé chacun).
- Avant la mise en ligne sur q-leap.eu : ajouter le quiz à la politique de confidentialité (données, finalité, 2 ans, suppression sur demande à contact@q-leap.eu), et ajouter l'origine q-leap.eu à ALLOWED_ORIGINS.
