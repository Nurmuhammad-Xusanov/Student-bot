import { api, esc, getMe, go, fmtDate, fmtNum, haptic, toast } from '../core.js';
import { TONES, avatar, badge, icon, iconBox, initials, pctTone } from '../ui.js';
import { bindOtp, otpHtml } from '../otp.js';

const ROLE = { student: ["O'quvchi", 'graduation-cap'], teacher: ['Ustoz', 'school'], super_admin: ['Super-admin', 'shield-check'] };

function header(me) {
  const [label, ic] = ROLE[me.role] || ROLE.student;
  return `<div class="mb-5 flex items-center gap-2.5"><img src="img/ibratli-216.webp" alt="" class="h-9 w-9 rounded-xl ring-1 ring-accent/30" width="36" height="36">
      <div class="leading-tight"><div class="text-[13px] font-bold uppercase tracking-wider text-accent">Ibratli Study</div><div class="text-[11px] text-muted">O'quv markazi</div></div></div>
    <div class="mb-5 flex items-center gap-3">
      <span class="avatar border border-accent/25 bg-accent/15 text-accent" style="width:52px;height:52px;font-size:18px">${esc(initials(me.name))}</span>
      <div class="min-w-0 flex-1">
        <div class="flex items-start justify-between gap-2">
          <span class="pt-0.5 text-sm text-muted">Assalomu alaykum,</span>
          <span class="inline-flex shrink-0 items-center gap-1 rounded-full border border-accent/30 bg-accent/15 px-2.5 py-1 text-xs font-semibold text-accent">${icon(ic, 12)}${label}</span>
        </div>
        <div id="myName" class="mt-0.5"><div class="flex items-center gap-1.5"><h1 class="break-words text-xl font-bold leading-tight tracking-tight text-fg">${esc(me.name)}</h1>
          <button class="ibtn !h-8 !w-8 shrink-0" data-myname="edit" aria-label="Ismni tahrirlash">${icon('pencil', 15)}</button></div></div>
      </div>
    </div>`;
}

const wrap = (inner, me) => `<div class="mx-auto flex min-h-[calc(100dvh-7.5rem)] max-w-[440px] flex-col justify-between">
  <div>${inner}</div>
  <div class="pb-2 pt-4 text-center text-xs text-fg/40">@${esc(me.bot_username || 'IbratliStudyBot')}</div></div>`;

const groupsChips = (me) => (me.groups.length ? `<div class="mt-6"><div class="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted">${icon('users-round', 14)} Guruhlarim</div>
  <div class="flex flex-wrap gap-2">${me.groups.map((g) => `<span class="badge b-muted !px-3 !py-1.5 !text-[13px]">${icon('school', 14)}${esc(g.name)}</span>`).join('')}</div></div>` : '');

export default async function home(view) {
  const me = await getMe();
  return me.is_teacher ? teacherHome(view, me) : studentHome(view, me);
}

// Foydalanuvchi o'z ismini o'zi to'g'rilaydi (✏️ → joyida tahrirlash)
function bindMyName(view, me) {
  const box = view.querySelector('#myName');
  if (!box) return;
  const show = () => {
    box.innerHTML = `<div class="flex items-center gap-1.5"><h1 class="break-words text-xl font-bold leading-tight tracking-tight text-fg">${esc(me.name)}</h1>
      <button class="ibtn !h-8 !w-8 shrink-0" data-myname="edit" aria-label="Ismni tahrirlash">${icon('pencil', 15)}</button></div>`;
  };
  box.onclick = async (e) => {
    const b = e.target.closest('[data-myname]'); if (!b) return;
    if (b.dataset.myname === 'edit') {
      box.innerHTML = `<div class="flex gap-2"><input class="input !min-h-[40px]" id="mn" maxlength="60" value="${esc(me.name)}" autocomplete="off">
        <button class="btn btn-primary btn-sm shrink-0" data-myname="save">Saqlash</button></div>
        <div class="mt-1 text-[11px] text-muted">Familiya va ism, masalan: Karimov Aziz</div>`;
      box.querySelector('#mn').focus();
      return;
    }
    b.disabled = true;
    try {
      const r = await api('PUT', '/me/name', { name: box.querySelector('#mn').value.trim() });
      me.name = r.name; haptic('success'); toast('Ism yangilandi', 'ok'); show();
    } catch (err) { b.disabled = false; haptic('error'); toast(err.message, 'bad'); }
  };
}

// ───────────── O'QUVCHI ─────────────
async function studentHome(view, me) {
  const [{ results }, { pending }, { groups: prog }] = await Promise.all([
    api('GET', '/my/results').catch(() => ({ results: [] })),
    api('GET', '/my/pending').catch(() => ({ pending: [] })),
    api('GET', '/my/progress').catch(() => ({ groups: [] })),
  ]);
  const progCard = prog.length ? prog.map((g) => `<button class="tap card mb-3 flex w-full items-center gap-3 p-3.5 text-left" data-go="board/${g.id}">
      <span class="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-gold/15 text-xl">${g.streak ? '🔥' : '🏆'}</span>
      <span class="min-w-0 flex-1"><span class="block text-[15px] font-bold">${g.streak ? `${g.streak} ta ketma-ket vazifa` : 'Oylik reyting'}${g.place ? ` · ${g.place}/${g.board_n}-o'rin` : ''}</span>
        <span class="block truncate text-xs text-muted">${esc(g.name)}${g.badges.length ? ' · ' + esc(g.badges.join(' · ')) : ''}</span></span>
      <span class="text-muted">${icon('chevron-right', 18)}</span></button>`).join('') : '';
  const mistakes = results.reduce((s, r) => s + (r.mistakes || 0), 0);
  const practiceCard = mistakes ? `<button class="tap card mb-3 flex w-full items-center gap-3.5 p-3.5 text-left" data-go="practice">
      ${iconBox('target', 'rose', 20)}<span class="min-w-0 flex-1"><span class="block text-[15px] font-bold">Xatolar ustida ishlash</span>
        <span class="block truncate text-xs text-muted">${mistakes} ta savolni qayta yechib ko'ring</span></span>
      <span class="text-muted">${icon('chevron-right', 18)}</span></button>` : '';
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
  view.innerHTML = wrap(`${header(me)}${hw}${practiceCard}${progCard}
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
  bindMyName(view, me);
  requestAnimationFrame(() => view.querySelectorAll('.bar > i[data-w]').forEach((el) => { el.style.width = `${el.dataset.w}%`; }));
  bindOtp(view, (code) => go(`solve/${code}`));
}

// ───────────── USTOZ ─────────────
async function teacherHome(view, me) {
  const sk = '<span class="skel inline-block h-6 w-9 rounded-lg align-middle"></span>';
  const [label] = ROLE[me.role] || ROLE.teacher;
  const stat = (id, text, tone, ic, to, extra = '') => `<button class="ib-stat tap text-left ${extra}" data-go="${to}"><span class="ib-ic ${tone}">${icon(ic, 22)}</span>
    <span class="min-w-0 flex-1"><span class="mono block text-[22px] font-bold leading-tight tabular-nums" id="${id}">${sk}</span><span class="block text-[12.5px] text-muted">${text}</span></span></button>`;
  const li = (to, ic, title, sub, id = '') => `<button class="ib-li tap" data-go="${to}"><span class="ib-nb">${icon(ic, 22)}</span>
    <span class="min-w-0 flex-1 text-left"><span class="block text-[15.5px] font-bold">${title}</span><span class="block truncate text-[12.5px] text-muted" ${id ? `id="${id}"` : ''}>${sub}</span></span>
    <span class="text-muted">${icon('chevron-right', 20)}</span></button>`;
  view.innerHTML = `<div class="ib-hero"><div class="flex items-center gap-3.5">
      <span class="ib-av">${esc(initials(me.name))}</span>
      <div class="min-w-0 flex-1"><div class="text-xs opacity-80">Assalomu alaykum</div>
        <div class="break-words text-[19px] font-bold leading-tight">${esc(me.name)}</div>
        <span class="ib-chip">${label}</span></div>
      <img src="img/ibratli-216.webp" alt="" class="h-11 w-11 rounded-xl ring-1 ring-white/25" width="44" height="44"></div></div>
    <div class="mx-auto max-w-[440px]">
      <button class="ib-cta tap" data-go="import"><span class="text-[18px] font-bold">Test tuzish</span>${icon('wand-sparkles', 26)}</button>
      <div class="mb-3 grid grid-cols-2 gap-3">
        ${stat('st-active', 'Faol testlar', 'ib-ic-ok', 'clipboard-list', 'tests/active')}
        ${stat('st-students', "O'quvchilar", 'ib-ic-vio', 'users-round', 'students')}
        ${stat('st-groups', 'Guruhlar', 'ib-ic-gold', 'school', 'dashboard', 'col-span-2')}
      </div>
      <div class="mb-2.5 mt-5 text-[17px] font-bold">Boshqaruv</div>
      ${li('dashboard', 'chart-column', 'Guruh jurnali', 'Uyga vazifalar jadvali')}
      ${li('tests', 'clipboard-list', 'Testlarim', 'natijalar va boshqaruv', 'nav-tests')}
      ${me.role === 'super_admin' ? li('users', 'shield-check', 'Foydalanuvchilar', "Barcha o'quvchi va ustozlar") : ''}
      <div class="pb-2 pt-3 text-center text-xs text-fg/40">@${esc(me.bot_username || 'IbratliStudyBot')}</div>
    </div>`;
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
