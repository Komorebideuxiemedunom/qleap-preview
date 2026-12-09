// Tests the quiz relay without Cloudflare or Brevo: D1 is replaced by an in-memory SQLite
// (node:sqlite), Brevo's API is simulated and the quiz files are read from docs/assets/data.
// Usage: node tools/quiz-relay/test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import worker from './worker.js';

const here = (p) => new URL(p, import.meta.url);
const sqlite = new DatabaseSync(':memory:');
sqlite.exec(readFileSync(here('./schema.sql'), 'utf8'));
const DB = { prepare(sql) { const st = sqlite.prepare(sql); let args = [];
  const o = { bind(...a) { args = a; return o; }, async first() { return st.get(...args); }, async run() { return st.run(...args); },
    async all() { return { results: st.all(...args) }; } }; return o; } };
const DATA = 'https://site.test/assets/data/';
const env = { DB, BREVO_API_KEY: 'k', RECIPIENT: 'digital@q-leap.eu', SENDER_EMAIL: 'bot@q-leap.eu', SENDER_NAME: 'Quiz',
  ALLOWED_ORIGINS: 'https://komorebideuxiemedunom.github.io', BREVO_LIST_ID: '42', QUIZ_DATA_URL: DATA,
  TRAINING_URL_FR: 'https://site.test/trainings/f/', TRAINING_URL_EN: 'https://site.test/en/trainings/f/', ADMIN_PASSWORD: 'secret-pw' };
const SITE = 'https://komorebideuxiemedunom.github.io';
const QFR = JSON.parse(readFileSync(here('../../docs/assets/data/quiz.fr.json'), 'utf8'));
const RIGHT = QFR.questions.map((q) => q.answer);
let mails = [], contacts = [], created = [], newList = [], brevoStatus = 201;
globalThis.fetch = async (url, init = {}) => {
  if (url.startsWith(DATA)) return new Response(readFileSync(here('../../docs/assets/data/' + url.slice(DATA.length))));
  assert.equal(init.headers['api-key'], 'k');
  if (url.endsWith('/smtp/email')) { mails.push(JSON.parse(init.body)); return new Response('{}', { status: brevoStatus }); }
  if (url.endsWith('/contacts')) { contacts.push(JSON.parse(init.body)); return new Response('{}', { status: brevoStatus }); }
  if (url.endsWith('/account')) return new Response('{}', { status: 200 });
  if (url.endsWith('/contacts/attributes')) return Response.json({ attributes: [{ name: 'PRENOM' }, { name: 'NOM' }, { name: 'QUIZ_SCORE' }] });
  if (url.includes('/contacts/attributes/normal/')) { created.push(url.split('/').pop()); return new Response('', { status: 201 }); }
  if (url.includes('/contacts/lists?')) return Response.json({ lists: [{ id: 3, name: 'Autre' }] });
  if (url.includes('/contacts/folders')) return Response.json({ folders: [{ id: 9 }] });
  if (url.endsWith('/contacts/lists')) { newList.push(JSON.parse(init.body)); return Response.json({ id: 77 }, { status: 201 }); }
  throw new Error('unexpected ' + url);
};
const answers = (wrong = []) => RIGHT.map((a, i) => (wrong.includes(i + 1) ? (a + 1) % 4 : a));
const body = (over = {}) => JSON.stringify({ firstName: 'Marie', lastName: 'Dupont', job: 'Test analyst', email: 'Marie@Example.com',
  marketing: false, lang: 'fr', quiz: 'istqb-foundation', answers: answers([2, 5]), ...over });
const post = (b, origin = SITE) => worker.fetch(new Request('https://q.test/result', { method: 'POST', body: b,
  headers: { Origin: origin, 'Content-Type': 'text/plain;charset=UTF-8' } }), env);
const rows = () => sqlite.prepare('SELECT * FROM results ORDER BY id').all();
const toTeam = () => mails.filter((m) => m.to[0].email === 'digital@q-leap.eu');
const toPerson = () => mails.filter((m) => m.to[0].email !== 'digital@q-leap.eu');

// 1. valid result: score computed here (13/15, whatever the page claims), stored, 2 mails, Brevo contact
let res = await post(body({ score: 15 }));
assert.equal(res.status, 200); assert.deepEqual(await res.json(), { ok: true, score: 13, total: 15 });
assert.equal(rows().length, 1); assert.equal(rows()[0].email, 'marie@example.com'); assert.equal(rows()[0].score, 13);
assert.match(toTeam()[0].subject, /Marie Dupont · 13\/15/); assert.match(toTeam()[0].htmlContent, /Test analyst/);
assert.equal(contacts[0].attributes.QUIZ_SCORE, 13); assert.deepEqual(contacts[0].listIds, [42]);
// Brevo set-up done once by the Worker: missing attributes created, French name attributes used
assert.deepEqual(created.sort(), ['QUIZ_DATE', 'QUIZ_LANGUE', 'QUIZ_OFFRES', 'QUIZ_POSTE']);
assert.equal(contacts[0].attributes.PRENOM, 'Marie'); assert.equal('FIRSTNAME' in contacts[0].attributes, false);
assert.equal('QUIZ_OFFRES' in contacts[0].attributes, false);
// 2. recap to the person: French, mistakes (Q2, Q5) with their answer, the right one and the explanation
const recap = toPerson()[0];
assert.equal(recap.to[0].email, 'marie@example.com'); assert.equal(recap.replyTo.email, 'digital@q-leap.eu');
assert.match(recap.subject, /Votre résultat au quiz ISTQB Foundation : 13\/15/);
assert.match(recap.htmlContent, /Vos erreurs \(2\)/); assert.match(recap.htmlContent, /Vos bonnes réponses \(13\)/);
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const q2 = QFR.questions[1];
assert.ok(recap.htmlContent.includes(esc(q2.options[(q2.answer + 1) % 4])) && recap.htmlContent.includes(esc(q2.explanation)));
assert.ok(recap.htmlContent.indexOf('Question 2') < recap.htmlContent.indexOf('Question 1<'), 'mistakes first');
assert.ok(recap.htmlContent.includes('https://site.test/trainings/f/'));
// 3. English recap from the English quiz
mails = []; await post(body({ lang: 'en', answers: answers([]) }));
assert.match(toPerson()[0].subject, /Your ISTQB Foundation quiz result: 15\/15/); assert.match(toPerson()[0].htmlContent, /No mistakes/);
// 4. consent sets QUIZ_OFFRES
await post(body({ marketing: true })); assert.equal(contacts.at(-1).attributes.QUIZ_OFFRES, true); assert.equal(rows().at(-1).marketing, 1);
// 5. HTML escaped, control chars stripped (no header injection through the subject)
mails = []; await post(body({ firstName: '<b>Eve</b>\r\nBcc: x@y.z' }));
assert.ok(mails.every((m) => !m.htmlContent.includes('<b>Eve') && !/[\r\n]/.test(m.subject)));
// 6. rejections, nothing stored
const n = rows().length;
for (const [b, o, code] of [
  [body(), 'https://evil.example', 403], ['not json', SITE, 400], [body({ email: 'nope' }), SITE, 400],
  [body({ job: '' }), SITE, 400], [body({ answers: [1, 2] }), SITE, 400], [body({ answers: Array(15).fill(7) }), SITE, 400],
  [body({ quiz: 'other' }), SITE, 400], [body({ lastName: 'x'.repeat(81) }), SITE, 400], ['x'.repeat(9000), SITE, 400],
]) assert.equal((await post(b, o)).status, code, b.slice(0, 40));
assert.equal(rows().length, n);
// 7. localhost allowed for local tests
assert.equal((await post(body(), 'http://localhost:8771')).status, 200);
// 8. Brevo down: still ok and stored
brevoStatus = 500; const before = rows().length;
assert.equal((await post(body())).status, 200); assert.equal(rows().length, before + 1); brevoStatus = 201;
// 9. flood guard: past 20 a day for one address, stored but no more mails (2 per quiz)
mails = []; for (let i = 0; i < 25; i++) await post(body({ email: 'flood@example.com' }));
assert.equal(mails.length, 40);
// 10. private page: closed without the password, grouped by e-mail with names, mistakes listed; CSV
const get = (path, pw) => worker.fetch(new Request('https://q.test' + path, { headers: pw ? { Authorization: 'Basic ' + btoa('q-leap:' + pw) } : {} }), env);
assert.equal((await get('/admin')).status, 401); assert.equal((await get('/admin', 'wrong')).status, 401);
res = await get('/admin', 'secret-pw'); assert.equal(res.status, 200);
const page = await res.text();
assert.ok(page.indexOf('flood@example.com') < page.indexOf('marie@example.com'), 'sorted by e-mail');
assert.match(page, /Marie Dupont/); assert.match(page, /2 erreurs : Q2, Q5/); assert.ok(!page.includes('<b>Eve'));
res = await get('/admin.csv', 'secret-pw'); assert.match(res.headers.get('Content-Type'), /text\/csv/);
const csv = await res.text(); assert.match(csv, /marie@example.com;Marie;Dupont;Test analyst;fr;istqb-foundation;13;15/);
assert.equal((await worker.fetch(new Request('https://q.test/admin'), { ...env, ADMIN_PASSWORD: '' })).status, 503);
// 11. purge after 2 years
sqlite.prepare("UPDATE results SET created_at = '2020-01-01T00:00:00.000Z' WHERE id = 1").run();
await worker.scheduled({}, env); assert.equal(rows().some((r) => r.id === 1), false);
// 12. health and CORS preflight
res = await worker.fetch(new Request('https://q.test/health'), env); assert.equal((await res.json()).ok, true);
res = await worker.fetch(new Request('https://q.test/result', { method: 'OPTIONS', headers: { Origin: SITE } }), env);
assert.equal(res.headers.get('Access-Control-Allow-Origin'), SITE);
// 13. without BREVO_LIST_ID: the list « Quiz ISTQB – maquette » is created once, then reused
const { default: fresh } = await import('./worker.js?fresh');
sqlite.exec("DELETE FROM settings"); contacts = [];
const env2 = { ...env, BREVO_LIST_ID: '0' };
const post2 = (b) => fresh.fetch(new Request('https://q.test/result', { method: 'POST', body: b, headers: { Origin: SITE } }), env2);
await post2(body({ email: 'a@example.com' })); await post2(body({ email: 'b@example.com' }));
assert.equal(newList.length, 1); assert.deepEqual(newList[0], { name: 'Quiz ISTQB – maquette', folderId: 9 });
assert.deepEqual(contacts.map((c) => c.listIds[0]), [77, 77]);
console.log('quiz relay: all tests passed');
