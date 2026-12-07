// Mini App xavfsizlik tutun-sinovi (haqiqiy Chrome):
//  F-04: CSP sarlavhalari ostida sahifa buzilmaydi (Tailwind, KaTeX ishlaydi, "Refused to ..." xatolari yo'q)
//  F-07: har bir /api so'rovi imzolangan X-Telegram-Init-Data bilan ketadi (imzosiz zaxira so'rovlar yo'q)
//
//   emulator + dev_seed.py (natija seed.txt ga) + dev_server.py ishlab turganda:
//   node scripts/security_smoke.mjs seed.txt        (playwright-core o'rnatilgan papkadan)
import { chromium } from 'playwright-core';
import fs from 'fs';

const seed = fs.readFileSync(process.argv[2] || 'seed.txt', 'utf8').split('\n');
const initOf = (p) => new URL(seed.find((l) => l.startsWith(p)).split(': ').slice(1).join(': ')).searchParams.get('dev_init');
const BASE = 'http://localhost:8000/webapp/';
const problems = [];
const fail = (m) => { problems.push(m); console.log('  ✗', m); };
const ok = (m) => console.log('  ✓', m);

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome-stable', args: ['--no-sandbox'] });

async function session(name, init, routes, extra = async () => {}) {
  console.log(`\n[${name}]`);
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.addInitScript((i) => sessionStorage.setItem('dev_init', i), init);
  const api = [], csp = [];
  page.on('request', (r) => { if (new URL(r.url()).pathname.startsWith('/api/')) api.push({ url: r.url(), h: r.headers()['x-telegram-init-data'] }); });
  page.on('console', (m) => { if (/Content Security Policy|Refused to/i.test(m.text())) csp.push(m.text().slice(0, 200)); });
  page.on('pageerror', (e) => fail(`${name}: JS xatosi: ${e.message.slice(0, 120)}`));

  let headers;
  page.on('response', (r) => { if (r.url() === BASE + '?r=' + routes[0]) headers = r.headers(); });
  for (const r of routes) { await page.goto(`${BASE}?r=${r}`); await page.waitForTimeout(1500); }
  await extra(page);

  const missing = api.filter((x) => x.h !== init);
  api.length && !missing.length ? ok(`${api.length} ta /api so'rov — barchasida imzolangan initData bor`) : fail(`${name}: initData'siz so'rovlar: ${JSON.stringify(missing.slice(0, 3))}`);
  csp.length ? fail(`${name}: CSP buzilishlari: ${csp.join(' | ')}`) : ok("CSP buzilishlari yo'q");

  const st = await page.evaluate(() => ({
    bg: getComputedStyle(document.body).backgroundColor,
    maxw: Math.round(document.querySelector('#app').getBoundingClientRect().width),
    katex: document.querySelectorAll('.katex').length,
    tg: typeof window.Telegram,
  }));
  ['rgb(9, 9, 11)', 'rgb(245, 246, 248)'].includes(st.bg) ? ok(`Tailwind/CSS qo'llandi (mavzu foni ${st.bg})`) : fail(`${name}: kutilmagan fon rangi ${st.bg}`);
  st.tg === 'object' ? ok('telegram-web-app.js yuklandi') : fail(`${name}: Telegram SDK yuklanmadi`);
  await ctx.close();
  return st;
}

// ustoz: ko'p sahifalar, KaTeX bor sahifada formulalar chiqishi kerak
const teacher = initOf('Ustoz');
const tests = await (async () => {
  const c = await browser.newContext(); const p = await c.newPage();
  await p.goto(BASE); await p.evaluate((i) => sessionStorage.setItem('dev_init', i), teacher);
  const t = await p.evaluate(async () => (await (await fetch('/api/tests/mine', { headers: { 'X-Telegram-Init-Data': sessionStorage.getItem('dev_init') } })).json()).tests);
  await c.close(); return t;
})();
const t2 = tests.find((t) => t.title.startsWith('Kvadrat'));
const st = await session('ustoz', teacher, ['', 'dashboard', 'tests', `test/${t2.id}`, 'create', 'import', 'search', 'student/3'],
  async (page) => { await page.goto(`${BASE}?r=student/3/${t2.id}`); await page.waitForTimeout(1500);
    (await page.evaluate(() => document.querySelectorAll('.katex').length)) > 0 ? ok('KaTeX formulalari chizildi') : fail('KaTeX ishlamadi (CSP?)'); });

const student = initOf('Bobur');
await session("o'quvchi", student, [`solve/${t2.code}`, 'results', ''], async (page) => {
  await page.goto(`${BASE}?r=solve/${t2.code}`); await page.waitForTimeout(1500);
  (await page.evaluate(() => document.querySelectorAll('.katex').length)) > 0 ? ok('Savoldagi formulalar chizildi') : fail('savol KaTeX ishlamadi');
  await page.click('.math-input >> nth=0'); await page.waitForTimeout(300);
  (await page.evaluate(() => !!document.querySelector('.mathkb'))) ? ok('Matematik klaviatura ochildi') : fail('klaviatura ochilmadi');
});

// CSP haqiqatan bloklaydimi: begona manbadan skript va inline skript
{
  const c = await browser.newContext(); const p = await c.newPage();
  await p.goto(BASE);
  const blocked = await p.evaluate(() => new Promise((resolve) => {
    const seen = [];
    document.addEventListener('securitypolicyviolation', (e) => seen.push(e.violatedDirective));
    const a = document.createElement('script'); a.src = 'https://evil.example/x.js'; document.head.appendChild(a);
    const b = document.createElement('script'); b.textContent = 'window.__pwned = 1'; document.head.appendChild(b);
    setTimeout(() => resolve({ seen, pwned: window.__pwned === 1 }), 800);
  }));
  console.log('\n[CSP bloklash]');
  blocked.seen.length >= 2 && !blocked.pwned ? ok(`begona skript va inline skript bloklandi (${[...new Set(blocked.seen)].join(', ')})`) : fail(`CSP bloklamadi: ${JSON.stringify(blocked)}`);
  await c.close();
}

await browser.close();
console.log(problems.length ? `\nTopilgan muammolar: ${problems.length}` : "\nHAMMASI YAXSHI ✅");
process.exit(problems.length ? 1 : 0);
