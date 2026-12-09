// Tailwind Play CDN sozlamasi (inline skript o'rniga — CSP uchun). Ranglar CSS o'zgaruvchilardan (css/app.css) — yorug'/qorong'i mavzu.
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;
tailwind.config = {
  darkMode: ['selector', '[data-theme="dark"]'],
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
