// Testni yechish: savol matni bilan (KaTeX) yoki faqat javob varaqasi. Yopishqoq savollar navigatori, jonli taymer, natija halqasi.
import {
  $, $$, ApiError, LETTERS, api, confirmDialog, esc, fmtDate, fmtNum, getMe, go, haptic, hideMainButton, mainButton, onLeave, pageHeader,
  reload, renderMath, toast, updateMainButton,
} from '../core.js';
import { animateRings, badge, confetti, countdown, emptyState, icon, iconBox, ring } from '../ui.js';
import { bindOtp, otpHtml } from '../otp.js';
import { closeMathKb, openMathKb, renderPreview } from '../mathkb.js';
import { startGuard } from '../guard.js';

// ───────────── imtihon ko'rinishi: bordo sahifa, logo, oltin taymer, har safar bitta savol ─────────────
function examOn(view) {
  document.documentElement.classList.add('exam-on');
  view.classList.add('exam');
  onLeave(() => { document.documentElement.classList.remove('exam-on'); view.classList.remove('exam'); });
}
const examHead = (test, sub) => `<header class="ex-top"><img src="img/ibratli-216.webp" alt="" width="72" height="72">
  <div class="min-w-0"><div class="ex-eyebrow">IBRATLI STUDY</div><h1 class="ex-title">${esc(test.title)}</h1>
  <p class="ex-sub">${sub}</p></div></header>`;

export default async function solve(view, code) {
  if (!code) return codeForm(view);
  let data;
  try {
    data = await api('GET', `/tests/by-code/${encodeURIComponent(code)}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return notFound(view, code);
    throw e;
  }
  const { test, questions, access, submission, attempt, retake } = data;
  if (submission && !(access.ok && attempt)) return showResult(view, test, submission, true, data.review, questions, retake);
  if (!access.ok) {
    view.innerHTML = pageHeader(esc(test.title), `Kod: <span class="mono">${test.code}</span>`) + emptyState({
      art: 'lock', title: "Testni yechib bo'lmaydi", text: esc(access.reason),
      cta: `<button class="btn btn-ghost" data-go="">${icon('house', 18)} Bosh sahifa</button>`,
    });
    return;
  }
  if (data.needs_start) return startScreen(view, test, access, retake, data.expired_before);
  renderSheet(view, test, questions, access, attempt);
}

// ───────────── boshlashdan oldingi ekran: vaqt «Boshlash» bosilganda ketadi ─────────────
function startScreen(view, test, access, retake, expiredBefore = false) {
  const min = test.time_limit_min;
  const dur = min % 60 === 0 ? `${min / 60} soat` : `${min} daqiqa`;
  examOn(view);
  view.innerHTML = examHead(test, `${test.question_count} ta savol · ${dur} · kod <span class="mono">${test.code}</span>`) + `
    <section class="ex-card ex-start">
      <h2 class="ex-h2">Topshiriqqa tayyorlaning</h2>
      ${expiredBefore ? `<div class="ex-note !mb-0">${icon('alarm-clock', 16)} Oldingi safar testni boshlagansiz, lekin vaqt tugab, javoblar yuborilmagan — bu urinish <b>sarflangan</b> hisoblanadi. Yangi urinishda vaqt yangidan sanaladi.</div>` : ''}
      <ul class="ex-list">
        <li>${icon('timer', 18)}<span>«Boshlash»ni bosgan zahoti <b>${dur}</b> sanaladi va to'xtatib bo'lmaydi — ilovadan chiqib ketsangiz ham ketaveradi.</span></li>
        <li>${icon('send', 18)}<span>Vaqt tugasa, belgilangan javoblaringiz <b>avtomatik yuboriladi</b>.</span></li>
        <li>${icon('info', 18)}<span>${test.max_attempts > 1
          ? `Urinishlar: <b>${(retake?.used || 0) + 1}/${test.max_attempts}</b> — eng yaxshi natijangiz hisobga olinadi.`
          : 'Har bir testga faqat <b>1 marta</b> javob berish mumkin.'}</span></li>
        <li>${icon('eye', 18)}<span>Sahifadan chiqsangiz, savollar yopiladi va bu natijada ko'rsatiladi.</span></li>
        ${test.deadline ? `<li>${icon('alarm-clock', 18)}<span>Test muddati: <b>${fmtDate(test.deadline)}</b>${access.late ? ' · ' + badge('Kechikkan', 'warn') : ''}${test.accept_late && test.close_at ? `<br>Kechikib topshirish <b>${fmtDate(test.close_at)}</b> gacha (kechikkan deb belgilanadi)` : ''}</span></li>` : ''}
      </ul>
      <button class="ex-btn" id="begin">${icon('play', 18)} Boshlash</button>
    </section>`;
  const b = $('#begin', view);
  b.onclick = async () => {
    b.disabled = true;
    try {
      const { attempt, questions } = await api('POST', `/tests/by-code/${test.code}/start`);
      haptic('success');
      renderSheet(view, test, questions, access, attempt);
    } catch (e) {
      b.disabled = false; haptic('error'); toast(e.message, 'bad');
    }
  };
}

// ───────────── kod kiritish ─────────────
function codeForm(view) {
  view.innerHTML = pageHeader('Test yechish', 'Ustozingiz bergan kodni kiriting') + `
    <div class="card p-5">
      <div class="mb-4 flex items-center gap-3">${iconBox('key-round', 'blue', 22)}<div><div class="text-[15px] font-bold">Test kodi</div><div class="text-xs text-muted">6 xonali raqam</div></div></div>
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
    art: 'notfound', title: 'Bunday test yo\'q', text: `<span class="mono font-semibold text-fg">${esc(code)}</span> kodli test topilmadi. Kodni tekshirib, qayta kiriting.`,
    cta: `<button class="btn btn-primary" data-go="solve">${icon('refresh-cw', 18)} Qayta kiritish</button>`,
  });
}

// ───────────── yechish ─────────────
function renderSheet(view, test, questions, access, attempt) {
  const qt = test.question_types;
  const total = qt.length;
  const byNum = Object.fromEntries((questions || []).map((q) => [q.num, q]));
  // Javoblar aynan shu urinishga bog'lanadi: bitta telefondagi boshqa o'quvchiga yoki keyingi urinishga o'tib qolmasin
  const storePrefix = `ans_${test.code}`;
  const storeKey = attempt ? `${storePrefix}_${attempt.started_at}` : storePrefix;
  try { Object.keys(localStorage).filter((k) => k.startsWith(storePrefix) && k !== storeKey).forEach((k) => localStorage.removeItem(k)); } catch { /* */ }
  let answers = {};
  try { answers = JSON.parse(localStorage.getItem(storeKey) || '{}'); } catch { answers = {}; }

  const save = () => { try { localStorage.setItem(storeKey, JSON.stringify(answers)); } catch { /* */ } };
  const has = (n) => Boolean(String(answers[n] || '').trim());
  const answered = () => Array.from({ length: total }, (_, i) => i + 1).filter(has).length;
  const btnText = () => `Yuborish · ${answered()}/${total}`;

  const choiceRow = (n) => {
    const count = Number(test.options_count[n - 1]) || 5;
    return LETTERS.slice(0, count).split('').map((L) =>
      `<button class="chip ${answers[n] === L.toLowerCase() ? 'on' : ''}" data-q="${n}" data-v="${L.toLowerCase()}">${L}</button>`).join('');
  };
  // Ochiq javob: odatda telefonning o'z klaviaturasi; chekkadagi «∑» tugmasi matematik klaviaturani yoqadi
  // (yoqilganda maydon faqat o'qiladi va telefon klaviaturasi chiqmaydi)
  const mathMode = {};
  const openField = (n) => (mathMode[n]
    ? `<div class="input math-input flex min-h-[52px] flex-1 items-center justify-center" data-open="${n}" role="button" tabindex="0"></div>`
    : `<input class="input flex-1" data-open="${n}" value="${esc(answers[n] || '')}" placeholder="Javobni yozing" autocomplete="off" autocapitalize="off" maxlength="100">`);
  const openInput = (n) => `<div class="oq flex items-center gap-2" data-oq="${n}">${openField(n)}
    <button type="button" class="mk-toggle ${mathMode[n] ? 'on' : ''}" data-mtoggle="${n}" aria-label="Matematik klaviatura" title="Matematik klaviatura">${icon('sigma', 22)}</button></div>`;
  const mountMath = (root) => $$('.math-input', root).forEach((el) => renderPreview(el, answers[el.dataset.open] || '', 'Javobni kiriting'));

  const questionCard = (n) => {
    const q = byNum[n] || {};
    const isChoice = qt[n - 1] === 'c';
    const opts = q.options || {};
    return `<div class="ex-q qcard" id="q-${n}">
      <div class="mb-3 flex items-center gap-2"><span class="ex-num mono">${n}</span>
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
      <div class="flex items-center gap-3"><span class="mono w-7 shrink-0 text-right text-sm font-bold text-muted">${n}</span>
      ${qt[n - 1] === 'c' ? `<div class="flex flex-1 flex-wrap gap-1.5">${choiceRow(n)}</div>` : `<div class="flex-1">${openInput(n)}</div>`}</div></div>`;

  const nums = Array.from({ length: total }, (_, i) => i + 1);
  const hasDeadline = Boolean(test.deadline);
  const paged = Boolean(test.has_text);   // matnli test — har safar bitta savol; faqat javob varaqasi — ro'yxat
  examOn(view);
  view.innerHTML = examHead(test, `${total} ta savol · kod <span class="mono">${test.code}</span>`) + `
    <div class="ex-bar">
      ${hasDeadline || attempt ? `<div class="ex-timer mono" id="timer">${icon('timer', 20)}<span data-t>--:--:--</span></div>` : ''}
      <div class="ex-prog"><small id="prog">Javob berilgan: 0 / ${total}</small><div class="ex-track"><i id="progbar"></i></div></div>
      <button class="ex-btn ex-btn-sm" id="finish" type="button">Yakunlash</button>
    </div>
    <div class="ex-note">${attempt ? `Vaqt: <b>${test.time_limit_min} daqiqa</b> — tugasa javoblar avtomatik yuboriladi. ` : ''}${hasDeadline ? `Tugash vaqti: <b>${fmtDate(test.deadline)}</b>${access.late ? ' · ' + badge('Kechikkan', 'warn') : ''}. ` : ''}${test.max_attempts > 1 ? 'Urinishlar soni: <b>' + test.max_attempts + ' tagacha</b>.' : 'Har bir testga faqat <b>1 marta</b> javob berish mumkin.'}</div>
    ${paged
      ? `<div id="qpages">${nums.map(questionCard).join('')}</div>
         <div class="ex-nav"><button class="ex-btn ex-ghost" id="prevQ" type="button">${icon('arrow-left', 18)} Oldingi</button><button class="ex-btn ex-ghost" id="nextQ" type="button">Keyingi ${icon('arrow-right', 18)}</button></div>
         <div class="ex-dots" id="qnav">${nums.map((n) => `<button class="qn" data-n="${n}" aria-label="${n}-savol">${n}</button>`).join('')}</div>`
      : `<div class="ex-card divide-y divide-line px-3.5">${nums.map(sheetRow).join('')}</div>
         <div class="ex-dots" id="qnav" hidden>${nums.map((n) => `<button class="qn" data-n="${n}">${n}</button>`).join('')}</div>`}`;

  renderMath(view);
  mountMath(view);

  // ── navigator holati ──
  const chips = Object.fromEntries($$('.qn', view).map((c) => [c.dataset.n, c]));
  let curN = 1;
  const syncNav = () => {
    nums.forEach((n) => chips[n].classList.toggle('done', has(n)));
    const a = answered();
    $('#prog', view).textContent = `Javob berilgan: ${a} / ${total}`;
    $('#progbar', view).style.width = `${(a / total) * 100}%`;
    updateMainButton(btnText(), a === 0);
  };
  const goQ = (n, scroll = true) => {
    curN = Math.max(1, Math.min(total, n));
    nums.forEach((k) => {
      chips[k].classList.toggle('cur', k === curN);
      if (paged) document.getElementById(`q-${k}`).hidden = k !== curN;
    });
    if (paged) {
      $('#prevQ', view).disabled = curN === 1;
      $('#nextQ', view).innerHTML = curN === total ? `Yakunlash ${icon('check', 18)}` : `Keyingi ${icon('arrow-right', 18)}`;
    }
    if (scroll) window.scrollTo({ top: 0, behavior: 'smooth' });
  };
  syncNav();
  if (paged) {
    goQ(1, false);
    $('#qnav', view).addEventListener('click', (e) => { const c = e.target.closest('.qn'); if (c) goQ(Number(c.dataset.n)); });
    $('#prevQ', view).onclick = () => goQ(curN - 1);
    $('#nextQ', view).onclick = () => (curN === total ? finishBtn() : goQ(curN + 1));
  }

  // ── yuborish (qo'lda yoki vaqt tugaganda avtomatik) ──
  // Halollik himoyasi: ilovadan chiqishni sanash, nusxalashga to'siq, suv belgisi (faqat vaqtli urinish davomida)
  const guard = attempt ? startGuard(view, `guard_${test.code}_${attempt.started_at}`) : null;
  if (guard) onLeave(() => guard.stop());

  const RETRY_MS = 40_000;   // server vaqt tugagach yana 45 soniya qabul qiladi
  let sending = false, autoDue = false, netFailed = false;
  const send = async (auto) => {
    if (sending) { autoDue = autoDue || auto; return; }   // qo'sh bosish / qo'lda yuborish paytida vaqt tugashi
    sending = true;
    $('#finish', view).disabled = true;
    try { await submit(auto); } finally {
      sending = false;
      const f = $('#finish', view); if (f) f.disabled = false;
    }
    if (autoDue && view.isConnected && $('#finish', view)) { autoDue = false; await send(true); }
  };
  const submit = async (auto) => {
    closeMathKb();
    const clean = Object.fromEntries(Object.entries(answers).filter(([, v]) => String(v || '').trim()));
    if (auto && !Object.keys(clean).length) {
      hideMainButton();
      view.innerHTML = pageHeader(esc(test.title), `Kod: <span class="mono">${test.code}</span>`) + emptyState({
        art: 'lock', title: 'Vaqt tugadi', text: 'Birorta javob belgilanmagan edi, shuning uchun natija yo\'q.',
        cta: `<button class="btn btn-ghost" data-go="">${icon('house', 18)} Bosh sahifa</button>`,
      });
      return;
    }
    const until = Date.now() + RETRY_MS;
    try {
      let submission;
      for (;;) {
        try {
          ({ submission } = await api('POST', `/tests/by-code/${test.code}/submit`, { answers: clean, away: guard?.payload() }));
          break;
        } catch (e) {
          const temporary = e.status === 0 || e.status === 429 || e.status >= 500;
          netFailed = netFailed || temporary;
          if (!auto || !temporary || Date.now() > until) throw e;
          toast("Vaqt tugadi. Internet yo'q — javoblar qayta yuborilmoqda, ilovani yopmang", 'bad');
          await new Promise((r) => { setTimeout(r, 2500); });
        }
      }
      try { localStorage.removeItem(storeKey); } catch { /* */ }
      guard?.stop(true);
      haptic('success');
      if (auto) toast('Vaqt tugadi — javoblaringiz avtomatik yuborildi', 'ok');
      if (!view.isConnected) return;
      showResult(view, test, submission, false, false, questions, { allowed: submission.attempts_left > 0, used: submission.attempt_no, max: submission.max_attempts });
    } catch (e) {
      haptic('error');
      toast(e.message, 'bad');
      // Vaqt tugagan yoki javob oldingi so'rovda yetib borgan bo'lishi mumkin — haqiqiy holatni serverdan olamiz
      if (view.isConnected && (auto || (netFailed && e.status >= 400 && e.status < 500 && e.status !== 429))) reload();
    }
  };

  // ── taymer: boshlanganidan 1 soat (server vaqti bo'yicha, qurilma soati og'ishini hisobga olib) ──
  if (attempt) {
    const skew = new Date(attempt.expires_at).getTime() - new Date(attempt.server_now).getTime();
    // setTimeout: vaqt allaqachon tugagan bo'lsa, countdown shu zahoti chaqiradi — sahifa avval to'liq tayyor bo'lsin
    onLeave(countdown($('#timer', view), new Date(Date.now() + skew).toISOString(), () => setTimeout(() => send(true), 0)));
  } else if (hasDeadline && !access.late) {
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
    const tg = e.target.closest('[data-mtoggle]');
    if (tg) {   // telefon klaviaturasi ↔ matematik klaviatura
      const n = tg.dataset.mtoggle, box = tg.closest('.oq');
      mathMode[n] = !mathMode[n];
      document.activeElement?.blur?.();
      closeMathKb();
      box.outerHTML = openInput(n);
      const fresh = view.querySelector(`.oq[data-oq="${n}"]`);
      mountMath(fresh);
      haptic();
      if (mathMode[n]) openMathKb2(fresh.querySelector('.math-input'), n);
      else fresh.querySelector('input')?.focus();
      return;
    }
    const m = e.target.closest('.math-input');
    if (m) openMathKb2(m, m.dataset.open);
  });
  function openMathKb2(m, n) {
    m.classList.add('!border-accent');
    openMathKb({
      value: answers[n] || '',
      onChange: (v) => { answers[n] = v; renderPreview(m, v, 'Javobni kiriting'); save(); syncNav(); },
      onClose: () => m.classList.remove('!border-accent'),
    });
    setTimeout(() => m.scrollIntoView({ block: 'center', behavior: 'smooth' }), 60);
  }
  view.addEventListener('focusin', (e) => { if (e.target.matches?.('input[data-open]')) closeMathKb(); });
  view.addEventListener('input', (e) => {
    const n = e.target.dataset?.open;
    if (n && e.target.tagName === 'INPUT') { answers[n] = e.target.value; save(); syncNav(); }
  });
  onLeave(closeMathKb);

  async function finishBtn() {
    closeMathKb();
    const missing = total - answered();
    const note = test.max_attempts > 1 ? 'Eng yaxshi natijangiz hisobga olinadi.' : "Qayta yuborib bo'lmaydi.";
    const ok = await confirmDialog(missing
      ? `${missing} ta savol javobsiz qoldi. Baribir yuborasizmi? ${note}`
      : `Javoblarni yuborasizmi? ${note}`);
    if (!ok) return;
    await send(false);
  }
  $('#finish', view).onclick = finishBtn;
  mainButton(view, btnText(), finishBtn, { disabled: answered() === 0 });
}

// ───────────── natija ekrani ─────────────
function showResult(view, test, sub, already, review, questions, retake) {
  hideMainButton();
  closeMathKb();
  const qt = test.question_types;
  const total = sub.total;
  const score = fmtNum(sub.correct + (sub.bonus || 0));
  const wrong = sub.wrong;                               // null — ustoz xatolarni ko'rsatishni o'chirgan
  const wrongSet = new Set(wrong || []);
  const unanswered = wrong ? wrong.filter((n) => !sub.answers[n]).length : 0;
  const byNum = Object.fromEntries((questions || []).map((q) => [q.num, q]));

  examOn(view);
  const mmss = (sec) => `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;
  const pct = sub.percent;
  const level = pct >= 86 ? "A'lo" : pct >= 71 ? 'Yaxshi' : pct >= 56 ? 'Qoniqarli' : 'Qoniqarsiz';
  const okCount = wrong ? total - wrong.length : Math.round((pct / 100) * total);
  view.innerHTML = examHead(test, `${already ? 'Siz bu testni yechgansiz' : 'Javobingiz qabul qilindi'} · kod <span class="mono">${test.code}</span>`) + `
    <section class="ex-card ex-result">
      <h2 class="ex-res-title">Natija</h2>
      <p class="ex-res-who"><span id="resWho"></span>${sub.duration_s != null ? `sarflangan vaqt: ${mmss(sub.duration_s)}` : fmtDate(sub.submitted_at)}</p>
      ${ring(pct, { size: 196, stroke: 14, sub: '<span class="ex-res-lbl">O\'ZLASHTIRISH</span>' })}
      <span class="ex-level">${level}</span>
      ${wrong ? `<div class="ex-stats">
        <div class="ex-stat ok"><b>${okCount}</b><span>to'g'ri javob</span></div>
        <div class="ex-stat bad"><b>${wrong.length}</b><span>xato javob</span></div></div>` : ''}
      <p class="ex-res-ball">To'plangan ball: <b>${score} / ${total}</b></p>
      <div class="flex flex-wrap items-center justify-center gap-2">
        ${sub.bonus ? badge(`${sub.bonus > 0 ? '+' : ''}${fmtNum(sub.bonus)} bonus`, 'accent', 'sparkles') : ''}
        ${sub.late ? badge('Kechikkan', 'warn', 'alarm-clock') : ''}
        ${retake && retake.max > 1 ? badge(`Urinish ${retake.used}/${retake.max}`, 'accent', 'repeat') : ''}
        ${unanswered ? badge(`${unanswered} javobsiz`, 'muted', 'circle-help') : ''}
      </div>
      ${wrong && wrong.length ? `<div class="ex-wrongs"><div>Xato qilingan savollar:</div><div>${wrong.map((n) => `<b>${n}</b>`).join('')}</div></div>`
        : wrong ? '<div class="ex-wrongs ex-allok">Barcha savollar to\'g\'ri yechilgan!</div>' : ''}
    </section>
    ${retake?.allowed ? `<section class="ex-card mt-3"><div class="ex-h2 !text-[17px]">Natijadan qoniqmadingizmi?</div>
      <p class="ex-note !mb-3 !mt-1">Yana <b>${retake.max - retake.used} ta</b> urinish bor. Eng yaxshi natijangiz hisobga olinadi${sub.best_percent !== undefined && retake.used > 1 ? ` (hozirgi eng yaxshi: ${fmtNum(sub.best_percent)}%)` : ''}.</p>
      <button class="ex-btn w-full" id="retake">${icon('repeat', 18)} Qayta urinish</button></section>` : ''}

    ${wrong ? `<section class="ex-card mt-3">
      <div class="mb-3 flex items-center justify-between"><div class="flex items-center gap-2 text-[15px] font-bold">${icon('layout-grid', 18)} Savollar xaritasi</div>
        <span class="text-xs text-muted">bosing — tahlil</span></div>
      <div class="qmap" id="qmap">${Array.from({ length: total }, (_, i) => i + 1).map((n) =>
        `<button class="qcell ${wrongSet.has(n) ? (sub.answers[n] ? 'bad' : 'na') : 'ok'}" data-n="${n}">${n}</button>`).join('')}</div>
      <div id="qdetail" class="mt-3"></div>
    </section>` : `<div class="ex-card mt-3 flex items-start gap-3 text-sm">${icon('eye', 18)}<span class="ex-note !m-0">Ustoz xatolarni ko'rsatishni o'chirgan. To'g'ri javoblar test yakunlangandan keyin ochiladi.</span></div>`}

    ${review ? `<button class="ex-btn mt-3 w-full" data-go="review/${test.id}">${icon('list-checks', 18)} To'g'ri javoblar va xatolarim</button>`
      : `<div class="ex-note mt-3 flex items-start gap-2.5">${icon('lock', 16)}<span>To'g'ri javoblar ustoz testni yakunlagandan keyin «Natijalarim» bo'limida ko'rinadi.</span></div>`}
    <div class="mt-3 grid grid-cols-2 gap-3">
      <button class="ex-btn ex-ghost" data-go="results">${icon('chart-column', 18)} Natijalarim</button>
      <button class="ex-btn ex-ghost" data-go="">${icon('house', 18)} Bosh sahifa</button>
    </div>`;
  getMe().then((me) => { const w = view.querySelector('#resWho'); if (w && me?.name) w.textContent = `${me.name.toUpperCase()} · `; }).catch(() => {});

  animateRings(view);
  $('#retake', view)?.addEventListener('click', () => { startScreen(view, test, { late: false }, retake); window.scrollTo(0, 0); });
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
        <div class="mb-2 flex items-center gap-2"><span class="mono text-sm font-bold">${n}-savol</span>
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
