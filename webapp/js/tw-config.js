// Tailwind Play CDN sozlamasi (inline skript o'rniga — CSP uchun)
tailwind.config = {
      theme: { extend: {
        colors: { card: '#121212', card2: '#1a1a1a', line: '#262626', muted: '#8a8a8a',
                  accent: 'var(--accent)', ok: '#22c55e', bad: '#ef4444', warn: '#f59e0b' },
        fontFamily: { sans: ['-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'] },
      } },
    };
