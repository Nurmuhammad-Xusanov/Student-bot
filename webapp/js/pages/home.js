import { esc, getMe } from '../core.js';

const ROLE = { student: "👨‍🎓 O'quvchi", teacher: '👨‍🏫 Ustoz', super_admin: '🛡 Super-admin' };

const tile = (go, icon, title, sub) => `<button class="tile" data-go="${go}">
  <span class="text-2xl">${icon}</span><span class="font-semibold">${title}</span>
  <span class="text-xs text-muted">${sub}</span></button>`;

export default async function home(view) {
  const me = await getMe();
  const teacher = me.is_teacher;
  view.innerHTML = `
    <div class="mb-5">
      <div class="text-sm text-muted">Assalomu alaykum,</div>
      <h1 class="text-2xl font-bold">${esc(me.name)}</h1>
      <span class="mt-2 inline-block rounded-full bg-card px-3 py-1 text-xs text-muted border border-line">${ROLE[me.role]}</span>
    </div>
    ${teacher ? `<div class="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Ustoz</div>
    <div class="grid grid-cols-2 gap-3 mb-6">
      ${tile('create', '⚡', 'Test tuzish', "Kalitni qo'lda kiritish")}
      ${tile('import', '📥', 'JSON import', 'AI tuzgan testni yuklash')}
      ${tile('tests', '📋', 'Testlarim', 'Natijalar va boshqaruv')}
      ${tile('dashboard', '📊', 'Guruh jurnali', 'Uyga vazifalar jadvali')}
      ${tile('search', '🔍', "O'quvchi qidirish", 'Profil va natijalar')}
      ${tile('solve', '📝', 'Test yechish', 'Kod orqali')}
    </div>` : `
    <div class="grid grid-cols-2 gap-3 mb-6">
      ${tile('solve', '📝', 'Test yechish', 'Test kodi orqali')}
      ${tile('results', '📈', 'Natijalarim', 'Barcha yechgan testlarim')}
    </div>`}
    ${me.groups.length ? `<div class="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Guruhlarim</div>
      <div class="flex flex-wrap gap-2">${me.groups.map((g) =>
        `<span class="rounded-full bg-card border border-line px-3 py-1 text-sm">🏫 ${esc(g.name)}</span>`).join('')}</div>` : ''}
  `;
}
