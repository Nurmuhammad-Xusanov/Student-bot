// Testlarim
import { $$, api, esc, fmtDate, fmtNum, pageHeader } from '../core.js';
import { badge, emptyState, icon, iconBox, pctTone } from '../ui.js';

export default async function tests(view) {
  const { tests: list } = await api('GET', '/tests/mine');
  let filter = 'all';
  const newBtn = `<button class="btn btn-primary btn-sm shrink-0" data-go="create">${icon('plus', 18)} Yangi</button>`;
  if (!list.length) {
    view.innerHTML = pageHeader('Testlarim', '', newBtn) + emptyState({
      art: 'tests', title: "Hali test yo'q", text: "Birinchi testingizni tuzing: qo'lda belgilang yoki AI tayyorlagan JSON'ni yuklang.",
      cta: `<button class="btn btn-primary" data-go="create">${icon('zap', 18)} Test tuzish</button><button class="btn btn-ghost" data-go="import">${icon('sparkles', 18)} JSON import</button>`,
    });
    return;
  }
  const render = () => {
    const shown = list.filter((t) => filter === 'all' || t.status === filter);
    const count = (k) => (k === 'all' ? list.length : list.filter((t) => t.status === k).length);
    view.innerHTML = pageHeader('Testlarim', `${list.length} ta test`, newBtn) + `
      <div class="seg mb-4">${[['all', 'Hammasi'], ['active', 'Faol'], ['finished', 'Yakunlangan']].map(([k, l]) =>
        `<button class="${filter === k ? 'on' : ''}" data-f="${k}">${l} <span class="mono text-[11px] opacity-60">${count(k)}</span></button>`).join('')}</div>
      ${shown.length ? `<div class="space-y-2.5">${shown.map((t) => {
        const tone = t.stats.avg === null ? 'muted' : pctTone(t.stats.avg);
        return `<button class="card flex w-full items-center gap-3.5 p-3.5 text-left" data-go="test/${t.id}">
          ${iconBox(t.status === 'active' ? 'clipboard-list' : 'lock', t.status === 'active' ? 'emerald' : 'slate', 22)}
          <div class="min-w-0 flex-1">
            <div class="truncate text-[15px] font-semibold">${esc(t.title)}</div>
            <div class="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted"><span class="mono font-semibold text-fg/70">#${t.code}</span><span>${t.question_count} savol</span>
              ${t.group_name ? badge(esc(t.group_name), 'accent', 'school') : badge('Ochiq', 'muted', 'library')}
              ${t.deadline ? `<span class="inline-flex items-center gap-1">${icon('clock', 12)}${fmtDate(t.deadline)}</span>` : ''}</div>
          </div>
          <div class="shrink-0 text-right"><div class="mono flex items-center justify-end gap-1 text-sm font-bold">${icon('users-round', 14)}${t.stats.submissions}</div>
            <div class="mono mt-0.5 text-xs font-semibold ${tone === 'muted' ? 'text-muted' : `text-${tone}`}">${t.stats.avg === null ? '—' : fmtNum(t.stats.avg) + '%'}</div></div>
        </button>`;
      }).join('')}</div>` : '<div class="card p-8 text-center text-sm text-muted">Bu bo\'limda test yo\'q.</div>'}`;
    $$('[data-f]', view).forEach((b) => b.addEventListener('click', () => { filter = b.dataset.f; render(); }));
  };
  render();
}
