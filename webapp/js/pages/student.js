// O'quvchi profili (ustoz uchun, faqat o'qish), bitta test bo'yicha batafsil javoblar va o'quvchining o'z tahlili.
import { api, confirmDialog, copyText, esc, fmtDate, fmtNum, haptic, pageHeader, renderMath, shareLink, toast } from '../core.js';
import { animateRings, avatar, badge, icon, iconBox, pctTone, ring } from '../ui.js';
import { pctBox } from './results.js';

const durFmt = (sec) => {
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), r = sec % 60;
  return h ? `${h} soat ${m} daq` : m ? `${m} daq ${r} s` : `${r} s`;
};

export default async function student(view, sid, tid) {
  return tid ? detail(view, sid, tid) : profile(view, sid);
}

// ───────────── profil ─────────────
async function profile(view, sid) {
  const p = await api('GET', `/students/${sid}`);
  const s = p.stats;
  const done = s.homework_total - s.homework_missing - s.homework_pending;
  const tone = pctTone(s.avg);
  const kpi = (v, label, cls) => `<div class="kpi"><div class="mono text-[22px] font-bold leading-none ${cls}">${v}</div><div class="mt-1.5 text-[11px] font-medium leading-tight text-muted">${label}</div></div>`;
  view.innerHTML = pageHeader('O\'quvchi profili') + `
    <div class="card mb-3 flex items-center gap-4 p-4">
      ${avatar(p.student.name, 64)}
      <div class="min-w-0 flex-1"><div id="nameBox"></div>
        <div class="text-sm text-muted">${p.student.username ? '@' + esc(p.student.username) : 'username yo\'q'}</div>
        ${p.student.groups.length ? `<div class="mt-2 flex flex-wrap gap-1.5">${p.student.groups.map((g) => badge(esc(g.name), 'muted', 'school')).join('')}</div>` : ''}</div>
    </div>
    <div id="pcard"></div>
    <div class="mb-3 grid grid-cols-3 gap-2.5">
      ${kpi(s.solved, 'ishlagan testlar', '')}
      ${kpi(s.avg === null ? '—' : fmtNum(s.avg) + '%', "o'rtacha", s.avg === null ? 'text-muted' : `text-${tone}`)}
      ${kpi(s.homework_missing, 'bajarilmagan', s.homework_missing ? 'text-bad' : 'text-ok')}
    </div>
    ${s.homework_total ? `<div class="card mb-3 p-4"><div class="mb-2 flex items-center justify-between text-sm"><span class="font-semibold">Uyga vazifalar</span>
      <span class="mono text-xs font-semibold text-muted">${done}/${s.homework_total}${s.homework_pending ? ` · ${s.homework_pending} kutilmoqda` : ''}</span></div>
      <div class="bar"><i style="width:${(done / s.homework_total) * 100}%;background:rgb(var(--${s.homework_missing ? 'warn' : 'ok'}))"></i></div></div>` : ''}

    ${p.missing.length ? `<div class="card mb-3 border-bad/30 p-4"><div class="mb-2 flex items-center gap-2 text-sm font-bold text-bad">${icon('circle-x', 18)} Bajarilmagan uyga vazifalar</div>
      ${p.missing.map((t) => `<div class="flex items-center justify-between gap-3 border-t border-line py-2 text-sm first:border-0"><span class="truncate"><span class="mono text-xs text-muted">#${t.code}</span> ${esc(t.title)}</span>
        <span class="shrink-0 text-right text-xs text-muted">${t.started ? `<b class="${t.started.expired ? 'text-bad' : 'text-ok'}">${t.started.no}-urinish ${t.started.expired ? 'vaqti tugagan' : 'davom etmoqda'}</b><br>` : ''}${t.deadline ? fmtDate(t.deadline) : ''}</span></div>`).join('')}</div>` : ''}
    ${p.pending.length ? `<div class="card mb-3 p-4"><div class="mb-2 flex items-center gap-2 text-sm font-bold text-muted">${icon('hourglass', 18)} Kutilmoqda</div>
      ${p.pending.map((t) => `<div class="flex items-center justify-between gap-3 border-t border-line py-2 text-sm first:border-0"><span class="truncate"><span class="mono text-xs text-muted">#${t.code}</span> ${esc(t.title)}</span>
        <span class="shrink-0 text-right text-xs text-muted">${t.started ? `<b class="${t.started.expired ? 'text-bad' : 'text-ok'}">${t.started.no}-urinish ${t.started.expired ? 'vaqti tugagan' : 'davom etmoqda'}</b><br>` : ''}${t.deadline ? fmtDate(t.deadline) : ''}</span></div>`).join('')}</div>` : ''}

    <div class="mb-2.5 mt-5 text-xs font-semibold uppercase tracking-wider text-muted">Ishlagan testlari</div>
    ${p.submissions.length ? `<div class="space-y-2.5">${p.submissions.map((x) => `
      <button class="card flex w-full items-center gap-3.5 p-3.5 text-left" data-go="student/${sid}/${x.test_id}">
        ${pctBox(x.percent, 50)}
        <span class="min-w-0 flex-1"><span class="block truncate text-[15px] font-semibold">${esc(x.title)}</span>
          <span class="mt-0.5 block text-xs text-muted"><span class="mono">#${x.code}</span> · ${fmtDate(x.submitted_at)}${x.late ? ' · ' + 'kechikkan' : ''}${x.attempts > 1 ? ` · ${x.attempts} urinish` : ''}${x.duration_s != null ? ` · ${durFmt(x.duration_s)}` : ''}</span></span>
        <span class="mono text-sm font-bold">${fmtNum(x.score)}/${x.total}</span><span class="text-muted">${icon('chevron-right', 18)}</span>
      </button>`).join('')}</div>` : '<div class="card p-6 text-center text-sm text-muted">Hali test ishlamagan.</div>'}`;
  nameEditor(view.querySelector('#nameBox'), p.student.name, async (name) => { await api('PUT', `/students/${sid}/name`, { name }); p.student.name = name; });
  parentsCard(view, sid, p.student.name);
}

// ───────────── ota-onalar (ustoz uchun) ─────────────
// Ism: ko'rinish + ✏️ tugmasi → joyida tahrirlash (Telegram ichida prompt() ishlamaydi)
function nameEditor(box, initial, save) {
  let cur = initial;
  const show = () => {
    box.innerHTML = `<div class="flex items-center gap-1.5"><span class="truncate text-lg font-bold tracking-tight">${esc(cur)}</span>
      <button class="ibtn !h-8 !w-8 shrink-0" data-nm="edit" aria-label="Ismni tahrirlash">${icon('pencil', 15)}</button></div>`;
  };
  const edit = () => {
    box.innerHTML = `<div class="flex gap-2"><input class="input !min-h-[40px]" id="nm" maxlength="60" value="${esc(cur)}" autocomplete="off">
      <button class="btn btn-primary btn-sm shrink-0" data-nm="save">Saqlash</button></div>
      <div class="mt-1 text-[11px] text-muted">Familiya va ism, masalan: Aliyev Vali</div>`;
    box.querySelector('#nm').focus();
  };
  box.onclick = async (e) => {
    const b = e.target.closest('[data-nm]'); if (!b) return;
    if (b.dataset.nm === 'edit') { edit(); return; }
    const name = box.querySelector('#nm').value.trim();
    b.disabled = true;
    try { await save(name); cur = name; haptic('success'); toast('Ism yangilandi', 'ok'); show(); }
    catch (err) { b.disabled = false; haptic('error'); toast(err.message, 'bad'); }
  };
  show();
}

async function parentsCard(view, sid, name) {
  const mount = view.querySelector('#pcard');
  if (!mount) return;
  let d;
  try { d = await api('GET', `/students/${sid}/parents`); } catch { return; }
  let editPid = null;
  const draw = () => {
    mount.innerHTML = `<div class="card mb-3 p-4">
      <div class="mb-1 flex items-center justify-between gap-2"><span class="flex items-center gap-2 text-[15px] font-bold">${icon('users-round', 18)} Ota-onalar</span>${badge(`${d.parents.length}/${d.max}`, d.parents.length ? 'ok' : 'muted')}</div>
      ${d.parents.length ? `<div class="mt-2">${d.parents.map((p) => `<div class="flex items-center gap-2 border-t border-line py-2 first:border-0">
          ${editPid === p.id ? `<input class="input !min-h-[38px] flex-1" id="pn" maxlength="60" value="${esc(p.name)}" autocomplete="off">
            <button class="btn btn-primary btn-sm shrink-0" data-a="pnsave" data-pid="${p.id}">Saqlash</button>`
          : `<span class="min-w-0 flex-1 truncate text-sm font-medium">${esc(p.name)}${p.username ? ` <span class="text-xs text-muted">@${esc(p.username)}</span>` : ''}</span>
          <button class="ibtn !h-9 !w-9" data-a="pedit" data-pid="${p.id}" aria-label="Ismni tahrirlash">${icon('pencil', 15)}</button>`}
          <button class="ibtn !h-9 !w-9 !text-bad" data-a="prm" data-pid="${p.id}" data-pname="${esc(p.name)}" aria-label="Olib tashlash">${icon('user-x', 16)}</button></div>`).join('')}</div>`
        : `<div class="mt-1 text-xs leading-snug text-muted">Hali ota-ona biriktirilmagan. Havolani ota-onaga yuboring: u botni ochib, ismini yozadi va ulanadi.</div>`}
      <div class="mt-3 grid grid-cols-2 gap-2">
        <button class="btn btn-ghost btn-sm" data-a="plink">${icon('link', 16)}<span>Havola</span></button>
        <button class="btn btn-primary btn-sm" data-a="pshare">${icon('send', 16)}<span>Ulashish</span></button>
      </div>
      <button class="mt-2 flex items-center gap-1.5 text-xs font-medium text-muted" data-a="pregen">${icon('refresh-cw', 12)} Yangi havola yaratish (eskisi ishlamaydi)</button>
      ${d.parents.length ? `<div class="mt-3 border-t border-line pt-3"><div class="mb-1.5 text-xs font-semibold uppercase tracking-wider text-muted">Ota-onaga xabar</div>
        <textarea class="input" id="pmsg" rows="3" maxlength="1000" placeholder="Masalan: farzandingiz so'nggi 3 ta vazifani bajarmadi..."></textarea>
        <button class="btn btn-primary mt-2 w-full" data-a="psend">${icon('send', 18)} Botda yuborish</button></div>` : ''}
    </div>`;
  };
  draw();
  mount.onclick = async (e) => {
    const a = e.target.closest('[data-a]'); if (!a) return;
    try {
      switch (a.dataset.a) {
        case 'pedit': editPid = Number(a.dataset.pid); draw(); mount.querySelector('#pn')?.focus(); break;
        case 'pnsave': {
          const nm = mount.querySelector('#pn').value.trim();
          await api('PUT', `/students/${sid}/parents/${a.dataset.pid}/name`, { name: nm });
          editPid = null; d = await api('GET', `/students/${sid}/parents`); draw(); haptic('success'); toast('Ism yangilandi', 'ok'); break;
        }
        case 'plink': await copyText(d.link); toast('Havola nusxalandi', 'ok'); break;
        case 'pshare': shareLink(d.link, `${name} — ota-ona havolasi: ota-onaga yuboring`); break;
        case 'pregen':
          if (!await confirmDialog("Yangi havola yaratilsinmi? Eskisi ishlamay qoladi (ulangan ota-onalar o'z joyida qoladi).")) return;
          d = await api('POST', `/students/${sid}/parents/link`); draw(); haptic('success'); toast('Yangi havola tayyor', 'ok'); break;
        case 'prm':
          if (!await confirmDialog(`${a.dataset.pname} ota-ona sifatida olib tashlansinmi?`)) return;
          await api('DELETE', `/students/${sid}/parents/${a.dataset.pid}`);
          d = await api('GET', `/students/${sid}/parents`); draw(); haptic('success'); toast('Olib tashlandi', 'ok'); break;
        case 'psend': {
          const text = mount.querySelector('#pmsg').value.trim();
          if (!text) { toast('Xabar matnini yozing', 'bad'); return; }
          a.disabled = true;
          const r = await api('POST', `/students/${sid}/parents/message`, { text });
          mount.querySelector('#pmsg').value = ''; a.disabled = false; haptic('success');
          toast(r.sent === r.total ? `Yuborildi (${r.sent} ta ota-ona)` : `${r.sent}/${r.total} ta ota-onaga yetdi (qolganlari botni bloklagan)`, r.sent ? 'ok' : 'bad'); break;
        }
        default:
      }
    } catch (err) { a.disabled = false; haptic('error'); toast(err.message, 'bad'); }
  };
}

// ───────────── batafsil javoblar ─────────────
async function detail(view, sid, tid) {
  renderDetail(view, await api('GET', `/students/${sid}/tests/${tid}`));
}

/** O'quvchining o'zi uchun: yakunlangan test bo'yicha javoblari va to'g'ri javoblar */
export async function review(view, tid) {
  renderDetail(view, await api('GET', `/my/results/${tid}`), true);
}

export function renderDetail(view, d, own = false) {
  const r = d.result;
  const bad = d.questions.filter((q) => !q.ok);
  const unanswered = bad.filter((q) => !q.given).length;
  const fmt = (q, v) => (v ? (q.type === 'choice' ? v.toUpperCase() : v) : '—');
  view.innerHTML = pageHeader(esc(d.test.title), `<span class="mono">#${d.test.code}</span> · ${fmtDate(r.submitted_at)}`) + `
    <div class="card mb-3 flex items-center gap-4 p-4">
      <div class="shrink-0">${ring(r.percent, { size: 118, stroke: 11 })}</div>
      <div class="min-w-0 flex-1 space-y-1.5">
        <div class="mono text-2xl font-bold leading-none">${fmtNum(r.score)}<span class="text-base text-muted">/${r.total}</span></div>
        <div class="flex flex-wrap gap-1.5">${badge(`${d.questions.length - bad.length} to'g'ri`, 'ok', 'check')}${badge(`${bad.length - unanswered} xato`, 'bad', 'x')}${unanswered ? badge(`${unanswered} javobsiz`, 'muted', 'circle-help') : ''}</div>
        ${r.late ? badge('Kechikkan', 'warn', 'alarm-clock') : ''}
      </div>
    </div>
    <div class="card mb-3 p-4"><div class="mb-3 flex items-center gap-2 text-[15px] font-bold">${icon('layout-grid', 18)} Savollar xaritasi</div>
      <div class="qmap" id="qmap">${d.questions.map((q) => `<button class="qcell ${q.ok ? 'ok' : q.given ? 'bad' : 'na'}" data-n="${q.num}">${q.num}</button>`).join('')}</div></div>
    <div class="space-y-3" id="qlist">${d.questions.map((q) => {
      const correct = q.type === 'choice' ? (q.correct[0] || '') : q.correct.join(' | ');
      return `<div class="card qcard scroll-mt-4 p-4 ${q.ok ? '' : '!border-bad/30'}" id="qc-${q.num}">
        <div class="mb-3 flex items-center gap-2"><span class="mono grid h-8 min-w-8 place-items-center rounded-xl px-2 text-sm font-bold ${q.ok ? 'bg-ok/15 text-ok' : 'bg-bad/15 text-bad'}">${q.num}</span>
          ${q.ok ? badge("To'g'ri", 'ok', 'check') : badge(q.given ? 'Xato' : 'Javobsiz', q.given ? 'bad' : 'muted', q.given ? 'x' : 'circle-help')}</div>
        ${q.text ? `<div class="qtext math mb-3 text-[15px]">${esc(q.text)}</div>` : ''}
        ${q.options ? `<div class="mb-3 space-y-1.5">${Object.entries(q.options).map(([L, t]) => {
          const l = L.toLowerCase();
          const cls = l === correct ? 'ok' : l === q.given && !q.ok ? 'bad' : '';
          return `<div class="opt !min-h-[46px] ${cls}"><span class="letter">${L}</span><span class="qtext math min-w-0 flex-1 text-[15px]">${esc(t)}</span></div>`;
        }).join('')}</div>` : ''}
        <div class="grid grid-cols-2 gap-2">
          <div class="rounded-xl bg-fg/[.05] p-2.5"><div class="text-[11px] font-medium text-muted">${own ? 'Sizning javobingiz' : "O'quvchi javobi"}</div>
            <b class="mono text-[15px] ${q.ok ? 'text-ok' : 'text-bad'}">${esc(fmt(q, q.given))}</b></div>
          <div class="rounded-xl bg-fg/[.05] p-2.5"><div class="text-[11px] font-medium text-muted">To'g'ri javob</div>
            <b class="mono text-[15px] text-ok">${esc(q.type === 'choice' ? correct.toUpperCase() : correct)}</b></div>
        </div></div>`;
    }).join('')}</div>`;
  renderMath(view);
  animateRings(view);
  view.querySelector('#qmap').addEventListener('click', (e) => {
    const c = e.target.closest('.qcell');
    if (!c) return;
    const el = document.getElementById(`qc-${c.dataset.n}`);
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
    haptic();
  });
}
