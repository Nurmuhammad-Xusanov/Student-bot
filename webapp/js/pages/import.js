// JSON import: joylash/fayl → tekshirish (dry_run, oldindan ko'rish) → sozlamalar → saqlash.
import { $, ApiError, api, copyText, esc, getMe, haptic, hideMainButton, mainButton, pageHeader, renderMath, toast } from '../core.js';
import { bindSettings, defaultSettings, settingsHtml, settingsPayload } from '../forms.js';
import { badge, icon, iconBox } from '../ui.js';
import { createdScreen } from './created.js';

const PREVIEW_MAX = 30;

export default async function importPage(view) {
  const [{ groups }, me] = await Promise.all([api('GET', '/groups'), getMe()]);
  const st = { raw: '', preview: null, ...defaultSettings() };

  view.innerHTML = pageHeader('AI / JSON import', 'ChatGPT, Gemini yoki Claude tuzgan testni yuklash') + `
    <div class="card space-y-3 p-4">
      <textarea class="input mono !text-xs leading-relaxed" id="raw" rows="9" spellcheck="false"
        placeholder='{"title": "...", "keyboard_type": "math", "questions": [...]}'></textarea>
      <label class="btn btn-ghost w-full cursor-pointer text-sm">${icon('file-json', 18)} .json fayl yuklash<input type="file" accept=".json,application/json" id="file" class="hidden"></label>
      <div>
        <div class="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">AI uchun prompt (nusxalanadi)</div>
        <div class="grid grid-cols-2 gap-2.5">
          <button class="btn btn-ghost text-sm" data-prompt="abc">${icon('wand-sparkles', 18)}<span>Variantli (ABCD)</span></button>
          <button class="btn btn-ghost text-sm" data-prompt="full">${icon('wand-sparkles', 18)}<span>Yoziladigan</span></button>
        </div>
      </div>
      <button class="btn btn-primary w-full" id="check">${icon('search', 18)} Tekshirish</button>
    </div>
    <div id="result" class="mt-4"></div>`;

  const raw = $('#raw', view);
  const result = $('#result', view);
  raw.addEventListener('input', () => {
    st.raw = raw.value;
    if (st.preview) { st.preview = null; result.innerHTML = ''; hideMainButton(); }
  });
  view.querySelectorAll('[data-prompt]').forEach((b) => {
    const label = b.innerHTML;
    b.onclick = async () => {
      await copyText((me.ai_prompts || {})[b.dataset.prompt] || '');
      b.innerHTML = `${icon('check', 18)}<span>Nusxalandi</span>`; b.classList.add('btn-ok');
      setTimeout(() => { b.innerHTML = label; b.classList.remove('btn-ok'); }, 1700);
    };
  });
  $('#file', view).addEventListener('change', async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    if (f.size > 1_000_000) { toast('Fayl 1 MB dan oshmasin', 'bad'); return; }
    raw.value = st.raw = await f.text();
    check();
  });
  $('#check', view).onclick = check;

  async function check() {
    if (!st.raw.trim()) { toast('JSON matnini joylang', 'bad'); return; }
    result.innerHTML = '<div class="flex justify-center py-8"><div class="spinner"></div></div>';
    try {
      const data = await api('POST', '/tests/import', { json: st.raw, dry_run: true });
      st.preview = data;
      haptic('success');
      renderPreview(data);
    } catch (e) {
      haptic('error');
      hideMainButton();
      const errs = e instanceof ApiError && e.errors ? e.errors : [e.message];
      result.innerHTML = `<div class="card page-in border-bad/30 p-4">
        <div class="mb-2.5 flex items-center gap-2 font-bold text-bad">${icon('circle-alert', 20)} JSON'da xatolar bor</div>
        <ul class="space-y-1.5 text-sm">${errs.map((x) => `<li class="flex gap-2"><span class="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-bad"></span><span>${esc(x)}</span></li>`).join('')}</ul>
        <div class="mt-3 text-xs text-muted">Tuzatib, qayta «Tekshirish» ni bosing.</div></div>`;
    }
  }

  function renderPreview({ preview: p, questions }) {
    const shown = questions.slice(0, PREVIEW_MAX);
    result.innerHTML = `<div class="page-in">
      <div class="card mb-4 p-4">
        <div class="mb-1 flex items-center gap-2 font-bold text-ok">${icon('circle-check', 20)} JSON to'g'ri</div>
        <div class="text-lg font-bold tracking-tight">${esc(p.title)}</div>
        <div class="mt-3 flex flex-wrap gap-1.5">
          ${badge(`${p.total} ta savol`, 'accent', 'hash')}${badge(`variantli: ${p.choice}`, 'muted', 'list-checks')}${badge(`ochiq: ${p.open}`, 'muted', 'square-pen')}
          ${badge(p.keyboard_type === 'math' ? 'matematik klaviatura' : 'oddiy klaviatura', 'muted', p.keyboard_type === 'math' ? 'sigma' : 'pencil')}</div>
      </div>
      ${shown.length ? `<div class="mb-2.5 text-xs font-semibold uppercase tracking-wider text-muted">Oldindan ko'rish</div>
      <div class="mb-4 space-y-2.5" id="qs">${shown.map((q) => `<div class="card p-3.5">
        <div class="flex gap-2 text-sm"><b class="mono text-muted">${q.num}.</b><span class="qtext math min-w-0 flex-1">${esc(q.text)}</span></div>
        ${q.options ? `<div class="mt-2.5 grid gap-1 text-sm">${Object.entries(q.options).map(([L, t]) =>
          `<div class="flex gap-2"><b class="mono w-5 text-muted">${L}</b><span class="qtext math min-w-0 flex-1">${esc(t)}</span></div>`).join('')}</div>`
          : `<div class="mt-2 flex items-center gap-1.5 text-xs text-muted">${icon('square-pen', 13)} ochiq javob</div>`}
      </div>`).join('')}
      ${questions.length > PREVIEW_MAX ? `<div class="text-center text-sm text-muted">... va yana ${questions.length - PREVIEW_MAX} ta savol</div>` : ''}
      </div>` : `<div class="card mb-4 flex items-start gap-3 p-3.5 text-sm text-muted">${icon('info', 18)}<span>Savol matnlari yo'q — o'quvchilarga faqat javob varaqasi ko'rinadi.</span></div>`}
      <div class="mb-2.5 text-xs font-semibold uppercase tracking-wider text-muted">Sozlamalar</div>
      ${settingsHtml(groups, st)}</div>`;
    renderMath(result);
    bindSettings(result, st);

    mainButton(view, 'Testni saqlash', async () => {
      const s = settingsPayload(st);
      if (s.error) { toast(s.error, 'bad'); return; }
      try {
        const { test } = await api('POST', '/tests/import', { json: st.raw, ...s });
        haptic('success');
        await createdScreen(view, test);
      } catch (e) {
        haptic('error');
        toast(e.message, 'bad');
      }
    });
  }
}
