// ⚡ Test tuzish — 1-bosqich: nom, soni, klaviatura, sozlamalar; 2-bosqich: har savolga javob.
import { $, $$, LETTERS, api, esc, haptic, mainButton, pageHeader, toast, updateMainButton } from '../core.js';
import { bindSettings, defaultSettings, settingsHtml, settingsPayload } from '../forms.js';
import { createdScreen } from './created.js';

const DRAFT_KEY = 'create_draft_v1';
const PAGE = 50;
const CHIPS = [1, 3, 5, 10, 20, 30];

function loadDraft() {
  try { return JSON.parse(localStorage.getItem(DRAFT_KEY)); } catch { return null; }
}

export default async function create(view) {
  const { groups } = await api('GET', '/groups');
  const st = loadDraft() || { step: 1, title: '', count: 10, kb: 'normal', page: 0, questions: [], ...defaultSettings() };
  const save = () => { try { localStorage.setItem(DRAFT_KEY, JSON.stringify(st)); } catch { /* */ } };
  const ctx = { view, st, groups, save };
  st.step === 2 ? step2(ctx) : step1(ctx);
}

function step1(ctx) {
  const { view, st, groups, save } = ctx;
  view.innerHTML = pageHeader('⚡ Test tuzish', '1-bosqich: asosiy ma\'lumotlar') + `
    <div class="card p-4 space-y-4 mb-4">
      <div><label class="label">Test nomi</label>
        <input class="input" id="f-title" maxlength="100" placeholder="Masalan: Kvadrat tenglamalar" value="${esc(st.title)}"></div>
      <div><label class="label">Savollar soni (1–1000)</label>
        <input class="input" id="f-count" type="number" inputmode="numeric" min="1" max="1000" value="${st.count}">
        <div class="mt-2 flex flex-wrap gap-2">${CHIPS.map((c) =>
          `<button class="chip ${st.count === c ? 'on' : ''}" data-count="${c}">${c}</button>`).join('')}</div></div>
      <div><label class="label">Klaviatura turi</label>
        <div class="grid grid-cols-2 gap-2">
          <button class="chip !h-auto py-3 ${st.kb === 'normal' ? 'on' : ''}" data-kb="normal">⌨️ Oddiy</button>
          <button class="chip !h-auto py-3 ${st.kb === 'math' ? 'on' : ''}" data-kb="math">∑ Matematik</button>
        </div>
        <div class="mt-1 text-xs text-muted">Matematikda ochiq savollar uchun √, x², a/b, π, ≤, ≥ tugmalari chiqadi.</div></div>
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
  const btn = () => `💾 Saqlash (${done()}/${total})`;

  const row = (q, i) => {
    const n = i + 1;
    if (q.type === 'open') {
      return `<div class="py-3 border-b border-line last:border-0" data-row="${i}">
        <div class="mb-2 flex items-center gap-2"><span class="w-8 text-right font-bold text-muted">${n}.</span>
          <span class="flex-1 text-sm font-semibold">✏️ Ochiq javob</span>
          <button class="chip !h-8 text-xs" data-act="to-choice" data-i="${i}">A–E</button></div>
        <div class="space-y-2 pl-10">${q.answers.map((a, j) => `<div class="flex gap-2">
          <input class="input !py-2" data-ans="${i}" data-j="${j}" value="${esc(a)}" maxlength="100"
                 placeholder="${j ? 'Ekvivalent javob (masalan 0.5)' : "To'g'ri javob (masalan 1/2)"}">
          ${j ? `<button class="chip !h-10" data-act="rm" data-i="${i}" data-j="${j}">✕</button>` : ''}</div>`).join('')}
          ${q.answers.length < 10 ? `<button class="text-sm text-accent" data-act="add" data-i="${i}">+ Ekvivalent javob qo'shish</button>` : ''}
        </div></div>`;
    }
    return `<div class="flex items-center gap-2 py-2.5 border-b border-line last:border-0" data-row="${i}">
      <span class="w-8 shrink-0 text-right font-bold text-muted">${n}.</span>
      <div class="flex flex-1 flex-wrap gap-1.5">${LETTERS.split('').map((L) =>
        `<button class="chip ${q.answer === L ? 'on' : ''}" data-act="pick" data-i="${i}" data-v="${L}">${L}</button>`).join('')}</div>
      <button class="chip !min-w-0 !px-2.5" data-act="to-open" data-i="${i}" title="Ochiq javob">✏️</button></div>`;
  };

  const render = () => {
    const from = st.page * PAGE;
    const slice = st.questions.slice(from, from + PAGE);
    view.innerHTML = pageHeader(esc(st.title), `2-bosqich: to'g'ri javoblar · ${total} ta savol`) + `
      <div class="mb-3 flex items-center justify-between gap-2">
        <button class="btn btn-ghost !py-2 text-sm" data-act="step1">← Sozlamalar</button>
        <span class="text-sm text-muted" id="progress">${done()}/${total} belgilandi</span>
      </div>
      <div class="card px-3 py-1">${slice.map((q, k) => row(q, from + k)).join('')}</div>
      ${pages > 1 ? `<div class="mt-4 flex flex-wrap justify-center gap-2">${Array.from({ length: pages }, (_, p) =>
        `<button class="chip ${p === st.page ? 'on' : ''}" data-act="page" data-p="${p}">${p * PAGE + 1}–${Math.min(total, (p + 1) * PAGE)}</button>`).join('')}</div>` : ''}`;
  };

  const refresh = () => {
    const el = $('#progress', view);
    if (el) el.textContent = `${done()}/${total} belgilandi`;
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

