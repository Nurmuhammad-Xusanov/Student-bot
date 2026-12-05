// Test boshqaruv paneli: natijalar, xatolar, kalit, tugash vaqti, ball qo'shish, sozlamalar, yakunlash.
import {
  $, $$, api, confirmDialog, copyText, esc, fmtDate, fmtNum, getMe, haptic, isoToLocal, localToIso, pageHeader,
  pctClass, renderMath, shareLink, toast,
} from '../core.js';
import { OPTION_LABELS, switchRow } from '../forms.js';

const TABS = [['rank', '✅ Nechta topgani'], ['mist', '✅ Qaysi xatolari'], ['key', "❌ To'g'ri javoblar"], ['set', '⚙️ Sozlamalar']];
const MEDAL = { 1: '🥇', 2: '🥈', 3: '🥉' };

export default async function panel(view, tid) {
  const [data, me] = await Promise.all([api('GET', `/tests/${tid}/results`), getMe()]);
  const st = { tab: 'rank', open: null };
  const t = data.test;
  const qt = t.question_types;
  const byNum = Object.fromEntries((data.questions || []).map((q) => [q.num, q]));
  const link = `https://t.me/${me.bot_username}?start=t_${t.code}`;
  const keyStr = (n) => {
    const v = data.key[n] || [];
    return qt[n - 1] === 'c' ? (v[0] || '').toUpperCase() : v.join(' | ');
  };
  const given = (n, a) => (a ? (qt[n - 1] === 'c' ? a.toUpperCase() : a) : '—');

  const header = () => `
    <div class="card p-4 mb-4">
      <div class="flex items-start justify-between gap-3">
        <div class="min-w-0">
          <div class="text-xs text-muted">${t.status === 'active' ? '🟢 Faol' : '🔴 Yakunlangan'} · ${t.group_name ? `🏫 ${esc(t.group_name)}` : '🌐 Ochiq test'}</div>
          <div class="mt-1 text-sm">❓ ${t.question_count} ta savol · 🕒 ${t.deadline ? fmtDate(t.deadline) : 'muddat yo\'q'}</div>
        </div>
        <div class="text-right"><div class="text-xs text-muted">Kod</div><div class="text-2xl font-extrabold text-accent">${t.code}</div></div>
      </div>
      <div class="mt-3 grid grid-cols-3 gap-2 text-center">
        <div class="rounded-xl bg-black p-2"><div class="text-lg font-bold">${data.ranking.length}</div><div class="text-xs text-muted">yechgan</div></div>
        <div class="rounded-xl bg-black p-2"><div class="text-lg font-bold">${t.stats.avg === null ? '—' : fmtNum(t.stats.avg) + '%'}</div><div class="text-xs text-muted">o'rtacha</div></div>
        <div class="rounded-xl bg-black p-2"><div class="text-lg font-bold ${data.not_solved.length ? 'text-bad' : ''}">${t.group_name ? data.not_solved.length : '—'}</div><div class="text-xs text-muted">yechmagan</div></div>
      </div>
      <div class="mt-3 grid grid-cols-2 gap-2">
        <button class="btn btn-ghost !py-2 text-sm" data-a="copy">📋 Havola</button>
        <button class="btn btn-ghost !py-2 text-sm" data-a="share">📤 Ulashish</button>
      </div>
    </div>`;

  const rankTab = () => {
    if (!data.ranking.length) return `<div class="card p-6 text-center text-muted">Hali hech kim yechmagan.</div>${notSolved()}`;
    return `<div class="space-y-2">${data.ranking.map((r) => {
      const open = st.open === r.sid;
      return `<div class="card">
        <button class="flex w-full items-center gap-3 p-3 text-left" data-a="toggle" data-sid="${r.sid}">
          <span class="w-8 text-center text-lg">${MEDAL[r.place] || `<span class="text-sm text-muted">${r.place}</span>`}</span>
          <span class="min-w-0 flex-1"><span class="block truncate font-semibold">${esc(r.name)}</span>
            <span class="block text-xs text-muted">${fmtDate(r.submitted_at)}${r.late ? ' · ⏰ kechikkan' : ''}${r.bonus ? ` · ${r.bonus > 0 ? '+' : ''}${fmtNum(r.bonus)} bonus` : ''}</span></span>
          <span class="cell ${pctClass(r.percent)}">${fmtNum(r.correct + (r.bonus || 0))}/${r.total} · ${fmtNum(r.percent)}%</span>
        </button>
        ${open ? `<div class="border-t border-line p-3 text-sm space-y-3">
          <div><span class="text-muted">Xatolar:</span> ${r.wrong.length ? r.wrong.map((n) =>
            `<span class="inline-block rounded bg-bad/15 px-1.5 py-0.5 text-xs text-red-300 mr-1 mb-1">${n}: ${esc(given(n, r.answers[n]))}</span>`).join('') : '<span class="text-ok">yo\'q 🏆</span>'}</div>
          <div class="flex gap-2">
            <input class="input !py-2" type="number" step="0.5" inputmode="decimal" placeholder="+2 yoki -1" id="bonus-${r.sid}">
            <button class="btn btn-ghost !py-2 shrink-0" data-a="bonus" data-sid="${r.sid}">📊 Ball qo'shish</button>
          </div>
          <button class="btn btn-ghost w-full !py-2" data-go="student/${r.student_id}/${t.id}">🔍 Batafsil javoblari</button>
        </div>` : ''}
      </div>`;
    }).join('')}</div>${notSolved()}`;
  };

  const notSolved = () => (data.not_solved.length ? `<div class="card mt-4 p-4">
      <div class="mb-2 text-sm font-semibold text-bad">❌ Bajarilmagan (${data.not_solved.length})</div>
      <div class="flex flex-wrap gap-1.5">${data.not_solved.map((n) => `<span class="rounded-full bg-bad/10 px-2.5 py-1 text-xs text-red-300">${esc(n)}</span>`).join('')}</div>
    </div>` : '');

  const mistTab = () => {
    if (!data.ranking.length) return '<div class="card p-6 text-center text-muted">Hali hech kim yechmagan.</div>';
    const stats = [...data.question_stats].sort((a, b) => b.wrong - a.wrong);
    return `<div class="card p-4 mb-4"><div class="mb-3 font-semibold">📉 Savollar bo'yicha xatolar</div>
      <div class="space-y-2">${stats.map((s) => {
        const p = s.total ? Math.round((s.wrong / s.total) * 100) : 0;
        return `<div class="flex items-center gap-3 text-sm">
          <span class="w-10 shrink-0 font-semibold">${s.num}.</span>
          <div class="bar flex-1"><i style="width:${p}%;background:${p >= 60 ? '#ef4444' : p >= 30 ? '#f59e0b' : '#22c55e'}"></i></div>
          <span class="w-20 shrink-0 text-right text-xs text-muted">${s.wrong}/${s.total} (${p}%)</span></div>`;
      }).join('')}</div></div>
      <div class="card p-4"><div class="mb-3 font-semibold">👤 O'quvchilar xatolari</div>
      <div class="space-y-2 text-sm">${[...data.ranking].sort((a, b) => a.name.localeCompare(b.name)).map((r) => `
        <button class="block w-full border-b border-line pb-2 text-left last:border-0" data-go="student/${r.student_id}/${t.id}">
          <span class="font-semibold">${esc(r.name)}</span>
          <span class="block text-xs ${r.wrong.length ? 'text-red-300' : 'text-ok'}">${r.wrong.length ? r.wrong.join(', ') : 'xatosiz 🏆'}</span></button>`).join('')}</div></div>`;
  };

  const keyTab = () => `<div class="${t.has_text ? 'space-y-2' : 'card px-4 py-2 grid grid-cols-2 sm:grid-cols-3 gap-x-6'}" id="keylist">${
    Array.from({ length: t.question_count }, (_, i) => i + 1).map((n) => (t.has_text
      ? `<div class="card p-3 text-sm"><div><b>${n}.</b> <span class="qtext">${esc(byNum[n]?.text || '')}</span></div>
          <div class="mt-1.5 text-ok font-semibold">✓ ${esc(keyStr(n))}${byNum[n]?.options?.[keyStr(n)] ? ` — <span class="qtext font-normal">${esc(byNum[n].options[keyStr(n)])}</span>` : ''}</div></div>`
      : `<div class="flex justify-between border-b border-line py-1.5 text-sm"><span class="text-muted">${n}.</span><b>${esc(keyStr(n))}</b></div>`)).join('')}</div>`;

  const setTab = () => `
    <div class="card p-4 mb-4 space-y-3">
      <div><label class="label">Test nomi</label>
        <div class="flex gap-2"><input class="input" id="s-title" maxlength="100" value="${esc(t.title)}">
        <button class="btn btn-ghost shrink-0" data-a="title">💾</button></div></div>
      <div><label class="label">🕒 Tugash vaqti</label>
        <div class="flex gap-2"><input class="input" type="datetime-local" id="s-deadline" value="${isoToLocal(t.deadline)}">
        <button class="btn btn-ghost shrink-0" data-a="deadline">💾</button></div>
        ${t.deadline ? '<button class="mt-2 text-sm text-bad" data-a="clear-deadline">✕ Muddatni olib tashlash</button>' : ''}</div>
    </div>
    <div class="card px-4 py-1">${Object.entries(OPTION_LABELS).map(([k, l]) => switchRow(k, t[k], l)).join('')}</div>`;

  const footer = () => {
    const bc = t.broadcast;
    if (t.status === 'active') return '<button class="btn btn-danger mt-6 w-full" data-a="finish">♻️ Testni yakunlash</button>';
    if (bc?.status === 'partial') return `<button class="btn btn-primary mt-6 w-full" data-a="resume">📨 Qolganlarga yuborish (${bc.cursor}/${bc.total})</button>`;
    return '<div class="mt-6 text-center text-sm text-muted">🔴 Test yakunlangan, natijalar o\'quvchilarga yuborilgan.</div>';
  };

  const render = () => {
    const y = window.scrollY;
    view.innerHTML = pageHeader(esc(t.title), `Test boshqaruv paneli`) + header() + `
      <div class="tabs mb-4">${TABS.map(([k, l]) => `<button class="tab ${st.tab === k ? 'on' : ''}" data-tab="${k}">${l}</button>`).join('')}</div>
      <div id="tab">${{ rank: rankTab, mist: mistTab, key: keyTab, set: setTab }[st.tab]()}</div>
      ${footer()}`;
    if (st.tab === 'key') renderMath($('#tab', view));
    window.scrollTo(0, y);
  };

  const patch = async (body, msg) => {
    try {
      const { test } = await api('PATCH', `/tests/${t.id}`, body);
      Object.assign(t, test);
      haptic('success'); toast(msg, 'ok'); render();
    } catch (e) { haptic('error'); toast(e.message, 'bad'); }
  };

  view.onclick = async (e) => {
    const tab = e.target.closest('[data-tab]');
    if (tab) { st.tab = tab.dataset.tab; haptic(); render(); return; }
    const tg = e.target.closest('[data-toggle]');
    if (tg) { const k = tg.dataset.toggle; await patch({ [k]: !t[k] }, t[k] ? "❌ O'chirildi" : '✅ Yoqildi'); return; }
    const a = e.target.closest('[data-a]');
    if (!a) return;
    switch (a.dataset.a) {
      case 'copy': copyText(link); break;
      case 'share': shareLink(link, `📝 ${t.title} — test kodi: ${t.code}`); break;
      case 'toggle': st.open = st.open === a.dataset.sid ? null : a.dataset.sid; render(); break;
      case 'bonus': {
        const delta = Number($(`#bonus-${CSS.escape(a.dataset.sid)}`, view).value);
        if (!delta) { toast('Ball miqdorini kiriting', 'bad'); return; }
        try {
          const { submission } = await api('POST', `/submissions/${a.dataset.sid}/bonus`, { delta });
          const r = data.ranking.find((x) => x.sid === a.dataset.sid);
          Object.assign(r, { bonus: submission.bonus, percent: submission.percent });
          haptic('success'); toast(`✅ ${r.name}: ${fmtNum(submission.percent)}%`, 'ok'); render();
        } catch (err) { toast(err.message, 'bad'); }
        break;
      }
      case 'title': await patch({ title: $('#s-title', view).value }, '✅ Nom saqlandi'); break;
      case 'deadline': {
        const v = $('#s-deadline', view).value;
        if (!v) { toast('Vaqtni tanlang', 'bad'); return; }
        await patch({ deadline: localToIso(v) }, '✅ Tugash vaqti saqlandi');
        break;
      }
      case 'clear-deadline': await patch({ clear_deadline: true }, '✅ Muddat olib tashlandi'); break;
      case 'finish': {
        const ok = await confirmDialog(`Testni yakunlaysizmi? Boshqa javob qabul qilinmaydi. ${data.ranking.length} ta o'quvchiga `
          + (t.reveal_key ? 'ball, o\'rni va to\'liq kalit' : 'ball va o\'rni (kalitsiz)') + ' yuboriladi.');
        if (!ok) return;
        await runBroadcast('finish');
        break;
      }
      case 'resume': await runBroadcast('broadcast'); break;
      default:
    }
  };

  async function runBroadcast(kind) {
    toast('⏳ Yuborilmoqda...');
    try {
      const { broadcast: bc } = await api('POST', `/tests/${t.id}/${kind}`);
      t.status = 'finished';
      t.broadcast = { status: bc.status, cursor: bc.sent, total: bc.total };
      haptic('success');
      toast(bc.status === 'done' ? `✅ ${bc.total} ta o'quvchiga yuborildi` : `⏳ ${bc.sent}/${bc.total} yuborildi — davom ettiring`, 'ok');
      render();
    } catch (e) { haptic('error'); toast(e.message, 'bad'); }
  }

  render();
}
