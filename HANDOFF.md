# HANDOFF — CMISS
آخرین به‌روزرسانی: 2026-12-20 | وظیفه اصلی T-01 | نقطه ادامه M-03.7.5 / پذیرش آفلاین

## شروع و مرجع حاکم
مخزن https://github.com/elvito2808/Crypto-Market-Intelligence-Signal-System (main). چارچوب AAF v0.2 فقط در commit 04e86fcba71291d4d1d14edb77787f9f9b35404c از https://github.com/elvito2808/Adaptive-Agent-Framework . ابتدا README و AGENTS چارچوب و فایل‌های الزامی آن در همین نسخه، سپس AGENTS.md این مخزن، این فایل، .project/status.md و docs/architecture.md را بخوان. تاریخچه status مرجع جزئیات تصمیم‌ها و شواهد است؛ بندهای قدیمی pending در معماری یا status وضعیت جاری نیستند. شناسه‌های SCP حفظ شوند.

## هدف و تصمیم‌های مالک
- D-01: تحلیل Spot به درخواست مالک، افق تطبیقی، گزارش و سیگنال مشروط؛ خودکارسازی پس از موفقیت فاز اول و تصمیم جداگانه.
- D-02: مالک نام دارایی را می‌دهد؛ منابع چندگانه، KuCoin تنها حساب مالک است و بازار مرجع پیشنهادی نه وابستگی اجباری.
- D-03: رابط مدل هوش مصنوعی، منابع رایگان در اولویت؛ هزینه جدید نیازمند مجوز.
- D-04: ورودی ساده، تحلیل تطبیقی، منشأ شواهد، محاسبات قطعی، عدم قطعیت، سناریو و ابطال، قابلیت انتقال و ارزیابی تاریخی.
- D-05: Python 3 + Markdown Skills + JSON + CLI + pytest تأیید شده؛ بدون سرور/DB اولیه.
- D-06/D-07: همه منابع واجد شرایط انتخاب‌شده تلاش شوند؛ عدم توقف با شکست یک منبع، استفاده از همه شواهد معتبر مرتبط، ثبت نام/تعداد منابع انتخاب‌شده، تلاش‌شده، موفق، واقعاً استفاده‌شده، ناموفق و حذف‌شده با دلیل. تک‌منبعی استثنا، صفر منبع معتبر مانع نتیجه وابسته؛ شواهد ناکافی NO_SIGNAL. بدون دور زدن محدودیت دسترسی.
- D-08: هم‌زمانی و مهلت کلی قطعی و آزمون گسترده قبل از پایان M-03؛ هویت دارایی پیش از M-04؛ گزارش منابع واقعاً استفاده‌شده در M-05؛ تطبیق مستقل مرجع در M-06.
- هشت حوزه اولیه: تکنیکال، فاندامنتال/توکنومیکس، آنچین، مشتقات، نقدینگی/ریزساختار، اخبار/احساسات، اقتصاد کلان، رژیم/همبستگی. انتخاب تطبیقی؛ عامل اصلی واحد، ابزار قطعی، متخصص مستقل فقط در صورت ضرورت و دسترسی واقعی.

## روند و وضعیت
| مرحله | وضعیت | نتیجه |
|---|---|---|
| M-01 | تکمیل | نیازمندی و معیار پذیرش |
| M-02 | تکمیل | معماری و فناوری مصوب |
| M-03.1–M-03.4 | نمونه اولیه تکمیل | KuCoin BTC-USDT 1h، T-02 دریافت واقعی مالک و T-03 تطبیق OHLC |
| M-03.5 | پذیرش اولیه | tools/market_data.py، رجیستری KuCoin/Binance/Coinbase، پارامتر متغیر، مقایسه هم‌تراز، تحمل شکست؛ T-04: 24 آزمون موفق مالک، دو منبع موفق از سه |
| M-03.6 | پذیرش اولیه | tools/indicators.py، SMA/EMA/RSI/MACD/ATR/Bollinger، تغییرات قیمت/حجم، نوسان و همبستگی؛ T-05: 27 آزمون موفق مالک در 0.13s |
| M-03.7 | پیاده‌سازی بخشی، پذیرش باز | M-03.7.1/2 هم‌زمانی و مهلت کلی پیاده‌سازی؛ M-03.7.3 نگاشت هویت ساختاری (تأیید مستقل باز)؛ آزمون‌های M-03.7.4 نوشته‌شده و اجرا نشده؛ M-03.7.5 در انتظار رگرسیون کامل |
| M-04 | باقی‌مانده | مهارت‌های تخصصی و انتخاب تطبیقی حوزه‌ها |
| M-05 | باقی‌مانده | ترکیب شواهد، گزارش، سیگنال مشروط/NO_SIGNAL و گزارش منابع واقعی |
| M-06 | باقی‌مانده | اعتبارسنجی آفلاین، بک‌تست بدون lookahead، تطبیق مرجع مستقل |
| M-07 | باقی‌مانده | کاربرد واقعی خواندنی بدون معامله خودکار، شواهد مالک |

## شواهد و محدودیت‌ها
T-05: SOL-USDT 1h، 100 کندل بسته از هر یک از KuCoin و Binance، Coinbase ERROR؛ status در commit 8a547c6b91dc6ffa46e2d58a5cf97464fe1bee3a گزارش تطبیق مستقل محاسبات NumPy (27 مقدار، همبستگی 0.998407720922، خطای کمتر از 4e-14) را ثبت کرده است. این گزارش قبلی است؛ در نشست انتقال مجدداً اجرا نشده و بازبینی مستقل انسانی یا تمام سری زمانی نیست. شواهد اجرای 14 آزمون اولیه و محاسبه NumPy باید در صورت اتکا از خروجی قابل بازتولید بررسی شوند؛ اجرای مالک 27 آزمون صریحاً گزارش شده است. T-03 زمان دقیق نمودار و حجم مستقل تأیید نشده؛ کد خروج صریح و نسخه Python محیط venv گزارش نشده. T-04 زمان حدود 28s، timeout سوکت 10s تضمین مهلت کلی نیست. Coinbase 403 مانع ادامه نیست و علت قطعی نامعلوم است. هویت نماد هنوز موقت است. داده خام مالک در مخزن ثبت نشده. هیچ ادعای آمادگی عملیاتی یا سودآوری وجود ندارد.

## اقدام بعدی
M-03.7.5: آزمون آفلاین واقعی کل مخزن و بررسی رگرسیون قبل از پذیرش؛ M-03.7.3: تأیید هویت مستقل با متادیتای رسمی بازار هر صرافی و هویت قرارداد/شبکه در صورت نیاز؛ M-03.7.4: بررسی پوشش کامل‌تر منبع/دارایی/تایم‌فریم و منابع جایگزین در صورت توجیه. تا تأیید همه دروازه‌ها M-03 باز و M-04 متوقف است. اجرای آزمون آنلاین توسط عامل ممنوع؛ مالک می‌تواند خروجی آزمون خواندنی لازم را فراهم کند.

## نگهداری اجباری
این فایل خلاصه جاری و نقطه ورود انتقال است، نه جایگزین تاریخچه status. در هر تغییر معنادار وضعیت، تصمیم، مانع، شواهد آزمون، تغییر اولویت یا پایان مرحله و قبل از انتقال گفتگو، همین فایل و در صورت نیاز status را به‌روز کن؛ commit و بازخوانی را تأیید کن. وضعیت برنامه‌ریزی‌شده، پیاده‌شده، آزموده و پذیرفته را جدا نگه دار. شناسه‌ها ثابت؛ هیچ ادعای آزمون بدون شواهد، هیچ راز یا داده خام حساس. اختلاف سوابق را صریح حل کن. سیاست اختیار AAF حاکم است؛ هزینه، فناوری جدید، تغییر محدوده، تولید، مجوز امنیتی و معامله واقعی بدون تأیید لازم ممنوع.

## دلتا اجرایی M-03.7 — نشست فعلی
- تغییرات ثبت‌شده در main پس از commit مبنای e03642968311ca1dc96aec109f7804a8e03062e2: tools/market_data.py (threaded all-eligible attempts; monotonic deadline default 12s; explicit timeout; CLI --deadline)، tools/identity.py (canonical asset/quote IDs + explicit per-venue mapping and provenance validation)، tests/test_market_data.py (concurrency/deadline/identity/broader offline fixtures)، docs/multi-source.md. No framework change, new technology, live execution or costs.
- Regime of identity: without declared venue mapping results remain SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION; optional identity input filters missing/mismatched bindings and produces SUPPLIED_BINDINGS_REQUIRE_EXTERNAL_VERIFICATION, **not** independently confirmed identity. Official asset/contract and venue instrument evidence still required. No signal from symbol-only or claimed-only identity.
- Evidence: changed files read back with GitHub blob SHAs in .project/status.md; isolated implementation-pattern thread/queue scheduling test passed 2 checks using local reproduction; this is not the committed-code pytest run. New project tests are AUTHORED only, not executed. Previously owner-reported 27 passed are historical and predate new changes. Do not claim M-03.7 accepted.
- Next: use authorized project checkout Python 3 and run python -m pytest -q; record interpreter, exit code, pass/fail and fix any regression. Then validate actual per-venue instrument identities and finish M-03.7.5. If only owner has working repo runtime, request sanitized pytest output once and continue from that exact gate, not from scratch. No automatic live API tests.
