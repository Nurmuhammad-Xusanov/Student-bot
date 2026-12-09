// Test yaratishdagi umumiy sozlamalar bloki (guruh, tugash vaqti, toggle'lar) — create va import uchun.
import { $, $$, esc, localToIso } from './core.js';
import { icon, iconBox } from './ui.js';

// [sarlavha, izoh, ikonka, ton]
export const OPTION_LABELS = {
  show_mistakes: ["Xatolarni ko'rsatish", "O'quvchi yuborgach qaysi savollarda xato qilganini ko'radi", 'eye', 'violet'],
  reveal_key: ["To'g'ri javoblar berilishi", "Test yakunlanganda o'quvchilarga to'liq kalit yuboriladi", 'key-round', 'amber'],
  notify: ['Bildirishnomalar', "Har bir o'quvchi yechganda sizga xabar keladi", 'bell', 'blue'],
  accept_late: ['Kechikkanlarni qabul qilish', "Muddat o'tgach ham «kechikkan» belgisi bilan qabul qilinadi", 'alarm-clock', 'rose'],
};

export function defaultSettings() {
  return { group_id: '', deadline: '', options: { show_mistakes: true, reveal_key: true, notify: true, accept_late: false, max_attempts: 1 } };
}

/** Urinishlar soni (1–3): ustoz o'quvchi testni necha marta yecha olishini tanlaydi */
export const attemptsRow = (value) => `<div class="py-3" id="attempts-row">
  <div class="mb-2 flex items-center gap-3">${iconBox('repeat', 'violet', 18, '!w-10 !h-10 !rounded-xl')}
    <span class="min-w-0 flex-1"><span class="block text-sm font-semibold">Urinishlar soni</span>
    <span class="block text-xs leading-snug text-muted">O'quvchi testni necha marta yecha oladi (eng yaxshi natija hisobga olinadi)</span></span></div>
  <div class="seg">${[1, 2, 3].map((n) => `<button type="button" class="${value === n ? 'on' : ''}" data-attempts="${n}">${n} marta</button>`).join('')}</div></div>`;

export const switchRow = (key, on, [title, sub, ic, tone]) => `
  <button type="button" class="flex w-full items-center gap-3 py-3 text-left" data-toggle="${key}">
    ${iconBox(ic, tone, 18, '!w-10 !h-10 !rounded-xl')}
    <span class="min-w-0 flex-1"><span class="block text-sm font-semibold">${title}</span><span class="block text-xs leading-snug text-muted">${sub}</span></span>
    <span class="switch ${on ? 'on' : ''}"></span></button>`;

export function settingsHtml(groups, st) {
  return `<div class="card space-y-4 p-4">
    <div><label class="label">Kimlar uchun</label>
      <select class="input" id="f-group">
        <option value="">Ochiq test — kodni bilgan har kim</option>
        ${groups.map((g) => `<option value="${g.id}" ${st.group_id === g.id ? 'selected' : ''}>${esc(g.name)} — uyga vazifa</option>`).join('')}
      </select></div>
    <div><label class="label">Tugash vaqti (ixtiyoriy)</label>
      <input class="input" type="datetime-local" id="f-deadline" value="${st.deadline || ''}"></div>
    <div class="divide-y divide-line border-t border-line">${Object.entries(OPTION_LABELS).map(([k, l]) => switchRow(k, st.options[k], l)).join('')}${attemptsRow(st.options.max_attempts || 1)}</div>
  </div>`;
}

export function bindSettings(root, st, onChange = () => {}) {
  $('#f-group', root).addEventListener('change', (e) => { st.group_id = e.target.value; onChange(); });
  $('#f-deadline', root).addEventListener('change', (e) => { st.deadline = e.target.value; onChange(); });
  $$('[data-attempts]', root).forEach((b) => b.addEventListener('click', () => {
    st.options.max_attempts = Number(b.dataset.attempts);
    $$('[data-attempts]', root).forEach((x) => x.classList.toggle('on', x === b));
    onChange();
  }));
  $$('[data-toggle]', root).forEach((b) => b.addEventListener('click', () => {
    const k = b.dataset.toggle;
    st.options[k] = !st.options[k];
    b.querySelector('.switch').classList.toggle('on', st.options[k]);
    onChange();
  }));
}

/** API uchun: deadline o'tmishda bo'lsa xato matni qaytaradi */
export function settingsPayload(st) {
  const deadline = localToIso(st.deadline);
  if (deadline && new Date(deadline) <= new Date()) return { error: "Tugash vaqti kelajakda bo'lishi kerak" };
  return { group_id: st.group_id || null, deadline, options: st.options };
}
