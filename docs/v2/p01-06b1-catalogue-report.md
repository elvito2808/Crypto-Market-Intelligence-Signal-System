# V2-P01-06B1 — کاتالوگ ۲۵ جایگزین و سه پکیج پژوهشی
2026-12-31. Base 3cdc6d4755c2afd1ae906714abfbd33d39ac08db. [طرح پیش‌ثبت](p01-06b1-candidate-plan.md) 6dc62d3889887906fcea5fd2ebef816fc7b80183؛ [کد](../../tools/compare_p0106b1_catalogue.py) cf3c8a4603bf62fb226932eb6fe93b45ea87d6ef (blob a3317bc7dfb22ba386e1cf0b66d9c3190f2ff5b9)؛ [نتایج تجمیعی](p01-06b1-results.json) 14a6f5bc5bd3bc915eb0daf08350e5382b7e6e64 (SHA256 429096b1e0168a1b7144d5cd296c4fecfecc11e91c2b5a9880dfa399bbd6a6a3).

## شواهد اجرا
Agent 0 هفت blob وابستگی محلی را با GitHub تطبیق داد؛ از آرشیو P02 و manifest پذیرفته‌شده، ۵۷ فایل canonical تأییدشده و فقط prefix بخش Development، ۲۱۹ روز/۱۹ نماد/۱۰۴۸۷ cutoff استفاده شد؛ P04 manifest، ۱۹ فایل تصمیم و گزارش Development تأیید شد. دو اجرای آفلاین تحت P00 seccomp exit 0 با خروجی byte-identical SHA256 364c79f00fba812c74b1191c622e5bce9daf91b4cc93cff68e098761ef257d58. آزمون مصنوعی prefix invariance، pivot تأییدشده، UTC day، WR/ATR و ADX/RSI تخت؛ آزمون جداگانهٔ یک نماد/۵ موقعیت؛ assert سقف موقعیت و نقدینگی در بازپخش. ۵ incumbent B با ۱۰ معیار ذخیره‌شده دقیقاً تطابق دارند. ۲۵ روش ×۳ هزینه و ۳ پکیج ×۳ هزینه، بدون unresolved و بدون missing marks. ۲۵/۲۵ در هزینه پایه منفی؛ ۷۳/۷۵ سناریوی نامزد منفی. D4 در 2x فقط ۲ معامله +16.95 و D5 فقط ۱۴ معامله +0.94؛ افزایش هزینه فراوانی معامله را تغییر داده، نه اثبات edge. هر ۹ سناریوی پکیج منفی. هیچ نامزد/پکیج شرایط مثبت بودن را ندارد. آزمون‌های کامل pytest و پیاده‌سازی مستقل تمام قواعد هنوز انجام نشده، نتیجه اکتشافی است.

فرمان: `PYTHONPATH="$PWD" python /path/to/offline.py tools/compare_p0106b1_catalogue.py /path/to/cmiss-p02-public /path/to/P02-archive.tar.xz /path/to/extracted-P04 /path/to/new-result.json`. خروجی کامل محلی؛ فقط aggregate بدون داده خام یا per-asset در Git.

## رتبه‌بندی واقعی در هر خانواده
ترتیب mean daily net، نه تبلیغ سودآوری. سرمایه مستقل 10000 USDT، هزینه فرضی هر طرف 0.1% fee+0.1% friction. جدول هزینه پایه، PnL USDT، افت سرمایه درصد. قواعد دقیق و پارامترها در پیش‌ثبت. نقاط قوت/ضعف مکانیسمی هستند؛ نه ادعای کارایی اثبات‌شده در بازار جدید.

|کد|روش و منطق|مزیت|ضعف|معامله|خالص|DD%|
|---|---|---|---|---:|---:|---:|
|A1|Donchian55 + RVOL1.2؛ شکست سقف قبلی بلندتر|نویز کمتر، مشارکت حجم|ورود دیر، شکست جعلی|567|-916.02|11.16|
|A4|ROC12 + RVOL؛ عبور شتاب از 1%|واکنش به شتاب واقعی|حساس به جهش پایانی|588|-1337.82|13.84|
|A3|Keltner20/ATR10×2؛ شکست کانال نوسان|سازگار با نوسان|تعقیب قیمت و whipsaw|755|-1434.07|14.91|
|A2|شکست سقف pivot 4/4 تأییدشده|سطح ساختاری|تاخیر تأیید/سطح قدیمی|925|-1795.05|18.37|
|A5|شکست OBV20 + قیمت بالای EMA20|ترکیب قیمت و حجم|حجم صرافی محدود و سیگنال پرتعداد|1185|-2748.07|28.15|
|B1|Williams %R50 خروج از زیر -80 در روند|پولبک عمیق‌تر و نویز کمتر|در روند تند فرصت‌ها از دست می‌روند|432|-859.15|9.55|
|B3|MACD12/26/9 عبور هیستوگرام از صفر بعد از پولبک|تأیید مومنتوم|تاخیر و چرخش کاذب|800|-1501.48|15.38|
|B5|CCI20 عبور -100|شناسایی بازگشت از انحراف|در بازار ناپایدار سیگنال مکرر|862|-1964.95|20.62|
|B2|بازپس‌گیری EMA20 بعد از لمس|ساده و سریع|نویز اطراف میانگین|1135|-2816.52|28.81|
|B4|Stochastic14/3 تقاطع K/D از منطقه پایین|تشخیص چرخش کوتاه|اشباع ماندگار، پرتعداد|1414|-3228.94|33.00|
|C2|RSI14 عبور از 30 در بازار غیرنزولی با ADX1h پایین|صبر برای خروج از اشباع فروش|بازگشت ناکامل یا سقوط مجدد|216|-268.38|3.14|
|C4|MFI14 عبور از 20|ترکیب قیمت و جریان حجمی|حساس به کیفیت حجم|332|-710.31|7.13|
|C5|سه افت و کندل شکست سقف قبلی|تأیید پرایس اکشن و حرکت قبلی|الگوی کم‌اطلاعات/بازگشت کوتاه|319|-852.32|8.86|
|C1|بازگشت داخل باند پایین BB20/2|انطباق با پراکندگی قیمت|روند نزولی می‌تواند باند را دنبال کند|709|-1339.88|14.16|
|C3|Z-score48 بازگشت از -1.5|اندازه‌گیری انحراف استاندارد|تغییر میانگین/دنباله سنگین|655|-1470.55|15.18|
|D4|ATR compression و شکست سقف20|انتخاب فشردگی شدید|۳۰ معامله؛ کمبود نمونه|30|-90.97|1.15|
|D5|فشردگی SD بازده20 نسبت به 48 و شکست20|نوسان بازده مستقل از سطح قیمت|کمیابی و شکست جعلی|252|-510.97|5.82|
|D3|شکست مادر کندل inside bar|ساختار روشن، سریع|شکست کاذب در بازار بی‌جهت|587|-1156.31|12.01|
|D1|TTM-inspired؛ خروج BB از KC و مومنتوم مثبت|انقباض+جهت|تأخیر و انقباض بی‌نتیجه|729|-1960.50|19.86|
|D2|NR7؛ شکست سقف کندل باریک‌ترین 7|تشخیص سریع انقباض|دامنه کوچک/whipsaw|942|-2077.46|21.21|
|E2|بازآزمایی کف fractal4/4 و برگشت|سطح حمایت عینی|سطح قدیمی/شکست واقعی|416|-698.38|7.05|
|E5|بازپس‌گیری S1 روز قبل|سطح عینی از OHLC روز بسته|مرز UTC قراردادی و شکست|522|-870.60|9.01|
|E4|جاروکردن کف روز گذشته و بازگشت|سطح مشخص و بدون آینده|حمایت تضمین نیست|589|-1179.75|11.80|
|E1|Sweep کف20 و بسته‌شدن نیمه بالای کندل|تأیید پس‌گیری حمایت|در سقوط شدید trap|784|-1353.31|14.16|
|E3|بازگشت از یک‌چهارم پایین کانال48|ورود پیش از مرکز محدوده|لغزش حمایت و تغییر دامنه|892|-1379.89|13.87|

D4 از نظر daily mean بالاتر است اما زیر کف 100 و برای بسته‌ها کنار گذاشته شد. S01B -952.09/583، S02B -944.50/366، S03B -93.97/23، S04B -786.62/331، S05B -289.52/240. A1 و B1 و D5 نسبت به incumbent خانواده خود زیان کمتری دارند؛ C2 نمونه کافی اما زیان کل بیشتر از S03B (نمونه ناکافی)؛ E2 ضعیف‌تر از S05B. C2 بهترین نامزد جدید دارای نمونه کافی بر اساس mean daily net؛ -1.243 USDT/trade, PF .608, DD3.14%, منفی. نگهداشت S05B به عنوان کنترل مهم؛ هیچ تعویض تولیدی.

## سه پکیج مستقل پژوهشی (انتخاب الگوریتم از پیش ثبت، ارزیابی همان Development دیده‌شده)
P1 همهٔ رژیم‌ها: A1 شکست، B1 پولبک، C2 بازگشت، D5 انبساط، E2 حمایت.
P2 روند و انبساط: A1,D5,B1,E5؛ E5 در محدوده نقش مکمل دارد؛ همپوشانی A1/D5 باقی است.
P3 بازگشت/پولبک: C2,E2,B1,D3؛ D3 در انبساط نقش مکمل دارد؛ B1 فقط روند مثبت. همبستگی C2/D3=-.068 و بیشترین Jaccard 1.77%، اما ضریب سود و کل زیان هنوز نامناسب.

|پکیج|معاملات|خالص 1x|PF|DD%|خالص 1.5x|خالص 2x|max abs corr|max Jaccard|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|P3|1463|-2825.99|.568|28.91|-1952.12|-1200.31|.310|.0177|
|P1|1629|-3054.51|.588|31.10|-2333.39|-1395.44|.310|.0772|
|P2|1583|-3071.75|.591|31.30|-2308.75|-1261.90|.286|.0772|

همبستگی daily مستقل در یک تاریخچه، Jaccard سیگنال‌های هم‌نماد/هم‌زمان، نه اثبات هج یا استقلال. سه پکیج سرمایه 10k مشترک/5 موقعیت/یک نماد، نه جمع ساده درآمد پنج استراتژی. همه رژیم‌های گزارش‌شده در هر بسته زیان‌ده‌اند. P3 کمترین زیان و DD (بالاتر از 15%) دارد. وقتی اجزا edge خالص ندارند، ترکیب کم‌همبسته لزوماً زیان را جبران نمی‌کند. هیچ پکیج قابل پذیرش نیست.

## منابع و محدودیت
[Deprez & Frömmel 2024](https://doi.org/10.1016/j.iref.2024.05.003)، [Svogun & Bazán-Palomino 2022](https://doi.org/10.1016/j.intfin.2022.101601)، [Price Channels](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/price-channels)، [Keltner Channels](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/keltner-channels)، [technical indicator catalog](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators)، [Williams R](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/williams-r)، [MFI](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/money-flow-index-mfi)، [TTM Squeeze](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/ttm-squeeze)، [NR7](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/narrow-range-day-nr7)، [Pivot Points](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/pivot-points)، [Wyckoff](https://chartschool.stockcharts.com/table-of-contents/market-analysis/market-analysis-articles/the-wyckoff-method-a-tutorial). Retrieved search excerpts 2026-12-31, methods not identical to CMISS. WR50 external winner was daily BTC study as in P01-06A, other settings here fixed hypotheses. No actual spread/liquidity/fill measures, no fresh validation, no independent optimality or causal evidence. Shared common geometry simplifies comparison but may be ill-suited to certain exits, especially mean reversion; future work test separately with preregistered inner chronological Development folds, parameter stability/cost, then untouched test if gated. Next P01-06B2: freeze narrower mechanism shortlist (A1/B1, C2, D5, incumbent S05B/E2 comparator); only as research leads, no rule promotion. Do not select solely on total loss, do not omit negative results. P01 redesign IN_PROGRESS, P04 negative DONE, P05 GATED, original rc2 protected, production_authorized=false, no new data or online test/cost/server/scheduler/orders.
