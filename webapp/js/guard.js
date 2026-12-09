// Test paytidagi "halollik" himoyasi (mijoz tomoni, to'siq sifatida — to'liq kafolat emas):
//  • ilovadan chiqishni sanash (ko'rinmay qolish, Telegram "deactivated", ilova yopilib qayta ochilishi);
//  • matnni nusxalash/belgilash/kontekst menyusini o'chirish;
//  • ilova yashirilganda ekranni bo'shatish (ilovalar almashtirgichidagi ko'rinish tarkibsiz);
//  • tasodifan yopilib ketmasligi uchun tasdiq so'rash va pastga surib yopishni o'chirish.
import { tg } from './core.js';

const ALLOWED = 'input, textarea, [contenteditable="true"]';

export function startGuard(view, key) {
  let st = { count: 0, seconds: 0, hiddenAt: null, lastSeen: null };
  try { st = { ...st, ...JSON.parse(localStorage.getItem(key) || '{}') }; } catch { /* */ }
  const now = () => Date.now();
  const save = () => { try { localStorage.setItem(key, JSON.stringify(st)); } catch { /* */ } };

  // Oldingi seansdan qolgan: ilova yashirilgan yoki yopilgan holda qolgan bo'lsa — shu vaqt "tashqarida" hisoblanadi
  if (st.hiddenAt) { st.seconds += Math.round((now() - st.hiddenAt) / 1000); st.hiddenAt = null; }
  else if (st.lastSeen && now() - st.lastSeen > 4000) { st.count += 1; st.seconds += Math.round((now() - st.lastSeen) / 1000); }
  st.lastSeen = now(); save();

  const hide = () => {
    if (st.hiddenAt) return;
    st.hiddenAt = now(); st.count += 1; save();
    document.documentElement.classList.add('guard-hide');
  };
  const show = () => {
    if (st.hiddenAt) { st.seconds += Math.round((now() - st.hiddenAt) / 1000); st.hiddenAt = null; }
    st.lastSeen = now(); save();
    document.documentElement.classList.remove('guard-hide');
  };
  const onVis = () => (document.hidden ? hide() : show());
  document.addEventListener('visibilitychange', onVis);
  window.addEventListener('pagehide', hide);
  tg?.onEvent?.('deactivated', hide);
  tg?.onEvent?.('activated', show);
  const beat = setInterval(() => { if (!document.hidden && !st.hiddenAt) { st.lastSeen = now(); save(); } }, 4000);

  // Nusxalash va belgilashga to'siq (kiritish maydonlari bundan mustasno)
  view.classList.add('no-copy');
  const block = (e) => { if (!e.target.closest?.(ALLOWED)) e.preventDefault(); };
  for (const ev of ['copy', 'cut', 'contextmenu', 'selectstart', 'dragstart']) view.addEventListener(ev, block);

  try { tg?.enableClosingConfirmation?.(); tg?.disableVerticalSwipes?.(); } catch { /* eski klient */ }

  return {
    /** Serverga yuboriladi: {count, seconds} (hozir yashirin bo'lsa — shu vaqt ham qo'shiladi) */
    payload() {
      const extra = st.hiddenAt ? Math.round((now() - st.hiddenAt) / 1000) : 0;
      return { count: Math.min(st.count, 500), seconds: Math.min(st.seconds + extra, 86400) };
    },
    stop(clear = false) {
      document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('pagehide', hide);
      tg?.offEvent?.('deactivated', hide);
      tg?.offEvent?.('activated', show);
      clearInterval(beat);
      for (const ev of ['copy', 'cut', 'contextmenu', 'selectstart', 'dragstart']) view.removeEventListener(ev, block);
      view.classList.remove('no-copy');
      document.documentElement.classList.remove('guard-hide');
      try { tg?.disableClosingConfirmation?.(); tg?.enableVerticalSwipes?.(); } catch { /* */ }
      if (clear) { try { localStorage.removeItem(key); } catch { /* */ } }
    },
  };
}
