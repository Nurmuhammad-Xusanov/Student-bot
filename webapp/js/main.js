import { boot, getMe, go, route } from './core.js';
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
import users, { userDetail } from './pages/users.js';
import child from './pages/parent.js';
import attempts from './pages/attempts.js';
import presult from './pages/presult.js';

// Ustoz sahifalari: o'quvchi ochsa — bosh sahifa (backend baribir 403 qaytaradi)
const teacherOnly = (page) => async (view, ...args) => {
  const me = await getMe();
  return me.is_teacher ? page(view, ...args) : home(view);
};

// route(nom, sahifa, skeleton turi) — yuklanayotganda shimmer skeleton shu turda ko'rinadi
route('', home, 'home');
route('solve', solve, 'detail');
route('results', results, 'list');
route('review', review, 'detail');
route('create', teacherOnly(create), 'form');
route('import', teacherOnly(importPage), 'form');
route('tests', teacherOnly(tests), 'list');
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
