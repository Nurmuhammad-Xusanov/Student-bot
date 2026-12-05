// 📥 JSON import: joylash/fayl → tekshirish (dry_run, oldindan ko'rish) → sozlamalar → saqlash.
import { $, ApiError, api, copyText, esc, getMe, haptic, hideMainButton, mainButton, pageHeader, renderMath, toast } from '../core.js';
import { bindSettings, defaultSettings, settingsHtml, settingsPayload } from '../forms.js';
import { createdScreen } from './created.js';

const PREVIEW_MAX = 30;

export default async function importPage(view) {
  const [{ groups }, me] = await Promise.all([api('GET', '/groups'), getMe()]);
  const st = { raw: '', preview: null, ...defaultSettings() };

  view.innerHTML = pageHeader('📥 JSON import', 'AI tuzgan testni yuklash') + `
    <div class="card p-4 space-y-3">
      <textarea class="input font-mono text-xs" id="raw" rows="9" spellcheck="false"
        placeholder='{"title": "...", "keyboard_type": "math", "questions": [...]}'></textarea>
      <div class="grid grid-cols-2 gap-2">
        <label class="btn btn-ghost text-sm cursor-pointer">📄 .json fayl<input type="file" accept=".json,application/json" id="file" class="hidden"></label>
        <button class="btn btn-ghost text-sm" id="prompt">🤖 AI uchun prompt</button>
      </div>
      <button class="btn btn-primary w-full" id="check">🔍 Tekshirish</button>
    </div>
    <div id="result" class="mt-4"></div>`;

  const raw = $('#raw', view);
  const result = $('#result', view);
  raw.addEventListener('input', () => {
    st.raw = raw.value;
    if (st.preview) { st.preview = null; result.innerHTML = ''; hideMainButton(); }
  });
  $('#prompt', view).onclick = () => copyText(me.ai_prompt || '');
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
      result.innerHTML = `<div class="card p-4 border-bad/40">
        <div class="mb-2 font-semibold text-bad">❌ JSON'da xatolar bor</div>
        <ul class="space-y-1 text-sm">${errs.map((x) => `<li>• ${esc(x)}</li>`).join('')}</ul>
        <div class="mt-3 text-xs text-muted">Tuzatib, qayta «Tekshirish» ni bosing.</div></div>`;
    }
  }

  function renderPreview({ preview: p, questions }) {
    const shown = questions.slice(0, PREVIEW_MAX);
    result.innerHTML = `
      <div class="card p-4 mb-4">
        <div class="text-ok font-semibold">✅ JSON to'g'ri</div>
        <div class="mt-1 text-lg font-bold">${esc(p.title)}</div>
        <div class="mt-2 flex flex-wrap gap-2 text-xs">
          <span class="rounded-full bg-card2 px-3 py-1">❓ ${p.total} ta savol</span>
          <span class="rounded-full bg-card2 px-3 py-1">🔘 variantli: ${p.choice}</span>
          <span class="rounded-full bg-card2 px-3 py-1">✏️ ochiq: ${p.open}</span>
          <span class="rounded-full bg-card2 px-3 py-1">${p.keyboard_type === 'math' ? '∑ matematik' : '⌨️ oddiy'} klaviatura</span>
        </div>
      </div>
      ${shown.length ? `<div class="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Oldindan ko'rish</div>
      <div class="space-y-2 mb-4" id="qs">${shown.map((q) => `<div class="card p-3">
        <div class="text-sm"><b>${q.num}.</b> <span class="qtext">${esc(q.text)}</span></div>
        ${q.options ? `<div class="mt-2 grid gap-1 text-sm text-muted">${Object.entries(q.options).map(([L, t]) =>
          `<div><b class="text-neutral-300">${L})</b> <span class="qtext">${esc(t)}</span></div>`).join('')}</div>` : '<div class="mt-1 text-xs text-muted">✏️ ochiq javob</div>'}
      </div>`).join('')}
      ${questions.length > PREVIEW_MAX ? `<div class="text-center text-sm text-muted">... va yana ${questions.length - PREVIEW_MAX} ta savol</div>` : ''}
      </div>` : '<div class="card p-3 mb-4 text-sm text-muted">Savol matnlari yo\'q — o\'quvchilarga faqat javob varaqasi ko\'rinadi.</div>'}
      <div class="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Sozlamalar</div>
      ${settingsHtml(groups, st)}`;
    renderMath(result);
    bindSettings(result, st);

    mainButton(view, '💾 Testni saqlash', async () => {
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
