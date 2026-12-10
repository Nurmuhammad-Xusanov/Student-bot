// Mavzuni (yorug' / qorong'i) sahifa chizilishidan oldin o'rnatadi — "yonib ketish" bo'lmasligi uchun sinxron skript.
// Telegram WebApp.colorScheme'ga moslashadi (ranglar — Ibratli Study brendi, themeParams ishlatilmaydi); Telegram tashqarisida — brauzer mavzusiga.
(function () {
  function apply() {
    var tg = window.Telegram && window.Telegram.WebApp;
    // Telegram SDK brauzerda ham yuklanadi va colorScheme'ni doim 'light' qaytaradi — shuning uchun faqat
    // Telegram ICHIDA (initData bor) unga ishonamiz; tashqarida brauzer mavzusiga qaraymiz.
    var inTg = !!(tg && tg.initData);
    var scheme = (inTg && tg.colorScheme) ||
      (window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
    var root = document.documentElement;
    root.setAttribute('data-theme', scheme);
    if (inTg) {
      try {
        var bg = scheme === 'light' ? '#FCF7F0' : '#180608';
        tg.setHeaderColor(bg); tg.setBackgroundColor(bg); tg.setBottomBarColor && tg.setBottomBarColor(bg);
      } catch (e) { /* eski klient */ }
    }
  }
  window.__applyTheme = apply;
  apply();
})();
