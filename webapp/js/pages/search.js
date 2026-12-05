// 🔍 O'quvchi qidirish
import { $, api, esc, onLeave, pageHeader } from '../core.js';

let lastQuery = '';

export default async function search(view) {
  view.innerHTML = pageHeader("🔍 O'quvchi qidirish", "Ism yoki familiya bo'yicha") + `
    <input class="input mb-4" id="q" placeholder="Masalan: Valiyev" autocomplete="off" value="${esc(lastQuery)}">
    <div id="res"></div>`;
  const input = $('#q', view);
  const res = $('#res', view);
  let timer; let seq = 0;

  const run = async () => {
    const q = input.value.trim();
    lastQuery = q;
    if (q.length < 2) { res.innerHTML = '<div class="text-center text-sm text-muted">Kamida 2 ta harf yozing.</div>'; return; }
    const my = ++seq;
    res.innerHTML = '<div class="flex justify-center py-6"><div class="spinner"></div></div>';
    try {
      const { students } = await api('GET', `/students/search?q=${encodeURIComponent(q)}`);
      if (my !== seq) return;
      res.innerHTML = students.length ? `<div class="space-y-2">${students.map((s) => `
        <button class="card w-full p-3 text-left" data-go="student/${s.id}">
          <div class="font-semibold">${esc(s.name)}</div>
          <div class="text-xs text-muted">${s.groups?.length ? '🏫 ' + s.groups.map(esc).join(', ') : s.username ? '@' + esc(s.username) : 'guruhsiz'}</div>
        </button>`).join('')}</div>` : '<div class="card p-6 text-center text-muted">Hech kim topilmadi.</div>';
    } catch (e) {
      if (my === seq) res.innerHTML = `<div class="card p-4 text-bad">${esc(e.message)}</div>`;
    }
  };

  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 350); });
  onLeave(() => clearTimeout(timer));
  setTimeout(() => input.focus(), 150);
  run();
}
