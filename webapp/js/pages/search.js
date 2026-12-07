// O'quvchi qidirish
import { $, api, esc, onLeave, pageHeader } from '../core.js';
import { avatar, badge, emptyState, icon } from '../ui.js';

let lastQuery = '';

export default async function search(view) {
  view.innerHTML = pageHeader("O'quvchi qidirish", "Ism yoki familiya bo'yicha") + `
    <div class="relative mb-4"><span class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">${icon('search', 20)}</span>
      <input class="input !pl-11" id="q" placeholder="Masalan: Valiyev" autocomplete="off" value="${esc(lastQuery)}"></div>
    <div id="res"></div>`;
  const input = $('#q', view);
  const res = $('#res', view);
  let timer; let seq = 0;

  const hint = () => emptyState({ art: 'search', title: 'Ism yozing', text: "Kamida 2 ta harf kiriting — o'quvchilaringiz orasidan qidiramiz." });
  const run = async () => {
    const q = input.value.trim();
    lastQuery = q;
    if (q.length < 2) { res.innerHTML = hint(); return; }
    const my = ++seq;
    res.innerHTML = '<div class="flex justify-center py-8"><div class="spinner"></div></div>';
    try {
      const { students } = await api('GET', `/students/search?q=${encodeURIComponent(q)}`);
      if (my !== seq) return;
      res.innerHTML = students.length ? `<div class="space-y-2.5">${students.map((s) => `
        <button class="card flex w-full items-center gap-3.5 p-3.5 text-left" data-go="student/${s.id}">
          ${avatar(s.name, 46)}
          <span class="min-w-0 flex-1"><span class="block truncate text-[15px] font-semibold">${esc(s.name)}</span>
            <span class="mt-1 flex flex-wrap gap-1.5">${s.groups?.length ? s.groups.map((g) => badge(esc(g), 'muted', 'school')).join('') : `<span class="text-xs text-muted">${s.username ? '@' + esc(s.username) : 'guruhsiz'}</span>`}</span></span>
          <span class="text-muted">${icon('chevron-right', 18)}</span></button>`).join('')}</div>`
        : emptyState({ art: 'search', title: 'Hech kim topilmadi', text: "Ismni boshqacha yozib ko'ring (faqat o'z guruhlaringiz va testlaringizni yechganlar qidiriladi)." });
    } catch (e) {
      if (my === seq) res.innerHTML = `<div class="card p-4 text-sm text-bad">${esc(e.message)}</div>`;
    }
  };

  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 350); });
  onLeave(() => clearTimeout(timer));
  setTimeout(() => input.focus(), 150);
  run();
}
