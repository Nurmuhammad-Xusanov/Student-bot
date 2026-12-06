// Testni yechish: savol matni bilan (KaTeX) yoki faqat javob varaqasi.
import {
  $, $$, ApiError, LETTERS, api, confirmDialog, esc, fmtDate, fmtNum, go, haptic, hideMainButton, mainButton, onLeave,
  pageHeader,
  renderMath, toast, updateMainButton,
} from '../core.js';
import { closeMathKb, openMathKb, renderPreview } from '../mathkb.js';

export default async function solve(view, code) {
  if (!code) return codeForm(view);
  const data = await api('GET', `/tests/by-code/${encodeURIComponent(code)}`);
  const { test, questions, access, submission } = data;
  if (submission) return showResult(view, test, submission, true, data.review);
  if (!access.ok) {
    view.innerHTML = pageHeader(esc(test.title), `Kod: ${test.code}`) +
      `<div class="card p-6 text-center"><div class="text-4xl">⛔️</div><div class="mt-2 font-semibold">${esc(access.reason)}</div></div>`;
    return;
  }
  renderSheet(view, test, questions, access);
}

function codeForm(view) {
  view.innerHTML = pageHeader('📝 Test yechish') + `
    <form class="card p-5 space-y-4" id="code-form">
      <div><label class="label">Test kodi</label>
        <input class="input text-center text-2xl font-bold tracking-widest" id="code" inputmode="numeric"
               pattern="[0-9]*" maxlength="9" placeholder="13" autocomplete="off"></div>
      <button class="btn btn-primary w-full" type="submit">Testni ochish →</button>
    </form>
    <p class="mt-4 text-center text-sm text-muted">Kodni ustozingiz beradi.</p>`;
  const input = $('#code', view);
  setTimeout(() => input.focus(), 150);
  $('#code-form', view).addEventListener('submit', (e) => {
    e.preventDefault();
    const c = input.value.trim();
    if (!/^\d+$/.test(c)) { toast('Test kodini kiriting', 'bad'); return; }
    go(`solve/${c}`);
  });
}

function renderSheet(view, test, questions, access) {
  const qt = test.question_types;
  const total = qt.length;
  const byNum = Object.fromEntries((questions || []).map((q) => [q.num, q]));
  const storeKey = `ans_${test.code}`;
  let answers = {};
  try { answers = JSON.parse(localStorage.getItem(storeKey) || '{}'); } catch { answers = {}; }
  const isMath = test.keyboard_type === 'math';

  const save = () => { try { localStorage.setItem(storeKey, JSON.stringify(answers)); } catch { /* */ } };
  const answered = () => Object.values(answers).filter((v) => String(v || '').trim()).length;
  const btnText = () => `✅ Yuborish (${answered()}/${total})`;

  const choiceRow = (n) => {
    const count = Number(test.options_count[n - 1]) || 5;
    return LETTERS.slice(0, count).split('').map((L) =>
      `<button class="chip ${answers[n] === L.toLowerCase() ? 'on' : ''}" data-q="${n}" data-v="${L.toLowerCase()}">${L}</button>`).join('');
  };
  const openInput = (n) => isMath
    ? `<div class="input math-input min-h-[2.9rem] flex items-center" data-open="${n}" role="button"></div>`
    : `<input class="input" data-open="${n}" value="${esc(answers[n] || '')}" placeholder="Javobni yozing" autocomplete="off" maxlength="100">`;

  const questionCard = (n) => {
    const q = byNum[n] || {};
    const isChoice = qt[n - 1] === 'c';
    const opts = q.options || {};
    return `<div class="card p-4" id="q-${n}">
      <div class="mb-2 flex items-center gap-2 text-sm text-muted"><span class="font-bold text-neutral-100">${n}.</span>
        ${isChoice ? '' : '<span class="rounded bg-card2 px-2 py-0.5 text-xs">✏️ ochiq savol</span>'}</div>
      ${q.text ? `<div class="qtext mb-3 math">${esc(q.text)}</div>` : ''}
      ${isChoice
        ? (Object.keys(opts).length
          ? `<div class="space-y-2">${Object.entries(opts).map(([L, t]) =>
              `<button class="opt ${answers[n] === L.toLowerCase() ? 'on' : ''}" data-q="${n}" data-v="${L.toLowerCase()}">
                 <span class="letter">${L}</span><span class="qtext math pt-0.5">${esc(t)}</span></button>`).join('')}</div>`
          : `<div class="flex flex-wrap gap-2">${choiceRow(n)}</div>`)
        : openInput(n)}
    </div>`;
  };

  const sheetRow = (n) => `<div class="flex items-center gap-3 py-2 border-b border-line last:border-0" id="q-${n}">
      <span class="w-8 shrink-0 text-right font-bold text-muted">${n}.</span>
      <div class="flex flex-1 flex-wrap gap-1.5">${qt[n - 1] === 'c' ? choiceRow(n) : `<div class="flex-1">${openInput(n)}</div>`}</div>
    </div>`;

  const nums = Array.from({ length: total }, (_, i) => i + 1);
  view.innerHTML = pageHeader(esc(test.title), `Kod: ${test.code} · ${total} ta savol`) + `
    <div class="card mb-4 p-4 text-sm space-y-1">
      ${test.deadline ? `<div>🕒 Tugash vaqti: <b>${fmtDate(test.deadline)}</b>${access.late ? ' <span class="text-warn">(kechikkan)</span>' : ''}</div>` : ''}
      <div class="text-muted">⚠️ Har bir testga faqat <b class="text-neutral-100">1 marta</b> javob berish mumkin.</div>
    </div>
    ${test.has_text
      ? `<div class="space-y-3">${nums.map(questionCard).join('')}</div>`
      : `<div class="card px-3 py-1">${nums.map(sheetRow).join('')}</div>`}`;

  renderMath(view);
  // Matematik maydonlarning boshlang'ich ko'rinishi
  $$('[data-open]', view).forEach((el) => { if (isMath) renderPreview(el, answers[el.dataset.open] || ''); });

  const refresh = () => updateMainButton(btnText(), answered() === 0);

  view.addEventListener('click', (e) => {
    const b = e.target.closest('[data-q][data-v]');
    if (b) {
      const n = b.dataset.q;
      answers[n] = answers[n] === b.dataset.v ? '' : b.dataset.v;
      $$(`[data-q="${n}"]`, view).forEach((x) => x.classList.toggle('on', x.dataset.v === answers[n]));
      haptic(); save(); refresh();
      return;
    }
    const m = e.target.closest('.math-input');
    if (m) {
      const n = m.dataset.open;
      $$('.math-input', view).forEach((x) => x.classList.remove('!border-accent'));
      m.classList.add('!border-accent');
      openMathKb({
        value: answers[n] || '',
        onChange: (v) => { answers[n] = v; renderPreview(m, v); save(); refresh(); },
        onClose: () => m.classList.remove('!border-accent'),
      });
      setTimeout(() => m.scrollIntoView({ block: 'center', behavior: 'smooth' }), 50);
    }
  });
  view.addEventListener('input', (e) => {
    const n = e.target.dataset?.open;
    if (n && !isMath) { answers[n] = e.target.value; save(); refresh(); }
  });
  onLeave(closeMathKb);

  mainButton(view, btnText(), async () => {
    closeMathKb();
    const missing = total - answered();
    const ok = await confirmDialog(missing
      ? `${missing} ta savol javobsiz qoldi. Baribir yuborasizmi? Qayta yuborib bo'lmaydi.`
      : "Javoblarni yuborasizmi? Qayta yuborib bo'lmaydi.");
    if (!ok) return;
    const clean = Object.fromEntries(Object.entries(answers).filter(([, v]) => String(v || '').trim()));
    try {
      const { submission } = await api('POST', `/tests/by-code/${test.code}/submit`, { answers: clean });
      try { localStorage.removeItem(storeKey); } catch { /* */ }
      haptic('success');
      showResult(view, test, submission, false);
    } catch (e) {
      haptic('error');
      if (e instanceof ApiError && e.status === 409) { toast(e.message, 'bad'); return; }
      toast(e.message, 'bad');
    }
  }, { disabled: answered() === 0 });
}

function showResult(view, test, sub, already, review = false) {
  hideMainButton();
  closeMathKb();
  const score = fmtNum(sub.correct + (sub.bonus || 0));
  const color = sub.percent >= 60 ? 'text-ok' : sub.percent >= 40 ? 'text-warn' : 'text-bad';
  const qt = test.question_types;
  view.innerHTML = pageHeader(esc(test.title), `Kod: ${test.code}`) + `
    <div class="card p-6 text-center">
      <div class="text-5xl">${sub.percent >= 85 ? '🏆' : sub.percent >= 60 ? '✅' : '📘'}</div>
      <div class="mt-2 text-sm text-muted">${already ? 'Siz bu testni yechgansiz' : 'Javobingiz qabul qilindi!'}</div>
      <div class="mt-3 text-4xl font-extrabold ${color}">${score}/${sub.total}</div>
      <div class="text-lg font-semibold ${color}">${fmtNum(sub.percent)}%</div>
      ${sub.bonus ? `<div class="mt-1 text-xs text-muted">shu jumladan ${sub.bonus > 0 ? '+' : ''}${fmtNum(sub.bonus)} bonus ball</div>` : ''}
      ${sub.late ? '<div class="mt-1 text-xs text-warn">⏰ Kechikib topshirildi</div>' : ''}
      <div class="mt-2 text-xs text-muted">${fmtDate(sub.submitted_at)}</div>
    </div>
    ${sub.wrong ? `<div class="card mt-4 p-4">
      <div class="mb-3 font-semibold">🔠 Kalitlardagi xatoliklarim</div>
      ${sub.wrong.length ? `<div class="space-y-1.5 text-sm">${sub.wrong.map((n) => {
        const g = sub.answers[n];
        return `<div class="flex justify-between gap-3 border-b border-line pb-1.5 last:border-0">
          <span class="font-semibold">${n}-savol</span>
          <span class="${g ? 'text-bad' : 'text-muted'}">${g ? `siz: ${esc(qt[n - 1] === 'c' ? g.toUpperCase() : g)} ❌` : 'javob berilmagan'}</span></div>`;
      }).join('')}</div>` : '<div class="text-ok">🏆 Barcha javoblar to\'g\'ri!</div>'}
      ${test.reveal_key && sub.wrong.length ? '<div class="mt-3 text-xs text-muted">🔑 To\'g\'ri javoblar test yakunlanganda botga yuboriladi.</div>' : ''}
    </div>` : ''}
    ${review ? `<button class="btn btn-primary mt-4 w-full" data-go="review/${test.id}">🔍 To'g'ri javoblar va xatolarim</button>`
      : already ? '<div class="mt-4 text-center text-xs text-muted">🔒 To\'g\'ri javoblar ustoz testni yakunlagandan keyin «Natijalarim» bo\'limida ko\'rinadi.</div>' : ''}
    <div class="mt-4 grid grid-cols-2 gap-3">
      <button class="btn btn-ghost" data-go="results">📈 Natijalarim</button>
      <button class="btn btn-ghost" data-go="">🏠 Bosh sahifa</button>
    </div>`;
  if (!already) toast('✅ Natija botga ham yuborildi', 'ok');
}
