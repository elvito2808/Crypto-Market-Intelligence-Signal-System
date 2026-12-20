# وضعیت پروژه CMISS
تاریخ: 2026-12-20
- چارچوب: elvito2808/Adaptive-Agent-Framework v0.2 @ 04e86fcba71291d4d1d14edb77787f9f9b35404c
- مبنای مخزن: 5eb91f5f761c0a03893b710257914f3acc1faa7b (README.md)
- T-01: طراحی سیستم تحلیل مستند بازار و سیگنال مشروط، مطابق Purpose and request.md مالک.
- حوزه‌های اولیه: تکنیکال، فاندامنتال و توکنومیکس، آنچین، مشتقات، نقدینگی و ریزساختار، اخبار و احساسات، اقتصاد کلان، رژیم بازار و همبستگی. فهرست باز و اهمیت تطبیقی برحسب دارایی و افق زمانی.
- الگوی پیشنهادی: Primary Agent واحد، مهارت‌های تخصصی حسب نیاز، ابزارهای قطعی برای داده و محاسبات و بک‌تست، ترکیب و اعتبارسنجی شواهد، متخصص مستقل فقط در صورت ضرورت و قابلیت واقعی. خروجی گزارش یا سیگنال مشروط؛ اجرای معامله در محدوده فعلی نیست.
- B-01 / Q-01: مالک رفع مانع دسترسی را اعلام کرد؛ خواندن مخزن و مجوز push مستقیماً مشاهده شد.
- M-01: ثبت مبانی و تثبیت نیازمندی‌ها؛ ثبت فایل‌ها باید با بازخوانی تأیید شود. محدوده عملیاتی اولیه طبق D-01 تعیین شد؛ جزئیات ورودی و معیار پذیرش در حال تعیین است.
- نقشه راه پیشنهادی: M-02 طراحی و مقایسه فناوری؛ M-03 موتور داده؛ M-04 مهارت‌ها؛ M-05 ترکیب و سیگنال؛ M-06 اعتبارسنجی آفلاین؛ M-07 آزمون کاربرد واقعی بدون معامله خودکار (شواهد آنلاین طبق سیاست مالک).
- فناوری طبق D-05 تأیید شده؛ هزینه جدید، استقرار عملیاتی و معاملات واقعی تأیید نشده‌اند.
- اقدام بعدی: آزمون زنده محدود توسط مالک مطابق docs/live-check.md و بررسی شواهد.
- محدودیت: آزمون آفلاین نمونه انجام شده؛ دسترسی زنده و واگذاری مستقل آزموده نشده‌اند.

## D-01 — پاسخ‌های مالک به Q-02 تا Q-05
- Q-02: C، با توضیح صریح مالک: ابتدا فقط تحلیل به درخواست مالک؛ خودکارسازی پس از موفقیت فاز اول و تصمیم بعدی. خودکارسازی فعلاً خارج از محدوده اجرا.
- Q-03: A، Spot.
- Q-04: D، افق زمانی تطبیقی.
- Q-05: C، گزارش تحلیلی همراه با سیگنال مشروط و مستند.
- هیچ فناوری یا هزینه یا اجرای آنلاین جدید تأیید نشده است.

## D-02 — پاسخ مالک به Q-06 و Q-07
- Q-06: A؛ دارایی توسط مالک مشخص می‌شود؛ کشف فرصت از میان دارایی‌ها در فاز اول خارج از محدوده است.
- Q-07: C؛ تحلیل چندمنبعی و چندصرافی، بدون محدودیت به یک صرافی.
- مالک فقط در KuCoin حساب دارد. پیشنهاد طراحی: تفکیک منابع تحلیل از بازار مرجع سیگنال قابل استفاده برای مالک؛ بررسی شرایط Spot در KuCoin. منابع مشخص هنوز انتخاب نشده‌اند.
- دسترسی حساب خصوصی، کلید API و اجرای سفارش درخواست یا تأیید نشده است.

## D-03 — پاسخ مالک به Q-08 و Q-09
- Q-08: A؛ مالک نام ارز را به مدل هوش مصنوعی می‌دهد و مدل مطابق الگوی پروژه عمل می‌کند. رابط گرافیکی مستقل در فاز اول لازم نیست.
- Q-09: A؛ اولویت منابع رایگان، بررسی موردی منابع پولی در صورت ضرورت؛ هر هزینه جدید نیازمند تأیید است.
- پیشنهاد معماری: چارچوب تخصصی عامل‌محور، مستقل از مدل تا حد امکان، با مهارت‌ها و ابزارهای قطعی؛ عدم صدور سیگنال در صورت شواهد ناکافی.
- نیازمندی‌های پایه فاز اول مشخص شده‌اند؛ معیارهای پذیرش و قرارداد خروجی در طراحی بعدی تکمیل شوند. انتخاب فناوری همچنان نیازمند AUTH-01 است.

## D-04 / M-02
مالک معیارهای موفقیت پیشنهادی را پذیرفت و M-02 را درخواست کرد. M-01 نیازمندی پایه تکمیل. طراحی منطقی و قراردادهای پیشنهادی در docs/architecture.md (commit 8440c0f07f0250c7aa7835347bdafe76efbe5e92) ثبت و بازخوانی شد. M-02 در انتظار تأیید فناوری AUTH-01؛ پیشنهاد Python 3 + JSON + pytest + CLI محلی و Markdown، بدون سرور/DB اولیه. هیچ پیاده‌سازی یا آزمون اجرا نشده. گام بعد پس از تأیید: نمونه کوچک داده Spot و آزمون آفلاین؛ شواهد زنده طبق سیاست AAF.

## D-05 / M-03.1
مالک صریحاً Python 3 + Markdown Skills + JSON + CLI + pytest را تأیید کرد (AUTH-01). M-02 تکمیل؛ M-03 آغاز شد. نمونه BTC-USDT Spot KuCoin، کندل 1hour، API عمومی Classic https://api.kucoin.com/api/v1/market/candles مطابق https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-klines . سقف 1500، وزن 3، بدون احراز هویت؛ بازه بدون معامله ممکن است فاقد کندل باشد. نمونه محلی در محیط موقت با Python 3.13.5 و pytest 9.0.2 آزموده شد: 14 آزمون آفلاین موفق. کد هنوز در مخزن ثبت نشده؛ آزمون زنده انجام نشده و دروازه امکان‌سنجی باز است.

## M-03.4 — انتشار نمونه و آماده‌سازی آزمون مالک
نمونه قبلی از محیط موقت بازیابی و مجدداً آزموده شد: 14 passed in 0.04s. tools/kucoin.py، tests/test_kucoin.py، requirements-dev.txt و docs/live-check.md ثبت و بازخوانی تأیید شدند (آخرین commit فایل‌ها ff9b11d3254e0a877bdbbaa9d7ba60b58ae2b541). آزمون زنده هنوز انجام نشده؛ مالک دستور python -m tools.kucoin --count 2 را اجرا و JSON و کد خروج و مقایسه کندل بسته را ارائه کند. نمونه محدود به BTC-USDT و 1hour، قرارداد دسته‌ای اولیه و ساعت محلی است. هیچ کلید خصوصی یا معامله لازم نیست. M-03 باز است.

## T-02 — شواهد آزمون زنده مالک
2026-12-20T12:43:13Z، Windows/Python 3.10.11، python -m tools.kucoin --count 2؛ مالک JSON با status OK، بدون quality_flags و missing_intervals ارائه کرد. BTC-USDT Spot، دو کندل بسته 10–11 و 11–12 UTC. OHLC اول 46353.8/46423.3/46187.4/46356.5، دوم 46356.5/46559.1/46345.4/46509.3؛ حجم BTC 146.94400468 و 80.1544469؛ turnover USDT 6805166.591350591 و 3725488.904491055. سازگاری داخلی، زمان، تعداد و واحدهای اعلام‌شده بررسی شد؛ 7/8 معیار بر اساس شواهد مالک. تطبیق مستقل OHLC با نمودار مرجع و کد خروج صریح هنوز دریافت نشده؛ آزمون pytest روی Python 3.10.11 نیز گزارش نشده. دروازه نهایی باز؛ اقدام بعدی مقایسه کندل 11:00 UTC با نمودار KuCoin. هیچ آزمون آنلاین توسط عامل انجام نشده.

## T-03 — تطبیق نمودار مالک
تصویر نمودار KuCoin BTC/USDT 1h ارائه شد. OHLC انتخاب‌شده 46356.5/46559.1/46345.4/46509.3 دقیقاً با کندل دوم T-02 مطابق است؛ اختلاف هر چهار مقدار صفر. زمان دقیق کندل در تصویر قابل مشاهده نیست؛ تطبیق عددی تأیید، تطبیق مستقل timestamp همچنان محدود. تصویر کامل مرورگر به مخزن منتقل نشد. کد خروج و pytest روی Python 3.10.11 همچنان گزارش نشده. نمونه دریافت زنده و نگاشت OHLC موفق بر اساس شواهد مالک؛ پذیرش کامل بدون قید ادعا نمی‌شود. M-03 باز؛ توسعه چندمنبعی و پارامترهای متغیر گام بعد، با حفظ موارد اعتبارسنجی باز.

## D-06 — Source independence and graceful degradation
Owner explicitly requires no fixed exchange set and no single exchange as a mandatory dependency. Select eligible registered providers dynamically by asset identity, market, interval, access, quality and cost. Extensible registry and provider capability metadata; isolate failures with bounded timeouts and explicit per-source outcomes; continue with valid remaining evidence, no invented fallback or silent omission. Record attempted/succeeded/failed/skipped sources, reasons, provenance and coverage. Compare only aligned closed candles with matching base/quote/interval; venue differences are not automatically errors; never sum or average indiscriminately. No fixed minimum exchange count: assess evidence sufficiency per domain and horizon; single-source evidence explicitly labeled, zero valid sources blocks that data-dependent conclusion, insufficient evidence yields NO_SIGNAL. KuCoin is optional for general analysis; if unavailable, do not claim KuCoin-specific actionable execution conditions. No bypass of access restrictions. Alternative documented providers may be selected without requiring Kraken. M-03.5 implementation remains pending; this is a design requirement, not tested behavior.

## D-07 — Mandatory multi-exchange collection and reporting
Owner requires attempting every eligible selected exchange, not stopping at the first successful response. Selection must not artificially restrict coverage to one exchange; consider all registered eligible exchanges, document exclusions. Use all valid relevant responses, with bounded per-source timeouts and explicit outcomes. Single-exchange analysis is exceptional and permitted only after all other eligible exchanges have been attempted without usable responses; label reduced coverage, never imply multi-source corroboration. Zero valid sources blocks dependent conclusions; evidence sufficiency still governs NO_SIGNAL. Every report must state counts and names of selected/attempted, successful, actually used, failed and excluded exchanges with reasons; distinguish successful retrieval from use in analysis. Acceptance tests: first succeeds but remaining providers still called; partial failure uses all valid responses; single-source only after remaining attempts; all fail; report counts and identities accurate. This supplements D-06. Implementation and tests pending M-03.5.

## M-03.5 — implementation published
Added tools/market_data.py, tests/test_market_data.py, docs/multi-source.md. KuCoin/Binance/Coinbase adapters, extensible registry, all eligible attempts, per-source failure isolation, variable symbol/pair/interval, aligned complete-window comparison and coverage counts. Existing KuCoin CLI unchanged. Official docs reviewed; new adapters not live verified. Tests authored, not executed in this turn; acceptance remains open. Symbol identity requires agent confirmation; full analysis report not yet implemented. Owner check: python -m pytest -q then python -m tools.market_data SOL --interval 1h --count 2. No online test by assistant.

## T-04 — Owner acceptance evidence M-03.5
Owner reported pytest 9.0.2 in .venv: 24 passed in 0.15s. Live SOL-USDT 1h count 2 at 2026-12-20T13:27:21Z: all 3 registered venues attempted; KuCoin and Binance OK, Coinbase HTTP_403, mode MULTI_SOURCE. Both valid sources retained; two aligned closed candles each, close differences 0.01 USDT (0.0166972783%) and zero. Internal OHLC and comparison arithmetic consistent. D-06/D-07 collector behavior demonstrated by owner evidence; no assistant online test. M-03.5 initial collector acceptance passed for tested scenarios, not full report/identity validation. Remaining: Coinbase access cause unknown, no bypass; total wall time ~28s despite socket timeout 10s (not hard deadline); independent venue identity/reference check, broader intervals/assets, explicit exit code and venv Python version not supplied. analysis_used_sources null correctly indicates no agent analysis yet. Next M-03 computational tools, with remaining limitations tracked. No claim of production readiness.

## D-08 / M-03.6
Coinbase 403 not mandatory to resolve; add alternatives. Before final M-03 acceptance: concurrent collection and hard overall deadline, broader asset/interval tests; before M-04 resolve asset identity; M-05 actual analysis source reporting; M-06 independent venue reference validation. M-03.6 added tools/indicators.py and tests/test_indicators.py: Decimal per-source SMA20 EMA20 RSI14 MACD12/26/9 ATR14 Bollinger20/2, price/volume changes, rolling 20-return population volatility, aligned cross-venue return Pearson correlation. SMA-seeded EMA/Wilder, first TR high-low, flat RSI 50; insufficient data null. Symbol identity still provisional, no signal. Reference tests authored, not executed; acceptance pending. Owner commands: python -m pytest -q; python -m tools.market_data SOL --interval 1h --count 100 > market-data.json; python -m tools.indicators market-data.json. Use UTF-8 output (PowerShell 5 redirection may produce UTF-16; use Out-File -Encoding utf8). No live assistant test. Independent reference comparison remains required in M-03.6.

## T-05 — M-03.6 acceptance evidence
Owner reported 27 pytest tests passed in 0.13s. Uploaded SOL-USDT 1h snapshot 2026-12-20T13:37:06Z: 100 candles each KuCoin and Binance, Coinbase ERROR. Independent NumPy recomputation in assistant runtime matched 13 latest metrics per venue and Pearson correlation over 99 returns (0.998407720922), max absolute error <4e-14. This is separate numerical implementation, not independent human review or all-series validation. M-03.6 initial numerical acceptance passed; M-03 remains open for D-08 gates (concurrency/deadline, identity, broader coverage). No raw uploads committed.

## M-03.7 — implementation progress (2026-12-20)
- Baseline resumed from e03642968311ca1dc96aec109f7804a8e03062e2; AAF v0.2 pinned unchanged. Existing D-01–D-08, T-01–T-05 and previously reported acceptance evidence preserved.
- M-03.7.1/2 IMPLEMENTED (not yet fully accepted): tools/market_data.py attempts all eligible venues concurrently using daemon threads; monotonic overall return deadline (default 12s, optional CLI --deadline), explicit ERROR / OVERALL_DEADLINE_EXCEEDED for unfinished sources, retains responses completed before deadline. Per-request bounded workers, not actual cancellation of blocking system calls. Existing market-data schema 0.2 and indicators consumer core contract retained; overall_deadline_seconds is additive. Late responses not counted.
- M-03.7.3 PARTIAL: tools/identity.py implements structural canonical asset/quote identifiers and per-venue instrument binding/evidence-locator validation. Optional collect(identity=...) excludes unbound or mismatched venues; no assertion of independently verified identity. Default symbol-only collection is still exploratory, and cannot support an actionable signal. Official venue listings / contract identity evidence and AI-side identity confirmation remain pending; do not mark identity gate accepted.
- M-03.7.4 PARTIAL: tests/test_market_data.py adds mocked barrier concurrent-source, slow deadline/all slow, four asset/interval combinations, invalid deadline, and identity mapping/exclusion cases. No assistant live market calls. No new alternative live provider validated; Coinbase 403 previously observed by owner remains a nonmandatory limitation.
- M-03.7.5 PENDING: complete repository pytest regression / precision and source-matching review / broader validated venue cases. A separate local *isolated logic reproduction* of thread/queue/deadline scheduling passed 2 checks (3-party barrier and slow/fast completion in about 0.082s); this does NOT constitute running committed Python module or the repository pytest suite. Source code/readback checked through GitHub (market_data blob 5f0e232ab99051854530699e1c7066af1e10a555; identity blob b71eb8617e44c5e0bc19388d9bb2970ceac0b5f6; test blob 60e708358cc7822a71811c1100ed91b0b7bfe049). New pytest tests are AUTHORED, NOT EXECUTED in project runtime.
- Next eligible actions: run actual offline pytest in authorized Python checkout, fix failures, obtain per-venue authoritative identity mappings for selected test asset, then perform M-03.7.5 final gate and close M-03 only if evidenced; otherwise mark remaining gap, M-04 blocked. Owner-assisted offline command: python -m pytest -q; provide Python version, count/failures and exit code. No assistant online tests, secrets, payments or trading.
