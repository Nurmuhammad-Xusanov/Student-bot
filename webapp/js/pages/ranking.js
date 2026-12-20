// Yakunlangan testning to'liq natijalari (har kimning eng yaxshi urinishi): o'quvchi o'z o'rnini guruh bilan solishtiradi.
import { api, esc, fmtNum, pageHeader } from '../core.js';
import { icon, medal, pctTone } from '../ui.js';

const dur = (s) => {
  if (s === null || s === undefined) return null;
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}` : `${m}:${String(r).padStart(2, '0')}`;
};

export default async function ranking(view, tid) {
  const d = await api('GET', `/tests/${tid}/ranking`);
  const me = d.ranking.find((r) => r.me);
  const tone = me ? pctTone(me.percent) : 'muted';
  const diff = me && d.avg !== null ? me.percent - d.avg : null;
  const iMissed = (d.non_solvers || []).some((x) => x.me);
  const top = iMissed ? `<div class="card mb-3 border-bad bg-bad/10 p-4 text-center">
    <div class="text-[11px] font-bold uppercase tracking-widest text-bad">Natija</div>
    <div class="mt-1 text-xl font-extrabold text-bad">🔴 SIZ BU TESTNI BAJARMADINGIZ</div>
    <div class="mt-1 text-xs text-muted">Natijangiz 0. Uyga vazifani o'z vaqtida topshirish — sizning mas'uliyatingiz.</div></div>` : me ? `<div class="card mb-3 border-accent/50 p-4">
    <div class="text-[17px] font-bold">Sizning natijangiz</div>
    <div class="text-xs text-muted">Eng yaxshi urinish${me.attempts > 1 ? ` (${me.attempts}-urinishda)` : ''}</div>
    <div class="mt-3 grid grid-cols-2 gap-2 text-center">
      <div class="rounded-xl bg-fg/5 py-2.5"><div class="mono text-2xl font-bold text-${tone}">${fmtNum(me.percent)}%</div><div class="text-[10px] text-muted">natija</div></div>
      <div class="rounded-xl bg-fg/5 py-2.5"><div class="mono text-2xl font-bold">${me.place}<span class="text-sm text-muted">/${d.n}</span></div><div class="text-[10px] text-muted">o'rni</div></div>
      <div class="rounded-xl bg-fg/5 py-2.5"><div class="mono text-base font-bold">${fmtNum(me.correct + (me.bonus || 0))}/${me.total}</div><div class="text-[10px] text-muted">ball</div></div>
      <div class="rounded-xl bg-fg/5 py-2.5"><div class="mono text-base font-bold ${diff >= 0 ? 'text-ok' : 'text-bad'}">${diff >= 0 ? '+' : ''}${fmtNum(diff)}%</div><div class="text-[10px] text-muted">o'rtachadan</div></div></div>
    <div class="mt-3 text-xs text-muted">Guruh bilan taqqoslash</div>
    <div class="relative mt-2 h-2.5 rounded-full bg-fg/10"><i class="absolute inset-y-0 left-0 rounded-full" style="width:${me.percent}%;background:rgb(var(--${tone}))"></i>
      <u class="absolute -inset-y-1 w-0.5 bg-gold" style="left:${d.avg}%"></u></div>
    <div class="mono mt-1 flex justify-between text-[10px] text-muted"><span>0%</span><span class="text-gold">▲ o'rtacha ${fmtNum(d.avg)}%</span><span>100%</span></div></div>` : '';
  view.innerHTML = pageHeader('Test natijalari', `${esc(d.test.title)} · ${esc(d.group)}`) + top + `
    <div class="mb-2 mt-1 flex items-baseline justify-between"><div class="flex items-center gap-2 text-[15px] font-bold">${icon('list-ordered', 18)} Barcha natijalar</div>
      <span class="text-xs text-muted">${d.n} ta · eng yaxshi urinish</span></div>
    <div class="space-y-2">${d.ranking.map((r) => {
      const tn = pctTone(r.percent), t = dur(r.duration_s);
      return `<div class="card flex items-center gap-3 p-3 ${r.me ? 'border-accent bg-accent/10' : ''}">${medal(r.place)}
        <span class="min-w-0 flex-1"><span class="flex items-center justify-between gap-2"><span class="truncate text-sm font-semibold">${esc(r.name)}${r.me ? ' <span class="badge b-ok !px-1.5 !py-0 !text-[9px]">SIZ</span>' : ''}</span>
          <span class="mono text-sm font-bold text-${tn}">${fmtNum(r.percent)}%</span></span>
          <span class="bar mt-1.5 block"><i style="width:${r.percent}%;background:rgb(var(--${tn}))"></i></span>
          <span class="mono mt-1 flex gap-2.5 text-[11px] text-muted"><span>${fmtNum(r.correct + (r.bonus || 0))}/${r.total}</span>${t ? `<span>⏱ ${t}</span>` : ''}${r.attempts > 1 ? `<span>🔁 ${r.attempts}-urinish</span>` : ''}</span></span></div>`;
    }).join('')}</div>
    ${(d.non_solvers || []).length ? `<div class="mb-2 mt-5 flex items-center gap-2 text-[15px] font-bold text-bad">${icon('circle-x', 18)} Bajarmaganlar (${d.non_solvers.length})</div>
      <div class="space-y-2">${d.non_solvers.map((x) => `<div class="card flex items-center justify-between gap-3 border-bad/40 bg-bad/10 p-3 ${x.me ? 'border-bad' : ''}">
        <span class="truncate text-sm font-semibold">${esc(x.name)}${x.me ? ' <span class="badge b-bad !px-1.5 !py-0 !text-[9px]">SIZ</span>' : ''}</span>
        <span class="shrink-0 rounded-md bg-bad/20 px-2 py-0.5 text-[11px] font-extrabold uppercase tracking-wider text-bad">Bajarmadi</span></div>`).join('')}</div>` : ''}
    <div class="mt-4 text-center text-xs text-muted">Faqat shu test berilgan guruh a'zolariga ko'rinadi.</div>`;
}
