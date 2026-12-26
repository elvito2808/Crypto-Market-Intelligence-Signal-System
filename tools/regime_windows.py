"""Descriptive UTC-aligned rolling correlations. Never used for signal admission."""
from decimal import Decimal
from functools import lru_cache
import math

from tools import indicators
from tools.kucoin import utc

WINDOW = 20
BARS = 64
TOLERANCE = 1e-10


@lru_cache(maxsize=1)
def engine():
    try:
        import pandas
    except Exception:  # Optional binary extensions can also fail during initialization.
        return None
    return pandas


def returns_by_close(pd, rows, end, step):
    """Align before differencing, so a missing close invalidates both adjacent returns."""
    grid = pd.date_range(end=pd.Timestamp(end, unit="s", tz="UTC"),
                         periods=BARS, freq=pd.Timedelta(seconds=step))
    prices = {}
    for row in rows:
        t = indicators.stamp(row["close_at"])
        if (row["closed"] is not True or indicators.stamp(row["open_at"]) != t-step
                or not end-BARS*step < t <= end or (end-t) % step):
            raise ValueError("INVALID_WINDOW")
        key = pd.Timestamp(int(t), unit="s", tz="UTC")
        if key in prices:
            raise ValueError("DUPLICATE_TIME")
        price = indicators.number(row["close"])
        if price <= 0:
            raise ValueError("INVALID_PRICE")
        prices[key] = price
    ordered = pd.Series(prices, dtype=object).reindex(grid).tolist()
    values = [((b/a)-1)*100 if isinstance(a, Decimal) and isinstance(b, Decimal) else None
              for a, b in zip(ordered, ordered[1:])]
    return pd.Series(values, index=grid[1:], dtype=object)


def window(frame, estimate):
    paired = frame.dropna()
    result = dict(start=utc(frame.index[0].timestamp()), end=utc(frame.index[-1].timestamp()),
                  pairs=len(paired), expected=len(frame), r=None)
    if len(paired) != len(frame):
        return dict(result, status="INCOMPLETE")
    x, y = paired.asset.tolist(), paired.benchmark.tolist()
    if len(set(x)) == 1 or len(set(y)) == 1:
        return dict(result, status="ZERO_VARIANCE")
    reference = indicators.corr(x, y)
    if (reference is None or not math.isfinite(estimate)
            or abs(estimate - float(reference)) > TOLERANCE):
        return dict(result, status="NUMERIC_MISMATCH")
    return dict(result, status="OK", r=format(max(-1., min(1., estimate)), ".12g"))


def compare(asset, benchmark, end, step):
    pd = engine()
    if pd is None:
        return dict(status="PANDAS_UNAVAILABLE")
    frame = pd.DataFrame(dict(asset=returns_by_close(pd, asset, end, step),
                              benchmark=returns_by_close(pd, benchmark, end, step)))
    numeric = frame.astype(float)
    rolling = numeric.asset.rolling(WINDOW, min_periods=WINDOW).corr(numeric.benchmark)
    recent = window(frame.iloc[-WINDOW:], rolling.iloc[-1])
    previous = window(frame.iloc[-2*WINDOW:-WINDOW], rolling.iloc[-WINDOW-1])
    complete = not numeric.isna().any().any() and numeric.nunique().min() > 1
    full = window(frame, numeric.asset.corr(numeric.benchmark) if complete else math.nan)
    delta = None
    if recent["status"] == previous["status"] == "OK":
        delta = str(Decimal(recent["r"]) - Decimal(previous["r"]))
    status = "OK" if all(w["status"] == "OK" for w in (full, recent, previous)) else "PARTIAL"
    return dict(status=status, full=full, recent=recent, previous=previous, delta_r=delta)


def report(used, primary, references, matched, benchmark, end, step):
    results = []
    for venue in used:
        row = dict(venue=venue, benchmark=benchmark+"-USDT", status="NO_VALID_BENCHMARK")
        if venue in matched and venue in references:
            try:
                row.update(compare(primary[venue][0]["candles"], references[venue][0]["candles"],
                                   end, step))
            except Exception:
                # A failed optional engine cannot invalidate primary Decimal evidence.
                row["status"] = "CALCULATION_FAILED"
        results.append(row)
    return results


def describe(row):
    prefix = f"همبستگی غلتان {row['venue']} با {row['benchmark']}"
    if "recent" not in row:
        return f"{prefix} | در دسترس نیست ({row['status']})"

    def label(w):
        value = f"{Decimal(w['r']):+.3f}" if w["status"] == "OK" else w["status"]
        return f"{value} ({w['pairs']}/{w['expected']})"

    return (f"{prefix} | قبلی {label(row['previous'])} | اخیر {label(row['recent'])}"
            f" | کل {label(row['full'])}")
