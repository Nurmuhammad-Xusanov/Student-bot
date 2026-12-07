// 6 xonali kod uchun alohida katakchalar (OTP uslubi): raqam yozilsa keyingisiga o'tadi, buferdan joylash butun kodni to'ldiradi.
import { esc } from './core.js';

export const otpHtml = (id = 'otp', n = 6) =>
  `<div class="otp" id="${esc(id)}" role="group" aria-label="Test kodi">${Array.from({ length: n }, (_, i) =>
    `<input inputmode="numeric" pattern="[0-9]*" maxlength="1" autocomplete="${i === 0 ? 'one-time-code' : 'off'}" aria-label="${i + 1}-raqam" data-i="${i}">`).join('')}</div>`;

/** root ichidagi .otp ni ulaydi. onComplete(kod) — barcha katakchalar to'lganda. Qaytaradi: { clear, focus, value }. */
export function bindOtp(root, onComplete = () => {}) {
  const box = root.classList?.contains('otp') ? root : root.querySelector('.otp');
  const inputs = [...box.querySelectorAll('input')];
  const n = inputs.length;
  const value = () => inputs.map((i) => i.value).join('');
  const sync = () => inputs.forEach((i) => i.classList.toggle('filled', Boolean(i.value)));
  const fill = (digits, from = 0) => {
    const d = digits.replace(/\D/g, '').slice(0, n - from);
    [...d].forEach((ch, k) => { inputs[from + k].value = ch; });
    sync();
    const next = inputs[Math.min(from + d.length, n - 1)];
    next.focus();
    if (value().length === n) setTimeout(() => onComplete(value()), 120);
  };
  inputs.forEach((inp, i) => {
    inp.addEventListener('input', () => {
      const v = inp.value.replace(/\D/g, '');
      if (v.length > 1) { inp.value = ''; fill(v, i); return; }   // avtoto'ldirish (SMS kod) bir katakka tushsa
      inp.value = v; sync();
      if (v && i < n - 1) inputs[i + 1].focus();
      if (value().length === n) setTimeout(() => onComplete(value()), 120);
    });
    inp.addEventListener('keydown', (e) => {
      if (e.key === 'Backspace' && !inp.value && i > 0) { inputs[i - 1].value = ''; inputs[i - 1].focus(); sync(); e.preventDefault(); }
      else if (e.key === 'ArrowLeft' && i > 0) inputs[i - 1].focus();
      else if (e.key === 'ArrowRight' && i < n - 1) inputs[i + 1].focus();
      else if (e.key === 'Enter' && value().length === n) onComplete(value());
    });
    inp.addEventListener('paste', (e) => {
      const text = (e.clipboardData || window.clipboardData)?.getData('text') || '';
      if (/\d/.test(text)) { e.preventDefault(); fill(text, 0); }
    });
    inp.addEventListener('focus', () => inp.select());
  });
  return {
    clear() { inputs.forEach((i) => { i.value = ''; }); sync(); inputs[0].focus(); },
    focus() { (inputs.find((i) => !i.value) || inputs[0]).focus(); },
    value,
  };
}
