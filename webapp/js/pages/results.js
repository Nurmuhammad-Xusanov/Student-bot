import { api, esc, fmtDate, fmtNum, pageHeader } from '../core.js';
import { badge, emptyState, icon, pctTone } from '../ui.js';

/** Foiz katakchasi (yumshoq rangli kvadrat). */
export const pctBox = (p, size = 54) => {
  const t = pctTone(p);
  return `<div class="mono grid shrink-0 place-items-center rounded-2xl font-bold ${t === 'muted' ? 'bg-fg/5 text-muted' : `bg-${t}/10 text-${t}`}" style="width:${size}px;height:${size}px;font-size:${size > 50 ? 15 : 13}px">${fmtNum(p)}%</div>`;
};

export default async function results(view) {
  const { results: list } = await api('GET', '/my/results');
  const count = list.length ? `${list.length} ta test` : '';
  if (!list.length) {
    view.innerHTML = pageHeader('Natijalarim') + emptyState({
      art: 'results', title: 'Hali natija yo\'q', text: 'Birinchi testingizni yeching — natijalaringiz shu yerda to\'planadi.',
      cta: `<button class="btn btn-primary" data-go="solve">${icon('key-round', 18)} Test yechish</button>`,
    });
    return;
  }
  const mistakes = list.reduce((s, r) => s + (r.mistakes || 0), 0);
  view.innerHTML = pageHeader('Natijalarim', count) + (mistakes
    ? `<button class="btn btn-primary mb-3 w-full" data-go="practice">${icon('target', 18)} Xatolar ustida ishlash · ${mistakes}</button>` : '') + `<div class="space-y-2.5">${list.map((r) => `
    <${r.review ? `button data-go="review/${r.test_id}"` : 'div'} class="card flex w-full items-center gap-3.5 p-3.5 text-left">
      ${pctBox(r.percent)}
      <div class="min-w-0 flex-1">
        <div class="truncate text-[15px] font-semibold">${esc(r.title)}</div>
        <div class="mt-0.5 text-xs text-muted"><span class="mono">#${r.code}</span> · ${fmtDate(r.submitted_at)}</div>
        <div class="mt-1.5 flex flex-wrap items-center gap-1.5">
          <span class="mono text-xs font-semibold">${fmtNum(r.correct + (r.bonus || 0))}/${r.total}</span>
          ${r.status === 'finished' ? badge('Yakunlangan', 'muted') : badge('Davom etmoqda', 'accent')}
          ${r.late ? badge('Kechikkan', 'warn', 'alarm-clock') : ''}
          ${r.review ? badge('Tahlil', 'ok', 'list-checks') : `<span class="inline-flex items-center gap-1 text-[11px] text-muted">${icon('lock', 12)} yakunlanguncha yopiq</span>`}
        </div>
      </div>
      ${r.review ? `<span class="text-muted">${icon('chevron-right', 18)}</span>` : ''}
    </${r.review ? 'button' : 'div'}>`).join('')}</div>`;
}
