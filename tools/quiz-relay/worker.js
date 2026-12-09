// ISTQB practice-quiz relay (Cloudflare Worker + D1 + Brevo) for the qleap-preview mock-up.
//
// POST /result   text/plain body holding JSON (no CORS preflight, so the page never waits):
//                { firstName, lastName, job, email, marketing, lang, quiz, answers }.
//                The score is computed here from the answers and the quiz file published on the
//                site (QUIZ_DATA_URL), never taken from the page. The result is stored in D1
//                (table results, schema.sql); then, in the background:
//                  - the person gets a recap e-mail: every question, their answer, the correct
//                    answer and the explanation, mistakes first;
//                  - the team gets one e-mail (first name, last name, job, e-mail, score);
//                  - the person is added or updated in the Brevo list « Quiz ISTQB – maquette ».
//                Answers {"ok": true, "score": n, "total": n} or {"ok": false, "error": "…"}.
// GET  /admin    Private results page (HTTP Basic auth, user "q-leap", password ADMIN_PASSWORD):
//                participants sorted by e-mail, with name, job, every attempt and its mistakes.
//                /admin.csv: the same as a CSV file. Without ADMIN_PASSWORD set, both are closed.
// GET  /health   {"ok": true} when the database answers, Brevo accepts the key and a list is set.
// Cron (daily)   deletes results older than RETENTION_DAYS (2 years, as stated on the quiz page).
//
// No account: the person's own history lives in their browser (localStorage, assets/js/quiz.js),
// and nothing about a participant can be read back through POST. Only /admin shows results.
//
// Settings (wrangler.toml [vars] and secrets): BREVO_API_KEY and ADMIN_PASSWORD (secrets),
// RECIPIENT, SENDER_EMAIL, SENDER_NAME, ALLOWED_ORIGINS (comma-separated; localhost is always
// allowed), BREVO_LIST_ID (optional: the list is otherwise found or created, see ensureBrevo), QUIZ_DATA_URL, TRAINING_URL_FR, TRAINING_URL_EN.

const RETENTION_DAYS = 730;
const MAX_PER_EMAIL_PER_DAY = 20; // beyond, still stored but no e-mail and no Brevo update
const QUIZZES = { 'istqb-foundation': 'quiz' }; // quiz id → data file name (quiz.json, quiz.fr.json)
const LIMITS = { firstName: 80, lastName: 80, job: 120, email: 254 };
const FOUNDATION = 'istqb-certified-tester-foundation-level';

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const origin = request.headers.get('Origin') || '';
    const cors = corsHeaders(origin, env);
    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
    if (request.method === 'GET' && url.pathname === '/health') return health(env, cors);
    if (request.method === 'GET' && (url.pathname === '/admin' || url.pathname === '/admin.csv')) return admin(request, env, url.pathname.endsWith('.csv'));
    if (request.method !== 'POST' || url.pathname !== '/result') return json({ ok: false, error: 'not found' }, 404, cors);
    if (!allowed(origin, env)) return json({ ok: false, error: 'origin not allowed' }, 403, cors);

    let data;
    try {
      const text = await request.text();
      if (text.length > 8000) throw new Error('too large');
      data = JSON.parse(text);
    } catch {
      return json({ ok: false, error: 'invalid request' }, 400, cors);
    }
    const r = validate(data);
    if (r.error) return json({ ok: false, error: r.error }, 400, cors);

    let quiz;
    try {
      quiz = await loadQuiz(env, r.quiz, r.lang);
    } catch (e) {
      console.error('quiz data', String(e));
      return json({ ok: false, error: 'quiz unavailable' }, 503, cors);
    }
    const total = quiz.questions.length;
    if (r.answers.length !== total || r.answers.some((a, i) => a >= quiz.questions[i].options.length)) return json({ ok: false, error: 'invalid answers' }, 400, cors);
    r.total = total;
    r.score = r.answers.reduce((n, a, i) => n + (a === quiz.questions[i].answer), 0);

    const now = new Date().toISOString();
    const recent = await env.DB.prepare('SELECT COUNT(*) AS n FROM results WHERE email = ? AND created_at > ?')
      .bind(r.email, new Date(Date.now() - 86400000).toISOString()).first();
    await env.DB.prepare(`INSERT INTO results (created_at, email, first_name, last_name, job, lang, quiz, score, total, answers, marketing)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
      .bind(now, r.email, r.firstName, r.lastName, r.job, r.lang, r.quiz, r.score, r.total, JSON.stringify(r.answers), r.marketing ? 1 : 0).run();

    if ((recent?.n || 0) < MAX_PER_EMAIL_PER_DAY) {
      const jobs = [['team mail', notify(env, r, now)], ['recap mail', recap(env, r, quiz)], ['brevo contact', upsertContact(env, r, now)]];
      const work = Promise.allSettled(jobs.map(([, p]) => p)).then((all) =>
        all.forEach((p, i) => p.status === 'rejected' && console.error(jobs[i][0], String(p.reason))));
      ctx?.waitUntil ? ctx.waitUntil(work) : await work;
    }
    return json({ ok: true, score: r.score, total: r.total }, 200, cors);
  },

  async scheduled(event, env) {
    const limit = new Date(Date.now() - RETENTION_DAYS * 86400000).toISOString();
    await env.DB.prepare('DELETE FROM results WHERE created_at < ?').bind(limit).run();
  },
};

function validate(d) {
  if (!d || typeof d !== 'object') return { error: 'invalid request' };
  const r = {};
  for (const [k, max] of Object.entries(LIMITS)) {
    const v = typeof d[k] === 'string' ? d[k].replace(/[\u0000-\u001f\u007f]/g, ' ').trim() : '';
    if (!v) return { error: `missing ${k}` };
    if (v.length > max) return { error: `${k} too long` };
    r[k] = v;
  }
  r.email = r.email.toLowerCase();
  if (!/^[^\s@<>"',;]+@[^\s@<>"',;]+\.[a-z]{2,}$/i.test(r.email)) return { error: 'invalid email' };
  if (!QUIZZES[d.quiz]) return { error: 'unknown quiz' };
  r.quiz = d.quiz;
  r.lang = d.lang === 'fr' ? 'fr' : 'en';
  if (!Array.isArray(d.answers) || !d.answers.length || d.answers.length > 100 || !d.answers.every((a) => Number.isInteger(a) && a >= 0 && a <= 9))
    return { error: 'invalid answers' };
  r.answers = d.answers;
  r.marketing = d.marketing === true;
  return r;
}

// Questions, options, correct answers and explanations, from the site itself (one source of truth).
const quizCache = new Map();
async function loadQuiz(env, id, lang) {
  const url = `${env.QUIZ_DATA_URL}${QUIZZES[id]}${lang === 'fr' ? '.fr' : ''}.json`;
  const hit = quizCache.get(url);
  if (hit && hit.at > Date.now() - 600000) return hit.data;
  const res = await fetch(url, { cf: { cacheTtl: 600 } });
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  const data = await res.json();
  if (!Array.isArray(data.questions) || !data.questions.length) throw new Error('no questions');
  quizCache.set(url, { at: Date.now(), data });
  return data;
}

async function brevo(env, path, body) {
  const response = await fetch(`https://api.brevo.com/v3/${path}`, {
    method: 'POST',
    headers: { 'api-key': env.BREVO_API_KEY, 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
  const text = await response.text();
  try { return text ? JSON.parse(text) : {}; } catch { return {}; }
}

function notify(env, r, now) {
  const pct = Math.round((r.score / r.total) * 100);
  const rows = [
    ['Prénom', r.firstName], ['Nom', r.lastName], ['Poste', r.job], ['E-mail', r.email],
    ['Note', `${r.score} / ${r.total} (${pct} %)`], ['Langue', r.lang.toUpperCase()],
    ['Offres de formation', r.marketing ? 'oui' : 'non'], ['Date', now.replace('T', ' ').slice(0, 16) + ' UTC'],
  ];
  const html = `<p>Quiz ISTQB Foundation terminé sur la maquette du site.</p><table cellpadding="6" style="border-collapse:collapse;font:14px Arial,sans-serif">${
    rows.map(([k, v]) => `<tr><th align="left" style="border-bottom:1px solid #ddd">${k}</th><td style="border-bottom:1px solid #ddd">${escape(v)}</td></tr>`).join('')}</table>`;
  return brevo(env, 'smtp/email', {
    sender: { email: env.SENDER_EMAIL, name: env.SENDER_NAME || 'Quiz ISTQB' },
    to: [{ email: env.RECIPIENT }],
    replyTo: { email: r.email, name: `${r.firstName} ${r.lastName}` },
    subject: `Quiz ISTQB : ${r.firstName} ${r.lastName} · ${r.score}/${r.total}`,
    htmlContent: html,
  });
}

const RECAP = {
  fr: {
    subject: (s, t) => `Votre résultat au quiz ISTQB Foundation : ${s}/${t}`,
    hello: (n) => `Bonjour ${n},`,
    intro: (s, t) => `Merci d’avoir fait notre quiz d’entraînement ISTQB Foundation. Votre score : <strong>${s} / ${t}</strong>.`,
    low: 'La formation ISTQB Foundation vous aidera à consolider ces points avant l’examen.',
    mid: 'Une bonne base : revoyez les questions manquées avant de vous présenter à l’examen.',
    high: 'Très bon résultat : vous pouvez envisager l’examen Foundation, ou un niveau Advanced.',
    mistakes: 'Vos erreurs', correct: 'Vos bonnes réponses', yours: 'Votre réponse', right: 'Bonne réponse',
    none: 'Aucune erreur, bravo !', cta: 'Voir la formation ISTQB Foundation', q: 'Question',
    reply: 'Une question sur votre résultat ou sur nos formations ? Répondez simplement à cet e-mail.',
    note: 'Questions d’entraînement dans le style de l’examen, ce ne sont pas des questions officielles.',
    sign: 'L’équipe formation Q-Leap',
  },
  en: {
    subject: (s, t) => `Your ISTQB Foundation quiz result: ${s}/${t}`,
    hello: (n) => `Hello ${n},`,
    intro: (s, t) => `Thank you for taking our ISTQB Foundation practice quiz. Your score: <strong>${s} / ${t}</strong>.`,
    low: 'The ISTQB Foundation course will help you strengthen these points before the exam.',
    mid: 'A good base: review the questions you missed before sitting the exam.',
    high: 'Very good result: you could take the Foundation exam, or look at an Advanced level.',
    mistakes: 'Your mistakes', correct: 'Your correct answers', yours: 'Your answer', right: 'Correct answer',
    none: 'No mistakes, well done!', cta: 'See the ISTQB Foundation course', q: 'Question',
    reply: 'Any question about your result or our courses? Simply reply to this e-mail.',
    note: 'Practice questions in the style of the exam; they are not official exam questions.',
    sign: 'The Q-Leap training team',
  },
};

function recap(env, r, quiz) {
  const t = RECAP[r.lang];
  const qs = quiz.questions.map((q, i) => ({ n: i + 1, q, a: r.answers[i], ok: r.answers[i] === q.answer }));
  const wrong = qs.filter((x) => !x.ok), right = qs.filter((x) => x.ok);
  const advice = r.score < 10 ? t.low : r.score >= 12 ? t.high : t.mid;
  const course = r.lang === 'fr' ? env.TRAINING_URL_FR : env.TRAINING_URL_EN;
  const item = (x) => `<tr><td style="padding:14px 0;border-bottom:1px solid #e5e5e5;font:14px/1.5 Arial,sans-serif;color:#141414">
    <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:#777">${t.q} ${x.n}</div>
    <div style="font-weight:bold;margin:4px 0 8px">${escape(x.q.question)}</div>
    ${x.ok ? `<div style="color:#0a7a4f">✓ ${escape(x.q.options[x.q.answer])}</div>`
    : `<div style="color:#b42318">✗ ${t.yours} : ${escape(x.q.options[x.a] ?? '—')}</div><div style="color:#0a7a4f">✓ ${t.right} : ${escape(x.q.options[x.q.answer])}</div>`}
    <div style="color:#555;margin-top:6px">${escape(x.q.explanation || '')}</div></td></tr>`;
  const html = `<div style="max-width:640px;margin:0 auto;font:15px/1.6 Arial,sans-serif;color:#141414">
    <p>${escape(t.hello(r.firstName))}</p><p>${t.intro(r.score, r.total)}</p><p>${advice}</p>
    ${course ? `<p><a href="${escape(course)}" style="display:inline-block;background:#141414;color:#fff;padding:12px 20px;text-decoration:none;font-weight:bold">${t.cta}</a></p>` : ''}
    <h2 style="font-size:18px;margin:28px 0 4px">${t.mistakes} (${wrong.length})</h2>
    ${wrong.length ? `<table width="100%" cellspacing="0">${wrong.map(item).join('')}</table>` : `<p>${t.none}</p>`}
    ${right.length ? `<h2 style="font-size:18px;margin:28px 0 4px">${t.correct} (${right.length})</h2><table width="100%" cellspacing="0">${right.map(item).join('')}</table>` : ''}
    <p style="margin-top:28px">${t.reply}</p><p>${t.sign}</p><p style="font-size:12px;color:#777">${t.note}</p></div>`;
  return brevo(env, 'smtp/email', {
    sender: { email: env.SENDER_EMAIL, name: 'Q-Leap' },
    to: [{ email: r.email, name: `${r.firstName} ${r.lastName}` }],
    replyTo: { email: env.RECIPIENT },
    subject: t.subject(r.score, r.total),
    htmlContent: html,
  });
}

async function upsertContact(env, r, now) {
  const { listId, names } = await ensureBrevo(env);
  const [first, last] = names.split(',');
  const attributes = {
    [first]: r.firstName, [last]: r.lastName,
    QUIZ_POSTE: r.job, QUIZ_SCORE: r.score, QUIZ_DATE: now.slice(0, 10), QUIZ_LANGUE: r.lang,
  };
  // Agreement to training offers is only ever switched on here, never off by a later quiz
  // without the box: a person who agreed once withdraws through Brevo's unsubscribe link.
  if (r.marketing) attributes.QUIZ_OFFRES = true;
  return brevo(env, 'contacts', { email: r.email, attributes, listIds: [listId], updateEnabled: true });
}

// The list and the contact attributes are created here, from Cloudflare, the first time they are
// needed (the Brevo account only accepts API calls from authorised addresses, and Cloudflare's
// are). The result is kept in D1 (table settings). BREVO_LIST_ID in [vars], when set, wins.
const LIST_NAME = 'Quiz ISTQB – maquette';
const ATTRS = { QUIZ_POSTE: 'text', QUIZ_SCORE: 'float', QUIZ_DATE: 'date', QUIZ_LANGUE: 'text', QUIZ_OFFRES: 'boolean' };
let brevoSetup = null;
async function ensureBrevo(env) {
  if (brevoSetup) return brevoSetup;
  const row = await env.DB.prepare("SELECT value FROM settings WHERE key = 'brevo'").first();
  if (row) return (brevoSetup = JSON.parse(row.value));
  const attrs = (await brevoGet(env, 'contacts/attributes')).attributes || [];
  for (const [name, type] of Object.entries(ATTRS)) {
    if (!attrs.some((a) => a.name === name)) await brevo(env, `contacts/attributes/normal/${name}`, { type });
  }
  const names = attrs.some((a) => a.name === 'PRENOM') ? 'PRENOM,NOM' : 'FIRSTNAME,LASTNAME';
  let listId = Number(env.BREVO_LIST_ID) || 0;
  if (!listId) {
    const lists = (await brevoGet(env, 'contacts/lists?limit=50')).lists || [];
    listId = lists.find((l) => l.name === LIST_NAME)?.id;
    if (!listId) {
      const folder = ((await brevoGet(env, 'contacts/folders?limit=1')).folders || [])[0];
      if (!folder) throw new Error('no Brevo contact folder');
      listId = (await brevo(env, 'contacts/lists', { name: LIST_NAME, folderId: folder.id })).id;
    }
  }
  brevoSetup = { listId, names };
  await env.DB.prepare("INSERT OR REPLACE INTO settings (key, value) VALUES ('brevo', ?)").bind(JSON.stringify(brevoSetup)).run();
  return brevoSetup;
}
async function brevoGet(env, path) {
  const res = await fetch(`https://api.brevo.com/v3/${path}`, { headers: { 'api-key': env.BREVO_API_KEY, Accept: 'application/json' } });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}

// ---- Private results page --------------------------------------------------------------------

async function admin(request, env, csv) {
  const deny = () => new Response('Accès réservé', { status: 401, headers: { 'WWW-Authenticate': 'Basic realm="Quiz ISTQB", charset="UTF-8"', 'Cache-Control': 'no-store' } });
  if (!env.ADMIN_PASSWORD) return new Response('Page fermée : ADMIN_PASSWORD n’est pas défini.', { status: 503 });
  const auth = request.headers.get('Authorization') || '';
  let given = '';
  try { given = auth.startsWith('Basic ') ? atob(auth.slice(6)) : ''; } catch { /* bad header */ }
  if (!(await sameText(given, `q-leap:${env.ADMIN_PASSWORD}`))) return deny();

  const { results = [] } = await env.DB.prepare('SELECT * FROM results ORDER BY email, created_at DESC').all();
  const head = { 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex', 'Referrer-Policy': 'no-referrer' };
  if (csv) {
    const cols = ['created_at', 'email', 'first_name', 'last_name', 'job', 'lang', 'quiz', 'score', 'total', 'marketing', 'answers'];
    const cell = (v) => { const s = String(v ?? ''); return /[",;\n]/.test(s) || /^[=+\-@]/.test(s) ? `"${s.replace(/^([=+\-@])/, "'$1").replace(/"/g, '""')}"` : s; };
    const body = '﻿' + [cols.join(';'), ...results.map((r) => cols.map((c) => cell(r[c])).join(';'))].join('\r\n');
    return new Response(body, { headers: { ...head, 'Content-Type': 'text/csv; charset=utf-8', 'Content-Disposition': 'attachment; filename="quiz-istqb.csv"' } });
  }

  const quizzes = {};
  for (const lang of ['fr', 'en']) { try { quizzes[lang] = await loadQuiz(env, 'istqb-foundation', lang); } catch { /* shown without details */ } }
  const people = new Map();
  for (const r of results) { if (!people.has(r.email)) people.set(r.email, []); people.get(r.email).push(r); }
  const date = (iso) => iso.replace('T', ' ').slice(0, 16);
  const detail = (r) => {
    const q = quizzes[r.lang]?.questions; if (!q) return '';
    const a = JSON.parse(r.answers);
    const wrong = q.map((x, i) => ({ i, x, a: a[i] })).filter((w) => w.a !== w.x.answer);
    if (!wrong.length) return '<span class="ok">aucune erreur</span>';
    return `<details><summary>${wrong.length} erreur${wrong.length > 1 ? 's' : ''} : Q${wrong.map((w) => w.i + 1).join(', Q')}</summary><ol>${wrong.map((w) =>
      `<li value="${w.i + 1}"><b>${escape(w.x.question)}</b><br><span class="ko">✗ ${escape(w.x.options[w.a] ?? '—')}</span><br><span class="ok">✓ ${escape(w.x.options[w.x.answer])}</span></li>`).join('')}</ol></details>`;
  };
  const rows = [...people.entries()].map(([email, list]) => {
    const last = list[0], best = Math.max(...list.map((r) => r.score));
    return `<section><header><h2>${escape(last.first_name)} ${escape(last.last_name)}</h2><a href="mailto:${escape(email)}">${escape(email)}</a><span>${escape(last.job)}</span>
      <span class="tag">${list.length} tentative${list.length > 1 ? 's' : ''} · meilleur ${best}/${last.total}</span>${list.some((r) => r.marketing) ? '<span class="tag tag--b">offres : oui</span>' : ''}</header>
      <table><tr><th>Date (UTC)</th><th>Note</th><th>Langue</th><th>Erreurs</th></tr>${list.map((r) =>
        `<tr><td>${date(r.created_at)}</td><td class="score">${r.score}/${r.total}</td><td>${r.lang.toUpperCase()}</td><td>${detail(r)}</td></tr>`).join('')}</table></section>`;
  }).join('');
  const html = `<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Quiz ISTQB · résultats</title><style>
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#141414;margin:0;background:#f6f6f4}
main{max-width:1000px;margin:0 auto;padding:32px 20px}h1{margin:0 0 4px}.sub{color:#666;margin:0 0 24px}
.bar{display:flex;gap:12px;align-items:center;margin-bottom:24px}input{font:inherit;padding:8px 10px;border:1px solid #bbb;flex:1}
a.btn{background:#141414;color:#fff;padding:9px 14px;text-decoration:none}
section{background:#fff;border:1px solid #e3e3e3;margin-bottom:16px;padding:16px 20px}
header{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:baseline;margin-bottom:8px}h2{font-size:18px;margin:0}header span{color:#555}
.tag{background:#eef;color:#334!important;padding:1px 8px;font-size:13px}.tag--b{background:#e6f6ef;color:#0a5!important}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:6px 8px;border-top:1px solid #eee;vertical-align:top}th{font-size:12px;color:#777;text-transform:uppercase;letter-spacing:.05em}
.score{font-weight:700;white-space:nowrap}.ok{color:#0a7a4f}.ko{color:#b42318}summary{cursor:pointer}ol{margin:8px 0;padding-left:28px}li{margin-bottom:8px}
</style></head><body><main><h1>Quiz ISTQB Foundation · résultats</h1>
<p class="sub">${people.size} participant${people.size > 1 ? 's' : ''}, ${results.length} quiz terminé${results.length > 1 ? 's' : ''} · trié par e-mail · conservation 2 ans</p>
<div class="bar"><input type="search" placeholder="Filtrer par nom, e-mail, poste…" oninput="for(const s of document.querySelectorAll('section'))s.hidden=!s.querySelector('header').textContent.toLowerCase().includes(this.value.toLowerCase())"><a class="btn" href="admin.csv">Export CSV</a></div>
${rows || '<p>Aucun résultat pour l’instant.</p>'}</main></body></html>`;
  return new Response(html, { headers: { ...head, 'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'" } });
}

// Constant-time comparison (hash both sides, then compare the digests byte by byte).
async function sameText(a, b) {
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([a, b].map((s) => crypto.subtle.digest('SHA-256', enc.encode(s))));
  const u = new Uint8Array(x), v = new Uint8Array(y);
  let diff = 0;
  for (let i = 0; i < u.length; i++) diff |= u[i] ^ v[i];
  return diff === 0;
}

// ---- Helpers ---------------------------------------------------------------------------------

async function health(env, cors) {
  const out = { ok: false, db: false, brevo: false, quiz: false, admin: !!env.ADMIN_PASSWORD };
  try { await env.DB.prepare('SELECT 1').first(); out.db = true; } catch (e) { out.dbError = String(e).slice(0, 200); }
  try {
    const res = await fetch('https://api.brevo.com/v3/account', { headers: { 'api-key': env.BREVO_API_KEY || '', Accept: 'application/json' } });
    out.brevo = res.ok;
  } catch { /* keep false */ }
  try { await loadQuiz(env, 'istqb-foundation', 'fr'); out.quiz = true; } catch { /* keep false */ }
  try { out.list = (await ensureBrevo(env)).listId; } catch (e) { out.list = false; out.listError = String(e).slice(0, 200); }
  out.ok = out.db && out.brevo && out.list && out.quiz;
  return json(out, out.ok ? 200 : 503, cors);
}

function allowed(origin, env) {
  if (/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin)) return true;
  return (env.ALLOWED_ORIGINS || '').split(',').map((s) => s.trim()).filter(Boolean).includes(origin);
}
function corsHeaders(origin, env) {
  const h = { 'Access-Control-Allow-Methods': 'POST, GET, OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type', Vary: 'Origin' };
  if (allowed(origin, env)) h['Access-Control-Allow-Origin'] = origin;
  return h;
}
function json(data, status, headers) {
  return new Response(JSON.stringify(data), { status, headers: { ...headers, 'Content-Type': 'application/json' } });
}
function escape(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
