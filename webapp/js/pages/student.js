// 🔍 O'quvchi profili (faqat o'qish) va bitta test bo'yicha batafsil javoblar.
import { api, esc, fmtDate, fmtNum, pageHeader, pctClass, renderMath } from '../core.js';

export default async function student(view, sid, tid) {
  return tid ? detail(view, sid, tid) : profile(view, sid);
}

async function profile(view, sid) {
  const p = await api('GET', `/students/${sid}`);
  const s = p.stats;
  view.innerHTML = pageHeader(esc(p.student.name), p.student.username ? '@' + esc(p.student.username) : "O'quvchi profili") + `
    ${p.student.groups.length ? `<div class="mb-3 flex flex-wrap gap-1.5">${p.student.groups.map((g) =>
      `<span class="rounded-full bg-card border border-line px-3 py-1 text-xs">🏫 ${esc(g.name)}</span>`).join('')}</div>` : ''}
    <div class="grid grid-cols-3 gap-2 mb-4 text-center">
      <div class="card p-3"><div class="text-xl font-bold">${s.solved}</div><div class="text-xs text-muted">ishlagan testlar</div></div>
      <div class="card p-3"><div class="text-xl font-bold ${s.avg === null ? '' : s.avg >= 60 ? 'text-ok' : 'text-warn'}">${s.avg === null ? '—' : fmtNum(s.avg) + '%'}</div><div class="text-xs text-muted">o'rtacha</div></div>
      <div class="card p-3"><div class="text-xl font-bold ${s.homework_missing ? 'text-bad' : 'text-ok'}">${s.homework_missing}</div><div class="text-xs text-muted">bajarilmagan</div></div>
    </div>
    ${s.homework_total ? `<div class="mb-4 text-sm text-muted">Uyga vazifalar: ${s.homework_total - s.homework_missing - s.homework_pending}/${s.homework_total} bajarilgan${s.homework_pending ? `, ${s.homework_pending} ta kutilmoqda` : ''}</div>` : ''}

    ${p.missing.length ? `<div class="card p-4 mb-4"><div class="mb-2 text-sm font-semibold text-bad">❌ Bajarilmagan uyga vazifalar</div>
      ${p.missing.map((t) => `<div class="flex justify-between border-b border-line py-1.5 text-sm last:border-0">
        <span class="truncate">#${t.code} ${esc(t.title)}</span><span class="shrink-0 text-xs text-muted">${t.deadline ? fmtDate(t.deadline) : ''}</span></div>`).join('')}</div>` : ''}
    ${p.pending.length ? `<div class="card p-4 mb-4"><div class="mb-2 text-sm font-semibold text-muted">⏳ Kutilmoqda</div>
      ${p.pending.map((t) => `<div class="flex justify-between py-1 text-sm"><span class="truncate">#${t.code} ${esc(t.title)}</span>
        <span class="shrink-0 text-xs text-muted">${t.deadline ? '🕒 ' + fmtDate(t.deadline) : ''}</span></div>`).join('')}</div>` : ''}

    <div class="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Ishlagan testlari</div>
    ${p.submissions.length ? `<div class="space-y-2">${p.submissions.map((x) => `
      <button class="card flex w-full items-center gap-3 p-3 text-left" data-go="student/${sid}/${x.test_id}">
        <span class="min-w-0 flex-1"><span class="block truncate font-semibold">${esc(x.title)}</span>
          <span class="block text-xs text-muted">#${x.code} · ${fmtDate(x.submitted_at)}${x.late ? ' · ⏰' : ''}</span></span>
        <span class="cell ${pctClass(x.percent)}">${fmtNum(x.score)}/${x.total} · ${fmtNum(x.percent)}%</span>
      </button>`).join('')}</div>` : '<div class="card p-6 text-center text-muted">Hali test ishlamagan.</div>'}`;
}

async function detail(view, sid, tid) {
  renderDetail(view, await api('GET', `/students/${sid}/tests/${tid}`));
}

/** O'quvchining o'zi uchun: yakunlangan test bo'yicha javoblari va to'g'ri javoblar */
export async function review(view, tid) {
  renderDetail(view, await api('GET', `/my/results/${tid}`), true);
}

export function renderDetail(view, d, own = false) {
  const r = d.result;
  const fmt = (q, v) => (v ? (q.type === 'choice' ? v.toUpperCase() : v) : '—');
  view.innerHTML = pageHeader(esc(d.test.title), `#${d.test.code} · ${fmtDate(r.submitted_at)}`) + `
    <div class="card mb-4 flex items-center justify-between p-4">
      <div><div class="text-xs text-muted">Natija</div><div class="text-2xl font-extrabold">${fmtNum(r.score)}/${r.total}</div></div>
      <span class="cell ${pctClass(r.percent)} !px-4 !py-2 text-lg">${fmtNum(r.percent)}%</span>
    </div>
    ${(() => { const bad = d.questions.filter((q) => !q.ok).length;
      return `<div class="mb-3 text-sm text-muted">✅ ${d.questions.length - bad} ta to'g'ri · ❌ ${bad} ta xato</div>`; })()}
    <div class="space-y-2" id="qs">${d.questions.map((q) => {
      const correct = q.type === 'choice' ? (q.correct[0] || '') : q.correct.join(' | ');
      return `<div class="card p-3 ${q.ok ? '' : 'border-bad/40'}">
        <div class="flex items-start gap-2">
          <span class="text-lg">${q.ok ? '✅' : '❌'}</span>
          <div class="min-w-0 flex-1">
            <div class="text-sm"><b>${q.num}.</b> ${q.text ? `<span class="qtext">${esc(q.text)}</span>` : ''}</div>
            ${q.options ? `<div class="mt-2 space-y-1">${Object.entries(q.options).map(([L, t]) => {
              const l = L.toLowerCase();
              const cls = l === correct ? 'ok' : l === q.given && !q.ok ? 'bad' : '';
              return `<div class="opt ${cls} !py-1.5 text-sm"><span class="letter !w-6 !h-6 text-xs">${L}</span><span class="qtext">${esc(t)}</span></div>`;
            }).join('')}</div>` : ''}
            <div class="mt-2 grid grid-cols-2 gap-2 text-sm">
              <div class="rounded-lg bg-black p-2"><div class="text-xs text-muted">${own ? 'Sizning javobingiz' : "O'quvchi javobi"}</div><b class="${q.ok ? 'text-ok' : 'text-bad'}">${esc(fmt(q, q.given))}</b></div>
              <div class="rounded-lg bg-black p-2"><div class="text-xs text-muted">To'g'ri javob</div><b class="text-ok">${esc(q.type === 'choice' ? correct.toUpperCase() : correct)}</b></div>
            </div>
          </div>
        </div>
      </div>`;
    }).join('')}</div>`;
  renderMath(view);
}
