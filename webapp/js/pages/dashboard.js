// Guruh jurnali: ikki rejim — Kartalar (telefon uchun) va Jadval (to'liq matritsa) + eksport.
import { $, api, confirmDialog, esc, fmtDate, fmtNum, go, haptic, pageHeader, pctClass, toast } from '../core.js';
import { avatar, emptyState, icon, iconBox, pctTone } from '../ui.js';

const SORTS = [['name', 'Ism'], ['avg', "O'rtacha %"], ['missing', 'Bajarilmagan']];
const MODE_KEY = 'dash_mode';

const loadMode = () => {
  try { const m = localStorage.getItem(MODE_KEY); if (m === 'cards' || m === 'table') return m; } catch { /* */ }
  return innerWidth < 640 ? 'cards' : 'table';
};

export default async function dashboard(view, gid) {
  const { groups } = await api('GET', '/groups');
  if (!groups.length) return noGroups(view);
  const group = groups.find((g) => g.id === gid) || groups[0];
  const m = await api('GET', `/groups/${group.id}/matrix`);
  let sort = 'name';
  let mode = loadMode();
  let newOpen = false;

  const sorted = () => [...m.students].sort((a, b) => {
    if (sort === 'avg') return (b.avg ?? -1) - (a.avg ?? -1);
    if (sort === 'missing') return b.missing - a.missing;
    return a.name.localeCompare(b.name);
  });
  const idx = Object.fromEntries(m.tests.map((t, i) => [t.id, i + 1]));

  // ── jadval katagi ──
  const cell = (s, t) => {
    const c = s.cells[t.id];
    if (!c || c.status === 'missing') return `<span class="cell cell-miss">${icon('x', 12)} Bajarilmagan</span>`;
    if (c.status === 'pending') return `<span class="cell cell-pend">${icon('hourglass', 12)} Kutilmoqda</span>`;
    if (c.status === 'na') return '<span class="cell text-muted">—</span>';
    return `<button class="cell ${pctClass(c.percent)} w-full mono" data-go="student/${s.id}/${t.id}">${fmtNum(c.score)}/${c.total} <span class="opacity-75">(${fmtNum(c.percent)}%)</span>${c.late ? ' ⏰' : ''}</button>`;
  };

  // ── karta ichidagi mini yorliqlar: #1: 93% ──
  const miniBadge = (s, t) => {
    const c = s.cells[t.id], n = idx[t.id];
    if (!c || c.status === 'na') return '';
    const globe = t.homework ? '' : icon('library', 11);
    if (c.status === 'done') return `<span class="badge b-${pctTone(c.percent)} mono !text-[11px]">${globe}#${n}: ${fmtNum(c.percent)}%</span>`;
    if (c.status === 'pending') return `<span class="badge b-muted mono !text-[11px]">#${n}: Kutilmoqda</span>`;
    return `<span class="badge b-bad mono !text-[11px]">#${n}: Bajarilmagan</span>`;
  };

  const studentCard = (s) => {
    const tone = pctTone(s.avg);
    return `<button class="card flex w-full flex-col gap-3 p-3.5 text-left" data-go="student/${s.id}">
      <div class="flex items-center gap-3">${avatar(s.name, 44)}
        <div class="min-w-0 flex-1"><div class="truncate text-[15px] font-semibold">${esc(s.name)}</div>
          <div class="text-xs text-muted">${s.assigned ? `Uyga vazifa: <b class="mono ${s.missing ? 'text-bad' : 'text-ok'}">${s.done}/${s.assigned}</b>` : "Uyga vazifa yo'q"}</div></div>
        <span class="badge ${s.avg === null ? 'b-muted' : `b-${tone}`} mono !px-3 !py-1.5 !text-[13px]">${s.avg === null ? '—' : fmtNum(s.avg) + '%'}</span>
      </div>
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
          <span class="min-w-0 flex-1 truncate text-sm">${esc(s.name)}${dupNames.has(norm(s.name)) ? ` <span class="badge b-warn !text-[10px]" title="Guruhda bir xil ismli o'quvchi bor">takror ism</span>` : ''}<span class="mono ml-1.5 text-[10px] text-muted">${s.id}</span></span>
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

  const table = () => `<div class="matrix-wrap"><table class="matrix"><thead><tr>
      <th class="sticky-col">O'quvchi</th><th>Uyga vazifa</th><th>O'rtacha</th>
      ${m.tests.map((t) => `<th><button class="text-left" data-go="test/${t.id}">
        <div class="max-w-[9rem] truncate font-semibold"><span class="mono text-accent">#${idx[t.id]}</span> ${t.homework ? '' : '🌐 '}${esc(t.title)}</div>
        <div class="text-[11px] font-normal text-muted">${t.deadline ? fmtDate(t.deadline) : fmtDate(t.created_at).split(' ')[0]}</div>
        <div class="mono text-[11px] font-normal text-muted">${t.done}/${m.students.length} · ${t.avg === null ? '—' : fmtNum(t.avg) + '%'}</div></button></th>`).join('')}
    </tr></thead><tbody>${sorted().map((s) => `<tr>
      <td class="sticky-col"><button class="flex max-w-[9.5rem] items-center gap-2 text-left font-semibold" data-go="student/${s.id}">${avatar(s.name, 26)}<span class="truncate">${esc(s.name)}</span></button></td>
      <td class="mono text-center font-semibold ${s.missing ? 'text-bad' : s.assigned ? 'text-ok' : 'text-muted'}">${s.assigned ? `${s.done}/${s.assigned}` : '—'}</td>
      <td><span class="cell ${pctClass(s.avg)} mono">${s.avg === null ? '—' : fmtNum(s.avg) + '%'}</span></td>
      ${m.tests.map((t) => `<td>${cell(s, t)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

  const render = () => {
    const totalHw = m.tests.filter((t) => t.homework).length;
    const doneAll = m.students.reduce((s, x) => s + x.done, 0);
    const avgs = m.students.map((s) => s.avg).filter((x) => x !== null);
    const avg = avgs.length ? avgs.reduce((a, b) => a + b, 0) / avgs.length : null;
    const stat = (v, l, cls = '') => `<div class="text-center"><div class="mono text-[22px] font-bold leading-none ${cls}">${v}</div><div class="mt-1.5 text-[11px] font-medium text-muted">${l}</div></div>`;
    view.innerHTML = pageHeader('Guruh jurnali', 'Natijalar va uyga vazifalar') + `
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
      </div>

      ${manage()}
      ${!m.students.length ? emptyState({ art: 'group', title: "Guruhda hali o'quvchi yo'q", text: "Taklif havolasini o'quvchilarga yuboring — ular bosganda avtomatik qo'shiladi.",
          cta: `<button class="btn btn-primary" data-copy="${esc(group.invite_link)}">${icon('link', 18)}<span>Havolani nusxalash</span></button>` })
        : `${!totalHw ? `<div class="card mb-3 flex items-center gap-3 p-3.5 text-sm">${iconBox('clipboard-list', 'amber', 20)}
            <span class="flex-1 text-muted">Bu guruhga hali uyga vazifa berilmagan. Test yaratishda shu guruhni tanlang.</span>
            <button class="btn btn-primary btn-sm shrink-0" data-go="create">${icon('zap', 16)}</button></div>` : ''}
          <div class="seg mb-3"><button data-mode="cards" class="${mode === 'cards' ? 'on' : ''}">${icon('rows-3', 16)} Kartalar</button><button data-mode="table" class="${mode === 'table' ? 'on' : ''}">${icon('table-2', 16)} Jadval</button></div>
          <div class="mb-3 flex items-center gap-2 overflow-x-auto text-sm"><span class="shrink-0 text-muted">Saralash:</span>
            ${SORTS.map(([k, l]) => `<button class="tab ${sort === k ? 'on' : ''}" data-sort="${k}">${l}</button>`).join('')}</div>
          ${mode === 'cards' ? `${legend()}<div class="space-y-2.5">${sorted().map(studentCard).join('')}</div>` : table()}`}`;
  };

  view.onclick = async (e) => {
    const g = e.target.closest('[data-g]');
    if (g) { haptic(); go(`dashboard/${g.dataset.g}`, { replace: true }); return; }
    const md = e.target.closest('[data-mode]');
    if (md) { mode = md.dataset.mode; try { localStorage.setItem(MODE_KEY, mode); } catch { /* */ } render(); return; }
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
  view.innerHTML = pageHeader('Guruh jurnali') + emptyState({
    art: 'group', title: "Hali guruh yo'q", text: "Guruh yarating va taklif havolasini o'quvchilarga yuboring.",
    cta: `<form id="ng" class="flex w-full max-w-sm gap-2"><input class="input" id="ng-name" maxlength="60" placeholder="11-A Matematika"><button class="btn btn-primary shrink-0">Yaratish</button></form>`,
  });
  $('#ng', view).addEventListener('submit', (e) => { e.preventDefault(); createGroup($('#ng-name', view).value); });
}
