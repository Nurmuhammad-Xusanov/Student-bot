// Super-admin: barcha foydalanuvchilar ro'yxati va to'liq ma'lumotlari
import { $, api, esc, fmtDate, fmtNum, onLeave, pageHeader } from '../core.js';
import { avatar, badge, emptyState, icon, pctTone } from '../ui.js';

const ROLE = { student: ["O'quvchi", 'accent', 'graduation-cap'], teacher: ['Ustoz', 'ok', 'school'], super_admin: ['Super-admin', 'warn', 'shield-check'] };
const FILTERS = [['', 'Hammasi', 'all'], ['student', "O'quvchilar", 'student'], ['teacher', 'Ustozlar', 'teacher'], ['pending', 'Kirmagan', 'pending']];
const roleBadge = (u) => (u.registered ? badge(...ROLE[u.role]) : badge('Hali kirmagan', 'muted', 'hourglass'));
let state = { q: '', role: '' };

export default async function users(view) {
  view.innerHTML = pageHeader('Foydalanuvchilar', 'Botdagi barcha ro\'yxatdan o\'tganlar') + `
    <div class="relative mb-3"><span class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">${icon('search', 20)}</span>
      <input class="input !pl-11" id="q" placeholder="Ism, @username yoki ID" autocomplete="off" value="${esc(state.q)}"></div>
    <div id="chips" class="mb-4 flex gap-2 overflow-x-auto pb-1"></div><div id="res"></div>`;
  const input = $('#q', view); const chips = $('#chips', view); const res = $('#res', view);
  let timer; let seq = 0; let counts = null;

  const drawChips = () => {
    chips.innerHTML = FILTERS.map(([v, label, k]) => `<button class="badge ${state.role === v ? 'b-accent' : 'b-muted'} !px-3.5 !py-2 !text-[13px] shrink-0" data-f="${v}">${label}${counts ? ` · ${counts[k]}` : ''}</button>`).join('');
    chips.querySelectorAll('[data-f]').forEach((b) => b.addEventListener('click', () => { state.role = b.dataset.f; drawChips(); run(); }));
  };
  const run = async () => {
    const my = ++seq;
    res.innerHTML = '<div class="flex justify-center py-8"><div class="spinner"></div></div>';
    try {
      const d = await api('GET', `/admin/users?q=${encodeURIComponent(state.q)}&role=${state.role}`);
      if (my !== seq) return;
      counts = d.counts; drawChips();
      res.innerHTML = d.users.length ? `<div class="space-y-2.5">${d.users.map((u) => `
        <button class="card flex w-full items-center gap-3.5 p-3.5 text-left" data-go="user/${u.id}">
          ${avatar(u.name || '?', 46)}
          <span class="min-w-0 flex-1"><span class="block truncate text-[15px] font-semibold">${esc(u.name || 'Ismsiz')}</span>
            <span class="mt-0.5 block truncate text-xs text-muted">${u.username ? '@' + esc(u.username) + ' · ' : ''}<span class="mono">${u.id}</span></span>
            <span class="mt-1.5 flex flex-wrap gap-1.5">${roleBadge(u)}${u.group_count ? badge(`${u.group_count} guruh`, 'muted', 'school') : ''}</span></span>
          <span class="text-muted">${icon('chevron-right', 18)}</span></button>`).join('')}</div>
        ${d.truncated ? '<div class="mt-3 text-center text-xs text-muted">Faqat dastlabki 300 tasi ko\'rsatildi — qidiruvdan foydalaning.</div>' : ''}`
        : emptyState({ art: 'search', title: 'Hech kim topilmadi', text: "Boshqa so'z yoki filtr bilan urinib ko'ring." });
    } catch (e) { if (my === seq) res.innerHTML = `<div class="card p-4 text-sm text-bad">${esc(e.message)}</div>`; }
  };
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { state.q = input.value.trim(); run(); }, 300); });
  onLeave(() => clearTimeout(timer));
  drawChips(); run();
}

const kv = (k, v) => `<div class="flex items-start justify-between gap-4 border-t border-line py-2.5 text-sm first:border-0"><span class="shrink-0 text-muted">${k}</span><span class="min-w-0 break-words text-right font-medium">${v}</span></div>`;

export async function userDetail(view, id) {
  const d = await api('GET', `/admin/users/${id}`);
  const u = d.user;
  const term = u.role === 'teacher' ? (u.teacher_until ? `${fmtDate(u.teacher_until)} gacha` : 'umrbod') : null;
  const stat = (v, label, cls = '') => `<div class="kpi"><div class="mono text-[22px] font-bold leading-none ${cls}">${v}</div><div class="mt-1.5 text-[11px] font-medium leading-tight text-muted">${label}</div></div>`;
  view.innerHTML = pageHeader('Foydalanuvchi') + `
    <div class="card mb-3 flex items-center gap-4 p-4">${avatar(u.name || '?', 64)}
      <div class="min-w-0 flex-1"><div class="truncate text-lg font-bold tracking-tight">${esc(u.name || 'Ismsiz')}</div>
        <div class="text-sm text-muted">${u.username ? '@' + esc(u.username) : "username yo'q"}</div>
        <div class="mt-2 flex flex-wrap gap-1.5">${roleBadge(u)}</div></div></div>
    <div class="card mb-3 px-4 py-1">
      ${kv('Telegram ID', `<span class="mono">${u.id}</span>`)}
      ${kv("Ro'yxatdan o'tgan", fmtDate(u.created_at))}
      ${kv('Oxirgi kirish', fmtDate(u.last_seen_at))}
      ${term ? kv('Ustozlik muddati', term) : ''}
      ${kv('Bot xabarnomalari', u.settings.notify === false ? "o'chiq" : 'yoqiq')}
    </div>
    <div class="mb-3 grid grid-cols-3 gap-2.5">
      ${stat(d.solved.count, 'yechgan testlar')}
      ${stat(d.solved.avg === null ? '—' : fmtNum(d.solved.avg) + '%', "o'rtacha", d.solved.avg === null ? 'text-muted' : `text-${pctTone(d.solved.avg)}`)}
      ${stat(d.joined_groups.length, "a'zo guruhlar")}
    </div>
    ${d.solved.last_at ? `<div class="mb-3 text-xs text-muted">Oxirgi test: ${fmtDate(d.solved.last_at)}</div>` : ''}
    ${d.can_profile && (u.role === 'student' || d.solved.count) ? `<button class="card mb-4 flex w-full items-center gap-3.5 p-3.5 text-left" data-go="student/${u.id}"><span class="min-w-0 flex-1"><span class="block text-[15px] font-semibold">Natijalar va uyga vazifalar</span><span class="block text-xs text-muted">Barcha testlari, javoblari, bajarilmaganlari</span></span><span class="text-muted">${icon('chevron-right', 18)}</span></button>` : ''}
    ${section("A'zo bo'lgan guruhlari", d.joined_groups.map((g) => `<div class="flex items-center justify-between gap-3 border-t border-line py-2.5 text-sm first:border-0"><span class="truncate">${esc(g.name)}</span>${g.archived ? badge('arxiv', 'muted') : ''}</div>`))}
    ${d.owned_groups.length ? section('Ochgan guruhlari', d.owned_groups.map((g) => `<div class="flex items-center justify-between gap-3 border-t border-line py-2.5 text-sm first:border-0"><span class="truncate">${esc(g.name)}</span><span class="shrink-0 text-xs text-muted">${g.member_count} o'quvchi · ${g.test_count} test</span></div>`)) : ''}
    ${d.owned_tests.length ? section('Yaratgan testlari', d.owned_tests.map((t) => `<button class="flex w-full items-center justify-between gap-3 border-t border-line py-2.5 text-left text-sm first:border-0" data-go="test/${t.id}"><span class="truncate"><span class="mono text-xs text-muted">#${t.code}</span> ${esc(t.title)}</span><span class="shrink-0 text-xs text-muted">${t.status === 'active' ? 'faol' : 'yakunlangan'}</span></button>`)) : ''}`;
}

function section(title, rows) {
  return `<div class="mb-2.5 mt-5 text-xs font-semibold uppercase tracking-wider text-muted">${title}</div>
    <div class="card px-4 py-1">${rows.length ? rows.join('') : '<div class="py-3 text-sm text-muted">Yo\'q</div>'}</div>`;
}
