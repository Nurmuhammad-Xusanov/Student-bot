import { api, esc, getMe, go, fmtDate, fmtNum } from '../core.js';
import { avatar, badge, icon, iconBox, pctTone } from '../ui.js';
import { bindOtp, otpHtml } from '../otp.js';

const ROLE = { student: ["O'quvchi", 'graduation-cap'], teacher: ['Ustoz', 'school'], super_admin: ['Super-admin', 'shield-check'] };

function header(me) {
  const [label, ic] = ROLE[me.role] || ROLE.student;
  return `<div class="mb-4 flex items-center gap-2.5"><img src="img/ibratli.webp" alt="" class="h-9 w-9 rounded-xl ring-1 ring-gold/30" width="36" height="36">
      <div class="leading-tight"><div class="text-[13px] font-bold tracking-wide text-accent">IBRATLI STUDY</div><div class="text-[11px] text-muted">O'quv markazi</div></div></div>
    <div class="mb-5 flex items-center gap-3.5">
    ${avatar(me.name, 52)}
    <div class="min-w-0 flex-1"><div class="text-sm text-muted">Assalomu alaykum,</div>
      <h1 class="truncate text-[22px] font-bold leading-tight tracking-tight">${esc(me.name)}</h1></div>
    ${badge(label, me.role === 'student' ? 'accent' : 'ok', ic)}
  </div>`;
}

const row = (to, tone, ic, title, sub) => `<button class="flex w-full items-center gap-3.5 p-3.5 text-left" data-go="${to}">
  ${iconBox(ic, tone, 20)}<span class="min-w-0 flex-1"><span class="block text-[15px] font-semibold">${title}</span><span class="block text-xs text-muted">${sub}</span></span>
  <span class="text-muted">${icon('chevron-right', 18)}</span></button>`;

const actionCard = (to, tone, ic, title, sub) => `<button class="tile" data-go="${to}">
  ${iconBox(ic, tone, 22)}<span><span class="block text-[15px] font-bold leading-tight">${title}</span><span class="mt-0.5 block text-xs leading-snug text-muted">${sub}</span></span></button>`;

const groupsChips = (me) => (me.groups.length ? `<div class="mt-6"><div class="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted">${icon('users-round', 14)} Guruhlarim</div>
  <div class="flex flex-wrap gap-2">${me.groups.map((g) => `<span class="badge b-muted !px-3 !py-1.5 !text-[13px]">${icon('school', 14)}${esc(g.name)}</span>`).join('')}</div></div>` : '');

export default async function home(view) {
  const me = await getMe();
  return me.is_teacher ? teacherHome(view, me) : studentHome(view, me);
}

// ───────────── O'QUVCHI ─────────────
async function studentHome(view, me) {
  const [{ results }, { pending }] = await Promise.all([
    api('GET', '/my/results').catch(() => ({ results: [] })),
    api('GET', '/my/pending').catch(() => ({ pending: [] })),
  ]);
  const n = results.length;
  const avg = n ? results.reduce((s, r) => s + r.percent, 0) / n : null;
  const tone = pctTone(avg);
  const hw = pending.length ? `<div class="mb-3">
      <div class="mb-2 flex items-center gap-2 text-sm font-bold">${icon('clipboard-list', 18)} Uyga vazifalar ${badge(String(pending.length), 'warn')}</div>
      <div class="card divide-y divide-line overflow-hidden">${pending.map((t) => `<button class="flex w-full items-center gap-3.5 p-3.5 text-left" data-go="solve/${t.code}">
        ${iconBox('clipboard-list', 'amber', 20)}
        <span class="min-w-0 flex-1"><span class="block truncate text-[15px] font-semibold">${esc(t.title)}</span>
          <span class="block truncate text-xs text-muted">${t.group ? esc(t.group) + ' · ' : ''}${t.deadline ? fmtDate(t.deadline) + (t.late ? ' · o\'tib ketgan' : ' gacha') : 'muddat belgilanmagan'}</span></span>
        <span class="text-muted">${icon('chevron-right', 18)}</span></button>`).join('')}</div></div>` : '';
  view.innerHTML = `${header(me)}${hw}
    <div class="card mb-3 p-4">
      <div class="flex items-end justify-between">
        <div><div class="text-xs font-medium text-muted">O'rtacha natija</div>
          <div class="mono mt-1 text-[34px] font-bold leading-none ${avg === null ? 'text-muted' : `text-${tone}`}">${avg === null ? '—' : `${fmtNum(avg)}<span class="text-xl">%</span>`}</div></div>
        <div class="text-right"><div class="mono text-[26px] font-bold leading-none">${n}</div><div class="mt-1 text-xs font-medium text-muted">bajarilgan test</div></div>
      </div>
      <div class="bar mt-4"><i style="width:0%;background:rgb(var(--${avg === null ? 'muted' : tone}))" data-w="${avg ?? 0}"></i></div>
      ${n ? '' : '<div class="mt-3 text-xs text-muted">Hali test yechilmagan — birinchi testingizni boshlang.</div>'}
    </div>

    <div class="card mb-3 p-4">
      <div class="mb-3 flex items-center gap-3">${iconBox('key-round', 'blue', 20)}
        <div><div class="text-[15px] font-bold">Testga kirish</div><div class="text-xs text-muted">Ustozingiz bergan 6 xonali kodni kiriting</div></div></div>
      ${otpHtml('home-otp')}
    </div>

    <div class="card overflow-hidden"><button class="flex w-full items-center gap-3.5 p-3.5 text-left" data-go="results">
      ${iconBox('chart-column', 'emerald', 20)}<span class="min-w-0 flex-1"><span class="block text-[15px] font-semibold">Natijalarim</span><span class="block text-xs text-muted">Barcha yechgan testlar va tahlil</span></span>
      <span class="text-muted">${icon('chevron-right', 18)}</span></button></div>
    ${groupsChips(me)}`;
  requestAnimationFrame(() => view.querySelectorAll('.bar > i[data-w]').forEach((el) => { el.style.width = `${el.dataset.w}%`; }));
  bindOtp(view, (code) => go(`solve/${code}`));
}

// ───────────── USTOZ ─────────────
async function teacherHome(view, me) {
  const [tests, groups] = await Promise.all([
    api('GET', '/tests/mine').catch(() => ({ tests: [] })),
    api('GET', '/groups').catch(() => ({ groups: [] })),
  ]);
  const active = tests.tests.filter((t) => t.status === 'active').length;
  const students = groups.groups.reduce((s, g) => s + (g.member_count || 0), 0);
  const kpi = (v, label, tone, ic) => `<div class="kpi"><span class="ico mx-auto mb-2 ${tone}" style="width:36px;height:36px;border-radius:12px">${icon(ic, 18)}</span>
    <div class="mono text-[22px] font-bold leading-none">${v}</div><div class="mt-1.5 text-[11px] font-medium leading-tight text-muted">${label}</div></div>`;
  view.innerHTML = `${header(me)}
    <div class="mb-3 grid grid-cols-3 gap-2.5">
      ${kpi(active, 'Faol testlar', 'bg-accent/15 text-accent', 'clipboard-list')}
      ${kpi(students, "Jami o'quvchilar", 'bg-ok/15 text-ok', 'users-round')}
      ${kpi(groups.groups.length, 'Guruhlar', 'bg-gold/15 text-gold', 'school')}
    </div>
    <div class="mb-3 grid grid-cols-2 gap-3">
      ${actionCard('create', 'blue', 'zap', 'Yangi test', "Javoblarni qo'lda belgilash")}
      ${actionCard('import', 'violet', 'sparkles', 'AI / JSON import', 'Tayyor testni yuklash')}
      ${actionCard('dashboard', 'emerald', 'chart-column', 'Guruh jurnali', 'Uyga vazifalar jadvali')}
      ${actionCard('search', 'amber', 'search', "O'quvchi qidirish", 'Profil va natijalar')}
    </div>
    <div class="card divide-y divide-line overflow-hidden">
      ${me.role === 'super_admin' ? row('users', 'rose', 'shield-check', 'Foydalanuvchilar', "Barcha o'quvchi va ustozlar · to'liq ma'lumot") : ''}
      ${row('tests', 'sky', 'clipboard-list', 'Testlarim', `${tests.tests.length} ta test · natijalar va boshqaruv`)}
      ${row('solve', 'slate', 'key-round', 'Test yechish', 'Kod orqali o\'zingiz sinab ko\'rish')}
    </div>
    ${groupsChips(me)}`;
}
