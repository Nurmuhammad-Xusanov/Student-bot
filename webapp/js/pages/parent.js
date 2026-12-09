// Ota-ona: farzandining natijalari (faqat o'qish). Savolma-savol javoblar ko'rsatilmaydi.
import { api, esc, fmtDate, fmtNum, pageHeader } from '../core.js';
import { avatar, badge, icon, pctTone } from '../ui.js';
import { pctBox } from './results.js';

const durFmt = (sec) => {
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), r = sec % 60;
  return h ? `${h} soat ${m} daq` : m ? `${m} daq ${r} s` : `${r} s`;
};

export default async function child(view, sid) {
  const p = await api('GET', `/parent/children/${sid}`);
  const s = p.stats;
  const done = s.homework_total - s.homework_missing - s.homework_pending;
  const tone = pctTone(s.avg);
  const kpi = (v, label, cls) => `<div class="kpi"><div class="mono text-[22px] font-bold leading-none ${cls}">${v}</div><div class="mt-1.5 text-[11px] font-medium leading-tight text-muted">${label}</div></div>`;
  const list = (title, ic, cls, rows) => (rows.length ? `<div class="card mb-3 p-4"><div class="mb-2 flex items-center gap-2 text-sm font-bold ${cls}">${icon(ic, 18)} ${title}</div>
    ${rows.map((t) => `<div class="flex items-center justify-between gap-3 border-t border-line py-2 text-sm first:border-0"><span class="truncate">${esc(t.title)}</span>
      <span class="shrink-0 text-xs text-muted">${t.deadline ? fmtDate(t.deadline) : ''}</span></div>`).join('')}</div>` : '');
  view.innerHTML = pageHeader('Farzandim') + `
    <div class="card mb-3 flex items-center gap-4 p-4">${avatar(p.student.name, 60)}
      <div class="min-w-0 flex-1"><div class="text-lg font-bold leading-tight tracking-tight">${esc(p.student.name)}</div>
        ${p.student.groups.length ? `<div class="mt-2 flex flex-wrap gap-1.5">${p.student.groups.map((g) => badge(esc(g.name), 'muted', 'school')).join('')}</div>` : ''}</div></div>
    <div class="mb-3 grid grid-cols-3 gap-2.5">
      ${kpi(s.solved, 'ishlagan testlar', '')}
      ${kpi(s.avg === null ? '—' : fmtNum(s.avg) + '%', "o'rtacha", s.avg === null ? 'text-muted' : `text-${tone}`)}
      ${kpi(s.homework_missing, 'bajarilmagan', s.homework_missing ? 'text-bad' : 'text-ok')}
    </div>
    ${s.homework_total ? `<div class="card mb-3 p-4"><div class="mb-2 flex items-center justify-between text-sm"><span class="font-semibold">Uyga vazifalar</span>
      <span class="mono text-xs font-semibold text-muted">${done}/${s.homework_total}${s.homework_pending ? ` · ${s.homework_pending} kutilmoqda` : ''}</span></div>
      <div class="bar"><i style="width:${(done / s.homework_total) * 100}%;background:rgb(var(--${s.homework_missing ? 'warn' : 'ok'}))"></i></div></div>` : ''}
    ${list('Bajarilmagan uyga vazifalar', 'circle-x', 'text-bad', p.missing)}
    ${list('Kutilmoqda', 'hourglass', 'text-muted', p.pending)}
    <div class="mb-2.5 mt-5 text-xs font-semibold uppercase tracking-wider text-muted">So'nggi natijalar</div>
    ${p.submissions.length ? `<div class="space-y-2.5">${p.submissions.map((x) => `
      <div class="card flex items-center gap-3.5 p-3.5">${pctBox(x.percent, 50)}
        <span class="min-w-0 flex-1"><span class="block truncate text-[15px] font-semibold">${esc(x.title)}</span>
          <span class="mt-0.5 block text-xs text-muted">${fmtDate(x.submitted_at)}${x.late ? ' · kechikkan' : ''}${x.attempts > 1 ? ` · ${x.attempts} urinish` : ''}${x.duration_s != null ? ` · ${durFmt(x.duration_s)}` : ''}</span></span>
        <span class="mono text-sm font-bold">${fmtNum(x.score)}/${x.total}</span></div>`).join('')}</div>`
      : '<div class="card p-6 text-center text-sm text-muted">Hali test ishlamagan.</div>'}`;
}
