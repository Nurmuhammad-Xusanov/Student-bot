import { boot, current, getMe, go, route } from './core.js';
import { icon } from './ui.js';
import create from './pages/create.js';
import dashboard from './pages/dashboard.js';
import home, { parentPage } from './pages/home.js';
import importPage from './pages/import.js';
import panel from './pages/panel.js';
import results from './pages/results.js';
import search from './pages/search.js';
import solve from './pages/solve.js';
import student, { review } from './pages/student.js';
import tests from './pages/tests.js';
import students from './pages/students.js';
import users, { userDetail } from './pages/users.js';
import child from './pages/parent.js';
import attempts from './pages/attempts.js';
import presult from './pages/presult.js';
import ranking from './pages/ranking.js';

// Ustoz sahifalari: o'quvchi ochsa — bosh sahifa (backend baribir 403 qaytaradi)
const teacherOnly = (page) => async (view, ...args) => {
  const me = await getMe();
  return me.is_teacher ? page(view, ...args) : home(view);
};

// Pastki navigatsiya paneli (ustoz uchun, faqat asosiy bo'limlarda)
const TABS = [['', 'Bosh sahifa', 'house'], ['dashboard', 'Guruhlar', 'school'], ['tests', 'Testlar', 'clipboard-list']];
const tabbar = document.createElement('nav');
tabbar.id = 'ibnav'; tabbar.className = 'ibnav hidden';
document.body.appendChild(tabbar);
document.addEventListener('ib:route', async (e) => {
  const name = e.detail || '';
  const me = await getMe().catch(() => null);
  const show = Boolean(me?.is_teacher) && TABS.some((t) => t[0] === name);
  tabbar.classList.toggle('hidden', !show);
  document.body.classList.toggle('has-tabbar', show);
  if (show) tabbar.innerHTML = TABS.map(([p, l, ic]) => `<button class="${p === name ? 'on' : ''}" data-tab="${p}">${icon(ic, 22)}<span>${l}</span></button>`).join('');
});
tabbar.addEventListener('click', (e) => {
  const b = e.target.closest('[data-tab]');
  if (b && b.dataset.tab !== current().split('/')[0]) go(b.dataset.tab, { replace: true });
});

// route(nom, sahifa, skeleton turi) — yuklanayotganda shimmer skeleton shu turda ko'rinadi
route('', home, 'home');
route('solve', solve, 'detail');
route('results', results, 'list');
route('review', review, 'detail');
route('create', teacherOnly(create), 'form');
route('import', teacherOnly(importPage), 'form');
route('tests', teacherOnly(tests), 'list');
route('students', teacherOnly(students), 'list');
route('test', teacherOnly(panel), 'detail');
route('dashboard', teacherOnly(dashboard), 'table');
route('search', teacherOnly(search), 'list');
route('student', teacherOnly(student), 'detail');
route('attempts', teacherOnly(attempts), 'detail');

const adminOnly = (page) => async (view, ...args) => {
  const me = await getMe();
  return me.role === 'super_admin' ? page(view, ...args) : home(view);
};
const parentOnly = (page) => async (view, ...args) => {
  const me = await getMe();
  return me.role === 'parent' || me.children_count > 0 ? page(view, ...args) : home(view);
};
route('child', parentOnly(child), 'detail');
route('children', parentOnly(parentPage), 'home');
route('presult', parentOnly(presult), 'detail');
route('ranking', ranking, 'detail');
route('users', adminOnly(users), 'list');
route('user', adminOnly(userDetail), 'detail');

// KaTeX CSS bosh sahifani to'smasligi uchun media=print bilan yuklanadi — bu yerda yoqiladi
document.getElementById('katex-css')?.setAttribute('media', 'all');

boot(() => {
  // Bot tugmalari ?r=solve/13 ko'rinishida ochadi
  const r = new URLSearchParams(location.search).get('r') || '';
  if (r) go('', { silent: true });  // orqaga tugmasi bosh sahifaga qaytarsin
  go(r.replace(/^\/+|\/+$/g, ''));
});
