// O'quvchining bitta testdagi BARCHA urinishlari (ustoz uchun): natija, sarflangan vaqt, xatolar; vaqti tugagan urinishlar; bonus.
import { $, api, esc, fmtDate, fmtNum, haptic, pageHeader, toast } from '../core.js';
import { avatar, badge, icon, pctTone } from '../ui.js';

const dur = (s) => {
  if (s === null || s === undefined) return null;
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}` : `${m}:${String(r).padStart(2, '0')}`;
};

export default async function attempts(view, tid, sid) {
  const d = await api('GET', `/tests/${tid}/students/${sid}/attempts`);
  const { test, student } = d;
  const qt = test.question_types;
  const given = (n, a) => (a ? (qt[n - 1] === 'c' ? a.toUpperCase() : a) : '—');
  const done = d.attempts.filter((a) => a.state === 'done');
  const best = done.find((a) => a.best);
  const st = { sign: 1 };

  const card = (a) => {
    const title = `<span class="mono grid h-9 min-w-9 place-items-center rounded-xl bg-fg/5 px-2 text-sm font-bold">${a.no}</span>`;
    if (a.state === 'lapsed') {
      return `<div class="card border-bad/30 p-4"><div class="flex items-center gap-3">${title}
        <div class="min-w-0 flex-1"><div class="text-[15px] font-bold text-bad">${a.no}-urinish: vaqti tugagan</div>
        <div class="text-xs text-muted">Boshlangan: ${fmtDate(a.started_at)} · javob yuborilmagan, urinish sarflangan hisoblanadi</div></div>${icon('timer-off', 20)}</div></div>`;
    }
    if (a.state === 'running') {
      return `<div class="card border-ok/30 p-4"><div class="flex items-center gap-3">${title}
        <div class="min-w-0 flex-1"><div class="text-[15px] font-bold text-ok">${a.no}-urinish: davom etmoqda</div>
        <div class="text-xs text-muted">Boshlangan: ${fmtDate(a.started_at)}</div></div>${icon('timer', 20)}</div></div>`;
    }
    const tone = pctTone(a.percent);
    const t = dur(a.duration_s);
    const wrong = a.wrong || null;
    return `<div class="card p-4 ${a.best ? 'border-accent/50' : ''}">
      <div class="flex items-center gap-3">${title}
        <div class="min-w-0 flex-1"><div class="flex flex-wrap items-center gap-1.5 text-[15px] font-bold">${a.no}-urinish
          ${a.best ? badge('Eng yaxshi', 'accent', 'trophy') : ''}${a.late ? badge('Kechikkan', 'warn', 'alarm-clock') : ''}</div>
        <div class="text-xs text-muted">${fmtDate(a.submitted_at)}</div></div>
        <div class="mono text-2xl font-bold text-${tone}">${fmtNum(a.percent)}%</div></div>
      <div class="bar mt-3"><i style="width:${a.percent}%;background:rgb(var(--${tone}))"></i></div>
      <div class="mt-3 grid grid-cols-3 gap-2 text-center">
        <div class="rounded-xl bg-fg/5 py-2"><div class="mono text-base font-bold">${fmtNum(a.score)}<span class="text-xs text-muted">/${a.total}</span></div><div class="text-[10px] text-muted">ball</div></div>
        <div class="rounded-xl bg-fg/5 py-2"><div class="mono text-base font-bold ${a.duration_s !== null && a.duration_s < 900 ? 'text-bad' : ''}">${t || '—'}</div><div class="text-[10px] text-muted">⏱ sarflangan vaqt</div></div>
        <div class="rounded-xl bg-fg/5 py-2"><div class="mono text-base font-bold ${a.away_count ? 'text-warn' : ''}">${a.away_count || 0}×</div><div class="text-[10px] text-muted">ilovadan chiqish${a.away_s ? ' · ' + dur(a.away_s) : ''}</div></div>
      </div>
      ${wrong ? `<div class="mt-3 text-sm"><span class="text-muted">Xatolar:</span> ${wrong.length ? wrong.map((n) =>
        `<span class="badge b-bad mono mb-1 mr-1 !text-[11px]">${n}: ${esc(given(n, (a.answers || {})[n]))}</span>`).join('') : `<span class="badge b-ok">${icon('trophy', 12)} yo'q</span>`}</div>` : ''}
    </div>`;
  };

  const render = () => {
    view.innerHTML = pageHeader("O'quvchi urinishlari", esc(test.title)) + `
      <div class="card mb-3 flex items-center gap-4 p-4">${avatar(student.name, 56)}
        <div class="min-w-0 flex-1"><div class="truncate text-lg font-bold tracking-tight">${esc(student.name)}</div>
          <div class="text-sm text-muted">${student.username ? '@' + esc(student.username) + ' · ' : ''}Test #${test.code}</div></div>
        <div class="text-right"><div class="mono text-xl font-bold">${d.attempts.length}<span class="text-sm text-muted">/${test.max_attempts}</span></div><div class="text-[11px] text-muted">urinish</div></div>
      </div>
      <div class="space-y-3">${d.attempts.slice().reverse().map(card).join('')}</div>
      ${best ? `<button class="btn btn-ghost mt-3 w-full" data-go="student/${student.id}/${test.id}">${icon('list-checks', 18)} Eng yaxshi urinish: batafsil javoblar</button>` : ''}
      ${d.sid ? `<div class="card mt-3 p-4"><div class="mb-1.5 text-xs font-medium text-muted">Ball qo'shish yoki ayirish (eng yaxshi natijaga)${d.bonus ? ` · hozir ${d.bonus > 0 ? '+' : ''}${fmtNum(d.bonus)}` : ''}</div>
        <div class="flex items-center gap-2">
          <div class="seg shrink-0" style="width:112px"><button type="button" class="${st.sign > 0 ? 'on' : ''} !text-2xl" data-sign="1" aria-label="Qo'shish">+</button><button type="button" class="${st.sign < 0 ? 'on' : ''} !text-2xl" data-sign="-1" aria-label="Ayirish">−</button></div>
          <input class="input mono" type="number" min="0" step="0.5" inputmode="decimal" placeholder="Ball" id="bonus">
          <button class="btn btn-ghost shrink-0" data-bonus="save">Saqlash</button></div>
        ${d.bonus ? `<button class="btn btn-danger btn-sm mt-2.5 w-full" data-bonus="clear">${icon('x', 16)} Bonusni olib tashlash</button>` : ''}</div>` : ''}`;
  };

  view.onclick = async (e) => {
    const sg = e.target.closest('[data-sign]');
    if (sg) { st.sign = Number(sg.dataset.sign); view.querySelectorAll('[data-sign]').forEach((b) => b.classList.toggle('on', b === sg)); return; }
    const b = e.target.closest('[data-bonus]');
    if (!b) return;
    let delta;
    if (b.dataset.bonus === 'clear') delta = -(d.bonus || 0);
    else { const typed = Number($('#bonus', view).value); delta = st.sign < 0 ? -Math.abs(typed) : typed; }
    if (!delta) { toast('Ball miqdorini kiriting', 'bad'); return; }
    try {
      const { submission } = await api('POST', `/submissions/${d.sid}/bonus`, { delta });
      d.bonus = submission.bonus; d.percent = submission.percent;
      if (best) { best.percent = submission.percent; best.score = Math.round((best.correct + submission.bonus) * 100) / 100; }
      haptic('success'); toast(`${student.name}: ${fmtNum(submission.percent)}%`, 'ok'); render();
    } catch (err) { haptic('error'); toast(err.message, 'bad'); }
  };
  render();
}
