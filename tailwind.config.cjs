// Tailwind CSS (build vaqtida) sozlamasi. Mini App oldin brauzerda Tailwind Play CDN bilan "yig'ilardi" (sekin, ~350 KB skript);
// endi tayyor CSS fayl: webapp/css/tw.css. Qayta yig'ish:
//   cd <papka, bu yerda `npm i tailwindcss@3.4.16` qilingan> && node node_modules/tailwindcss/lib/cli.js \
//       -c <loyiha>/tailwind.config.cjs -i <loyiha>/webapp/css/tw.src.css -o <loyiha>/webapp/css/tw.css --minify
// (loyiha papkasidan ishga tushiring: content yo'llari shu papkaga nisbatan)
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;
module.exports = {
  content: ['webapp/index.html', 'webapp/js/**/*.js'],
  darkMode: ['selector', '[data-theme="dark"]'],
  // JS ichida satr bilan yig'iladigan klasslar (text-${tone}, bg-${t}) — skaner ularni ko'rmaydi
  safelist: [{ pattern: /^(text|bg)-(ok|warn|bad|muted|accent|gold|fg)$/ }],
  theme: {
    extend: {
      colors: {
        bg: v('bg'), card: v('card'), card2: v('card2'), fg: v('fg'), muted: v('muted'),
        accent: v('accent'), gold: v('gold'), onaccent: v('onaccent'), ok: v('ok'), bad: v('bad'), warn: v('warn'),
        line: 'var(--line)',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      borderRadius: { '4xl': '28px' },
    },
  },
};
