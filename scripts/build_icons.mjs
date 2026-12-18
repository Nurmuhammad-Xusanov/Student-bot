// Lucide ikonkalaridan (ISC litsenziya) webapp/js/icons.js ni yaratadi — ikonkalar kodning ichida, CDN kerak emas.
//   cd <papka, bu yerda `npm i lucide-static@0.469.0` qilingan> && node <loyiha>/scripts/build_icons.mjs <loyiha>
import fs from 'fs';
import path from 'path';
const root = process.argv[2] || '.';
const dir = path.join(process.cwd(), 'node_modules/lucide-static/icons');
const NAMES = `user users user-round graduation-cap book-open file-text plus circle-plus sparkles bot clipboard-list chart-column chart-no-axes-column
search check circle-check x circle-x copy share-2 send chevron-right chevron-left chevron-down arrow-left arrow-right clock timer alarm-clock
trophy medal award crown triangle-alert circle-alert info lock lock-keyhole lock-open download file-spreadsheet link settings bell bell-off trash-2
pencil key-round eye refresh-cw house list-checks target flame zap calculator sigma percent hash upload file-json wand-sparkles layout-grid
table-2 rows-3 list layers library school folder-open inbox search-x file-question party-popper hourglass square-pen delete arrow-up-right
clipboard-check clipboard-copy shield-check user-plus user-x users-round badge-check flag circle-help wifi-off smile frown rocket repeat save play message-circle timer-off list-ordered`.split(/\s+/);
const out = {};
for (const n of NAMES) {
  const f = path.join(dir, n + '.svg');
  if (!fs.existsSync(f)) { console.error('YO\'Q:', n); continue; }
  const svg = fs.readFileSync(f, 'utf8');
  out[n] = svg.replace(/^[\s\S]*?<svg[^>]*>/, '').replace(/<\/svg>[\s\S]*$/, '').replace(/\s*\n\s*/g, '').trim();
}
const js = `// Avto-yaratilgan: scripts/build_icons.mjs (Lucide Icons v0.469.0, ISC litsenziya — https://lucide.dev)
const PATHS = ${JSON.stringify(out)};

/** SVG ikonka (currentColor bilan bo'yaladi). size — px. */
export function icon(name, size = 20, cls = '') {
  const inner = PATHS[name];
  if (!inner) return '';
  return \`<svg class="ic \${cls}" xmlns="http://www.w3.org/2000/svg" width="\${size}" height="\${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">\${inner}</svg>\`;
}

export const hasIcon = (name) => name in PATHS;
`;
fs.writeFileSync(path.join(root, 'webapp/js/icons.js'), js);
console.log(Object.keys(out).length, 'ta ikonka,', Math.round(js.length / 1024), 'KB');
