// Yadro: Telegram WebApp, API, router, UI yordamchilari.
export const tg = window.Telegram?.WebApp;
const inTelegram = Boolean(tg && tg.initData);
const DEV = ['localhost', '127.0.0.1'].includes(location.hostname);

// ───────────── API ─────────────

function initData() {
  if (tg?.initData) return tg.initData;
  if (DEV) {  // faqat lokal sinov: ?dev_init=<imzolangan initData>
    const p = new URLSearchParams(location.search).get('dev_init');
    if (p) sessionStorage.setItem('dev_init', p);
    return sessionStorage.getItem('dev_init') || '';
  }
  return '';
}

export class ApiError extends Error {
  constructor(message, status, errors = null) { super(message); this.status = status; this.errors = errors; }
}

export async function api(method, path, body) {
  let res;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: { 'Content-Type': 'application/json', 'X-Telegram-Init-Data': initData() },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Internet aloqasi yo'q. Qayta urinib ko'ring.", 0);
  }
  let data = null;
  try { data = await res.json(); } catch { /* bo'sh javob */ }
  if (!res.ok) {
    const d = data?.detail;
    if (typeof d === 'string') throw new ApiError(d, res.status);
    if (d?.errors) throw new ApiError(d.errors[0], res.status, d.errors);
    if (Array.isArray(d)) {
      const errs = d.map((x) => `${(x.loc || []).slice(1).join('.')}: ${x.msg}`);
      throw new ApiError("Ma'lumot noto'g'ri: " + errs[0], res.status, errs);
    }
    throw new ApiError(`Xatolik (${res.status})`, res.status);
  }
  return data;
}

let mePromise = null;
export function getMe(force = false) {
  if (!mePromise || force) mePromise = api('GET', '/me').catch((e) => { mePromise = null; throw e; });
  return mePromise;
}

// ───────────── matn / format ─────────────

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const dtf = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Asia/Tashkent', day: '2-digit', month: '2-digit',
  year: 'numeric', hour: '2-digit', minute: '2-digit' });
export const fmtDate = (iso) => (iso ? dtf.format(new Date(iso)).replace(',', '') : '—');
export const fmtNum = (x) => (x === null || x === undefined ? '—' : String(Math.round(x * 10) / 10));
export const LETTERS = 'ABCDE';

export function pctClass(p) {
  if (p === null || p === undefined) return 'cell-pend';
  return p >= 60 ? 'cell-good' : p >= 40 ? 'cell-mid' : 'cell-low';
}

/** datetime-local qiymati (qurilma vaqti) → ISO */
export const localToIso = (v) => (v ? new Date(v).toISOString() : null);
/** ISO → datetime-local qiymati */
export function isoToLocal(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

export function renderMath(el) {
  if (!el || !window.renderMathInElement) return;
  window.renderMathInElement(el, {
    delimiters: [
      { left: '$$', right: '$$', display: true }, { left: '\\[', right: '\\]', display: true },
      { left: '$', right: '$', display: false }, { left: '\\(', right: '\\)', display: false },
    ],
    throwOnError: false, trust: false,
  });
}

// ───────────── UI ─────────────

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export const spinner = () => '<div class="flex justify-center py-16"><div class="spinner"></div></div>';

export function errorBox(e, retry = true) {
  return `<div class="card p-6 text-center">
    <div class="text-4xl">⚠️</div>
    <div class="mt-2 font-semibold">${esc(e?.message || 'Xatolik yuz berdi')}</div>
    ${retry ? '<button class="btn btn-ghost mt-4" data-action="reload">🔄 Qayta urinish</button>' : ''}
  </div>`;
}

export const empty = (icon, text) =>
  `<div class="card p-8 text-center text-muted"><div class="text-4xl mb-2">${icon}</div>${text}</div>`;

let toastTimer;
export function toast(msg, type = '') {
  const el = $('#toast');
  el.textContent = msg;
  el.className = `toast ${type}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add('hidden'), 2600);
}

export function haptic(kind = 'select') {
  const h = tg?.HapticFeedback;
  if (!h) return;
  try {
    if (kind === 'select') h.selectionChanged();
    else if (['success', 'error', 'warning'].includes(kind)) h.notificationOccurred(kind);
    else h.impactOccurred(kind);
  } catch { /* eski klient */ }
}

export function confirmDialog(message) {
  return new Promise((resolve) => {
    if (inTelegram && tg.showConfirm) tg.showConfirm(message, (ok) => resolve(Boolean(ok)));
    else resolve(window.confirm(message));
  });
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } finally { ta.remove(); }
  }
  toast('📋 Nusxalandi', 'ok');
}

export function openLink(url) {
  if (url.startsWith('https://t.me/') && tg?.openTelegramLink) tg.openTelegramLink(url);
  else if (tg?.openLink) tg.openLink(url);
  else window.open(url, '_blank');
}

export function shareLink(url, text) {
  openLink(`https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(text)}`);
}

// ── MainButton (Telegram'dan tashqarida — #dev-main) ──
let mainHandler = null;
export function mainButton(view, text, onClick, { disabled = false } = {}) {
  if (view && !view.isConnected) return;  // eskirgan sahifa
  hideMainButton();
  mainHandler = async () => {
    if (mainBusy) return;
    mainBusy = true;
    setMainProgress(true);
    try { await onClick(); } finally { mainBusy = false; setMainProgress(false); }
  };
  if (inTelegram) {
    tg.MainButton.setParams({ text, is_visible: true, is_active: !disabled });
    tg.MainButton.onClick(mainHandler);
  } else {
    const b = $('#dev-main');
    b.textContent = text; b.disabled = disabled; b.classList.remove('hidden');
    b.onclick = mainHandler;
  }
}
let mainBusy = false;
function setMainProgress(on) {
  if (inTelegram) { on ? tg.MainButton.showProgress(false) : tg.MainButton.hideProgress(); }
  else $('#dev-main').disabled = on;
}
export function updateMainButton(text, disabled = false) {
  if (inTelegram) tg.MainButton.setParams({ text, is_active: !disabled });
  else { const b = $('#dev-main'); b.textContent = text; b.disabled = disabled; }
}
export function hideMainButton() {
  if (inTelegram) {
    if (mainHandler) tg.MainButton.offClick(mainHandler);
    tg.MainButton.hide();
  } else {
    $('#dev-main').classList.add('hidden');
  }
  mainHandler = null;
}

// ───────────── router ─────────────
// Sahifa ichidagi navigatsiya xotirada (stack); Telegram BackButton bilan bog'langan.

const routes = {};
const stack = [];
let cleanups = [];

export const route = (name, fn) => { routes[name] = fn; };
export const onLeave = (fn) => cleanups.push(fn);
export const current = () => stack[stack.length - 1] || '';

export function go(path, { replace = false, silent = false } = {}) {
  if (replace) stack.pop();
  stack.push(path);
  if (!silent) render();
}

export function back() {
  if (stack.length > 1) { stack.pop(); render(); } else if (inTelegram) tg.close();
}

export function reload() { render(); }

async function render() {
  cleanups.forEach((f) => { try { f(); } catch { /* */ } });
  cleanups = [];
  hideMainButton();
  const path = current();
  const [name, ...args] = path.split('/');
  const page = routes[name] || routes[''];
  const app = $('#app');
  const view = document.createElement('div');
  app.replaceChildren(view);
  view.innerHTML = spinner();
  window.scrollTo(0, 0);
  if (inTelegram) stack.length > 1 ? tg.BackButton.show() : tg.BackButton.hide();
  try {
    await page(view, ...args.map(decodeURIComponent));
  } catch (e) {
    console.error(e);
    if (view.isConnected) view.innerHTML = errorBox(e);
  }
}

export function pageHeader(title, subtitle = '') {
  const backBtn = !inTelegram && stack.length > 1
    ? '<button class="btn btn-ghost !px-3 !py-2" data-action="back">←</button>' : '';
  return `<header class="mb-4 flex items-center gap-3">${backBtn}
    <div class="min-w-0"><h1 class="text-xl font-bold truncate">${title}</h1>
    ${subtitle ? `<div class="text-sm text-muted truncate">${subtitle}</div>` : ''}</div></header>`;
}

export function boot(onReady) {
  if (tg) {
    tg.ready();
    tg.expand();
    try { tg.setHeaderColor('#000000'); tg.setBackgroundColor('#000000'); } catch { /* */ }
    if (tg.themeParams?.button_color) document.documentElement.style.setProperty('--accent', tg.themeParams.button_color);
    tg.BackButton.onClick(back);
    try { tg.disableVerticalSwipes?.(); } catch { /* */ }
  }
  document.addEventListener('click', (e) => {
    const goEl = e.target.closest('[data-go]');
    if (goEl) { e.preventDefault(); haptic(); go(goEl.dataset.go); return; }
    const act = e.target.closest('[data-action]');
    if (act?.dataset.action === 'back') back();
    if (act?.dataset.action === 'reload') reload();
  });
  onReady();
}
