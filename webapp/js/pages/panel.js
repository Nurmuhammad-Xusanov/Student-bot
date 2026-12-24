// Test boshqaruv paneli: kod bloki, reyting (medal + progress), xatolar tahlili (eng qiyin 3 savol), kalit, sozlamalar, yakunlash.
import {
  $, api, confirmDialog, esc, fmtDate, fmtNum, getMe, go, haptic, isoToLocal, localToIso, heroHeader, renderMath, shareLink, toast,
} from '../core.js';
import { OPTION_LABELS, attemptsRow, switchRow } from '../forms.js';
import { animateRings, badge, icon, iconBox, medal, pctTone } from '../ui.js';

const durFmt = (sec) => { const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), r = sec % 60; return h ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}` : `${m}:${String(r).padStart(2, '0')}`; };

const TABS = [['rank', 'Reyting', 'trophy'], ['mist', 'Xatolar', 'target'], ['key', 'Kalit', 'key-round'], ['sus', 'Nazorat', 'triangle-alert'], ['set', 'Sozlamalar', 'settings']];
const groupCode = (c) => String(c).replace(/^(\d{3})(\d{3})$/, '$1 $2');
const tv = (p) => (pctTone(p) === 'muted' ? 'muted' : pctTone(p));

export default async function panel(view, tid) {
  const [data, me] = await Promise.all([api('GET', `/tests/${tid}/results`), getMe()]);
  const st = { tab: 'rank' };
  const t = data.test;
  const qt = t.question_types;
  const byNum = Object.fromEntries((data.questions || []).map((q) => [q.num, q]));
  const link = `https://t.me/${me.bot_username}?start=t_${t.code}`;
  const keyStr = (n) => {
    const v = data.key[n] || [];
    return qt[n - 1] === 'c' ? (v[0] || '').toUpperCase() : v.join(' | ');
  };
  const given = (n, a) => (a ? (qt[n - 1] === 'c' ? a.toUpperCase() : a) : '—');
  const snippet = (n) => { const x = (byNum[n]?.text || '').replace(/\$/g, '').replace(/\s+/g, ' ').trim(); return x.length > 70 ? x.slice(0, 70) + '…' : x; };

  const header = () => `
    <div class="card mb-3 p-4">
      <div class="mb-3.5 flex flex-wrap items-center gap-1.5">
        ${t.status === 'active' ? badge('Faol', 'ok', 'circle-check') : badge('Yakunlangan', 'muted', 'lock')}
        ${t.group_name ? badge(esc(t.group_name), 'accent', 'school') : badge('Ochiq test', 'b-line'.slice(2), 'library')}
        ${t.deadline ? badge(fmtDate(t.deadline), 'warn', 'clock') : ''}
      </div>
      <div class="flex items-end justify-between gap-3">
        <div><div class="text-[11px] font-semibold uppercase tracking-wider text-muted">Test kodi</div>
          <div class="code-block mt-1.5">${groupCode(t.code)}</div></div>
        <div class="text-right text-xs text-muted"><div class="mono text-base font-bold text-fg">${t.question_count}</div>savol</div>
      </div>
      <div class="mt-4 grid grid-cols-3 gap-2">
        <button class="btn btn-ghost btn-sm" data-copy="${t.code}">${icon('copy', 16)}<span>Kod</span></button>
        <button class="btn btn-ghost btn-sm" data-copy="${esc(link)}">${icon('link', 16)}<span>Havola</span></button>
        <button class="btn btn-primary btn-sm" data-a="share">${icon('send', 16)}<span>Ulashish</span></button>
      </div>
      <button class="btn btn-ghost btn-sm mt-2 w-full" data-a="copy">${icon('copy', 16)}<span>Boshqa guruhga ham berish</span></button>
      <div id="copybox"></div>
      <button class="btn btn-ghost btn-sm mt-2 w-full" data-a="pdf">${icon('file-text', 16)}<span>PDF hisobot (botga yuborish)</span></button>
      <div class="mt-4 grid grid-cols-3 gap-2 border-t border-line pt-4 text-center">
        <div><div class="mono text-xl font-bold">${data.ranking.length}</div><div class="mt-1 text-[11px] font-medium text-muted">yechgan</div></div>
        <div><div class="mono text-xl font-bold ${t.stats.avg === null ? 'text-muted' : `text-${tv(t.stats.avg)}`}">${t.stats.avg === null ? '—' : fmtNum(t.stats.avg) + '%'}</div><div class="mt-1 text-[11px] font-medium text-muted">o'rtacha</div></div>
        <div><div class="mono text-xl font-bold ${data.not_solved.length ? 'text-bad' : 'text-muted'}">${t.group_name ? data.not_solved.length : '—'}</div><div class="mt-1 text-[11px] font-medium text-muted">yechmagan</div></div>
      </div>
    </div>`;

  // Hisobot bloki (PDF'dagi kabi): asosiy ko'rsatkichlar + natijalar taqsimoti
  const summary = () => {
    const rk = data.ranking, n = rk.length;
    const scores = rk.map((r) => r.correct + (r.bonus || 0)).sort((a, b) => a - b);
    const median = n % 2 ? scores[(n - 1) / 2] : (scores[n / 2 - 1] + scores[n / 2]) / 2;
    const best = rk[0], worst = rk[n - 1];
    const ge60 = rk.filter((r) => r.percent >= 60).length, full = rk.filter((r) => r.percent >= 100).length;
    const kpi = (label, val, sub, col) => `<div class="card relative overflow-hidden p-3 pl-4">
      <i class="absolute bottom-3 left-2 top-3 w-[3px] rounded-full" style="background:rgb(var(--${col}))"></i>
      <div class="text-[10px] font-semibold uppercase tracking-wider text-muted">${label}</div>
      <div class="mono mt-1 text-xl font-bold leading-none">${val}</div>
      <div class="mt-1 truncate text-[11px] text-muted">${sub}</div></div>`;
    const buckets = [['81–100%', 81, 101, 'ok'], ['61–80%', 61, 81, 'accent'], ['41–60%', 41, 61, 'gold'], ['21–40%', 21, 41, 'warn'], ['0–20%', 0, 21, 'bad']]
      .map(([l, lo, hi, col]) => ({ l, col, c: rk.filter((r) => r.percent >= lo && r.percent < hi).length }));
    const mx = Math.max(1, ...buckets.map((b) => b.c));
    const tm = rk.map((r) => r.duration_s).filter((x) => x !== null && x !== undefined);
    const tAvg = tm.length ? Math.round(tm.reduce((x, y) => x + y, 0) / tm.length) : null;
    const fastest = tm.length ? rk.find((r) => r.duration_s === Math.min(...tm)) : null;
    const slowest = tm.length ? rk.find((r) => r.duration_s === Math.max(...tm)) : null;
    const retakers = rk.filter((r) => r.attempts > 1).length;
    return `<div class="mb-3 grid grid-cols-2 gap-2.5">
        ${kpi('Eng yuqori ball', fmtNum(best.correct + (best.bonus || 0)), esc(best.name), 'ok')}
        ${kpi('Eng past ball', fmtNum(worst.correct + (worst.bonus || 0)), esc(worst.name), 'bad')}
        ${kpi("O'rtacha / mediana", `${fmtNum(scores.reduce((a, b) => a + b, 0) / n)} / ${fmtNum(median)}`, `${fmtNum(t.stats.avg)}% o'rtacha foiz`, 'gold')}
        ${kpi('60%+ / 100%', `${ge60} / ${full}`, `${Math.round((ge60 / n) * 100)}% qatnashchilar 60%+`, 'accent')}
        ${kpi("⏱ O'rtacha vaqt", tAvg === null ? '—' : durFmt(tAvg), 'sarflangan vaqt', 'accent')}
        ${kpi('Qayta urinish', `${retakers} ta`, '2 va undan ko\'p urinish', 'gold')}
        ${kpi('Eng tez', fastest ? durFmt(fastest.duration_s) : '—', fastest ? esc(fastest.name) : '', 'ok')}
        ${kpi('Eng uzoq', slowest ? durFmt(slowest.duration_s) : '—', slowest ? esc(slowest.name) : '', 'warn')}
      </div>
      <div class="card mb-3 p-4"><div class="mb-3 flex items-center gap-2 text-[15px] font-bold">${icon('chart-column', 18)} Natijalar taqsimoti</div>
        <div class="space-y-2.5">${buckets.map((b) => `<div class="flex items-center gap-3 text-sm">
          <span class="mono w-[4.2rem] shrink-0 text-xs font-semibold text-muted">${b.l}</span>
          <div class="bar flex-1"><i style="width:${(b.c / mx) * 100}%;background:rgb(var(--${b.col}))"></i></div>
          <span class="mono w-[4.6rem] shrink-0 text-right text-[11px] text-muted">${b.c} ta (${Math.round((b.c / n) * 100)}%)</span></div>`).join('')}</div></div>
      <div class="card mb-3 p-4"><div class="mb-3 flex items-center gap-2 text-[15px] font-bold">${icon('trophy', 18)} Eng yaxshi uchlik</div>
        <div class="space-y-3">${rk.slice(0, 3).map((r, i) => `<button class="flex w-full items-center gap-3 text-left" data-go="attempts/${t.id}/${r.student_id}">${medal(i + 1)}
          <span class="min-w-0 flex-1"><span class="block truncate text-sm font-semibold">${esc(r.name)}</span>
          <span class="mono block text-[11px] text-muted">${fmtNum(r.correct + (r.bonus || 0))}/${r.total} ball${r.duration_s !== null && r.duration_s !== undefined ? ' · ⏱ ' + durFmt(r.duration_s) : ''}</span></span>
          <span class="mono text-lg font-bold text-${tv(r.percent)}">${fmtNum(r.percent)}%</span></button>`).join('')}</div></div>`;
  };

  const rankTab = () => {
    if (!data.ranking.length) return `<div class="card p-8 text-center text-sm text-muted">${icon('hourglass', 26)}<div class="mt-2">Hali hech kim yechmagan.</div></div>${unfinished()}${notSolved()}`;
    return `${summary()}
      <div class="mb-2 mt-1 flex items-baseline justify-between"><div class="flex items-center gap-2 text-[15px] font-bold">${icon('list-ordered', 18)} Barcha natijalar</div>
        <span class="text-xs text-muted">${data.ranking.length} ta · eng yaxshi urinish</span></div>
      <div class="space-y-2.5">${data.ranking.map((r) => {
      const tone = tv(r.percent);
      const dur = r.duration_s !== null && r.duration_s !== undefined ? durFmt(r.duration_s) : null;
      return `<button class="card flex w-full items-center gap-3 p-3.5 text-left" data-go="attempts/${t.id}/${r.student_id}">
          ${medal(r.place)}
          <span class="min-w-0 flex-1">
            <span class="flex items-center justify-between gap-2"><span class="truncate text-[15px] font-semibold">${esc(r.name)}</span><span class="mono text-sm font-bold text-${tone}">${fmtNum(r.percent)}%</span></span>
            <span class="bar mt-1.5 block"><i style="width:${r.percent}%;background:rgb(var(--${tone}))"></i></span>
            <span class="mono mt-1.5 flex flex-wrap gap-x-2.5 gap-y-0.5 text-[11px] text-muted">
              <span><b class="text-fg">${fmtNum(r.correct + (r.bonus || 0))}</b>/${r.total}</span>
              ${dur ? `<span>⏱ <b class="${r.duration_s < 900 ? 'text-bad' : 'text-fg'}">${dur}</b></span>` : ''}
              <span>${fmtDate(r.submitted_at)}</span>
              ${r.attempts > 1 ? `<span class="text-accent">🔁 ${r.attempts} urinish</span>` : ''}
              ${r.late ? '<span class="text-warn">kechikkan</span>' : ''}${r.away_count ? `<span>👀 ${r.away_count}×</span>` : ''}${r.bonus ? `<span>${r.bonus > 0 ? '+' : ''}${fmtNum(r.bonus)} bonus</span>` : ''}</span>
          </span>
          <span class="text-muted">${icon('chevron-right', 18)}</span>
        </button>`;
    }).join('')}</div>${unfinished()}${notSolved()}`;
  };

  const unfinished = () => ((data.unfinished || []).length ? `<div class="card mt-3 border-warn/40 p-4">
      <div class="mb-2.5 flex items-center gap-2 text-sm font-bold text-warn">${icon('timer-off', 18)} Boshlagan, lekin topshirmagan (${data.unfinished.length})</div>
      ${data.unfinished.map((u) => `<div class="flex items-center justify-between gap-3 border-t border-line py-2 text-sm first:border-0"><span class="truncate font-semibold">${esc(u.name)}</span>
        <span class="shrink-0 text-xs text-muted">${u.no}-urinish · ${fmtDate(u.started_at)} · ${u.expired ? '<b class="text-bad">vaqti tugagan (sarflangan)</b>' : "<b class='text-ok'>davom etmoqda</b>"}</span></div>`).join('')}</div>` : '');

  const notSolved = () => (data.not_solved.length ? `<div class="card mt-3 border-bad/30 p-4">
      <div class="mb-2.5 flex items-center gap-2 text-sm font-bold text-bad">${icon('circle-x', 18)} Bajarilmagan (${data.not_solved.length})</div>
      <div class="flex flex-wrap gap-1.5">${data.not_solved.map((n) => `<span class="badge b-bad !text-xs">${esc(n)}</span>`).join('')}</div></div>` : '');

  const mistTab = () => {
    if (!data.ranking.length) return `<div class="card p-8 text-center text-sm text-muted">${icon('hourglass', 26)}<div class="mt-2">Hali hech kim yechmagan.</div></div>`;
    const stats = [...data.question_stats].sort((a, b) => b.wrong - a.wrong);
    const hard = stats.filter((s) => s.wrong > 0).slice(0, 3);
    const pc = (s) => (s.total ? Math.round((s.wrong / s.total) * 100) : 0);
    return `${hard.length ? `<div class="card mb-3 border-warn/40 bg-warn/[.06] p-4">
        <div class="mb-3 flex items-center gap-2 text-[15px] font-bold text-warn">${icon('triangle-alert', 18)} Eng qiyin ${hard.length} ta savol</div>
        <div class="space-y-3">${hard.map((s, i) => `<div class="flex items-center gap-3">
          <span class="mono grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-warn/15 text-sm font-bold text-warn">${s.num}</span>
          <div class="min-w-0 flex-1"><div class="flex items-baseline justify-between gap-2"><span class="truncate text-sm font-semibold">${snippet(s.num) ? esc(snippet(s.num)) : `${s.num}-savol`}</span>
            <span class="mono shrink-0 text-sm font-bold text-bad">${pc(s)}%</span></div>
            <div class="bar mt-1.5"><i style="width:${pc(s)}%;background:rgb(var(--bad))"></i></div>
            <div class="mono mt-1 text-[11px] text-muted">${s.wrong}/${s.total} ta o'quvchi xato qilgan</div></div></div>`).join('')}</div></div>`
      : `<div class="card mb-3 flex items-center gap-3 p-4 text-sm font-semibold text-ok">${icon('trophy', 20)} Barcha savollar to'g'ri yechilgan!</div>`}
      <div class="card mb-3 p-4"><div class="mb-3 flex items-center gap-2 text-[15px] font-bold">${icon('chart-column', 18)} Savollar bo'yicha xatolar</div>
      <div class="space-y-2.5">${stats.map((s) => `<div class="flex items-center gap-3 text-sm">
        <span class="mono w-8 shrink-0 text-xs font-semibold text-muted">${s.num}</span>
        <div class="bar flex-1"><i style="width:${pc(s)}%;background:rgb(var(--${pc(s) >= 60 ? 'bad' : pc(s) >= 30 ? 'warn' : 'ok'}))"></i></div>
        <span class="mono w-[4.6rem] shrink-0 text-right text-[11px] text-muted">${s.wrong}/${s.total} · ${pc(s)}%</span></div>`).join('')}</div></div>
      <div class="card p-4"><div class="mb-2 flex items-center gap-2 text-[15px] font-bold">${icon('users-round', 18)} O'quvchilar xatolari</div>
      <div>${[...data.ranking].sort((a, b) => a.name.localeCompare(b.name)).map((r) => `
        <button class="flex w-full items-start gap-3 border-t border-line py-2.5 text-left first:border-0" data-go="student/${r.student_id}/${t.id}">
          <span class="min-w-0 flex-1"><span class="block text-sm font-semibold">${esc(r.name)}</span>
            <span class="mono block text-xs ${r.wrong.length ? 'text-bad' : 'text-ok'}">${r.wrong.length ? r.wrong.join(', ') : "xatosiz"}</span></span>
          <span class="mt-1 text-muted">${icon('chevron-right', 16)}</span></button>`).join('')}</div></div>`;
  };

  const keyTab = () => (t.has_text
    ? `<div class="space-y-2.5">${Array.from({ length: t.question_count }, (_, i) => i + 1).map((n) => `<div class="card p-3.5 text-sm">
        <div class="flex gap-2"><span class="mono font-bold text-muted">${n}.</span><span class="qtext min-w-0 flex-1">${esc(byNum[n]?.text || '')}</span></div>
        <div class="mt-2 flex flex-wrap items-center gap-1.5">${badge(`${icon('check', 12)} ${esc(keyStr(n))}`, 'ok')}${byNum[n]?.options?.[keyStr(n)] ? `<span class="qtext text-muted">${esc(byNum[n].options[keyStr(n)])}</span>` : ''}</div></div>`).join('')}</div>`
    : `<div class="card grid grid-cols-2 gap-x-7 px-4 py-2 sm:grid-cols-3">${Array.from({ length: t.question_count }, (_, i) => i + 1).map((n) =>
        `<div class="flex items-center justify-between border-b border-line py-2 text-sm"><span class="mono text-xs text-muted">${n}</span><b class="mono">${esc(keyStr(n))}</b></div>`).join('')}</div>`);

  const susTab = () => {
    const it = data.integrity || { pairs: [], fast: [], away: [] };
    const note = `<div class="card mb-3 flex items-start gap-3 p-3.5 text-[13px] leading-snug">${iconBox('info', 'sky', 18, '!w-9 !h-9 !rounded-xl')}
      <span class="text-muted">Tizim faqat <b class="text-fg">belgilaydi</b> — qaror sizniki. Bir xil darslikdan tayyorlangan o'quvchilar ham o'xshash xato qilishi mumkin.</span></div>`;
    if (!it.flagged) return note + `<div class="card flex items-center gap-3 p-4 text-sm font-semibold text-ok">${icon('shield-check', 20)} Shubhali holat topilmadi.</div>`;
    const sec = (title, ic, body) => `<div class="mb-1.5 mt-4 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted">${icon(ic, 14)} ${title}</div><div class="space-y-2.5">${body}</div>`;
    const pairs = it.pairs.length ? sec(`Shubhali juftliklar (${it.pairs.length})`, 'users-round', it.pairs.map((p) => `<div class="card p-3.5">
        <div class="flex items-center justify-between gap-2"><span class="min-w-0 truncate text-sm font-semibold">${esc(p.a)} <span class="text-muted">↔</span> ${esc(p.b)}</span>${badge(p.level === 'high' ? 'yuqori' : "o'rta", p.level === 'high' ? 'bad' : 'warn')}</div>
        <div class="mt-1.5 text-xs text-muted"><b class="text-fg">${p.same.length} ta</b> bir xil xato javob (${p.wrong_a} va ${p.wrong_b} xatodan)${p.gap_s !== null ? ` · topshirish farqi ${durFmt(p.gap_s)}` : ''}</div>
        <div class="mono mt-1 text-[11px] text-bad">Savollar: ${p.same.join(', ')}</div></div>`).join('')) : '';
    const fast = it.fast.length ? sec(`G'ayritabiiy tez (${it.fast.length})`, 'timer', it.fast.map((f) => `<div class="card flex items-center justify-between gap-2 p-3.5 text-sm">
        <span class="min-w-0 truncate font-semibold">${esc(f.name)}</span><span class="mono shrink-0 text-xs text-muted">${durFmt(f.duration_s)} · ${fmtNum(f.percent)}%</span></div>`).join('')) : '';
    const away = it.away.length ? sec(`Ilovadan ko'p chiqqanlar (${it.away.length})`, 'eye', it.away.map((a) => `<div class="card flex items-center justify-between gap-2 p-3.5 text-sm">
        <span class="min-w-0 truncate font-semibold">${esc(a.name)}</span><span class="mono shrink-0 text-xs text-muted">${a.count}× · ${durFmt(a.seconds)}</span></div>`).join('')) : '';
    return note + pairs + fast + away;
  };

  const setTab = () => `
    <div class="card mb-3 space-y-4 p-4">
      <div><label class="label">Test nomi</label>
        <div class="flex gap-2"><input class="input" id="s-title" maxlength="100" value="${esc(t.title)}">
        <button class="ibtn" data-a="title" aria-label="Saqlash">${icon('save', 20)}</button></div></div>
      <div><label class="label">Tugash vaqti</label>
        <div class="flex gap-2"><input class="input" type="datetime-local" id="s-deadline" value="${isoToLocal(t.deadline)}">
        <button class="ibtn" data-a="deadline" aria-label="Saqlash">${icon('save', 20)}</button></div>
        ${t.deadline ? `<button class="mt-2.5 flex items-center gap-1.5 text-sm font-medium text-bad" data-a="clear-deadline">${icon('x', 14)} Muddatni olib tashlash</button>` : ''}</div>
      ${t.accept_late && t.deadline ? `<div><label class="label">Kechikib qabul qilish tugashi</label>
        <div class="flex gap-2"><input class="input" type="datetime-local" id="s-late" value="${isoToLocal(t.close_at)}">
        <button class="ibtn" data-a="late-until" aria-label="Saqlash">${icon('save', 20)}</button></div>
        <div class="mt-1.5 text-xs leading-snug text-muted">Muddat o'tgach topshirmaganlarga darhol ogohlantirish ketadi; shu vaqtgacha kechikib topshirish mumkin, keyin test o'zi yopiladi va natijalar yuboriladi (belgilanmasa — muddatdan 4 soat keyin).</div></div>` : ''}
    </div>
    <div class="card divide-y divide-line px-4">${Object.entries(OPTION_LABELS).map(([k, l]) => switchRow(k, t[k], l)).join('')}${attemptsRow(t.max_attempts || 1)}</div>`;

  const footer = () => {
    const bc = t.broadcast;
    if (t.status === 'active') return `<button class="btn btn-danger mt-6 w-full" data-a="finish">${icon('flag', 18)} Testni yakunlash</button>`;
    if (bc?.status === 'partial') return `<button class="btn btn-primary mt-6 w-full" data-a="resume">${icon('send', 18)} Qolganlarga yuborish (${bc.cursor}/${bc.total})</button>`;
    return `${t.group_name ? `<button class="btn btn-ghost mt-6 w-full" data-a="resend">${icon('send', 18)} Natijalarni o'quvchilarga qayta yuborish</button>` : ''}
      <div class="mt-4 flex items-center justify-center gap-2 text-center text-sm text-muted">${icon('lock', 16)} Test yakunlangan, natijalar o'quvchilarga yuborilgan.</div>`;
  };

  const render = () => {
    const y = window.scrollY;
    view.innerHTML = heroHeader(esc(t.title), 'Test boshqaruv paneli') + header() + `
      <div class="tabs mb-4">${TABS.map(([k, l, ic]) => `<button class="tab ${st.tab === k ? 'on' : ''}" data-tab="${k}">${icon(ic, 16)}${l}${k === 'sus' && data.integrity?.flagged ? ` <span class="badge b-warn !px-1.5 !py-0 !text-[10px]">${data.integrity.flagged}</span>` : ''}</button>`).join('')}</div>
      <div id="tab" class="page-in">${{ rank: rankTab, mist: mistTab, key: keyTab, sus: susTab, set: setTab }[st.tab]()}</div>
      ${footer()}`;
    if (st.tab === 'key') renderMath($('#tab', view));
    animateRings(view);
    window.scrollTo(0, y);
  };

  const patch = async (body, msg) => {
    try {
      const { test } = await api('PATCH', `/tests/${t.id}`, body);
      Object.assign(t, test);
      haptic('success'); toast(msg, 'ok'); render();
    } catch (e) { haptic('error'); toast(e.message, 'bad'); }
  };

  view.onclick = async (e) => {
    const tab = e.target.closest('[data-tab]');
    if (tab) { st.tab = tab.dataset.tab; haptic(); render(); return; }
    const at = e.target.closest('[data-attempts]');
    if (at) { await patch({ max_attempts: Number(at.dataset.attempts) }, 'Urinishlar: ' + at.dataset.attempts + ' marta'); return; }
    const tg = e.target.closest('[data-toggle]');
    if (tg) { const k = tg.dataset.toggle; await patch({ [k]: !t[k] }, t[k] ? "O'chirildi" : 'Yoqildi'); return; }
    const a = e.target.closest('[data-a]');
    if (!a) return;
    switch (a.dataset.a) {
      case 'share': shareLink(link, `${t.title} — test kodi: ${t.code}`); break;
      case 'resend': {
        if (!await confirmDialog("Natijalar va guruh reytingi shu testni yechgan o'quvchilarga qayta yuborilsinmi?")) return;
        a.disabled = true;
        try { const r = await api('POST', `/tests/${t.id}/resend-results`); haptic('success'); toast(`O'quvchilarga yuborildi: ${r.sent} ta xabar`, 'ok'); }
        catch (err) { haptic('error'); toast(err.message, 'bad'); }
        a.disabled = false; break;
      }
      case 'copy': {
        const box = $('#copybox', view);
        if (box.innerHTML) { box.innerHTML = ''; break; }
        const { groups } = await api('GET', '/groups');
        const free = groups.filter((g) => g.id !== t.group_id);
        box.innerHTML = free.length ? `<div class="mt-2 space-y-2 rounded-2xl border border-line p-3">
            <select class="input" id="cp-group">${free.map((g) => `<option value="${g.id}">${esc(g.name)}</option>`).join('')}</select>
            <label class="label !mb-0 mt-1">Tugash vaqti (ixtiyoriy)</label>
            <input class="input" type="datetime-local" id="cp-deadline">
            <button class="btn btn-primary w-full" data-a="copy-go">${icon('send', 16)} Berish va xabar yuborish</button></div>`
          : '<div class="mt-2 text-center text-xs text-muted">Boshqa guruh yo\'q — avval guruh yarating.</div>';
        break;
      }
      case 'copy-go': {
        const gid = $('#cp-group', view).value, dl = $('#cp-deadline', view).value;
        if (!await confirmDialog("Test tanlangan guruhga YANGI vazifa sifatida beriladi va o'quvchilarga xabar yuboriladi. Davom etasizmi?")) return;
        a.disabled = true;
        try {
          const r = await api('POST', `/tests/${t.id}/copy`, { group_id: gid, deadline: dl ? localToIso(dl) : null });
          haptic('success'); toast(`Berildi: kod ${r.test.code} · ${r.notified.sent}/${r.notified.total} o'quvchiga xabar`, 'ok');
          go(`test/${r.test.id}`);
        } catch (err) { haptic('error'); toast(err.message, 'bad'); a.disabled = false; }
        break;
      }
      case 'pdf': {
        a.disabled = true;
        try { await api('POST', `/tests/${t.id}/report`); haptic('success'); toast('PDF hisobot botga yuborildi', 'ok'); }
        catch (e) { haptic('error'); toast(e.message, 'bad'); }
        a.disabled = false; break;
      }
      case 'title': await patch({ title: $('#s-title', view).value }, 'Nom saqlandi'); break;
      case 'deadline': {
        const v = $('#s-deadline', view).value;
        if (!v) { toast('Vaqtni tanlang', 'bad'); return; }
        await patch({ deadline: localToIso(v) }, 'Tugash vaqti saqlandi');
        break;
      }
      case 'late-until': {
        const v = $('#s-late', view).value;
        if (!v) { toast('Vaqtni tanlang', 'bad'); return; }
        await patch({ late_until: localToIso(v) }, 'Qabul qilish tugashi saqlandi');
        break;
      }
      case 'clear-deadline': await patch({ clear_deadline: true }, 'Muddat olib tashlandi'); break;
      case 'finish': {
        const ok = await confirmDialog(`Testni yakunlaysizmi? Boshqa javob qabul qilinmaydi. ${data.ranking.length} ta o'quvchiga `
          + (t.reveal_key ? "ball, o'rni va to'liq kalit" : "ball va o'rni (kalitsiz)") + ' yuboriladi.');
        if (!ok) return;
        await runBroadcast('finish');
        break;
      }
      case 'resume': await runBroadcast('broadcast'); break;
      default:
    }
  };

  async function runBroadcast(kind) {
    toast('Yuborilmoqda...');
    try {
      const { broadcast: bc } = await api('POST', `/tests/${t.id}/${kind}`);
      t.status = 'finished';
      t.broadcast = { status: bc.status, cursor: bc.sent, total: bc.total };
      haptic('success');
      toast(bc.busy ? 'Natijalar hozir yuborilmoqda — birozdan keyin tekshiring'
        : bc.status === 'done' ? `${bc.total} ta o'quvchiga yuborildi` : `${bc.sent}/${bc.total} yuborildi — davom ettiring`, 'ok');
      render();
    } catch (e) { haptic('error'); toast(e.message, 'bad'); }
  }

  render();
}
