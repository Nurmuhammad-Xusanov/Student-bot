// Yadro: Telegram WebApp, API, router, umumiy yordamchilar.
import { icon } from './icons.js';
import { skeleton } from './ui.js';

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
  const offline = e?.status === 0;
  return `<div class="card px-6 py-9 text-center page-in">
    <span class="ico mx-auto mb-4 bg-rose-500/10 text-rose-500" style="width:60px;height:60px;border-radius:20px">${icon(offline ? 'wifi-off' : 'triangle-alert', 28)}</span>
    <div class="text-lg font-bold tracking-tight">${offline ? "Internet yo'q" : 'Xatolik yuz berdi'}</div>
    <div class="mx-auto mt-1.5 max-w-xs text-sm leading-relaxed text-muted">${esc(e?.message || 'Birozdan keyin qayta urinib ko\'ring.')}</div>
    ${retry ? `<button class="btn btn-ghost mt-5" data-action="reload">${icon('refresh-cw', 18)} Qayta urinish</button>` : ''}
  </div>`;
}

let toastTimer;
export function toast(msg, type = '') {
  const el = $('#toast');
  const ic = type === 'bad' ? 'circle-alert' : type === 'ok' ? 'circle-check' : 'info';
  el.innerHTML = `${icon(ic, 18)}<span>${esc(msg).replace(/\n/g, '<br>')}</span>`;
  el.className = `toast ${type}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add('hidden'), 2600);
}

let lastHaptic = 0;
export function haptic(kind = 'select') {
  const h = tg?.HapticFeedback;
  if (!h) return;
  lastHaptic = Date.now();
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
  haptic('success');
}

/** [data-copy] tugmasi: nusxalaydi va "Nusxalandi ✓" ko'rinishiga o'tadi. */
function flipCopied(btn) {
  if (btn._orig === undefined) btn._orig = btn.innerHTML;
  clearTimeout(btn._t);
  const compact = btn.classList.contains('ibtn');
  btn.innerHTML = compact ? icon('check', 20) : `${icon('check', 18)}<span>Nusxalandi</span>`;
  btn.classList.add('done');
  btn._t = setTimeout(() => { btn.innerHTML = btn._orig; btn.classList.remove('done'); }, 1700);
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
const skeletons = {};
const stack = [];
let cleanups = [];

/** route(nom, sahifa, skeletonTuri) — skeletonTuri: 'home' | 'list' | 'detail' | 'table' | 'form' */
export const route = (name, fn, skeletonKind = 'list') => { routes[name] = fn; skeletons[name] = skeletonKind; };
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

/** Sahifa kontenti tayyor bo'lgach silliq paydo bo'lish animatsiyasi. */
export function fadeIn(el) {
  el.classList.remove('page-in');
  void el.offsetWidth;
  el.classList.add('page-in');
}

// Havola bo'lagi API manziliga qo'yiladi — «../», «?», «#» bilan boshqa manzilga burib bo'lmasin
function safeArg(a) {
  const v = decodeURIComponent(a);
  if (/[/\\?#]|^\.{1,2}$/.test(v)) throw new Error("Havola noto'g'ri.");
  return v;
}

async function render() {
  cleanups.forEach((f) => { try { f(); } catch { /* */ } });
  cleanups = [];
  hideMainButton();
  const path = current();
  const [name, ...args] = path.split('/');
  const known = Object.prototype.hasOwnProperty.call(routes, name);
  const page = routes[known ? name : ''];
  const app = $('#app');
  const view = document.createElement('div');
  app.replaceChildren(view);
  view.innerHTML = skeleton(skeletons[known ? name : ''] || 'list');
  window.scrollTo(0, 0);
  if (inTelegram) stack.length > 1 ? tg.BackButton.show() : tg.BackButton.hide();
  try {
    await page(view, ...args.map(safeArg));
  } catch (e) {
    console.error(e);
    if (view.isConnected) view.innerHTML = errorBox(e);
  }
  if (view.isConnected) fadeIn(view);
  document.dispatchEvent(new CustomEvent('ib:route', { detail: name }));
}

export function pageHeader(title, subtitle = '', right = '') {
  const backBtn = !inTelegram && stack.length > 1
    ? `<button class="ibtn" data-action="back" aria-label="Orqaga">${icon('arrow-left', 20)}</button>` : '';
  return `<header class="mb-5 flex items-center gap-3">${backBtn}
    <div class="min-w-0 flex-1"><h1 class="truncate text-[22px] font-bold leading-tight tracking-tight">${title}</h1>
    ${subtitle ? `<div class="mt-0.5 truncate text-sm text-muted">${subtitle}</div>` : ''}</div>${right}</header>`;
}

/** Ustoz sahifalari uchun Ibratli bordo sarlavhasi (orqaga tugmasi, sarlavha, logo). */
export function heroHeader(title, subtitle = '', right = '') {
  const backBtn = !inTelegram && stack.length > 1
    ? `<button class="ib-back" data-action="back" aria-label="Orqaga">${icon('arrow-left', 20)}</button>` : '';
  return `<header class="ib-hero ib-hero-sm"><div class="flex items-center gap-3">${backBtn}
    <div class="min-w-0 flex-1"><h1 class="truncate text-[21px] font-bold leading-tight">${title}</h1>
    ${subtitle ? `<div class="mt-0.5 truncate text-[13px] opacity-80">${subtitle}</div>` : ''}</div>${right}
    <img src="img/ibratli-216.webp" alt="" class="h-10 w-10 shrink-0 rounded-xl ring-1 ring-white/25" width="40" height="40"></div></header>`;
}

export function boot(onReady) {
  if (tg) {
    tg.ready();
    tg.expand();
    tg.BackButton.onClick(back);
    try { tg.disableVerticalSwipes?.(); } catch { /* */ }
    try { tg.onEvent('themeChanged', () => window.__applyTheme?.()); } catch { /* */ }
  }
  document.addEventListener('click', (e) => {
    const goEl = e.target.closest('[data-go]');
    if (goEl) { e.preventDefault(); go(goEl.dataset.go); return; }
    const cp = e.target.closest('[data-copy]');
    if (cp) { copyText(cp.dataset.copy); flipCopied(cp); return; }
    const act = e.target.closest('[data-action]');
    if (act?.dataset.action === 'back') back();
    if (act?.dataset.action === 'reload') reload();
  });
  // Har bir bosishda yengil tebranish (agar boshqa haptic allaqachon ishlamagan bo'lsa)
  document.addEventListener('click', (e) => {
    if (Date.now() - lastHaptic < 150) return;
    if (e.target.closest('button, [data-go], a, .tile, .opt, .chip, .tab, .qn, .qcell, label')) haptic('light');
  });
  onReady();
}
