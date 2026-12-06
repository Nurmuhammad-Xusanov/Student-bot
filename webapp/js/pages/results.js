import { api, empty, esc, fmtDate, fmtNum, pageHeader, pctClass } from '../core.js';

export default async function results(view) {
  const { results: list } = await api('GET', '/my/results');
  view.innerHTML = pageHeader('📈 Natijalarim', `${list.length} ta test`) + (list.length
    ? `<div class="space-y-2">${list.map((r) => `
        <${r.review ? `button data-go="review/${r.test_id}"` : 'div'} class="card w-full p-4 text-left">
          <div class="flex items-center gap-3">
            <div class="min-w-0 flex-1">
              <div class="font-semibold truncate">${esc(r.title)}</div>
              <div class="text-xs text-muted">#${r.code} · ${fmtDate(r.submitted_at)}${r.late ? ' · ⏰ kechikkan' : ''}</div>
            </div>
            <div class="cell ${pctClass(r.percent)} !px-3">
              <div>${fmtNum(r.correct + (r.bonus || 0))}/${r.total}</div><div class="text-xs">${fmtNum(r.percent)}%</div>
            </div>
          </div>
          <div class="mt-2 text-xs ${r.review ? 'text-accent font-semibold' : 'text-muted'}">${r.review
            ? "🔍 To'g'ri javoblar va xatolarimni ko'rish →" : `🔒 ${esc(r.review_note)}`}</div>
        </${r.review ? 'button' : 'div'}>`).join('')}</div>`
    : empty('📭', 'Hali birorta test yechmagansiz.<br><button class="btn btn-primary mt-4" data-go="solve">📝 Test yechish</button>'));
}
