// Matematik klaviatura: 2 tab (123 Asosiy / f(x) Belgilar) + katta jonli KaTeX ko'rinish.
import { haptic } from './core.js';
import { icon } from './icons.js';

// Tugma: [yorliq, kiritiladigan matn, sinf]
const TABS = {
  a: [
    ['7', '7', 'num'], ['8', '8', 'num'], ['9', '9', 'num'], ['a/b', '/', 'fn'], ['√', '√', 'fn'],
    ['4', '4', 'num'], ['5', '5', 'num'], ['6', '6', 'num'], ['x²', '²', 'fn'], ['xⁿ', '^', 'fn'],
    ['1', '1', 'num'], ['2', '2', 'num'], ['3', '3', 'num'], ['+', '+', 'fn'], ['−', '-', 'fn'],
    ['0', '0', 'num'], ['.', '.', 'num'], ['⌫', '⌫', 'del'], ['✓', 'done', 'done'],
  ],
  b: [
    ['π', 'π', 'fn'], ['≤', '≤', 'fn'], ['≥', '≥', 'fn'], ['≠', '≠', 'fn'], ['°', '°', 'fn'],
    ['(', '(', 'fn'], [')', ')', 'fn'], ['x', 'x', 'fn'], ['y', 'y', 'fn'], ['∞', '∞', 'fn'],
    ['=', '=', 'fn'], ['<', '<', 'fn'], ['>', '>', 'fn'], ['⌫', '⌫', 'del'], ['✓', 'done', 'done'],
  ],
};

/** Kiritilgan ifodani KaTeX ko'rinishiga (faqat ko'rsatish uchun) */
export function toLatex(s) {
  let t = String(s || '');
  t = t.replace(/√\(([^()]*)\)/g, '\\sqrt{$1}').replace(/√([0-9a-zπ.]+)/gi, '\\sqrt{$1}').replace(/√$/, '\\sqrt{\\square}');
  t = t.replace(/(\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)/g, '\\frac{$1}{$2}');
  t = t.replace(/\^(-?[0-9a-z.]+|\([^)]*\))/gi, (m, a) => `^{${a.replace(/^\(|\)$/g, '')}}`).replace(/\^$/, '^{\\square}');
  return t.replace(/π/g, '\\pi ').replace(/≤/g, '\\le ').replace(/≥/g, '\\ge ').replace(/≠/g, '\\ne ').replace(/∞/g, '\\infty ')
    .replace(/°/g, '^{\\circ}').replace(/\*/g, '\\cdot ').replace(/²/g, '^{2}');
}

export function renderPreview(el, value, placeholder = "Javob shu yerda ko'rinadi") {
  if (!value) { el.innerHTML = `<span class="ph">${placeholder}</span>`; return; }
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
  let v = value, tab = 'a';
  const el = document.createElement('div');
  el.className = 'mathkb';
  el.innerHTML = `<div class="preview"></div>
    <div class="seg kbtabs"><button data-tab="a" class="on">123 Asosiy</button><button data-tab="b">f(x) Belgilar</button></div>
    <div class="grid"></div>`;
  const preview = el.querySelector('.preview'), grid = el.querySelector('.grid');
  const drawKeys = () => {
    grid.innerHTML = TABS[tab].map(([label, val, cls]) => {
      const span = cls === 'done' && tab === 'a' ? ' style="grid-column:span 2"' : '';
      const inner = val === 'done' ? `${icon('check', 18)} Tayyor` : val === '⌫' ? icon('delete', 22) : label;
      return `<button class="key ${cls}"${span} data-k="${val}">${inner}</button>`;
    }).join('');
  };
  drawKeys();
  renderPreview(preview, v);
  el.addEventListener('click', (e) => {
    const t = e.target.closest('[data-tab]');
    if (t) { tab = t.dataset.tab; el.querySelectorAll('[data-tab]').forEach((b) => b.classList.toggle('on', b === t)); drawKeys(); haptic(); return; }
    const k = e.target.closest('[data-k]')?.dataset.k;
    if (!k) return;
    haptic('light');
    if (k === 'done') { closeMathKb(); return; }
    if (k === '⌫') v = [...v].slice(0, -1).join('');
    else if (v.length < 100) v += k;
    renderPreview(preview, v);
    onChange(v);
  });
  // Uzoq bosish ⌫ — hammasini tozalash
  let timer;
  el.addEventListener('pointerdown', (e) => {
    if (e.target.closest('[data-k="⌫"]')) timer = setTimeout(() => { v = ''; renderPreview(preview, v); onChange(v); haptic('medium'); }, 600);
  });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => el.addEventListener(ev, () => clearTimeout(timer)));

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
