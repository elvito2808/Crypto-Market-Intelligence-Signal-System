# HANDOFF — CMISS
آخرین به‌روزرسانی: 2026-12-20 | وظیفه اصلی T-01 | نقطه ادامه T-09: دریافت شواهد رسمی متادیتای SOL-USDT توسط مالک، سپس پذیرش هویت/رفتار M-04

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
| M-03.7 | پیاده‌سازی و آزمون آفلاین پذیرفته؛ اعتبارسنجی زنده جزئی | ۴۹ آزمون موفق Windows (T-06)؛ T-07: هر چهار صرافی تلاش‌شده، KuCoin/Binance موفق، Coinbase deadline و OKX 403؛ identity خروجی SYMBOL_ONLY، مسیر strict زنده تأیید نشده |
| M-04 | آغاز و پیاده‌سازی اولیه؛ پذیرش رفتاری باز | دو مهارت سبک analysis-planning و domain-evidence، کاتالوگ، هشت حوزه، پنج سناریو؛ آزمون ساختاری آفلاین موفق، ارزیابی رفتار مستقل انجام نشده |
| M-05 | باقی‌مانده | ترکیب شواهد، گزارش، سیگنال مشروط/NO_SIGNAL و گزارش منابع واقعی |
| M-06 | باقی‌مانده | اعتبارسنجی آفلاین، بک‌تست بدون lookahead، تطبیق مرجع مستقل |
| M-07 | باقی‌مانده | کاربرد واقعی خواندنی بدون معامله خودکار، شواهد مالک |

## شواهد و محدودیت‌ها
T-05: SOL-USDT 1h، 100 کندل بسته از هر یک از KuCoin و Binance، Coinbase ERROR؛ status در commit 8a547c6b91dc6ffa46e2d58a5cf97464fe1bee3a گزارش تطبیق مستقل محاسبات NumPy (27 مقدار، همبستگی 0.998407720922، خطای کمتر از 4e-14) را ثبت کرده است. این گزارش قبلی است؛ در نشست انتقال مجدداً اجرا نشده و بازبینی مستقل انسانی یا تمام سری زمانی نیست. شواهد اجرای 14 آزمون اولیه و محاسبه NumPy باید در صورت اتکا از خروجی قابل بازتولید بررسی شوند؛ اجرای مالک 27 آزمون صریحاً گزارش شده است. T-03 زمان دقیق نمودار و حجم مستقل تأیید نشده؛ کد خروج صریح و نسخه Python محیط venv گزارش نشده. T-04 زمان حدود 28s، timeout سوکت 10s تضمین مهلت کلی نیست. Coinbase 403 مانع ادامه نیست و علت قطعی نامعلوم است. هویت نماد هنوز موقت است. داده خام مالک در مخزن ثبت نشده. هیچ ادعای آمادگی عملیاتی یا سودآوری وجود ندارد.

## اقدام بعدی
T-08: دروازه متادیتای هویت و پایه مهارت‌های M-04 نوشته و 75 آزمون آفلاین موفق شده‌اند. برای پذیرش Windows و شواهد حقیقی، مالک ابتدا git pull origin main و python -m pytest -q را اجرا کند؛ در صورت موفقیت، فقط مالک طبق docs/identity-metadata.md خروجی عمومی خواندنی متادیتای KuCoin/Binance را ثبت کند. سپس عامل منشأ و هویت را ارزیابی و سناریوهای رفتاری M-04 را بررسی کند. M-03 کلی تا قبول شواهد هویت باز و M-04 تا آزمون رفتاری جزئی است؛ M-05–07 هنوز آغاز نشده‌اند. API زنده توسط عامل، هزینه، سفارش و خودکارسازی ممنوع است.

## نگهداری اجباری
این فایل خلاصه جاری و نقطه ورود انتقال است، نه جایگزین تاریخچه status. در هر تغییر معنادار وضعیت، تصمیم، مانع، شواهد آزمون، تغییر اولویت یا پایان مرحله و قبل از انتقال گفتگو، همین فایل و در صورت نیاز status را به‌روز کن؛ commit و بازخوانی را تأیید کن. وضعیت برنامه‌ریزی‌شده، پیاده‌شده، آزموده و پذیرفته را جدا نگه دار. شناسه‌ها ثابت؛ هیچ ادعای آزمون بدون شواهد، هیچ راز یا داده خام حساس. اختلاف سوابق را صریح حل کن. سیاست اختیار AAF حاکم است؛ هزینه، فناوری جدید، تغییر محدوده، تولید، مجوز امنیتی و معامله واقعی بدون تأیید لازم ممنوع.

## دلتا اجرایی M-03.7 — نشست فعلی
- تغییرات ثبت‌شده در main پس از commit مبنای e03642968311ca1dc96aec109f7804a8e03062e2: tools/market_data.py (threaded all-eligible attempts; monotonic deadline default 12s; explicit timeout; CLI --deadline)، tools/identity.py (canonical asset/quote IDs + explicit per-venue mapping and provenance validation)، tests/test_market_data.py (concurrency/deadline/identity/broader offline fixtures)، docs/multi-source.md. No framework change, new technology, live execution or costs.
- Regime of identity: without declared venue mapping results remain SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION; optional identity input filters missing/mismatched bindings and produces SUPPLIED_BINDINGS_REQUIRE_EXTERNAL_VERIFICATION, **not** independently confirmed identity. Official asset/contract and venue instrument evidence still required. No signal from symbol-only or claimed-only identity.
- Evidence: source/test files reproduced locally and Git blob SHAs matched the current GitHub files. Actual offline full-suite Python 3.13.5 / pytest 9.0.2 / python -m pytest -q: 49 passed in 0.28s. This includes added OKX tests and original indicator consumers. Initial 3 fixture expectation failures after adding OKX were corrected and the final full suite passed; full details are in .project/status.md. Owner-reported 27 passed are historical. The passed tests are offline, not live API or independent official instrument metadata validation.
- Next: owner-assisted read-only live collection for 4 registered venues if required for M-03 acceptance; capture source outcomes, identity evidence and bounded wall time. Public SOL/USDT example in docs/identity-sol-example.json binds KuCoin/Binance only; unbound Coinbase/OKX excluded in strict mode by design. Actual OKX market-data access is not yet demonstrated. No automatic live API tests or trading.

## اعتبارسنجی قطعی آخرین تغییرات
- M-03.7.1/2: هم‌زمانی و مهلت کلی پیش‌فرض 12s با آزمون‌های کند/سریع، همه‌ناموفق و چندمنبعی. لغو فیزیکی Thread یا پایان قطعی DNS ادعا نشده؛ فقط بازگشت محدود تابع و ثبت Timeout.
- M-03.7.3: tools/identity.py + --identity-file و نمونه SOL/USDT در docs/identity-sol-example.json. کد نگاشت را به نماد ارسالی adapter تطبیق می‌دهد؛ منبعِ بدون نگاشت حذف با دلیل؛ منشأ شواهد وب‌صفحه بررسی شده اما متادیتای API زنده یا هویت همه توکن‌ها تأیید نیست.
- M-03.7.4: رجیستری KuCoin, Binance, Coinbase, OKX؛ آداپتور Spot فقط‌خواندنی OKX مطابق مستندات رسمی و بدون تست زنده توسط عامل؛ آزمون چند ارز و تایم‌فریم با fixture.
- M-03.7.5: تمامی 49 آزمون در محیط محلی Python 3.13.5 / pytest 9.0.2 موفق؛ 8 فایل کد/آزمون/نمونه با SHA مخزن تطبیق داده شده؛ آخرین نتیجه 49 passed in 0.28s. آزمایش واقعی آفلاین بود. پذیرش آمادگی عملیاتی یا سودآوری نیست.
- عدم تغییر AAF v0.2 @ 04e86fcba71291d4d1d14edb77787f9f9b35404c؛ شناسه‌های D/T/M پیشین محفوظ و استقرار/هزینه/معامله واقعی تأیید نشده‌اند.

## T-06 — Windows pytest correction (2026-12-20)
مالک نسخه c87f1beb5a6f0b03a4c32fcd9dad1db23b11559c را تأیید و 48 passed / 1 failed گزارش کرد: test_okx_unsupported_count_explicit به دلیل timestamp منفی (-712800) در Windows هنگام datetime.fromtimestamp با OSError Errno 22 شکست خورد. گزارش 49 passed قبلی صرفاً مربوط به محیط آزمون قبلی است و پذیرش Windows را ثابت نمی‌کرد؛ دروازه cross-platform دوباره باز شد. آزمون در tests/test_market_data.py با clock=lambda:1700000000 اصلاح شد؛ شروع پنجره 1698919200 و معتبر است. کاربرد آزمون همان بررسی حذف صرافی OKX در count=300 است. کد کاربردی دست‌نخورده، آزمون آنلاین انجام نشده. مرحله بعد برای مالک: git pull origin main سپس python -m pytest -q. تا خروجی Windows جدید، نتیجه 49/49 در Windows تأییدشده نیست؛ در صورت شکست جدید، علت بررسی و رفع شود و پس از موفقیت آزمون آفلاین، دروازه هویت/شواهد زنده طبق سیاست AAF دنبال شود.

## T-06 — نتیجه بازآزمایی Windows
مالک پس از اصلاح fixture خروجی `python -m pytest -q`: `49 passed in 0.37s` را ارسال کرد. ایراد Windows مربوط به timestamp منفی تست OKX رفع و پذیرش آفلاین M-03.7 در دامنه آزمون‌های فعلی احیا شد. این نتیجه گزارش‌شده توسط مالک است، نه اجرای مستقل عامل در محیط ویندوز. مرحله بعد: آزمون زنده فقط‌خواندنی توسط مالک (`python -m tools.market_data SOL --interval 1h --count 2 --deadline 12`) و بررسی نام/وضعیت منابع، کد خروج و زمان اجرا؛ تأیید هویت بازار و منبع براساس شواهد رسمی. M-03 تا این دروازه باز و M-04 شروع نشده است.

## T-07 — شواهد زنده فقط‌خواندنی مالک
- دستور مالک: python -m tools.market_data SOL --interval 1h --count 2 --deadline 12 ؛ کد خروج 0؛ as_of 2026-12-20T14:16:14Z. دو کندل بسته 12–13 و 13–14 UTC. 4 منبع منتخب/تلاش‌شده: kucoin, binance, coinbase, okx. دو منبع موفق و استفاده‌شده در *مقایسه*: kucoin و binance؛ دو منبع ناموفق: coinbase با OVERALL_DEADLINE_EXCEEDED، okx با HTTP_403. هیچ منبع حذف‌شده. حالت MULTI_SOURCE؛ analysis_used_sources=null، هنوز عامل تحلیل بازار اجرا نشده.
- closeهای دو بازه: [60.04, 60.04] و [61.32, 61.29] USDT؛ اختلاف‌ها 0 و 0.03 USDT (حدود 0.048947626%)؛ OHLC و تعداد و هم‌ترازی داخلی تأیید شد. این نتیجه گزارش‌شده مالک است، نه استعلام مستقیم عامل یا تطبیق مستقل قیمت با منبع سوم. مدت واقعی اجرای دستور با کرنومتر گزارش نشده؛ دروازه deadline آفلاین آزموده، نتیجه Coinbase نشانه وقوع deadline است ولی زمان دیواری <=12s را مستقلاً ثابت نمی‌کند.
- بررسی اسناد عمومی: اعلام رسمی KuCoin برای SOL/USDT، صفحه Spot Binance SOL/USDT، و شناسه Solana (solana) / Tether (tether) در CoinGecko با نگاشت نمونه docs/identity-sol-example.json سازگار است. اما خود خروجی CLI صرفاً SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION دارد و canonical_asset_id=null است. صحت مکانیزم strict روی API واقعی/تمام دارایی‌ها هنوز ثابت نیست؛ نمایش هویت تأییدشده برای این خروجی ممنوع است.
- M-03.7: بخش فنی و رگرسیون آفلاین پذیرفته؛ دروازه نمونه زنده چندمنبعی برای KuCoin و Binance با شواهد مالک موفق؛ شکست Coinbase/OKX مانع نیست و هیچ دورزنی نباید انجام شود. M-03 کلی هنوز باز به‌علت هویت تأییدنشده در مسیر عملیاتی و پوشش محدود. بر اساس D-08، مهارت‌های M-04 را می‌توان فقط در بخش مستقل از هویت واقعی و با ورودی مصنوعی طراحی کرد؛ هر تحلیل قابل اقدام باید دروازه هویت/شواهد را رعایت کند. M-05/M-06 هنوز آغاز نشده‌اند.
- اقدام بعدی: تکمیل قابلیت تأیید متادیتای رسمی venue و گیت هویت به‌صورت آفلاین با fixtures و تست‌های متناظر، سپس ادامه M-04 مهارت‌های تطبیقی؛ در صورت ضرورت آزمون آنلاین صرفاً مالک. شناسه‌های قبلی بدون تغییر. هیچ هزینه، معامله یا راه‌اندازی عملیاتی.

## T-08 — توسعه اعتبارسنجی هویت و مهارت‌های M-04 (آخرین وضعیت)
- M-03: tools/identity.py متادیتای رسمی Spot با نمونه ورودی آفلاین چهار صرافی را از نظر URL/ساختار، نماد، base/quote، وضعیت فعال و تازگی UTC بررسی می‌کند. tools/market_data.py قابلیت اختیاری --metadata-file و --require-metadata را به انتخاب منبع اضافه کرده؛ منابع فاقد مدرک، ناسازگار، قدیمی یا بدون امکان تأیید، به‌صراحت حذف می‌شوند. metadata_matched_sources و identity_status اعلام می‌شوند؛ حتی METADATA_MATCHED_PROVENANCE_UNVERIFIED اثبات اصالت JSON، هویت پروژه/قرارداد یا اجازه سیگنال نیست. بدون هیچ تطبیق: METADATA_MISSING_OR_REJECTED و NO_DATA. رفتار قدیمی بدون فایل هویت فقط exploratory است.
- ابزار خواندنیِ اختیاری برای اجرا فقط توسط مالک: tools/instrument_metadata.py. فایل docs/identity-sol-example.json اکنون base/quote صریح دارد. راهنمای مرحله‌به‌مرحله و URL مستندات رسمی: docs/identity-metadata.md. دورزدن 403 یا درخواست کلید وجود ندارد.
- M-04: skills/INDEX.md و دو مهارت analysis-planning (انتخاب تطبیقی افق و هشت حوزه و کنترل هویت/منابع) و domain-evidence (ارزیابی حوزه‌های منتخب با منشأ داده و تناقض‌ها) به مخزن اضافه شده‌اند. docs/m04-scenarios.md پنج سناریوی پذیرش رفتاری را تعریف می‌کند. مهارت‌ها دستورالعمل‌اند، نه Agentهای مستقل یا موتور صدور سیگنال. ارزیابی واقعی رفتار مدل روی سناریوها هنوز انجام نشده است.
- آزمون: 75 passed in 0.29s در Python 3.13.5/pytest 9.0.2 به‌صورت مستقیم و آفلاین با fixtures؛ 12 فایل کد/آزمون/مهارت/نمونه با Git blobهای ثبت‌شده بررسی و تطبیق داده شدند. آزمون Windows نسخه تازه هنوز گزارش نشده. نتیجه 49 passed Windows متعلق به T-06 قبل از این تغییرات است. T-07 قبلی صرفاً شواهد مالک برای دو منبع موفق، Coinbase timeout و OKX 403 باقی می‌ماند.
- وضعیت: M-03 PARTIAL (اعتبارسنجی ساختاری ابزار پیاده‌سازی/آزموده؛ صحت منشأ داده و هویت رسمیِ زنده هنوز پذیرفته نشده)، M-04 PARTIAL (اسناد مهارت و آزمون ساختاری انجام؛ پذیرش رفتاری مستقل باز)، M-05/M-06/M-07 NOT STARTED. هیچ معامله، سیگنال واقعی، کلید، اشتراک جدید، تست آنلاین توسط عامل یا تغییر نسخه AAF اتفاق نیفتاده است.
- ادامه: مالک روی Windows، داخل پوشه مخزن: git pull origin main ؛ python -m pytest -q ؛ فقط پس از موفقیت، در صورت ضرورت python -m tools.instrument_metadata --identity-file docs/identity-sol-example.json --output instrument-metadata.json و سپس python -m tools.market_data SOL --interval 1h --count 2 --deadline 12 --identity-file docs/identity-sol-example.json --metadata-file instrument-metadata.json --require-metadata . گزارش خلاصه outcomes، کد خروج و منابع حذف/تطبیق‌شده کافی است. فایل snapshot عمومی را بدون ضرورت در GitHub ثبت نکن. سپس ارزیابی شواهد و سناریوهای M-04؛ بدون درخواست تکراری نتایج قبلی.

## T-09 — Windows confirmation and next action
مالک در ترمینال Windows پس از تغییرات T-08 اجرای `python -m pytest -q` را گزارش کرد: `75 passed in 0.67s`. این شواهد مستقیم مالک است، نه اجرای عامل؛ هش HEAD محلی در این پیام مستقل ارائه نشده. پذیرش رگرسیون آفلاین Windows برای ابزارهای جدید M-03 و قراردادهای ساختاری M-04 ثبت شد. هویت پروژه/قرارداد، اصالت و دسترسی متادیتا از منابع زنده و ارزیابی رفتار واقعی مهارت‌ها هنوز تأیید نشده است. گام بعدی فقط توسط مالک (خواندنی، بدون کلید و معامله): `python -m tools.instrument_metadata --identity-file docs/identity-sol-example.json --output instrument-metadata.json`. خروجی ترمینال شامل outcomes و کد خروج کافی است؛ فایل instrument-metadata.json را در GitHub ثبت نکند. بعد از دریافت نتیجه، وضعیت strict identity و M-04 ارزیابی شود.
