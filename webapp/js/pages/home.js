import { api, esc, getMe, go, fmtDate, fmtNum } from '../core.js';
import { TONES, avatar, badge, icon, iconBox, initials, pctTone } from '../ui.js';
import { bindOtp, otpHtml } from '../otp.js';

const ROLE = { student: ["O'quvchi", 'graduation-cap'], teacher: ['Ustoz', 'school'], parent: ['Ota-ona', 'users-round'], super_admin: ['Super-admin', 'shield-check'] };

function header(me) {
  const [label, ic] = ROLE[me.role] || ROLE.student;
  return `<div class="mb-5 flex items-center gap-2.5"><img src="img/ibratli.webp" alt="" class="h-9 w-9 rounded-xl ring-1 ring-accent/30" width="36" height="36">
      <div class="leading-tight"><div class="text-[13px] font-bold uppercase tracking-wider text-accent">Ibratli Study</div><div class="text-[11px] text-muted">O'quv markazi</div></div></div>
    <div class="mb-5 flex items-center gap-3">
      <span class="avatar border border-accent/25 bg-accent/15 text-accent" style="width:52px;height:52px;font-size:18px">${esc(initials(me.name))}</span>
      <div class="min-w-0 flex-1">
        <div class="flex items-start justify-between gap-2">
          <span class="pt-0.5 text-sm text-muted">Assalomu alaykum,</span>
          <span class="inline-flex shrink-0 items-center gap-1 rounded-full border border-accent/30 bg-accent/15 px-2.5 py-1 text-xs font-semibold text-accent">${icon(ic, 12)}${label}</span>
        </div>
        <h1 class="mt-0.5 break-words text-xl font-bold leading-tight tracking-tight text-fg">${esc(me.name)}</h1>
      </div>
    </div>`;
}

const wrap = (inner, me) => `<div class="mx-auto flex min-h-[calc(100dvh-7.5rem)] max-w-[440px] flex-col justify-between">
  <div>${inner}</div>
  <div class="pb-2 pt-4 text-center text-xs text-fg/40">@${esc(me.bot_username || 'IbratliStudyBot')}</div></div>`;

const row = (to, tone, ic, title, sub, id = '') => `<button class="tap flex w-full items-center gap-3.5 p-3.5 text-left" data-go="${to}">
  <span class="ico-sm ${TONES[tone] || TONES.blue}">${icon(ic, 18)}</span><span class="min-w-0 flex-1"><span class="block text-[15px] font-semibold text-fg">${title}</span><span class="block truncate text-xs text-muted" ${id ? `id="${id}"` : ''}>${sub}</span></span>
  <span class="text-muted">${icon('chevron-right', 18)}</span></button>`;

const actionCard = (to, tone, ic, title, sub, primary = false) => `<button class="tap act ${primary ? 'tile-primary' : ''}" data-go="${to}">
  <span class="ico-sm ${TONES[tone] || TONES.blue}">${icon(ic, 18)}</span>
  <span class="min-w-0"><span class="block text-[13px] font-bold leading-tight text-fg">${title}</span><span class="mt-0.5 block text-[11px] leading-snug text-muted">${sub}</span></span></button>`;

const groupsChips = (me) => (me.groups.length ? `<div class="mt-6"><div class="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted">${icon('users-round', 14)} Guruhlarim</div>
  <div class="flex flex-wrap gap-2">${me.groups.map((g) => `<span class="badge b-muted !px-3 !py-1.5 !text-[13px]">${icon('school', 14)}${esc(g.name)}</span>`).join('')}</div></div>` : '');

export default async function home(view) {
  const me = await getMe();
  if (me.role === 'parent') return parentHome(view, me);
  return me.is_teacher ? teacherHome(view, me) : studentHome(view, me);
}

// ───────────── OTA-ONA ─────────────
export async function parentPage(view) { return parentHome(view, await getMe()); }

async function parentHome(view, me) {
  view.innerHTML = wrap(`${header(me)}<div class="flex justify-center py-10"><div class="spinner"></div></div>`, me);
  const { children } = await api('GET', '/parent/children').catch(() => ({ children: [] }));
  const card = (c) => `<button class="tap card flex w-full flex-col gap-3 p-3.5 text-left" data-go="child/${c.id}">
      <div class="flex items-center gap-3">${avatar(c.name, 46)}
        <div class="min-w-0 flex-1"><div class="truncate text-[15px] font-semibold text-fg">${esc(c.name)}</div>
          <div class="truncate text-xs text-muted">${c.groups.length ? esc(c.groups.join(', ')) : 'guruhsiz'}</div></div>
        <span class="text-muted">${icon('chevron-right', 18)}</span></div>
      <div class="grid grid-cols-3 gap-2 text-center">
        <div class="rounded-xl bg-fg/5 py-2"><div class="mono text-lg font-bold ${c.avg === null ? 'text-muted' : `text-${pctTone(c.avg)}`}">${c.avg === null ? '—' : fmtNum(c.avg) + '%'}</div><div class="text-[10px] text-muted">o'rtacha</div></div>
        <div class="rounded-xl bg-fg/5 py-2"><div class="mono text-lg font-bold">${c.pending}</div><div class="text-[10px] text-muted">kutilmoqda</div></div>
        <div class="rounded-xl bg-fg/5 py-2"><div class="mono text-lg font-bold ${c.missing ? 'text-bad' : 'text-ok'}">${c.missing}</div><div class="text-[10px] text-muted">bajarilmagan</div></div>
      </div></button>`;
  view.innerHTML = wrap(`${header(me)}
    <div class="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted">${icon('users-round', 14)} Farzandlarim</div>
    ${children.length ? `<div class="space-y-2.5">${children.map(card).join('')}</div>`
      : '<div class="card p-6 text-center text-sm text-muted">Farzand biriktirilmagan. Ustozdan ota-ona havolasini so\'rang.</div>'}
    <div class="card mt-3 p-4">
      <div class="mb-3 flex items-center gap-3">${iconBox('key-round', 'blue', 20)}
        <div><div class="text-[15px] font-bold">Testga kirish</div><div class="text-xs text-muted">Ustoz bergan 6 xonali kodni kiriting</div></div></div>
      ${otpHtml('home-otp')}
    </div>
    <div class="card mt-3 flex items-start gap-3 p-3.5 text-[13px] leading-snug">${iconBox('bell', 'sky', 18, '!w-9 !h-9 !rounded-xl')}
      <span class="text-muted">Xabarlar (vazifa berilganda, bajarilmaganda, natija va reyting) <b class="text-fg">botga</b> keladi. Qaysilari kerakligini botdagi ⚙️ Sozlamalarda tanlang.</span></div>`, me);
  bindOtp(view, (code) => go(`solve/${code}`));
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
  view.innerHTML = wrap(`${header(me)}${hw}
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
    ${groupsChips(me)}`, me);
  requestAnimationFrame(() => view.querySelectorAll('.bar > i[data-w]').forEach((el) => { el.style.width = `${el.dataset.w}%`; }));
  bindOtp(view, (code) => go(`solve/${code}`));
}

// ───────────── USTOZ ─────────────
async function teacherHome(view, me) {
  const sk = '<span class="skel inline-block h-7 w-10 rounded-lg align-middle"></span>';
  const stat = (id, label, tone, ic) => `<div class="stat text-center"><span class="ico-sm mx-auto ${tone}">${icon(ic, 18)}</span>
    <div class="mono mt-2.5 text-2xl font-bold leading-none tabular-nums text-fg" id="${id}">${sk}</div><div class="mt-1.5 text-[11px] font-medium leading-tight text-muted">${label}</div></div>`;
  view.innerHTML = wrap(`${header(me)}
    <div class="mb-2.5 grid grid-cols-3 gap-2.5">
      ${stat('st-active', 'Faol testlar', 'bg-accent/15 text-accent', 'clipboard-list')}
      ${stat('st-students', "Jami o'quvchilar", 'bg-ok/15 text-ok', 'users-round')}
      ${stat('st-groups', 'Guruhlar', 'bg-gold/15 text-gold', 'school')}
    </div>
    <div class="mb-3 grid grid-cols-2 gap-2.5">
      ${actionCard('create', 'blue', 'zap', 'Yangi test', "Javoblarni qo'lda belgilash", true)}
      ${actionCard('import', 'amber', 'sparkles', 'AI / JSON import', 'Tayyor testni yuklash')}
      ${actionCard('dashboard', 'emerald', 'chart-column', 'Guruh jurnali', 'Uyga vazifalar jadvali')}
      ${actionCard('search', 'amber', 'search', "O'quvchi qidirish", 'Profil va natijalar')}
    </div>
    <div class="card divide-y divide-line overflow-hidden !rounded-2xl">
      ${me.role === 'super_admin' ? row('users', 'rose', 'shield-check', 'Foydalanuvchilar', "Barcha o'quvchi va ustozlar · to'liq ma'lumot") : ''}
      ${me.children_count ? row('children', 'sky', 'users-round', 'Farzandlarim', `${me.children_count} ta farzand · natijalar va taqqoslash`) : ''}
      ${row('tests', 'blue', 'clipboard-list', 'Testlarim', 'natijalar va boshqaruv', 'nav-tests')}
      ${row('solve', 'amber', 'key-round', 'Test yechish', "Kod orqali o'zingiz sinab ko'rish")}
    </div>
    ${groupsChips(me)}`, me);
  const [tests, groups] = await Promise.all([
    api('GET', '/tests/mine').catch(() => ({ tests: [] })),
    api('GET', '/groups').catch(() => ({ groups: [] })),
  ]);
  const set = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };
  set('st-active', String(tests.tests.filter((t) => t.status === 'active').length));
  set('st-students', String(groups.groups.reduce((a, g) => a + (g.member_count || 0), 0)));
  set('st-groups', String(groups.groups.length));
  set('nav-tests', `${tests.tests.length} ta test · natijalar va boshqaruv`);
}
