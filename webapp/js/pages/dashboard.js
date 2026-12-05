// 📊 Guruh natijalari va uyga vazifalar — matritsa jadval + eksport.
import { $, api, copyText, empty, esc, fmtDate, fmtNum, go, haptic, pageHeader, pctClass, toast } from '../core.js';

const SORTS = [['name', 'Ism'], ['avg', "O'rtacha %"], ['missing', 'Bajarilmagan']];

export default async function dashboard(view, gid) {
  const { groups } = await api('GET', '/groups');
  if (!groups.length) return noGroups(view);
  const group = groups.find((g) => g.id === gid) || groups[0];
  const m = await api('GET', `/groups/${group.id}/matrix`);
  let sort = 'name';
  let newOpen = false;

  const cell = (s, t) => {
    const c = s.cells[t.id];
    if (!c || c.status === 'missing') return '<span class="cell cell-miss">❌ Bajarilmagan</span>';
    if (c.status === 'pending') return '<span class="cell cell-pend">⏳ Kutilmoqda</span>';
    if (c.status === 'na') return '<span class="cell text-muted">—</span>';
    return `<button class="cell ${pctClass(c.percent)} w-full" data-go="student/${s.id}/${t.id}">
      ${fmtNum(c.score)}/${c.total} <span class="opacity-75">(${fmtNum(c.percent)}%)</span>${c.late ? ' ⏰' : ''}</button>`;
  };

  const sorted = () => [...m.students].sort((a, b) => {
    if (sort === 'avg') return (b.avg ?? -1) - (a.avg ?? -1);
    if (sort === 'missing') return b.missing - a.missing;
    return a.name.localeCompare(b.name);
  });

  const render = () => {
    const totalHw = m.tests.filter((t) => t.homework).length;
    const extraCount = m.tests.length - totalHw;
    const doneAll = m.students.reduce((s, x) => s + x.done, 0);
    const avgs = m.students.map((s) => s.avg).filter((x) => x !== null);
    view.innerHTML = pageHeader('📊 Guruh jurnali', 'Natijalar va uyga vazifalar') + `
      <div class="tabs mb-3">${groups.map((g) =>
        `<button class="tab ${g.id === group.id ? 'on' : ''}" data-g="${g.id}">🏫 ${esc(g.name)}</button>`).join('')}
        <button class="tab" data-a="new">＋ Guruh</button></div>
      ${newOpen ? `<form class="card p-3 mb-3 flex gap-2" id="ng"><input class="input !py-2" id="ng-name" maxlength="60"
        placeholder="Yangi guruh nomi"><button class="btn btn-primary !py-2 shrink-0">Yaratish</button></form>` : ''}

      <div class="card p-4 mb-3">
        <div class="grid grid-cols-3 gap-2 text-center">
          <div><div class="text-lg font-bold">${m.students.length}</div><div class="text-xs text-muted">o'quvchi</div></div>
          <div><div class="text-lg font-bold">${totalHw}</div><div class="text-xs text-muted">uyga vazifa</div></div>
          <div><div class="text-lg font-bold">${avgs.length ? fmtNum(avgs.reduce((a, b) => a + b, 0) / avgs.length) + '%' : '—'}</div><div class="text-xs text-muted">o'rtacha</div></div>
        </div>
        <div class="mt-3 flex gap-2">
          <button class="btn btn-ghost flex-1 !py-2 text-sm" data-a="invite">🔗 Taklif havolasi</button>
          <button class="btn btn-ghost !py-2 text-sm" data-a="xlsx">📤 Excel</button>
          <button class="btn btn-ghost !py-2 text-sm" data-a="csv">CSV</button>
        </div>
        ${totalHw ? `<div class="mt-2 text-xs text-muted">Bajarilgan: ${doneAll}/${totalHw * m.students.length}</div>` : ''}
      </div>

      ${!m.students.length ? empty('👥', "Guruhda hali o'quvchi yo'q.<br>Taklif havolasini o'quvchilarga yuboring.")
        : `${!totalHw ? `<div class="card mb-3 flex items-center gap-3 p-3 text-sm">
            <span class="flex-1 text-muted">Bu guruhga hali uyga vazifa berilmagan. Test yaratishda shu guruhni tanlang.</span>
            <button class="btn btn-primary shrink-0 !py-2 text-sm" data-go="create">⚡ Test</button></div>` : ''}
          ${extraCount ? `<div class="mb-2 text-xs text-muted">🌐 belgili ustunlar — o'quvchilar yechgan boshqa testlaringiz (uyga vazifa emas, «bajarilmagan» hisoblanmaydi).</div>` : ''}
          <div class="mb-2 flex items-center gap-2 text-sm"><span class="text-muted">Saralash:</span>
            ${SORTS.map(([k, l]) => `<button class="tab !py-1 ${sort === k ? 'on' : ''}" data-sort="${k}">${l}</button>`).join('')}</div>
          <div class="matrix-wrap"><table class="matrix">
            <thead><tr>
              <th class="sticky-col">O'quvchi</th><th>Uyga vazifa</th><th>O'rtacha</th>
              ${m.tests.map((t) => `<th><button class="text-left" data-go="test/${t.id}">
                <div class="max-w-[9rem] truncate font-semibold">${t.homework ? '' : '🌐 '}#${t.code} ${esc(t.title)}</div>
                <div class="text-[11px] font-normal text-muted">${t.deadline ? '🕒 ' + fmtDate(t.deadline) : fmtDate(t.created_at).split(' ')[0]}</div>
                <div class="text-[11px] font-normal text-muted">${t.done}/${m.students.length} · ${t.avg === null ? '—' : fmtNum(t.avg) + '%'}</div>
              </button></th>`).join('')}
            </tr></thead>
            <tbody>${sorted().map((s) => `<tr>
              <td class="sticky-col"><button class="truncate text-left font-semibold text-accent max-w-[9rem]" data-go="student/${s.id}">${esc(s.name)}</button></td>
              <td class="text-center ${s.missing ? 'text-red-300' : s.assigned ? 'text-ok' : 'text-muted'} font-semibold">${s.assigned ? `${s.done}/${s.assigned}` : '—'}</td>
              <td><span class="cell ${pctClass(s.avg)}">${s.avg === null ? '—' : fmtNum(s.avg) + '%'}</span></td>
              ${m.tests.map((t) => `<td>${cell(s, t)}</td>`).join('')}
            </tr>`).join('')}</tbody>
          </table></div>`}`;
  };

  view.onclick = async (e) => {
    const g = e.target.closest('[data-g]');
    if (g) { haptic(); go(`dashboard/${g.dataset.g}`, { replace: true }); return; }
    const so = e.target.closest('[data-sort]');
    if (so) { sort = so.dataset.sort; haptic(); render(); return; }
    const a = e.target.closest('[data-a]')?.dataset.a;
    if (a === 'invite') copyText(group.invite_link);
    if (a === 'new') { newOpen = !newOpen; render(); $('#ng-name', view)?.focus(); }
    if (a === 'xlsx' || a === 'csv') {
      toast('⏳ Fayl tayyorlanmoqda...');
      try {
        await api('POST', `/groups/${group.id}/export?fmt=${a}`);
        haptic('success'); toast('✅ Fayl bot chatiga yuborildi', 'ok');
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
    toast('✅ Guruh yaratildi', 'ok');
    go(`dashboard/${group.id}`, { replace: true });
  } catch (e) { toast(e.message, 'bad'); }
}

function noGroups(view) {
  view.innerHTML = pageHeader('📊 Guruh jurnali') + `
    <div class="card p-6 text-center">
      <div class="text-4xl">🏫</div>
      <div class="mt-2 font-semibold">Hali guruh yo'q</div>
      <div class="mt-1 text-sm text-muted">Guruh yarating va taklif havolasini o'quvchilarga yuboring.</div>
      <form class="mt-4 flex gap-2" id="ng"><input class="input" id="ng-name" maxlength="60" placeholder="11-A Matematika">
        <button class="btn btn-primary shrink-0">Yaratish</button></form>
    </div>`;
  $('#ng', view).addEventListener('submit', (e) => { e.preventDefault(); createGroup($('#ng-name', view).value); });
}
