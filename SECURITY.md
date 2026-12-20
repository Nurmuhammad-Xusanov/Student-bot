# Xavfsizlik

**Himoya qatlamlari**
- **Autentifikatsiya:** Mini App so'rovlari Telegram `initData` HMAC-SHA256 imzosi bilan tekshiriladi (24 soatdan eskisi rad etiladi); webhook, cron va o'rnatish endpointlari alohida maxfiy kalit bilan; noto'g'ri kalit bilan urinishlar IP bo'yicha cheklanadi.
- **Ruxsat:** har bir marshrut rolni (o'quvchi / ustoz / super-admin) va ob'ekt egaligini (guruh, test, o'quvchi) tekshiradi; boshqa ustozning ma'lumotiga kirish testlar bilan sinab turiladi (`test_cross_tenant_isolation`).
- **Kirish tekshiruvi:** Pydantic chegaralari, raqamli yo'l parametrlari, so'rov tanasi hajmi (2 MB), ism-familiya qoidasi; Telegram xabarlarida foydalanuvchi matni HTML-escape qilinadi; ilovada barcha matn `esc()` orqali.
- **Cheklov:** Upstash Redis orqali taqsimlangan tezlik cheklovi (foydalanuvchi/IP bo'yicha), og'ir marshrutlar uchun alohida.
- **Brauzer himoyasi:** qat'iy CSP (faqat `self` va `telegram.org`; KaTeX o'zimizda joylashgan), HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP.
- **Sir-asrorlar:** kodda maxfiy kalit yo'q (pre-commit va CI `check_secrets`); production'da zaif kalit bo'lsa ilova ishga tushmaydi; Claude (MCP) havolasi bazada faqat xesh sifatida, 90 kunda o'zi bekor bo'ladi.
- **Ta'minot zanjiri:** barcha bog'liqliklar aniq versiyaga qadalgan (`requirements.txt`), CI'da `pip-audit`, Dependabot haftalik yangilaydi.

**Xabar berish:** zaiflik topsangiz, ommaviy issue ochmang — repo egasiga shaxsiy xabar yuboring.
