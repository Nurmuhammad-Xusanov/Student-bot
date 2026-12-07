// Umumiy UI komponentlar (core.js'ga bog'liq emas): ikonka konteynerlari, avatar, skeleton, halqa, konfetti, illyustratsiyalar, taymer.
import { icon } from './icons.js';

export { icon };

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// ───────────── ikonka konteynerlari (yumshoq rangli) ─────────────
export const TONES = {
  blue: 'bg-blue-500/10 text-blue-500', emerald: 'bg-emerald-500/10 text-emerald-500', violet: 'bg-violet-500/10 text-violet-500',
  amber: 'bg-amber-500/10 text-amber-500', rose: 'bg-rose-500/10 text-rose-500', sky: 'bg-sky-500/10 text-sky-500',
  slate: 'bg-slate-500/10 text-slate-500', orange: 'bg-orange-500/10 text-orange-500',
};
export const iconBox = (name, tone = 'blue', size = 22, extra = '') => `<span class="ico ${TONES[tone] || TONES.blue} ${extra}">${icon(name, size)}</span>`;

// ───────────── foiz → ton ─────────────
export const pctTone = (p) => (p === null || p === undefined ? 'muted' : p >= 60 ? 'ok' : p >= 40 ? 'warn' : 'bad');
export const pctVar = (p) => `rgb(var(--${pctTone(p) === 'muted' ? 'muted' : pctTone(p)}))`;
export const badge = (text, tone = 'muted', ic = '') => `<span class="badge b-${tone}">${ic ? icon(ic, 12) : ''}${text}</span>`;

// ───────────── avatar (ismning bosh harflari) ─────────────
export const initials = (name) => {
  const w = String(name || '?').trim().split(/\s+/).filter(Boolean);
  return ((w[0]?.[0] || '?') + (w[1]?.[0] || '')).toUpperCase();
};
const hueOf = (s) => { let h = 0; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
export function avatar(name, size = 42) {
  const h = hueOf(name);
  return `<span class="avatar" style="width:${size}px;height:${size}px;font-size:${Math.round(size * .36)}px;background:hsl(${h} 85% 58% / .16);color:hsl(${h} 70% 50%)">${esc(initials(name))}</span>`;
}

// ───────────── medal (1–3 o'rin) ─────────────
export const medal = (place) => (place <= 3
  ? `<span class="medal m${place}">${icon(place === 1 ? 'crown' : 'medal', 17)}</span>`
  : `<span class="medal bg-fg/5 text-muted mono text-sm font-bold">${place}</span>`);

// ───────────── skeleton (shimmer) ─────────────
const sk = (cls = '', style = '') => `<div class="skel ${cls}" style="${style}"></div>`;
export function skeleton(kind = 'list') {
  const head = `<div class="mb-5 flex items-center gap-3">${sk('', 'width:46px;height:46px;border-radius:14px')}<div class="flex-1 space-y-2">${sk('', 'height:20px;width:55%')}${sk('', 'height:12px;width:35%')}</div></div>`;
  if (kind === 'home') {
    return `<div class="mb-5 flex items-center gap-3">${sk('', 'width:52px;height:52px;border-radius:50%')}<div class="flex-1 space-y-2">${sk('', 'height:12px;width:30%')}${sk('', 'height:22px;width:55%')}</div></div>
      ${sk('', 'height:150px;border-radius:22px;margin-bottom:12px')}<div class="grid grid-cols-2 gap-3">${sk('', 'height:118px;border-radius:20px')}${sk('', 'height:118px;border-radius:20px')}${sk('', 'height:118px;border-radius:20px')}${sk('', 'height:118px;border-radius:20px')}</div>`;
  }
  if (kind === 'detail') {
    return head + sk('', 'height:140px;border-radius:22px;margin-bottom:12px') + [1, 2, 3].map(() => sk('', 'height:96px;border-radius:20px;margin-bottom:10px')).join('');
  }
  if (kind === 'table') {
    return head + sk('', 'height:46px;border-radius:16px;margin-bottom:12px') + sk('', 'height:92px;border-radius:20px;margin-bottom:12px') + [1, 2, 3, 4].map(() => sk('', 'height:84px;border-radius:20px;margin-bottom:10px')).join('');
  }
  if (kind === 'form') {
    return head + sk('', 'height:230px;border-radius:22px;margin-bottom:12px') + sk('', 'height:180px;border-radius:22px');
  }
  return head + [1, 2, 3, 4].map(() => `<div class="mb-3 flex items-center gap-3">${sk('', 'width:100%;height:78px;border-radius:20px')}</div>`).join('');
}

// ───────────── natija halqasi ─────────────
export function ring(percent, { size = 196, stroke = 14, sub = '' } = {}) {
  const p = Math.max(0, Math.min(100, Number(percent) || 0));
  const r = (size - stroke) / 2, c = 2 * Math.PI * r;
  return `<div class="relative mx-auto" style="width:${size}px;height:${size}px">
    <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" style="transform:rotate(-90deg)">
      <circle class="ring-track" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke-width="${stroke}"/>
      <circle class="ring-bar" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke-width="${stroke}" stroke-linecap="round"
        stroke="${pctVar(p)}" stroke-dasharray="${c}" stroke-dashoffset="${c}" data-off="${c * (1 - p / 100)}"/>
    </svg>
    <div class="absolute inset-0 flex flex-col items-center justify-center">
      <div class="mono text-[44px] font-extrabold leading-none" style="color:${pctVar(p)}"><span data-countup="${p}">0</span><span class="text-2xl">%</span></div>
      ${sub ? `<div class="mt-1.5 text-xs font-semibold text-muted">${sub}</div>` : ''}
    </div></div>`;
}

/** Halqa va hisoblagichlarni animatsiya qiladi (HTML joylangandan keyin chaqiring). */
export function animateRings(root = document) {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    root.querySelectorAll('.ring-bar[data-off]').forEach((el) => { el.style.strokeDashoffset = el.dataset.off; });
  }));
  root.querySelectorAll('[data-countup]').forEach((el) => {
    const target = Number(el.dataset.countup) || 0;
    if (reduced || !target) { el.textContent = Math.round(target * 10) / 10; return; }
    const t0 = performance.now(), dur = 1000;
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      el.textContent = Math.round(target * e * 10) / 10;
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}

// ───────────── konfetti (kutubxonasiz) ─────────────
export function confetti() {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.getElementById('confetti')?.remove();
  const cv = document.createElement('canvas'); cv.id = 'confetti';
  const dpr = window.devicePixelRatio || 1, W = innerWidth, H = innerHeight;
  cv.width = W * dpr; cv.height = H * dpr; document.body.appendChild(cv);
  const ctx = cv.getContext('2d'); ctx.scale(dpr, dpr);
  const colors = ['#22c55e', '#3b82f6', '#f59e0b', '#ec4899', '#8b5cf6', '#14b8a6'];
  const parts = Array.from({ length: 110 }, () => ({
    x: W / 2 + (Math.random() - .5) * 60, y: H * .34, vx: (Math.random() - .5) * 11, vy: -Math.random() * 11 - 4,
    w: 6 + Math.random() * 6, h: 4 + Math.random() * 6, r: Math.random() * 6, vr: (Math.random() - .5) * .35, c: colors[(Math.random() * colors.length) | 0],
  }));
  const t0 = performance.now();
  (function frame(t) {
    const k = (t - t0) / 2600;
    ctx.clearRect(0, 0, W, H);
    for (const p of parts) {
      p.vy += .32; p.vx *= .992; p.x += p.vx; p.y += p.vy; p.r += p.vr;
      ctx.save(); ctx.globalAlpha = Math.max(0, 1 - Math.max(0, k - .55) / .45);
      ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillStyle = p.c; ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h); ctx.restore();
    }
    if (k < 1) requestAnimationFrame(frame); else cv.remove();
  })(t0);
}

// ───────────── bo'sh holat illyustratsiyalari (minimal SVG) ─────────────
const S = 'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"';
const ART = {
  group: `<svg viewBox="0 0 160 120" fill="none" class="illus"><circle cx="80" cy="46" r="17" fill="currentColor" fill-opacity=".14" ${S} stroke-opacity=".7"/>
    <path d="M52 100c0-17 12-28 28-28s28 11 28 28" fill="currentColor" fill-opacity=".1" ${S} stroke-opacity=".7"/>
    <circle cx="38" cy="58" r="11" ${S} stroke-opacity=".35" fill="currentColor" fill-opacity=".06"/><path d="M18 100c0-12 8-20 20-20" ${S} stroke-opacity=".35"/>
    <circle cx="122" cy="58" r="11" ${S} stroke-opacity=".35" fill="currentColor" fill-opacity=".06"/><path d="M142 100c0-12-8-20-20-20" ${S} stroke-opacity=".35"/>
    <circle cx="124" cy="22" r="9" fill="currentColor"/><path d="M124 18v8M120 22h8" stroke="#fff" stroke-width="2" stroke-linecap="round"/></svg>`,
  tests: `<svg viewBox="0 0 160 120" fill="none" class="illus"><rect x="44" y="12" width="76" height="96" rx="14" fill="currentColor" fill-opacity=".06" ${S} stroke-opacity=".35" transform="rotate(6 82 60)"/>
    <rect x="36" y="14" width="80" height="96" rx="14" fill="currentColor" fill-opacity=".12" ${S} stroke-opacity=".75"/>
    <path d="M52 40l6 6 10-12" ${S}/><rect x="76" y="38" width="28" height="6" rx="3" fill="currentColor" fill-opacity=".45"/>
    <path d="M52 66l6 6 10-12" ${S} stroke-opacity=".55"/><rect x="76" y="64" width="22" height="6" rx="3" fill="currentColor" fill-opacity=".3"/>
    <circle cx="58" cy="92" r="6" ${S} stroke-opacity=".4"/><rect x="76" y="90" width="26" height="6" rx="3" fill="currentColor" fill-opacity=".2"/></svg>`,
  results: `<svg viewBox="0 0 160 120" fill="none" class="illus"><rect x="26" y="66" width="24" height="40" rx="7" fill="currentColor" fill-opacity=".14" ${S} stroke-opacity=".5"/>
    <rect x="68" y="42" width="24" height="64" rx="7" fill="currentColor" fill-opacity=".22" ${S} stroke-opacity=".75"/>
    <rect x="110" y="78" width="24" height="28" rx="7" fill="currentColor" fill-opacity=".1" ${S} stroke-opacity=".4"/>
    <path d="M80 12l4 9 10 1-7.5 6.5L89 39l-9-5.2L71 39l2.5-10.5L66 22l10-1z" fill="currentColor"/></svg>`,
  search: `<svg viewBox="0 0 160 120" fill="none" class="illus"><circle cx="70" cy="54" r="30" fill="currentColor" fill-opacity=".1" ${S} stroke-opacity=".75"/>
    <path d="M92 76l24 24" ${S} stroke-width="6"/><path d="M58 54a12 12 0 0 1 12-12" ${S} stroke-opacity=".5"/>
    <circle cx="122" cy="26" r="4" fill="currentColor"/><circle cx="34" cy="94" r="3" fill="currentColor" fill-opacity=".5"/></svg>`,
  journal: `<svg viewBox="0 0 160 120" fill="none" class="illus"><rect x="22" y="20" width="116" height="84" rx="14" fill="currentColor" fill-opacity=".08" ${S} stroke-opacity=".6"/>
    <path d="M22 46h116M62 46v58M100 46v58" ${S} stroke-opacity=".35"/><rect x="30" y="28" width="24" height="10" rx="5" fill="currentColor" fill-opacity=".4"/>
    <rect x="68" y="56" width="26" height="12" rx="6" fill="currentColor" fill-opacity=".5"/><rect x="106" y="76" width="26" height="12" rx="6" fill="currentColor" fill-opacity=".25"/></svg>`,
  lock: `<svg viewBox="0 0 160 120" fill="none" class="illus"><rect x="40" y="52" width="80" height="56" rx="14" fill="currentColor" fill-opacity=".12" ${S} stroke-opacity=".75"/>
    <path d="M56 52V40a24 24 0 0 1 48 0v12" ${S}/><circle cx="80" cy="80" r="6" fill="currentColor"/><path d="M80 84v8" ${S}/></svg>`,
  notfound: `<svg viewBox="0 0 160 120" fill="none" class="illus"><rect x="34" y="18" width="92" height="84" rx="14" fill="currentColor" fill-opacity=".08" ${S} stroke-opacity=".6"/>
    <circle cx="80" cy="56" r="18" ${S} stroke-opacity=".8"/><path d="M80 48v9M80 64h.01" ${S}/><rect x="52" y="84" width="56" height="6" rx="3" fill="currentColor" fill-opacity=".3"/></svg>`,
};

/** Bo'sh holat: illyustratsiya + sarlavha + tushuntirish + CTA (html — tayyor tugma HTML'i). */
export function emptyState({ art = 'tests', title, text = '', cta = '' }) {
  return `<div class="card px-6 py-9 text-center">
    <div class="mx-auto mb-4 w-44">${ART[art] || ART.tests}</div>
    <div class="text-lg font-extrabold tracking-tight">${title}</div>
    ${text ? `<div class="mx-auto mt-1.5 max-w-xs text-sm leading-relaxed text-muted">${text}</div>` : ''}
    ${cta ? `<div class="mt-5 flex flex-wrap justify-center gap-2">${cta}</div>` : ''}
  </div>`;
}

// ───────────── taymer ─────────────
export function fmtCountdown(ms) {
  if (ms <= 0) return '00:00:00';
  const s = Math.floor(ms / 1000), d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const p = (n) => String(n).padStart(2, '0');
  return d > 0 ? `${d}k ${p(h)}:${p(m)}:${p(sec)}` : `${p(h)}:${p(m)}:${p(sec)}`;
}

/** el ichida deadline'gacha qolgan vaqtni jonli ko'rsatadi. To'xtatish funksiyasini qaytaradi. */
export function countdown(el, deadlineIso, onExpire = () => {}) {
  const end = new Date(deadlineIso).getTime();
  let expired = false;
  const tick = () => {
    const left = end - Date.now();
    el.querySelector('[data-t]').textContent = fmtCountdown(left);
    el.classList.toggle('b-warn', left > 60_000 && left < 600_000);
    el.classList.toggle('b-bad', left <= 60_000);
    el.classList.toggle('b-muted', left >= 600_000);
    if (left <= 0 && !expired) { expired = true; onExpire(); }
  };
  tick();
  const id = setInterval(tick, 1000);
  return () => clearInterval(id);
}
