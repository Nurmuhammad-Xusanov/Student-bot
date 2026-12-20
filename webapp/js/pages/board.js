// Oylik reyting (guruh bo'yicha): o'quvchi o'z o'rnini, ketma-ket vazifalarini va nishonlarini ko'radi.
import { api, esc, fmtNum, pageHeader } from '../core.js';
import { icon, medal, pctTone } from '../ui.js';

export default async function board(view, gid) {
  const { groups } = await api('GET', '/my/progress');
  const g = groups.find((x) => x.id === gid) || groups[0];
  if (!g) {
    view.innerHTML = pageHeader('Oylik reyting') + '<div class="card p-6 text-center text-sm text-muted">Hozircha reyting yo\'q — guruhga qo\'shiling va vazifalarni topshiring.</div>';
    return;
  }
  const me = g.board.find((r) => r.me);
  view.innerHTML = pageHeader('Oylik reyting', esc(g.name)) + `
    <div class="card mb-3 p-4">
      <div class="grid grid-cols-2 gap-2 text-center">
        <div class="rounded-xl bg-fg/5 py-3"><div class="mono text-2xl font-bold">🔥 ${g.streak}</div><div class="text-[10px] text-muted">ketma-ket o'z vaqtida</div></div>
        <div class="rounded-xl bg-fg/5 py-3"><div class="mono text-2xl font-bold">${me ? `${me.place}<span class="text-sm text-muted">/${g.board_n}</span>` : '—'}</div><div class="text-[10px] text-muted">oy reytingidagi o'rni</div></div></div>
      ${g.badges.length ? `<div class="mt-3 flex flex-wrap justify-center gap-1.5">${g.badges.map((b) => `<span class="badge b-ok">${esc(b)}</span>`).join('')}</div>` : '<div class="mt-3 text-center text-xs text-muted">Vazifalarni o\'z vaqtida topshiring — nishonlar shu yerda paydo bo\'ladi.</div>'}
    </div>
    <div class="mb-2 flex items-center gap-2 text-[15px] font-bold">${icon('trophy', 18)} Shu oy bo'yicha</div>
    <div class="space-y-2">${g.board.map((r) => {
      const tn = pctTone(r.avg);
      return `<div class="card flex items-center gap-3 p-3 ${r.me ? 'border-accent bg-accent/10' : ''}">${medal(r.place)}
        <span class="min-w-0 flex-1"><span class="flex items-center justify-between gap-2"><span class="truncate text-sm font-semibold">${esc(r.name)}${r.me ? ' <span class="badge b-ok !px-1.5 !py-0 !text-[9px]">SIZ</span>' : ''}</span>
          <span class="mono text-sm font-bold text-${tn}">${fmtNum(r.avg)}%</span></span>
          <span class="bar mt-1.5 block"><i style="width:${r.avg}%;background:rgb(var(--${tn}))"></i></span>
          <span class="mono mt-1 block text-[11px] text-muted">${r.done} ta vazifa bo'yicha o'rtacha</span></span></div>`;
    }).join('') || '<div class="card p-6 text-center text-sm text-muted">Bu oyda hali natija yo\'q.</div>'}</div>`;
}
