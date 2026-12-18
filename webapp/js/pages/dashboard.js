// Guruh jurnali (test panelidagi Reyting uslubida): ko'rsatkichlar, taqsimot, eng yaxshi uchlik, o'quvchilar ro'yxati + eksport.
import { $, api, confirmDialog, copyText, esc, fmtNum, go, haptic, heroHeader, shareLink, toast } from '../core.js';
import { avatar, emptyState, icon, iconBox, medal, pctTone } from '../ui.js';

const SORTS = [['avg', "O'rtacha %"], ['name', 'Ism'], ['missing', 'Bajarilmagan']];

export default async function dashboard(view, gid) {
  const { groups } = await api('GET', '/groups');
  if (!groups.length) return noGroups(view);
  const group = groups.find((g) => g.id === gid) || groups[0];
  const m = await api('GET', `/groups/${group.id}/matrix`);
  let sort = 'avg';
  let newOpen = false;

  const sorted = () => [...m.students].sort((a, b) => {
    if (sort === 'avg') return (b.avg ?? -1) - (a.avg ?? -1);
    if (sort === 'missing') return b.missing - a.missing;
    return a.name.localeCompare(b.name);
  });
  const idx = Object.fromEntries(m.tests.map((t, i) => [t.id, i + 1]));

  // ── karta ichidagi mini yorliqlar: #1: 93% ──
  const miniBadge = (s, t) => {
    const c = s.cells[t.id], n = idx[t.id];
    if (!c || c.status === 'na') return '';
    const globe = t.homework ? '' : icon('library', 11);
    if (c.status === 'done') return `<span class="badge b-${pctTone(c.percent)} mono !text-[11px]">${globe}#${n}: ${fmtNum(c.percent)}%</span>`;
    if (c.status === 'pending') return `<span class="badge b-muted mono !text-[11px]">#${n}: Kutilmoqda</span>`;
    return `<span class="badge b-bad mono !text-[11px]">#${n}: Bajarilmagan</span>`;
  };

  // o'rtacha bo'yicha o'rin (bir xil o'rtachalar — bir xil o'rin)
  const place = (() => {
    const by = [...m.students].filter((x) => x.avg !== null).sort((a, b) => b.avg - a.avg);
    const out = {}; let prev = null, pl = 0;
    by.forEach((x, i) => { if (x.avg !== prev) { pl = i + 1; prev = x.avg; } out[x.id] = pl; });
    return out;
  })();
  const studentRow = (s) => {
    const tone = s.avg === null ? 'muted' : pctTone(s.avg);
    return `<button class="card flex w-full flex-col gap-2.5 p-3.5 text-left" data-go="student/${s.id}">
      <div class="flex items-center gap-3">${sort === 'avg' && place[s.id] ? (place[s.id] <= 3 ? medal(place[s.id]) : `<span class="mono grid h-9 w-9 shrink-0 place-items-center text-sm font-bold text-muted">${place[s.id]}</span>`) : avatar(s.name, 40)}
        <span class="min-w-0 flex-1"><span class="flex items-center justify-between gap-2"><span class="truncate text-[15px] font-semibold">${esc(s.name)}${s.name_ok === false ? ' <span class="badge b-bad !text-[10px]">ism noto\'g\'ri</span>' : ''}</span>
          <span class="mono text-sm font-bold ${tone === 'muted' ? 'text-muted' : `text-${tone}`}">${s.avg === null ? '—' : fmtNum(s.avg) + '%'}</span></span>
          <span class="bar mt-1.5 block"><i style="width:${s.avg ?? 0}%;background:rgb(var(--${tone}))"></i></span>
          <span class="mono mt-1 block text-[11px] text-muted">${s.assigned ? `Uyga vazifa: <b class="${s.missing ? 'text-bad' : 'text-ok'}">${s.done}/${s.assigned}</b>${s.missing ? ` · ${s.missing} ta bajarilmagan` : ''}` : "Uyga vazifa yo'q"}</span></span>
        <span class="text-muted">${icon('chevron-right', 18)}</span></div>
      ${m.tests.length ? `<div class="flex flex-wrap gap-1.5">${m.tests.map((t) => miniBadge(s, t)).join('') || '<span class="text-xs text-muted">Hali natija yo\'q</span>'}</div>` : ''}
    </button>`;
  };

  // Guruhni boshqarish: o'quvchini chiqarish va guruhni o'chirish
  const norm = (n) => n.toLowerCase().split(/\s+/).filter(Boolean).join(' ');
  const dupNames = (() => { const c = {}; m.students.forEach((x) => { c[norm(x.name)] = (c[norm(x.name)] || 0) + 1; }); return new Set(Object.keys(c).filter((k) => c[k] > 1)); })();
  const manage = () => `<details class="card mb-3 px-4 py-3"><summary class="flex cursor-pointer list-none items-center justify-between text-sm font-semibold">
      <span class="flex items-center gap-2">${icon('settings', 16)} Guruhni boshqarish</span><span class="text-muted">${icon('chevron-down', 16)}</span></summary>
    <div class="mt-3 border-t border-line pt-3">
      ${m.students.length ? `<div class="mb-1 text-xs font-semibold uppercase tracking-wider text-muted">O'quvchilarni chiqarish</div>
        <div class="mb-3">${[...m.students].sort((a, b) => a.name.localeCompare(b.name)).map((s) => `<div class="flex items-center gap-3 border-b border-line py-1.5 last:border-0">
          <span class="min-w-0 flex-1 truncate text-sm">${esc(s.name)}${dupNames.has(norm(s.name)) ? ` <span class="badge b-warn !text-[10px]" title="Guruhda bir xil ismli o'quvchi bor">takror ism</span>` : ''}${s.name_ok === false ? ` <span class="badge b-bad !text-[10px]" title="Haqiqiy ism-familiyaga o'xshamaydi">ism noto'g'ri</span>` : ''}<span class="mono ml-1.5 text-[10px] text-muted">${s.id}</span></span>
          <button class="btn btn-ghost btn-sm shrink-0 !text-bad" data-a="kick" data-sid="${s.id}" data-name="${esc(s.name)}">${icon('user-x', 16)}<span>Chiqarish</span></button></div>`).join('')}</div>` : ''}
      <button class="btn btn-danger w-full" data-a="delgroup">${icon('trash-2', 18)} Guruhni o'chirish</button>
      <div class="mt-2 text-center text-xs text-muted">Testlar va natijalar saqlanib qoladi, havola ishlamay qoladi.</div>
    </div></details>`;

  const legend = () => (m.tests.length ? `<details class="card mb-3 px-4 py-3"><summary class="flex cursor-pointer list-none items-center justify-between text-sm font-semibold">
      <span class="flex items-center gap-2">${icon('list', 16)} Testlar ro'yxati (${m.tests.length})</span><span class="text-muted">${icon('chevron-down', 16)}</span></summary>
    <div class="mt-3 space-y-2 border-t border-line pt-3">${m.tests.map((t) => `<button class="flex min-h-[46px] w-full items-center gap-2.5 text-left text-sm" data-go="test/${t.id}">
      <span class="mono w-7 shrink-0 text-xs font-bold text-accent">#${idx[t.id]}</span><span class="min-w-0 flex-1 truncate">${t.homework ? '' : icon('library', 12) + ' '}${esc(t.title)}</span>
      <span class="mono shrink-0 text-xs text-muted">${t.code}</span><span class="shrink-0 text-xs text-muted">${t.done}/${m.students.length}</span></button>`).join('')}
      ${m.tests.some((t) => !t.homework) ? `<div class="flex items-center gap-1.5 pt-1 text-xs text-muted">${icon('library', 12)} — uyga vazifa emas (qo'shimcha test), «bajarilmagan» hisoblanmaydi.</div>` : ''}</div></details>` : '');

  const kpi = (label, val, sub, col) => `<div class="card relative overflow-hidden p-3 pl-4">
      <i class="absolute bottom-3 left-2 top-3 w-[3px] rounded-full" style="background:rgb(var(--${col}))"></i>
      <div class="text-[10px] font-semibold uppercase tracking-wider text-muted">${label}</div>
      <div class="mono mt-1 text-xl font-bold leading-none">${val}</div>
      <div class="mt-1 truncate text-[11px] text-muted">${sub}</div></div>`;

  const summary = () => {
    const ranked = m.students.filter((x) => x.avg !== null).sort((a, b) => b.avg - a.avg);
    const n = ranked.length;
    if (!n) return '';
    const totalHw = m.tests.filter((t) => t.homework).length;
    const doneAll = m.students.reduce((x, y) => x + y.done, 0);
    const missAll = m.students.reduce((x, y) => x + y.missing, 0);
    const avg = ranked.reduce((x, y) => x + y.avg, 0) / n;
    const best = ranked[0], worst = ranked[n - 1];
    const ge60 = ranked.filter((x) => x.avg >= 60).length;
    const buckets = [['81–100%', 81, 101, 'ok'], ['61–80%', 61, 81, 'accent'], ['41–60%', 41, 61, 'gold'], ['21–40%', 21, 41, 'warn'], ['0–20%', 0, 21, 'bad']]
      .map(([l, lo, hi, col]) => ({ l, col, c: ranked.filter((x) => x.avg >= lo && x.avg < hi).length }));
    const mx = Math.max(1, ...buckets.map((b) => b.c));
    return `<div class="mb-3 grid grid-cols-2 gap-2.5">
        ${kpi("O'rtacha natija", fmtNum(avg) + '%', `${n} ta o'quvchi bo'yicha`, 'gold')}
        ${kpi('Uyga vazifa', totalHw ? `${doneAll}/${totalHw * m.students.length}` : '—', 'bajarilgan', 'ok')}
        ${kpi("Eng yuqori o'rtacha", fmtNum(best.avg) + '%', esc(best.name), 'ok')}
        ${kpi("Eng past o'rtacha", fmtNum(worst.avg) + '%', esc(worst.name), 'bad')}
        ${kpi('60%+ o\'quvchilar', `${ge60} / ${n}`, `${Math.round((ge60 / n) * 100)}% qatnashchilar`, 'accent')}
        ${kpi('Bajarilmagan', String(missAll), 'uyga vazifa', missAll ? 'bad' : 'ok')}
      </div>
      <div class="card mb-3 p-4"><div class="mb-3 flex items-center gap-2 text-[15px] font-bold">${icon('chart-column', 18)} O'rtacha natijalar taqsimoti</div>
        <div class="space-y-2.5">${buckets.map((b) => `<div class="flex items-center gap-3 text-sm">
          <span class="mono w-[4.2rem] shrink-0 text-xs font-semibold text-muted">${b.l}</span>
          <div class="bar flex-1"><i style="width:${(b.c / mx) * 100}%;background:rgb(var(--${b.col}))"></i></div>
          <span class="mono w-[4.6rem] shrink-0 text-right text-[11px] text-muted">${b.c} ta (${Math.round((b.c / n) * 100)}%)</span></div>`).join('')}</div></div>
      <div class="card mb-3 p-4"><div class="mb-3 flex items-center gap-2 text-[15px] font-bold">${icon('trophy', 18)} Eng yaxshi uchlik</div>
        <div class="space-y-3">${ranked.slice(0, 3).map((x, i) => `<button class="flex w-full items-center gap-3 text-left" data-go="student/${x.id}">${medal(i + 1)}
          <span class="min-w-0 flex-1"><span class="block truncate text-sm font-semibold">${esc(x.name)}</span>
          <span class="mono block text-[11px] text-muted">${x.assigned ? `uyga vazifa ${x.done}/${x.assigned}` : `${x.solved} ta test`}</span></span>
          <span class="mono text-lg font-bold text-${pctTone(x.avg)}">${fmtNum(x.avg)}%</span></button>`).join('')}</div></div>`;
  };

  const render = () => {
    const totalHw = m.tests.filter((t) => t.homework).length;
    const doneAll = m.students.reduce((s, x) => s + x.done, 0);
    const avgs = m.students.map((s) => s.avg).filter((x) => x !== null);
    const avg = avgs.length ? avgs.reduce((a, b) => a + b, 0) / avgs.length : null;
    const stat = (v, l, cls = '') => `<div class="text-center"><div class="mono text-[22px] font-bold leading-none ${cls}">${v}</div><div class="mt-1.5 text-[11px] font-medium text-muted">${l}</div></div>`;
    view.innerHTML = heroHeader('Guruh jurnali', 'Natijalar va uyga vazifalar') + `
      <div class="tabs mb-3">${groups.map((g) => `<button class="tab ${g.id === group.id ? 'on' : ''}" data-g="${g.id}">${icon('school', 16)}${esc(g.name)}</button>`).join('')}
        <button class="tab" data-a="new">${icon('plus', 16)} Guruh</button></div>
      ${newOpen ? `<form class="card mb-3 flex gap-2 p-3" id="ng"><input class="input" id="ng-name" maxlength="60" placeholder="Yangi guruh nomi"><button class="btn btn-primary shrink-0">Yaratish</button></form>` : ''}

      <div class="card mb-3 p-4">
        <div class="grid grid-cols-3 gap-2">${stat(m.students.length, "o'quvchi")}${stat(totalHw, 'uyga vazifa')}${stat(avg === null ? '—' : fmtNum(avg) + '%', "o'rtacha", avg === null ? '' : `text-${pctTone(avg)}`)}</div>
        ${totalHw ? `<div class="mt-3 flex items-center gap-2.5"><div class="bar flex-1"><i style="width:${(doneAll / (totalHw * Math.max(1, m.students.length))) * 100}%;background:rgb(var(--ok))"></i></div>
          <span class="mono text-xs font-semibold text-muted">${doneAll}/${totalHw * m.students.length} bajarilgan</span></div>` : ''}
        <div class="mt-3.5 grid grid-cols-3 gap-2">
          <button class="btn btn-ghost btn-sm" data-copy="${esc(group.invite_link)}">${icon('link', 16)}<span>Havola</span></button>
          <button class="btn btn-ghost btn-sm" data-a="xlsx">${icon('file-spreadsheet', 16)}<span>Excel</span></button>
          <button class="btn btn-ghost btn-sm" data-a="csv">${icon('download', 16)}<span>CSV</span></button>
        </div>
        <div class="mt-2 grid grid-cols-2 gap-2">
          <button class="btn btn-ghost btn-sm" data-a="gpl">${icon('users-round', 16)}<span>Ota-onalar havolasi</span></button>
          <button class="btn btn-primary btn-sm" data-a="gpls">${icon('send', 16)}<span>Ulashish</span></button>
        </div>
      </div>

      ${manage()}
      ${!m.students.length ? emptyState({ art: 'group', title: "Guruhda hali o'quvchi yo'q", text: "Taklif havolasini o'quvchilarga yuboring — ular bosganda avtomatik qo'shiladi.",
          cta: `<button class="btn btn-primary" data-copy="${esc(group.invite_link)}">${icon('link', 18)}<span>Havolani nusxalash</span></button>` })
        : `${!totalHw ? `<div class="card mb-3 flex items-center gap-3 p-3.5 text-sm">${iconBox('clipboard-list', 'amber', 20)}
            <span class="flex-1 text-muted">Bu guruhga hali uyga vazifa berilmagan. Test yaratishda shu guruhni tanlang.</span>
            <button class="btn btn-primary btn-sm shrink-0" data-go="import">${icon('wand-sparkles', 16)}</button></div>` : ''}
          ${summary()}
          <div class="mb-2 mt-1 flex items-baseline justify-between"><div class="flex items-center gap-2 text-[15px] font-bold">${icon('list-ordered', 18)} Barcha o'quvchilar</div>
            <span class="text-xs text-muted">${m.students.length} ta</span></div>
          <div class="mb-3 flex items-center gap-2 overflow-x-auto text-sm"><span class="shrink-0 text-muted">Saralash:</span>
            ${SORTS.map(([k, l]) => `<button class="tab ${sort === k ? 'on' : ''}" data-sort="${k}">${l}</button>`).join('')}</div>
          ${legend()}<div class="space-y-2.5">${sorted().map(studentRow).join('')}</div>`}`;
  };

  view.onclick = async (e) => {
    const g = e.target.closest('[data-g]');
    if (g) { haptic(); go(`dashboard/${g.dataset.g}`, { replace: true }); return; }
    const so = e.target.closest('[data-sort]');
    if (so) { sort = so.dataset.sort; render(); return; }
    const a = e.target.closest('[data-a]')?.dataset.a;
    if (a === 'new') { newOpen = !newOpen; render(); $('#ng-name', view)?.focus(); }
    if (a === 'kick') {
      const btn = e.target.closest('[data-a="kick"]');
      if (!await confirmDialog(`${btn.dataset.name} guruhdan chiqarilsinmi?`)) return;
      try { await api('DELETE', `/groups/${group.id}/members/${btn.dataset.sid}`); haptic('success'); toast('Guruhdan chiqarildi', 'ok'); go(`dashboard/${group.id}`, { replace: true }); }
      catch (err) { haptic('error'); toast(err.message, 'bad'); }
      return;
    }
    if (a === 'delgroup') {
      if (!await confirmDialog(`«${group.name}» guruhi o'chirilsinmi? A'zolar chiqariladi, havola ishlamaydi. Natijalar saqlanadi.`)) return;
      try { await api('DELETE', `/groups/${group.id}`); haptic('success'); toast("Guruh o'chirildi", 'ok'); go('dashboard', { replace: true }); }
      catch (err) { haptic('error'); toast(err.message, 'bad'); }
      return;
    }
    if (a === 'gpl' || a === 'gpls') {
      try {
        const { link } = await api('GET', `/groups/${group.id}/parent-link`);
        if (a === 'gpl') { await copyText(link); haptic('success'); toast("Ota-onalar havolasi nusxalandi", 'ok'); }
        else shareLink(link, `${group.name}: farzandingiz natijalari botga kelishi uchun shu havolani bosing, ro'yxatdan farzandingizni tanlang`);
      } catch (err) { haptic('error'); toast(err.message, 'bad'); }
      return;
    }
    if (a === 'xlsx' || a === 'csv') {
      toast('Fayl tayyorlanmoqda...');
      try {
        await api('POST', `/groups/${group.id}/export?fmt=${a}`);
        haptic('success'); toast('Fayl bot chatiga yuborildi', 'ok');
      } catch (err) { haptic('error'); toast(err.message, 'bad'); }
    }
  };
  view.onsubmit = (e) => {
    if (e.target.id !== 'ng') return;
    e.preventDefault();
    createGroup($('#ng-name', view).value);
  };
  render();
}

async function createGroup(raw) {
  const name = (raw || '').trim();
  if (!name) { toast('Guruh nomini yozing', 'bad'); return; }
  try {
    const { group } = await api('POST', '/groups', { name });
    haptic('success');
    toast('Guruh yaratildi', 'ok');
    go(`dashboard/${group.id}`, { replace: true });
  } catch (e) { toast(e.message, 'bad'); }
}

function noGroups(view) {
  view.innerHTML = heroHeader('Guruh jurnali') + emptyState({
    art: 'group', title: "Hali guruh yo'q", text: "Guruh yarating va taklif havolasini o'quvchilarga yuboring.",
    cta: `<form id="ng" class="flex w-full max-w-sm gap-2"><input class="input" id="ng-name" maxlength="60" placeholder="11-A Matematika"><button class="btn btn-primary shrink-0">Yaratish</button></form>`,
  });
  $('#ng', view).addEventListener('submit', (e) => { e.preventDefault(); createGroup($('#ng-name', view).value); });
}
