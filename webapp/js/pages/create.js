// Test tuzish — 1-bosqich: nom, soni, klaviatura, sozlamalar; 2-bosqich: har savolga javob.
import { $, $$, LETTERS, api, esc, haptic, mainButton, pageHeader, toast, updateMainButton } from '../core.js';
import { bindSettings, defaultSettings, settingsHtml, settingsPayload } from '../forms.js';
import { icon } from '../ui.js';
import { createdScreen } from './created.js';

const DRAFT_KEY = 'create_draft_v1';
const PAGE = 50;
const CHIPS = [1, 3, 5, 10, 20, 30];

function loadDraft() {
  try { return JSON.parse(localStorage.getItem(DRAFT_KEY)); } catch { return null; }
}

const steps = (n) => `<div class="mb-4 flex items-center gap-2"><span class="text-xs font-semibold text-muted">${n}-bosqich / 2</span>
  <div class="flex flex-1 gap-1.5"><i class="h-1.5 flex-1 rounded-full bg-accent"></i><i class="h-1.5 flex-1 rounded-full ${n === 2 ? 'bg-accent' : 'bg-fg/10'}"></i></div></div>`;

export default async function create(view) {
  const { groups } = await api('GET', '/groups');
  const st = loadDraft() || { step: 1, title: '', count: 10, kb: 'normal', page: 0, questions: [], ...defaultSettings() };
  const save = () => { try { localStorage.setItem(DRAFT_KEY, JSON.stringify(st)); } catch { /* */ } };
  const ctx = { view, st, groups, save };
  st.step === 2 ? step2(ctx) : step1(ctx);
}

function step1(ctx) {
  const { view, st, groups, save } = ctx;
  view.innerHTML = pageHeader('Yangi test', "Asosiy ma'lumotlar") + steps(1) + `
    <div class="card mb-3 space-y-4 p-4">
      <div><label class="label">Test nomi</label>
        <input class="input" id="f-title" maxlength="100" placeholder="Masalan: Kvadrat tenglamalar" value="${esc(st.title)}"></div>
      <div><label class="label">Savollar soni (1–1000)</label>
        <input class="input mono" id="f-count" type="number" inputmode="numeric" min="1" max="1000" value="${st.count}">
        <div class="mt-2.5 flex flex-wrap gap-2">${CHIPS.map((c) => `<button class="chip mono ${st.count === c ? 'on' : ''}" data-count="${c}">${c}</button>`).join('')}</div></div>
      <div><label class="label">Klaviatura turi</label>
        <div class="grid grid-cols-2 gap-2.5">
          <button class="opt flex-col !items-start !gap-1.5 ${st.kb === 'normal' ? 'on' : ''}" data-kb="normal"><span class="text-accent">${icon('pencil', 20)}</span><span class="text-sm font-semibold">Oddiy</span><span class="text-[11px] leading-snug text-muted">Matn va raqamlar</span></button>
          <button class="opt flex-col !items-start !gap-1.5 ${st.kb === 'math' ? 'on' : ''}" data-kb="math"><span class="text-accent">${icon('sigma', 20)}</span><span class="text-sm font-semibold">Matematik</span><span class="text-[11px] leading-snug text-muted">√ x² a/b π ≤ ≥</span></button>
        </div></div>
    </div>
    ${settingsHtml(groups, st)}`;

  const countInput = $('#f-count', view);
  $('#f-title', view).addEventListener('input', (e) => { st.title = e.target.value; save(); });
  countInput.addEventListener('input', () => {
    st.count = Number(countInput.value) || 0;
    $$('[data-count]', view).forEach((c) => c.classList.toggle('on', Number(c.dataset.count) === st.count));
    save();
  });
  $$('[data-count]', view).forEach((c) => c.addEventListener('click', () => {
    st.count = Number(c.dataset.count); countInput.value = st.count; haptic();
    $$('[data-count]', view).forEach((x) => x.classList.toggle('on', x === c)); save();
  }));
  $$('[data-kb]', view).forEach((b) => b.addEventListener('click', () => {
    st.kb = b.dataset.kb; haptic();
    $$('[data-kb]', view).forEach((x) => x.classList.toggle('on', x === b)); save();
  }));
  bindSettings(view, st, save);

  mainButton(view, 'Keyingi →', async () => {
    st.title = st.title.trim();
    if (!st.title) { toast('Test nomini kiriting', 'bad'); return; }
    if (!(st.count >= 1 && st.count <= 1000)) { toast("Savollar soni 1 dan 1000 gacha bo'lsin", 'bad'); return; }
    const p = settingsPayload(st);
    if (p.error) { toast(p.error, 'bad'); return; }
    // Savollar sonini moslashtirish (oldin kiritilganlar saqlanadi)
    st.questions = Array.from({ length: st.count }, (_, i) => st.questions[i] || { type: 'choice', answer: '', answers: [''] });
    st.step = 2; st.page = 0; save();
    step2(ctx);
  });
}

function step2(ctx) {
  const { view, st, save } = ctx;
  const total = st.questions.length;
  const pages = Math.ceil(total / PAGE);
  const done = () => st.questions.filter(isFilled).length;
  const btn = () => `Saqlash · ${done()}/${total}`;

  const row = (q, i) => {
    const n = i + 1;
    if (q.type === 'open') {
      return `<div class="border-b border-line py-3 last:border-0" data-row="${i}">
        <div class="mb-2.5 flex items-center gap-2"><span class="mono w-7 text-right text-sm font-bold text-muted">${n}</span>
          <span class="flex flex-1 items-center gap-1.5 text-sm font-semibold text-accent">${icon('square-pen', 16)} Ochiq javob</span>
          <button class="chip !min-w-[52px] text-xs" data-act="to-choice" data-i="${i}">A–E</button></div>
        <div class="space-y-2 pl-9">${q.answers.map((a, j) => `<div class="flex gap-2">
          <input class="input mono" data-ans="${i}" data-j="${j}" value="${esc(a)}" maxlength="100"
                 placeholder="${j ? 'Ekvivalent javob (masalan 0.5)' : "To'g'ri javob (masalan 1/2)"}">
          ${j ? `<button class="ibtn" data-act="rm" data-i="${i}" data-j="${j}" aria-label="O'chirish">${icon('x', 18)}</button>` : ''}</div>`).join('')}
          ${q.answers.length < 10 ? `<button class="flex items-center gap-1.5 py-1 text-sm font-medium text-accent" data-act="add" data-i="${i}">${icon('plus', 16)} Ekvivalent javob qo'shish</button>` : ''}
        </div></div>`;
    }
    return `<div class="flex items-center gap-2 border-b border-line py-2.5 last:border-0" data-row="${i}">
      <span class="mono w-7 shrink-0 text-right text-sm font-bold text-muted">${n}</span>
      <div class="flex flex-1 gap-1.5">${LETTERS.split('').map((L) =>
        `<button class="chip ${q.answer === L ? 'on' : ''}" data-act="pick" data-i="${i}" data-v="${L}">${L}</button>`).join('')}</div>
      <button class="ibtn !h-[46px] !w-[46px]" data-act="to-open" data-i="${i}" title="Ochiq javob" aria-label="Ochiq javob">${icon('square-pen', 18)}</button></div>`;
  };

  const render = () => {
    const from = st.page * PAGE;
    const slice = st.questions.slice(from, from + PAGE);
    const pct = total ? (done() / total) * 100 : 0;
    view.innerHTML = pageHeader(esc(st.title), `${total} ta savol`) + steps(2) + `
      <div class="mb-3 flex items-center gap-3">
        <button class="btn btn-ghost btn-sm" data-act="step1">${icon('arrow-left', 16)} Sozlamalar</button>
        <div class="flex min-w-0 flex-1 items-center gap-2.5"><div class="bar flex-1"><i id="pbar" style="width:${pct}%;background:rgb(var(--accent))"></i></div>
          <span class="mono shrink-0 text-xs font-semibold text-muted" id="progress">${done()}/${total}</span></div>
      </div>
      <div class="card px-3.5 py-1">${slice.map((q, k) => row(q, from + k)).join('')}</div>
      ${pages > 1 ? `<div class="mt-4 flex flex-wrap justify-center gap-2">${Array.from({ length: pages }, (_, p) =>
        `<button class="chip mono !text-xs ${p === st.page ? 'on' : ''}" data-act="page" data-p="${p}">${p * PAGE + 1}–${Math.min(total, (p + 1) * PAGE)}</button>`).join('')}</div>` : ''}`;
  };

  const refresh = () => {
    const el = $('#progress', view);
    if (el) el.textContent = `${done()}/${total}`;
    const bar = $('#pbar', view);
    if (bar) bar.style.width = `${total ? (done() / total) * 100 : 0}%`;
    updateMainButton(btn());
    save();
  };

  render();
  view.onclick = (e) => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const i = Number(b.dataset.i);
    const q = st.questions[i];
    switch (b.dataset.act) {
      case 'pick':
        q.answer = q.answer === b.dataset.v ? '' : b.dataset.v;
        $$(`[data-act="pick"][data-i="${i}"]`, view).forEach((x) => x.classList.toggle('on', x.dataset.v === q.answer));
        haptic(); refresh(); return;
      case 'to-open': q.type = 'open'; break;
      case 'to-choice': q.type = 'choice'; break;
      case 'add': q.answers.push(''); break;
      case 'rm': q.answers.splice(Number(b.dataset.j), 1); break;
      case 'page': st.page = Number(b.dataset.p); render(); window.scrollTo(0, 0); refresh(); return;
      case 'step1': st.step = 1; save(); step1(ctx); return;
      default: return;
    }
    const y = window.scrollY;
    render(); window.scrollTo(0, y); refresh();
    if (b.dataset.act === 'add' || b.dataset.act === 'to-open') {
      const inputs = $$(`[data-ans="${i}"]`, view);
      inputs[inputs.length - 1]?.focus();
    }
  };
  view.oninput = (e) => {
    const i = e.target.dataset.ans;
    if (i === undefined) return;
    st.questions[i].answers[Number(e.target.dataset.j)] = e.target.value;
    refresh();
  };

  mainButton(view, btn(), async () => {
    const missing = st.questions.findIndex((q) => !isFilled(q));
    if (missing >= 0) {
      st.page = Math.floor(missing / PAGE); render(); refresh();
      const el = $(`[data-row="${missing}"]`, view);
      el?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      el?.querySelectorAll('.chip, .input').forEach((c) => c.classList.add('missing'));
      toast(`${missing + 1}-savolga javob belgilanmagan`, 'bad');
      haptic('error');
      return;
    }
    const p = settingsPayload(st);
    if (p.error) { toast(p.error, 'bad'); return; }
    const body = {
      title: st.title, keyboard_type: st.kb, ...p,
      questions: st.questions.map((q) => (q.type === 'open'
        ? { type: 'open', answers: q.answers.map((a) => a.trim()).filter(Boolean) }
        : { type: 'choice', answer: q.answer })),
    };
    try {
      const { test } = await api('POST', '/tests', body);
      try { localStorage.removeItem(DRAFT_KEY); } catch { /* */ }
      haptic('success');
      await createdScreen(view, test);
    } catch (e) {
      haptic('error');
      toast(e.errors ? e.errors.join('\n') : e.message, 'bad');
    }
  });
}

const isFilled = (q) => (q.type === 'open' ? q.answers.some((a) => a.trim()) : Boolean(q.answer));
