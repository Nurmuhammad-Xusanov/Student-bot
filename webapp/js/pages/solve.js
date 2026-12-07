// Testni yechish: savol matni bilan (KaTeX) yoki faqat javob varaqasi. Yopishqoq savollar navigatori, jonli taymer, natija halqasi.
import {
  $, $$, ApiError, LETTERS, api, confirmDialog, esc, fmtDate, fmtNum, go, haptic, hideMainButton, mainButton, onLeave, pageHeader,
  renderMath, toast, updateMainButton,
} from '../core.js';
import { animateRings, badge, confetti, countdown, emptyState, icon, iconBox, ring } from '../ui.js';
import { bindOtp, otpHtml } from '../otp.js';
import { closeMathKb, openMathKb, renderPreview } from '../mathkb.js';

export default async function solve(view, code) {
  if (!code) return codeForm(view);
  let data;
  try {
    data = await api('GET', `/tests/by-code/${encodeURIComponent(code)}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return notFound(view, code);
    throw e;
  }
  const { test, questions, access, submission } = data;
  if (submission) return showResult(view, test, submission, true, data.review, questions);
  if (!access.ok) {
    view.innerHTML = pageHeader(esc(test.title), `Kod: <span class="mono">${test.code}</span>`) + emptyState({
      art: 'lock', title: "Testni yechib bo'lmaydi", text: esc(access.reason),
      cta: `<button class="btn btn-ghost" data-go="">${icon('house', 18)} Bosh sahifa</button>`,
    });
    return;
  }
  renderSheet(view, test, questions, access);
}

// ───────────── kod kiritish ─────────────
function codeForm(view) {
  view.innerHTML = pageHeader('Test yechish', 'Ustozingiz bergan kodni kiriting') + `
    <div class="card p-5">
      <div class="mb-4 flex items-center gap-3">${iconBox('key-round', 'blue', 22)}<div><div class="text-[15px] font-extrabold">Test kodi</div><div class="text-xs text-muted">6 xonali raqam</div></div></div>
      ${otpHtml('code-otp')}
      <button class="btn btn-primary mt-5 w-full" id="open" disabled>Testni ochish ${icon('arrow-right', 18)}</button>
    </div>
    <p class="mt-4 text-center text-sm text-muted">Kodni buferdan joylashtirsangiz, katakchalar o'zi to'ladi.</p>`;
  const btn = $('#open', view);
  const otp = bindOtp(view, (c) => go(`solve/${c}`));
  view.addEventListener('input', () => { btn.disabled = otp.value().length < 6; });
  btn.onclick = () => { if (otp.value().length === 6) go(`solve/${otp.value()}`); };
  setTimeout(() => otp.focus(), 200);
}

function notFound(view, code) {
  view.innerHTML = pageHeader('Test topilmadi') + emptyState({
    art: 'notfound', title: 'Bunday test yo\'q', text: `<span class="mono font-bold text-fg">${esc(code)}</span> kodli test topilmadi. Kodni tekshirib, qayta kiriting.`,
    cta: `<button class="btn btn-primary" data-go="solve">${icon('refresh-cw', 18)} Qayta kiritish</button>`,
  });
}

// ───────────── yechish ─────────────
function renderSheet(view, test, questions, access) {
  const qt = test.question_types;
  const total = qt.length;
  const byNum = Object.fromEntries((questions || []).map((q) => [q.num, q]));
  const storeKey = `ans_${test.code}`;
  let answers = {};
  try { answers = JSON.parse(localStorage.getItem(storeKey) || '{}'); } catch { answers = {}; }
  const isMath = test.keyboard_type === 'math';

  const save = () => { try { localStorage.setItem(storeKey, JSON.stringify(answers)); } catch { /* */ } };
  const has = (n) => Boolean(String(answers[n] || '').trim());
  const answered = () => Array.from({ length: total }, (_, i) => i + 1).filter(has).length;
  const btnText = () => `Yuborish · ${answered()}/${total}`;

  const choiceRow = (n) => {
    const count = Number(test.options_count[n - 1]) || 5;
    return LETTERS.slice(0, count).split('').map((L) =>
      `<button class="chip ${answers[n] === L.toLowerCase() ? 'on' : ''}" data-q="${n}" data-v="${L.toLowerCase()}">${L}</button>`).join('');
  };
  const openInput = (n) => isMath
    ? `<div class="input math-input flex min-h-[52px] items-center justify-center" data-open="${n}" role="button" tabindex="0"></div>`
    : `<input class="input" data-open="${n}" value="${esc(answers[n] || '')}" placeholder="Javobni yozing" autocomplete="off" maxlength="100">`;

  const questionCard = (n) => {
    const q = byNum[n] || {};
    const isChoice = qt[n - 1] === 'c';
    const opts = q.options || {};
    return `<div class="card qcard scroll-mt-36 p-4" id="q-${n}">
      <div class="mb-3 flex items-center gap-2"><span class="mono grid h-8 min-w-8 place-items-center rounded-xl bg-fg/5 px-2 text-sm font-extrabold">${n}</span>
        ${isChoice ? '' : badge('Ochiq savol', 'accent', 'square-pen')}</div>
      ${q.text ? `<div class="qtext mb-4 text-[15px] math">${esc(q.text)}</div>` : ''}
      ${isChoice
        ? (Object.keys(opts).length
          ? `<div class="space-y-2">${Object.entries(opts).map(([L, t]) =>
              `<button class="opt ${answers[n] === L.toLowerCase() ? 'on' : ''}" data-q="${n}" data-v="${L.toLowerCase()}">
                 <span class="letter">${L}</span><span class="qtext math min-w-0 flex-1 text-[15px]">${esc(t)}</span></button>`).join('')}</div>`
          : `<div class="flex flex-wrap gap-2">${choiceRow(n)}</div>`)
        : openInput(n)}
    </div>`;
  };

  const sheetRow = (n) => `<div class="qrow scroll-mt-36 py-3" id="q-${n}">
      <div class="flex items-center gap-3"><span class="mono w-7 shrink-0 text-right text-sm font-extrabold text-muted">${n}</span>
      ${qt[n - 1] === 'c' ? `<div class="flex flex-1 flex-wrap gap-1.5">${choiceRow(n)}</div>` : `<div class="flex-1">${openInput(n)}</div>`}</div></div>`;

  const nums = Array.from({ length: total }, (_, i) => i + 1);
  const hasDeadline = Boolean(test.deadline);
  view.innerHTML = pageHeader(esc(test.title), `Kod: <span class="mono">${test.code}</span> · ${total} ta savol`) + `
    <div class="qnav">
      <div class="mb-2 flex items-center justify-between gap-3">
        <div class="flex min-w-0 flex-1 items-center gap-2.5"><span class="mono text-[15px] font-extrabold" id="prog">0/${total}</span>
          <div class="bar max-w-[120px] flex-1"><i id="progbar" style="width:0%;background:rgb(var(--accent))"></i></div></div>
        ${hasDeadline ? `<span class="badge b-muted mono !text-[13px]" id="timer">${icon('timer', 14)}<span data-t>--:--:--</span></span>` : ''}
      </div>
      <div class="qnav-row" id="qnav">${nums.map((n) => `<button class="qn" data-n="${n}" aria-label="${n}-savol">${n}</button>`).join('')}</div>
    </div>
    <div class="card mb-4 flex items-start gap-3 p-3.5 text-[13px] leading-snug">
      <span class="mt-0.5 text-amber-500">${icon('info', 18)}</span>
      <div class="text-muted">${hasDeadline ? `Tugash vaqti: <b class="text-fg">${fmtDate(test.deadline)}</b>${access.late ? ' · ' + badge('Kechikkan', 'warn') : ''}. ` : ''}Har bir testga faqat <b class="text-fg">1 marta</b> javob berish mumkin.</div>
    </div>
    ${test.has_text
      ? `<div class="space-y-3">${nums.map(questionCard).join('')}</div>`
      : `<div class="card divide-y divide-line px-3.5">${nums.map(sheetRow).join('')}</div>`}`;

  renderMath(view);
  $$('[data-open]', view).forEach((el) => { if (isMath) renderPreview(el, answers[el.dataset.open] || '', 'Javobni kiriting'); });

  // ── navigator holati ──
  const chips = Object.fromEntries($$('.qn', view).map((c) => [c.dataset.n, c]));
  const syncNav = () => {
    nums.forEach((n) => chips[n].classList.toggle('done', has(n)));
    const a = answered();
    $('#prog', view).textContent = `${a}/${total}`;
    $('#progbar', view).style.width = `${(a / total) * 100}%`;
    updateMainButton(btnText(), a === 0);
  };
  syncNav();
  $('#qnav', view).addEventListener('click', (e) => {
    const c = e.target.closest('.qn');
    if (!c) return;
    document.getElementById(`q-${c.dataset.n}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  // Ko'rinib turgan savol navigatorda ajralib turadi
  let curN = null;
  const io = new IntersectionObserver((entries) => {
    entries.forEach((en) => {
      if (!en.isIntersecting) return;
      const n = en.target.id.slice(2);
      if (n === curN) return;
      chips[curN]?.classList.remove('cur'); curN = n; chips[n].classList.add('cur');
      chips[n].scrollIntoView({ inline: 'center', block: 'nearest', behavior: 'smooth' });
    });
  }, { rootMargin: '-150px 0px -62% 0px', threshold: 0 });
  nums.forEach((n) => { const el = document.getElementById(`q-${n}`); if (el) io.observe(el); });
  onLeave(() => io.disconnect());

  // ── taymer ──
  if (hasDeadline && !access.late) {
    const stop = countdown($('#timer', view), test.deadline, () => toast("Muddat tugadi — javoblar qabul qilinmasligi mumkin", 'bad'));
    onLeave(stop);
  } else if (hasDeadline) {
    const t = $('#timer', view); t.className = 'badge b-warn mono !text-[13px]'; t.innerHTML = `${icon('alarm-clock', 14)}<span>Kechikkan</span>`;
  }

  view.addEventListener('click', (e) => {
    const b = e.target.closest('[data-q][data-v]');
    if (b) {
      const n = b.dataset.q;
      answers[n] = answers[n] === b.dataset.v ? '' : b.dataset.v;
      $$(`[data-q="${n}"]`, view).forEach((x) => x.classList.toggle('on', x.dataset.v === answers[n]));
      haptic(); save(); syncNav();
      return;
    }
    const m = e.target.closest('.math-input');
    if (m) {
      const n = m.dataset.open;
      m.classList.add('!border-accent');
      openMathKb({
        value: answers[n] || '',
        onChange: (v) => { answers[n] = v; renderPreview(m, v, 'Javobni kiriting'); save(); syncNav(); },
        onClose: () => m.classList.remove('!border-accent'),
      });
      setTimeout(() => m.scrollIntoView({ block: 'center', behavior: 'smooth' }), 60);
    }
  });
  view.addEventListener('input', (e) => {
    const n = e.target.dataset?.open;
    if (n && !isMath) { answers[n] = e.target.value; save(); syncNav(); }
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
      showResult(view, test, submission, false, false, questions);
    } catch (e) {
      haptic('error');
      toast(e.message, 'bad');
    }
  }, { disabled: answered() === 0 });
}

// ───────────── natija ekrani ─────────────
function showResult(view, test, sub, already, review, questions) {
  hideMainButton();
  closeMathKb();
  const qt = test.question_types;
  const total = sub.total;
  const score = fmtNum(sub.correct + (sub.bonus || 0));
  const wrong = sub.wrong;                               // null — ustoz xatolarni ko'rsatishni o'chirgan
  const wrongSet = new Set(wrong || []);
  const unanswered = wrong ? wrong.filter((n) => !sub.answers[n]).length : 0;
  const byNum = Object.fromEntries((questions || []).map((q) => [q.num, q]));

  view.innerHTML = pageHeader(esc(test.title), `Kod: <span class="mono">${test.code}</span>`) + `
    <div class="card px-5 pb-6 pt-7 text-center">
      <div class="${already ? '' : 'pop'} mx-auto mb-3 grid h-11 w-11 place-items-center rounded-full ${already ? 'bg-fg/5 text-muted' : 'bg-emerald-500/15 text-emerald-500'}">${icon(already ? 'clipboard-check' : 'check', 24)}</div>
      <div class="text-[17px] font-extrabold tracking-tight">${already ? 'Siz bu testni yechgansiz' : 'Javobingiz qabul qilindi!'}</div>
      <div class="mb-5 mt-0.5 text-xs text-muted">${fmtDate(sub.submitted_at)}</div>
      ${ring(sub.percent, { sub: `<span class="mono text-base font-extrabold text-fg">${score}</span><span class="mono"> / ${total}</span>` })}
      <div class="mt-5 flex flex-wrap items-center justify-center gap-2">
        ${wrong ? `${badge(`${total - wrong.length} to'g'ri`, 'ok', 'check')}${badge(`${wrong.length - unanswered} xato`, 'bad', 'x')}${unanswered ? badge(`${unanswered} javobsiz`, 'muted', 'circle-help') : ''}` : ''}
        ${sub.bonus ? badge(`${sub.bonus > 0 ? '+' : ''}${fmtNum(sub.bonus)} bonus`, 'accent', 'sparkles') : ''}
        ${sub.late ? badge('Kechikkan', 'warn', 'alarm-clock') : ''}
      </div>
    </div>

    ${wrong ? `<div class="card mt-3 p-4">
      <div class="mb-3 flex items-center justify-between"><div class="flex items-center gap-2 text-[15px] font-extrabold">${icon('layout-grid', 18)} Savollar xaritasi</div>
        <span class="text-xs text-muted">bosing — tahlil</span></div>
      <div class="qmap" id="qmap">${Array.from({ length: total }, (_, i) => i + 1).map((n) =>
        `<button class="qcell ${wrongSet.has(n) ? (sub.answers[n] ? 'bad' : 'na') : 'ok'}" data-n="${n}">${n}</button>`).join('')}</div>
      <div id="qdetail" class="mt-3"></div>
    </div>` : `<div class="card mt-3 flex items-start gap-3 p-4 text-sm text-muted">${icon('eye', 18)}<span>Ustoz xatolarni ko'rsatishni o'chirgan. To'g'ri javoblar test yakunlangandan keyin ochiladi.</span></div>`}

    ${review ? `<button class="btn btn-primary mt-3 w-full" data-go="review/${test.id}">${icon('list-checks', 18)} To'g'ri javoblar va xatolarim</button>`
      : `<div class="mt-3 flex items-start gap-2.5 rounded-2xl bg-fg/[.04] p-3.5 text-xs leading-relaxed text-muted">${icon('lock', 16)}<span>To'g'ri javoblar ustoz testni yakunlagandan keyin «Natijalarim» bo'limida ko'rinadi.</span></div>`}
    <div class="mt-3 grid grid-cols-2 gap-3">
      <button class="btn btn-ghost" data-go="results">${icon('chart-column', 18)} Natijalarim</button>
      <button class="btn btn-ghost" data-go="">${icon('house', 18)} Bosh sahifa</button>
    </div>`;

  animateRings(view);
  if (!already && sub.percent >= 80) setTimeout(confetti, 450);
  if (!already) toast('Natija botga ham yuborildi', 'ok');

  // Savollar xaritasi: katakka bosilganda o'sha savol tahlili
  const detail = $('#qdetail', view);
  if (detail) {
    $('#qmap', view).addEventListener('click', (e) => {
      const c = e.target.closest('.qcell');
      if (!c) return;
      const n = Number(c.dataset.n), q = byNum[n], given = sub.answers[n], isWrong = wrongSet.has(n), isChoice = qt[n - 1] === 'c';
      const shown = given ? (isChoice ? given.toUpperCase() : given) : null;
      detail.innerHTML = `<div class="page-in rounded-2xl border ${isWrong ? 'border-bad/30 bg-bad/5' : 'border-ok/30 bg-ok/5'} p-3.5">
        <div class="mb-2 flex items-center gap-2"><span class="mono text-sm font-extrabold">${n}-savol</span>
          ${isWrong ? badge(given ? 'Xato' : 'Javobsiz', given ? 'bad' : 'muted', given ? 'x' : 'circle-help') : badge("To'g'ri", 'ok', 'check')}</div>
        ${q?.text ? `<div class="qtext math mb-2.5 text-sm">${esc(q.text)}</div>` : ''}
        ${q?.options && isChoice ? `<div class="mb-2.5 space-y-1.5">${Object.entries(q.options).map(([L, t]) => {
          const mine = given === L.toLowerCase();
          return `<div class="opt !min-h-[44px] ${mine ? (isWrong ? 'bad' : 'ok') : ''}"><span class="letter">${L}</span><span class="qtext math min-w-0 flex-1 text-sm">${esc(t)}</span></div>`;
        }).join('')}</div>` : ''}
        <div class="text-sm"><span class="text-muted">Sizning javobingiz:</span> <b class="mono ${isWrong ? 'text-bad' : 'text-ok'}">${shown ? esc(shown) : '—'}</b></div>
        ${isWrong ? `<div class="mt-1 text-xs text-muted">To'g'ri javob test yakunlangandan keyin ko'rinadi.</div>` : ''}</div>`;
      renderMath(detail);
      haptic();
    });
  }
}
