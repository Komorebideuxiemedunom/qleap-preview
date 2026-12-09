// ISTQB practice quiz. Before the first question the person gives first name, last name, job and
// e-mail. They are kept in this browser (localStorage), with the person's past scores, so the
// form is shown already filled in on the next visit, with no request to wait for. Each finished
// quiz is also sent to the quiz relay (tools/quiz-relay: database, team e-mail, Brevo list) in the
// background; the page never waits for it and never reads anything back from it.
(() => {
  const FR = document.documentElement.lang === 'fr', LOC = FR ? 'fr-FR' : 'en-GB', DATA = (window.QBASE || '/') + 'assets/data/', SUF = FR ? '.fr' : '';
  // Address of the deployed relay (tools/quiz-relay/deploy.sh writes it). Empty: results stay in the browser only.
  const ENDPOINT = 'https://qleap-quiz-preview.qleapdigital.workers.dev/result';
  const QUIZ = 'istqb-foundation', KEY = 'qleap-quiz';
  const PRIVACY = (window.QBASE || '/') + (FR ? 'data-protection-notice/' : 'en/privacy-policy/');
  const T = FR ? {
    hello: (n) => `Bon retour, ${n}. Vos informations sont déjà remplies : vérifiez-les et commencez.`,
    intro: 'Indiquez vos coordonnées pour commencer le quiz. À la fin, vous recevez par e-mail votre corrigé détaillé : vos erreurs, les bonnes réponses et leurs explications.',
    first: 'Prénom', last: 'Nom', job: 'Poste', email: 'E-mail professionnel',
    consent: `J’accepte que Q-Leap enregistre mes coordonnées et mes résultats au quiz pour suivre ma progression et me recontacter à ce sujet. Données conservées 2 ans (<a href="${PRIVACY}">politique de confidentialité</a>).`,
    marketing: 'Je souhaite recevoir les offres et les dates de formation de Q-Leap (facultatif, désinscription à tout moment).',
    start: 'Commencer le quiz', loading: 'Chargement du quiz…',
    kept: 'Vos coordonnées et vos scores sont gardés dans ce navigateur pour vous éviter de les ressaisir.',
    forget: 'Les effacer de cet appareil',
    history: 'Vos résultats précédents', of: 'sur', prev: 'Précédente', next: 'Suivante', see: 'Voir le score',
    score: 'Votre score :', review: 'Corrigé', correct: 'Bonne réponse :', again: 'Refaire le quiz',
    discuss: 'Parler de mon score', subject: 'Résultat du quiz ISTQB',
    mailBody: (s, t) => `Mon score au quiz : ${s}/${t}. J’aimerais parler formation.`,
    error: 'Le quiz n’a pas pu être chargé. Réessayez plus tard ou écrivez à <a href="mailto:training@q-leap.eu">training@q-leap.eu</a>.',
    advice: 'Relisez les explications et contactez notre équipe formation pour choisir la suite.',
    course: 'La formation Foundation est faite pour vous. ', nextSession: 'Prochaine session : ', onRequest: 'Prochaines dates sur demande.',
    exam: 'Vous pouvez passer l’examen Foundation ou viser un niveau Advanced.',
  } : {
    hello: (n) => `Welcome back, ${n}. Your details are already filled in: check them and start.`,
    intro: 'Enter your details to start the quiz. At the end, you receive your detailed review by e-mail: your mistakes, the correct answers and why.',
    first: 'First name', last: 'Last name', job: 'Job title', email: 'Work e-mail',
    consent: `I agree that Q-Leap stores my details and quiz results to follow my progress and contact me about them. Kept for 2 years (<a href="${PRIVACY}">privacy policy</a>).`,
    marketing: 'I would like to receive Q-Leap’s training offers and dates (optional, unsubscribe at any time).',
    start: 'Start the quiz', loading: 'Loading the quiz…',
    kept: 'Your details and scores are kept in this browser so you do not have to type them again.',
    forget: 'Remove them from this device',
    history: 'Your previous results', of: 'of', prev: 'Previous', next: 'Next', see: 'See score',
    score: 'Your score:', sent: (e) => `Your detailed review is on its way to ${e}.`, review: 'Answer review', correct: 'Correct answer:', again: 'Take the quiz again',
    discuss: 'Discuss your score', subject: 'ISTQB quiz result',
    mailBody: (s, t) => `My quiz score: ${s}/${t}. I would like to discuss training.`,
    error: 'The quiz could not be loaded. Please try again later or contact <a href="mailto:training@q-leap.eu">training@q-leap.eu</a>.',
    advice: 'Review the explanations and contact our training team to discuss your next step.',
    course: 'Consider the Foundation course. ', nextSession: 'Next session: ', onRequest: 'Next dates on request.',
    exam: 'Consider taking the Foundation exam or exploring an Advanced course.',
  };
  const root = document.querySelector('[data-quiz]');
  if (!root) return;
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (iso) => new Intl.DateTimeFormat(LOC, { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(iso));
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
  const save = (s) => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* private mode: nothing kept */ } };

  let store = load(), questions = [], answers = [], index = 0, sessions = [];
  const ready = Promise.all([
    fetch(DATA + 'quiz' + SUF + '.json').then((r) => { if (!r.ok) throw Error(); return r.json(); }),
    fetch(DATA + 'sessions' + SUF + '.json').then((r) => (r.ok ? r.json() : [])).catch(() => []),
  ]).then(([data, s]) => { questions = data.questions; sessions = s; });
  ready.catch(() => { root.innerHTML = `<p>${T.error}</p>`; });

  const historyHtml = () => {
    const h = (store.history || []).filter((r) => r.quiz === QUIZ).slice(-10).reverse();
    return h.length ? `<div class="quiz-history"><p class="eyebrow">${T.history}</p><ul>${h.map((r) =>
      `<li><span>${fmt(r.date)}</span><strong>${r.score} / ${r.total}</strong></li>`).join('')}</ul></div>` : '';
  };

  // Shown at once, from what this browser already holds: no network request before it.
  function gate() {
    const p = store.profile || {};
    const field = (name, label, type, auto) => `<div class="field"><label for="q-${name}">${label}</label><input id="q-${name}" name="${name}" type="${type}" autocomplete="${auto}" maxlength="${name === 'email' ? 254 : 120}" value="${esc(p[name] || '')}" required></div>`;
    root.innerHTML = `${historyHtml()}<form class="quiz-gate" novalidate>
      <p>${p.firstName ? esc(T.hello(p.firstName)) : T.intro}</p>
      <div class="quiz-gate__fields">${field('firstName', T.first, 'text', 'given-name')}${field('lastName', T.last, 'text', 'family-name')}${field('job', T.job, 'text', 'organization-title')}${field('email', T.email, 'email', 'email')}</div>
      <label class="check"><input type="checkbox" name="consent" required ${p.consent ? 'checked' : ''}><span>${T.consent}</span></label>
      <label class="check"><input type="checkbox" name="marketing" ${p.marketing ? 'checked' : ''}><span>${T.marketing}</span></label>
      <div class="quiz-actions"><button class="btn" type="submit">${T.start}</button></div>
      ${p.firstName ? `<p class="caption">${T.kept} <button class="linkbtn" type="button" data-forget>${T.forget}</button></p>` : ''}
    </form>`;
    const form = root.querySelector('form');
    form.querySelector('[data-forget]')?.addEventListener('click', () => { localStorage.removeItem(KEY); store = {}; gate(); root.querySelector('input').focus(); });
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      form.querySelectorAll('input[type=text],input[type=email]').forEach((i) => { i.value = i.value.trim(); });
      if (!form.reportValidity()) return;
      const f = new FormData(form);
      store.profile = { firstName: f.get('firstName'), lastName: f.get('lastName'), job: f.get('job'), email: f.get('email').toLowerCase(), consent: true, marketing: f.get('marketing') === 'on' };
      save(store);
      const btn = form.querySelector('[type=submit]'); btn.disabled = true; btn.textContent = T.loading;
      ready.then(() => { answers = []; index = 0; render(); root.querySelector('legend').focus(); });
    });
  }

  function render() {
    const q = questions[index];
    root.innerHTML = `<form><fieldset><legend tabindex="-1"><span class="eyebrow">Question ${index + 1} ${T.of} ${questions.length}</span><span class="h3">${esc(q.question)}</span></legend><div class="quiz-options">${q.options.map((o, i) => `<label><input type="radio" name="answer" value="${i}" ${answers[index] === i ? 'checked' : ''} required> <span>${esc(o)}</span></label>`).join('')}</div></fieldset><p aria-live="polite" data-feedback></p><div class="quiz-actions">${index ? `<button class="btn btn--ghost" type="button" data-prev>${T.prev}</button>` : ''}<button class="btn" type="submit">${index === questions.length - 1 ? T.see : T.next}</button></div></form>`;
    const form = root.querySelector('form');
    form.addEventListener('change', () => { answers[index] = Number(new FormData(form).get('answer')); });
    root.querySelector('[data-prev]')?.addEventListener('click', () => { index--; render(); root.querySelector('legend').focus(); });
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!form.reportValidity()) return;
      answers[index] = Number(new FormData(form).get('answer'));
      if (index < questions.length - 1) { index++; render(); root.querySelector('legend').focus(); } else result();
    });
  }

  function send() {
    if (!ENDPOINT) return;
    const p = store.profile;
    // text/plain body: no CORS preflight; keepalive: still sent if the person leaves the page.
    fetch(ENDPOINT, { method: 'POST', keepalive: true, body: JSON.stringify({ firstName: p.firstName, lastName: p.lastName, job: p.job, email: p.email, marketing: !!p.marketing, lang: FR ? 'fr' : 'en', quiz: QUIZ, answers }) }).catch(() => {});
  }

  function result() {
    const score = answers.reduce((n, a, i) => n + (a === questions[i].answer), 0);
    store.history = [...(store.history || []), { quiz: QUIZ, date: new Date().toISOString(), score, total: questions.length }].slice(-50);
    save(store);
    send();
    let advice = T.advice;
    if (score < 10) {
      const today = new Date(); today.setHours(0, 0, 0, 0);
      const next = sessions.filter((s) => s.slug === 'istqb-certified-tester-foundation-level' && new Date(s.start + 'T00:00:00') >= today).sort((a, b) => a.start.localeCompare(b.start))[0];
      advice = T.course + (next ? T.nextSession + fmt(next.start + 'T00:00:00') + '.' : T.onRequest);
    } else if (score >= 12) advice = T.exam;
    root.innerHTML = `<div aria-live="polite"><h3 class="h3" tabindex="-1">${T.score} ${score} / ${questions.length}</h3><p>${esc(advice)}</p>${ENDPOINT ? `<p class="caption">${esc(T.sent(store.profile.email))}</p>` : ''}</div>
      <div class="quiz-actions"><a class="btn" href="mailto:training@q-leap.eu?subject=${encodeURIComponent(T.subject)}&body=${encodeURIComponent(T.mailBody(score, questions.length))}">${T.discuss}</a><button class="btn btn--ghost" type="button" data-restart>${T.again}</button></div>
      ${historyHtml()}
      <div class="section-content"><h3 class="h3">${T.review}</h3><ol>${questions.map((q, i) => `<li><strong>${esc(q.question)}</strong><p>${T.correct} ${esc(q.options[q.answer])}. ${esc(q.explanation)}</p></li>`).join('')}</ol></div>`;
    root.querySelector('[data-restart]').addEventListener('click', () => { gate(); root.querySelector('form').scrollIntoView({ block: 'start' }); });
    root.querySelector('h3').focus();
  }

  gate();
})();
