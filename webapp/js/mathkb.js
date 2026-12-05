// Matematik klaviatura: √ x² a/b π ≤ ≥ ... (tizim klaviaturasi o'rniga)
import { haptic } from './core.js';

const KEYS = [
  ['7', '8', '9', '/', '√', 'π'],
  ['4', '5', '6', '*', 'x²', '^'],
  ['1', '2', '3', '-', '(', ')'],
  ['0', '.', 'x', '+', '≤', '≥'],
];
const INSERT = { 'x²': '²' };
const FN = new Set(['/', '√', 'π', '*', 'x²', '^', '-', '+', '(', ')', '≤', '≥', 'x']);

/** Kiritilgan ifodani KaTeX ko'rinishiga (faqat ko'rsatish uchun) */
export function toLatex(s) {
  let t = String(s || '');
  t = t.replace(/√\(([^()]*)\)/g, '\\sqrt{$1}').replace(/√([0-9a-zπ.]+)/gi, '\\sqrt{$1}').replace(/√$/, '\\sqrt{}');
  t = t.replace(/(-?[0-9.]+|\))\/([0-9.]+|\()/g, (m, a, b) => (a === ')' || b === '(' ? m : `\\frac{${a}}{${b}}`));
  return t.replace(/π/g, '\\pi ').replace(/≤/g, '\\le ').replace(/≥/g, '\\ge ').replace(/\*/g, '\\cdot ')
    .replace(/²/g, '^{2}');
}

export function renderPreview(el, value) {
  if (!value) { el.innerHTML = '<span class="text-muted text-sm">Javob shu yerda ko\'rinadi</span>'; return; }
  try {
    window.katex.render(toLatex(value), el, { throwOnError: false, trust: false });
  } catch {
    el.textContent = value;
  }
}

let current = null;

/** Klaviaturani ochish. onChange(value) har tugmada, onClose() yopilganda. */
export function openMathKb({ value = '', onChange, onClose }) {
  closeMathKb();
  let v = value;
  const el = document.createElement('div');
  el.className = 'mathkb';
  el.innerHTML = `<div class="preview"></div>
    <div class="grid">
      ${KEYS.flat().map((k) => `<button class="key ${FN.has(k) ? 'fn' : ''}" data-k="${k}">${k}</button>`).join('')}
      <button class="key del" data-k="⌫">⌫ O'chirish</button>
      <button class="key done" data-k="done">✓ Tayyor</button>
    </div>`;
  const preview = el.querySelector('.preview');
  renderPreview(preview, v);
  el.addEventListener('click', (e) => {
    const k = e.target.closest('[data-k]')?.dataset.k;
    if (!k) return;
    haptic();
    if (k === 'done') { closeMathKb(); return; }
    if (k === '⌫') v = [...v].slice(0, -1).join('');
    else if (v.length < 100) v += INSERT[k] || k;
    renderPreview(preview, v);
    onChange(v);
  });
  // Uzoq bosish ⌫ — hammasini tozalash
  let timer;
  const del = el.querySelector('.del');
  del.addEventListener('pointerdown', () => { timer = setTimeout(() => { v = ''; renderPreview(preview, v); onChange(v); }, 600); });
  ['pointerup', 'pointerleave'].forEach((ev) => del.addEventListener(ev, () => clearTimeout(timer)));

  document.body.appendChild(el);
  document.body.style.paddingBottom = `${el.offsetHeight + 16}px`;
  current = { el, onClose };
}

export function closeMathKb() {
  if (!current) return;
  current.el.remove();
  document.body.style.paddingBottom = '';
  const cb = current.onClose;
  current = null;
  cb?.();
}
