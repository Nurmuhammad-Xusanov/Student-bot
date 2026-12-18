// Ustozning barcha o'quvchilari (guruhlar bo'yicha), qidiruv bilan. Bosilsa — o'quvchi profili.
import { $, api, esc, heroHeader } from '../core.js';
import { avatar, emptyState, icon } from '../ui.js';

export default async function students(view) {
  const { students: list } = await api('GET', '/students');
  if (!list.length) {
    view.innerHTML = heroHeader("O'quvchilar") + emptyState({
      art: 'group', title: "Hali o'quvchi yo'q", text: "Guruh yarating va taklif havolasini o'quvchilarga yuboring.",
      cta: `<button class="btn btn-primary" data-go="dashboard">${icon('school', 18)} Guruhlar</button>`,
    });
    return;
  }
  const row = (s) => `<button class="card flex w-full items-center gap-3 p-3 text-left" data-go="student/${s.id}">${avatar(s.name, 42)}
    <span class="min-w-0 flex-1"><span class="block truncate text-[15px] font-semibold">${esc(s.name)}</span>
    <span class="block truncate text-xs text-muted">${s.groups.length ? esc(s.groups.join(', ')) : 'guruhsiz'}</span></span>
    <span class="text-muted">${icon('chevron-right', 18)}</span></button>`;
  view.innerHTML = heroHeader("O'quvchilar", `${list.length} ta o'quvchi`) + `
    <input class="input mb-3" id="q" placeholder="Ism bo'yicha qidirish" autocomplete="off">
    <div class="space-y-2" id="list">${list.map(row).join('')}</div>`;
  $('#q', view).addEventListener('input', (e) => {
    const words = e.target.value.toLowerCase().split(/\s+/).filter(Boolean);
    const shown = list.filter((s) => words.every((w) => s.name.toLowerCase().includes(w)));
    $('#list', view).innerHTML = shown.length ? shown.map(row).join('') : '<div class="card p-6 text-center text-sm text-muted">Topilmadi.</div>';
  });
}
