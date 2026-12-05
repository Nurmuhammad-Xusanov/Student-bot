// 📋 Testlarim
import { $$, api, empty, esc, fmtDate, fmtNum, pageHeader } from '../core.js';

export default async function tests(view) {
  const { tests: list } = await api('GET', '/tests/mine');
  let filter = 'all';
  const render = () => {
    const shown = list.filter((t) => filter === 'all' || t.status === filter);
    view.innerHTML = pageHeader('📋 Testlarim', `${list.length} ta test`) + `
      <div class="mb-4 flex items-center gap-2">
        <div class="tabs flex-1">${[['all', 'Hammasi'], ['active', '🟢 Faol'], ['finished', '🔴 Yakunlangan']].map(([k, l]) =>
          `<button class="tab ${filter === k ? 'on' : ''}" data-f="${k}">${l}</button>`).join('')}</div>
        <button class="btn btn-primary !py-2 text-sm" data-go="create">＋ Yangi</button>
      </div>
      ${shown.length ? `<div class="space-y-2">${shown.map((t) => `
        <button class="card w-full p-4 text-left" data-go="test/${t.id}">
          <div class="flex items-start gap-3">
            <div class="min-w-0 flex-1">
              <div class="font-semibold truncate">${t.status === 'active' ? '🟢' : '🔴'} ${esc(t.title)}</div>
              <div class="mt-0.5 text-xs text-muted">#${t.code} · ${t.question_count} savol · ${t.group_name ? `🏫 ${esc(t.group_name)}` : '🌐 ochiq'}</div>
              ${t.deadline ? `<div class="text-xs text-muted">🕒 ${fmtDate(t.deadline)}</div>` : ''}
            </div>
            <div class="text-right text-sm">
              <div class="font-bold">👤 ${t.stats.submissions}</div>
              <div class="text-xs text-muted">${t.stats.avg === null ? '—' : `${fmtNum(t.stats.avg)}%`}</div>
            </div>
          </div>
        </button>`).join('')}</div>`
        : empty('📭', filter === 'all' ? "Hali test yo'q." : "Bu bo'limda test yo'q.")}`;
    $$('[data-f]', view).forEach((b) => b.addEventListener('click', () => { filter = b.dataset.f; render(); }));
  };
  render();
}
