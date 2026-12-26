// Xatolar ustida ishlash: yakunlangan testlardagi xato savollarni qayta yechish. Natija va reytingga ta'sir qilmaydi.
import { $, $$, LETTERS, api, esc, go, haptic, onLeave, pageHeader, renderMath, toast } from '../core.js';
import { animateRings, badge, confetti, emptyState, icon, iconBox, ring } from '../ui.js';
import { closeMathKb, openMathKb, renderPreview } from '../mathkb.js';

const homeBtn = `<button class="btn btn-ghost" data-go="">${icon('house', 18)} Bosh sahifa</button>`;

/** practice — ro'yxat; practice/all — hammasidan aralash; practice/<test_id> — bitta testdan. */
export default async function practice(view, scope) {
  return scope ? session(view, scope) : overview(view);
}

// ───────────── ro'yxat ─────────────
async function overview(view) {
  const { tests, left, total } = await api('GET', '/my/practice');
  const head = pageHeader('Xatolar ustida ishlash', "Natijangiz va reytingga ta'sir qilmaydi");
  if (!tests.length) {
    view.innerHTML = head + emptyState({
      art: 'tests', title: "Hozircha xato savol yo'q",
      text: "Ustoz testni yakunlagach, xato qilgan savollaringiz shu yerda paydo bo'ladi. Faqat savol matni bor testlar ko'rinadi.", cta: homeBtn,
    });
    return;
  }
  const fixed = total - left;
  view.innerHTML = `${head}
    <div class="card mb-3 p-4">
      <div class="flex items-end justify-between">
        <div><div class="text-xs font-medium text-muted">Qolgan xatolar</div><div class="mono mt-1 text-[34px] font-bold leading-none ${left ? 'text-bad' : 'text-ok'}">${left}</div></div>
        <div class="text-right"><div class="mono text-[26px] font-bold leading-none text-ok">${fixed}</div><div class="mt-1 text-xs font-medium text-muted">to'g'rilangan</div></div>
      </div>
      <div class="bar mt-4"><i style="width:${(fixed / total) * 100}%;background:rgb(var(--ok))"></i></div>
      ${left ? `<button class="btn btn-primary mt-4 w-full" data-go="practice/all">${icon('play', 18)} Mashqni boshlash</button>`
        : '<div class="mt-3 text-sm font-semibold text-ok">Barcha xatolaringizni to\'g\'riladingiz!</div>'}
    </div>
    <div class="space-y-2.5">${tests.map((t) => `
      <${t.left ? `button data-go="practice/${t.test_id}"` : 'div'} class="card flex w-full items-center gap-3.5 p-3.5 text-left">
        ${iconBox(t.left ? 'target' : 'check', t.left ? 'rose' : 'emerald', 20)}
        <span class="min-w-0 flex-1"><span class="block truncate text-[15px] font-semibold">${esc(t.title)}</span>
          <span class="block truncate text-xs text-muted">${t.total - t.left}/${t.total} to'g'rilangan</span></span>
        ${t.left ? `${badge(`${t.left} ta`, 'bad')}<span class="text-muted">${icon('chevron-right', 18)}</span>` : ''}
      </${t.left ? 'button' : 'div'}>`).join('')}</div>`;
}

// ───────────── mashq: har safar bitta savol, javobdan keyin darhol tahlil ─────────────
async function session(view, scope) {
  onLeave(closeMathKb);
  const { questions, left } = await api('GET', `/my/practice/questions${scope === 'all' ? '' : `?test_id=${encodeURIComponent(scope)}`}`);
  const total = questions.length;
  if (!total) {
    view.innerHTML = pageHeader('Xatolar ustida ishlash') + emptyState({
      art: 'tests', title: "Mashq uchun savol qolmadi", text: "Bu yerdagi xatolarning hammasini to'g'rilagansiz.", cta: homeBtn,
    });
    return;
  }
  let i = 0, ok = 0, answer = '', result = null, busy = false, math = false;

  const optionRows = (q) => {
    const entries = Object.entries(q.options || {});
    const cls = (l) => (result ? (result.answer.includes(l) ? 'ok' : l === answer ? 'bad' : '') : l === answer ? 'on' : '');
    if (!entries.length) {
      return `<div class="flex flex-wrap gap-2">${LETTERS.slice(0, q.options_count || 5).split('').map((L) =>
        `<button class="chip ${cls(L.toLowerCase())}" data-v="${L.toLowerCase()}">${L}</button>`).join('')}</div>`;
    }
    return `<div class="space-y-2">${entries.map(([L, t]) => `<button class="opt ${cls(L.toLowerCase())}" data-v="${L.toLowerCase()}">
      <span class="letter">${L}</span><span class="qtext math min-w-0 flex-1 text-[15px]">${esc(t)}</span></button>`).join('')}</div>`;
  };
  const openRow = () => (result
    ? `<div class="rounded-xl bg-fg/[.05] p-2.5"><div class="text-[11px] font-medium text-muted">Sizning javobingiz</div><b class="mono text-[15px] ${result.correct ? 'text-ok' : 'text-bad'}">${esc(answer.trim() || '—')}</b></div>`
    : `<div class="oq flex items-center gap-2">${math
      ? '<div class="input math-input flex min-h-[52px] flex-1 items-center justify-center" role="button" tabindex="0"></div>'
      : `<input class="input flex-1" id="open" value="${esc(answer)}" placeholder="Javobni yozing" autocomplete="off" autocapitalize="off" maxlength="100">`}
      <button type="button" class="mk-toggle ${math ? 'on' : ''}" id="mtoggle" aria-label="Matematik klaviatura" title="Matematik klaviatura">${icon('sigma', 22)}</button></div>`);
  const verdict = (q) => (!result ? '' : `<div class="page-in mt-3 rounded-2xl border ${result.correct ? 'border-ok/30 bg-ok/5' : 'border-bad/30 bg-bad/5'} p-3.5" role="status">
      <div>${result.correct ? badge("To'g'ri! Xato to'g'rilandi", 'ok', 'check') : badge(answer.trim() ? 'Xato' : 'Javobsiz', 'bad', 'x')}</div>
      ${result.correct ? '' : `<div class="mt-2 text-sm"><span class="text-muted">To'g'ri javob:</span> <b class="mono text-ok">${esc(q.type === 'choice' ? result.answer.join(', ').toUpperCase() : result.answer.join(' | '))}</b></div>
        <div class="mt-1 text-xs text-muted">Bu savol ro'yxatda qoladi, keyinroq yana yechib ko'rasiz.</div>`}</div>`);

  const sync = () => { const b = $('#check', view); if (b) b.disabled = busy || !answer.trim(); };
  const draw = () => {
    const q = questions[i];
    closeMathKb();
    view.innerHTML = pageHeader('Xatolar ustida ishlash', esc(q.title)) + `
      <div class="mb-3"><div class="mb-1.5 flex justify-between text-xs font-semibold text-muted"><span>${i + 1} / ${total}</span><span class="text-ok">${ok} ta to'g'rilandi</span></div>
        <div class="bar"><i style="width:${((i + (result ? 1 : 0)) / total) * 100}%;background:rgb(var(--accent))"></i></div></div>
      <div class="card qcard p-4">
        <div class="mb-3 flex items-center gap-2">${badge(`${q.num}-savol`, 'muted')}${q.type === 'open' ? badge('Ochiq savol', 'accent', 'square-pen') : ''}</div>
        ${q.text ? `<div class="qtext math mb-4 text-[15px]">${esc(q.text)}</div>` : '<div class="mb-4 text-sm text-muted">Bu savolning matni kiritilmagan.</div>'}
        ${q.type === 'choice' ? optionRows(q) : openRow()}
        ${verdict(q)}
      </div>
      <div class="mt-3 flex gap-2.5">${result
        ? `<button class="btn btn-primary w-full" id="next">${i + 1 === total ? 'Yakunlash' : 'Keyingi savol'} ${icon('arrow-right', 18)}</button>`
        : `<button class="btn btn-ghost flex-1" id="skip">Bilmayman</button><button class="btn btn-primary flex-1" id="check">${icon('check', 18)} Tekshirish</button>`}</div>`;
    renderMath(view);
    const m = $('.math-input', view);
    if (m) renderPreview(m, answer, 'Javobni kiriting');
    sync();
  };

  const check = async () => {
    if (busy || result) return;
    busy = true;
    closeMathKb();
    $$('#check, #skip', view).forEach((b) => { b.disabled = true; });
    const q = questions[i];
    try {
      const r = await api('POST', '/my/practice/check', { test_id: q.test_id, num: q.num, answer: answer.trim() });
      if (!view.isConnected) return;
      result = r;
      if (r.correct) ok += 1;
      haptic(r.correct ? 'success' : 'error');
      draw();
    } catch (e) {
      haptic('error'); toast(e.message, 'bad');
      const s = $('#skip', view); if (s) s.disabled = false;
    } finally { busy = false; sync(); }
  };

  const finish = () => {
    const rest = left - ok;
    view.innerHTML = pageHeader('Mashq tugadi') + `
      <div class="card p-5 text-center">
        <div class="flex justify-center">${ring((ok / total) * 100, { size: 150, stroke: 12 })}</div>
        <div class="mt-4 text-lg font-bold">${total} ta savoldan ${ok} tasi to'g'rilandi</div>
        <div class="mt-1 text-sm text-muted">${rest ? `Yana ${rest} ta xato savol qoldi.` : 'Barcha xatolar to\'g\'rilandi!'}</div>
        <div class="mt-5 flex flex-wrap justify-center gap-2">${rest ? `<button class="btn btn-primary" id="again">${icon('repeat', 18)} Yana mashq qilish</button>` : ''}${homeBtn}</div>
      </div>`;
    animateRings(view);
    if (!rest) confetti();
    $('#again', view)?.addEventListener('click', () => go(`practice/${scope}`, { replace: true }));
    window.scrollTo(0, 0);
  };

  const openKb = () => {
    const m = $('.math-input', view);
    m.classList.add('!border-accent');
    openMathKb({
      value: answer,
      onChange: (v) => { answer = v; renderPreview(m, v, 'Javobni kiriting'); sync(); },
      onClose: () => m.classList.remove('!border-accent'),
    });
    setTimeout(() => m.scrollIntoView({ block: 'center', behavior: 'smooth' }), 60);
  };

  view.addEventListener('click', (e) => {
    if (e.target.closest('#next')) {
      i += 1; answer = ''; result = null; math = false;
      if (i === total) finish(); else { draw(); window.scrollTo(0, 0); }
      return;
    }
    if (busy || result) return;
    const v = e.target.closest('[data-v]');
    if (v) {
      answer = answer === v.dataset.v ? '' : v.dataset.v;
      $$('[data-v]', view).forEach((x) => x.classList.toggle('on', x.dataset.v === answer));
      haptic(); sync();
      return;
    }
    if (e.target.closest('#check')) { check(); return; }
    if (e.target.closest('#skip')) { answer = ''; check(); return; }
    if (e.target.closest('#mtoggle')) {
      math = !math;
      document.activeElement?.blur?.();
      draw(); haptic();
      if (math) openKb(); else $('#open', view)?.focus();
      return;
    }
    if (e.target.closest('.math-input')) openKb();
  });
  view.addEventListener('input', (e) => { if (e.target.id === 'open') { answer = e.target.value; sync(); } });
  view.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.id === 'open' && answer.trim()) check(); });
  draw();
}
