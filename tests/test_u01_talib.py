"""Offline U-01 reference audit. Run explicitly with requirements-u01.txt."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest

from tools.indicators import calculate

np = pytest.importorskip("numpy")
ta = pytest.importorskip("talib")

# Absolute floor for values close to zero, relative tolerance for large prices.
ATOL, RTOL = 1e-10, 1e-12
FIRST = dict(ema20=19, rsi14=14, atr14=13, macd=25, macd_signal=33, macd_histogram=33)
RAW_FIRST = dict(FIRST, atr14=14, macd=33)


def fixture(kind, n):
    def stamp(i):
        dt = datetime(2020, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        return dt.isoformat().replace("+00:00", "Z")

    candles = []
    for i in range(n):
        change = {"flat": 0, "rise": i, "fall": -i,
                  "gap": (i * 17 % 23) - 11 + (80 if 8 <= i < 60 else 0)}[kind]
        price = Decimal(2000 + change) / 10
        spread = Decimal(1 + i % 4) / 10
        candles.append(dict(open_at=stamp(i), close_at=stamp(i+1), closed=True,
                            open=str(price), close=str(price), high=str(price+spread),
                            low=str(price-spread), base_volume="10"))
    return dict(schema_version="0.2", market="spot", interval="1h", pair="TEST-USDT",
                window_start=stamp(0), window_end_exclusive=stamp(n), as_of=stamp(n),
                identity_status="synthetic", price_unit="USDT",
                sources=[dict(source_id="fixture", status="OK", candles=candles)])


def references(candles):
    high, low, close = (np.array([float(row[k]) for row in candles])
                        for k in ("high", "low", "close"))
    line, signal, hist = ta.MACD(close, 12, 26, 9)
    raw = dict(ema20=ta.EMA(close, 20), rsi14=ta.RSI(close, 14),
               atr14=ta.ATR(high, low, close, 14), macd=line,
               macd_signal=signal, macd_histogram=hist)
    # Verify the default MACD seed independently of the CMISS comparison.
    if len(close) >= 34:
        native = ta.EMA(close[14:], 12)[11:] - ta.EMA(close, 26)[25:]
        native_signal = ta.EMA(native, 9)[8:]
        for observed, expected in ((line, native[8:]), (signal, native_signal),
                                   (hist, native[8:] - native_signal)):
            np.testing.assert_allclose(observed[33:], expected, atol=ATOL, rtol=RTOL)
    # A previous close inside candle zero makes its true range high-low.
    padded = [np.r_[close[0], x] for x in (high, low, close)]
    # Seed each EMA at its own first full window, as specified by CMISS.
    line = ta.EMA(close, 12) - ta.EMA(close, 26)
    signal = np.full_like(close, np.nan)
    if len(close) > 25:
        signal[25:] = ta.EMA(line[25:], 9)
    aligned = dict(raw, atr14=ta.ATR(*padded, 14)[1:], macd=line,
                   macd_signal=signal, macd_histogram=line-signal)
    if np.all(close == close[0]):
        assert np.all(raw["rsi14"][14:] == 50)
    return raw, aligned


@pytest.mark.parametrize("kind,n", [(k, 256) for k in ("flat", "rise", "fall", "gap")]
                         + [("gap", n) for n in (1, 13, 14, 15, 19, 20, 25, 26, 33, 34)])
def test_u01(kind, n):
    data = fixture(kind, n)
    result = calculate(data)
    assert result["signal"] is None
    source = result["sources"][0]
    assert source["status"] == "OK"
    raw, aligned = references(data["sources"][0]["candles"])
    for key, start in FIRST.items():
        values = source["metrics"][key]
        assert [x is not None for x in values] == [i >= start for i in range(n)]
        assert source["latest_status"][key] == ("OK" if n > start else "INSUFFICIENT_DATA")
        actual = np.asarray(values, dtype=float)
        for ref, first in ((raw[key], RAW_FIRST[key]), (aligned[key], start)):
            assert np.isnan(ref[:first]).all() and np.isfinite(ref[first:]).all()
        assert np.isfinite(actual[start:]).all()
        np.testing.assert_allclose(actual, aligned[key], rtol=RTOL, atol=ATOL,
                                   equal_nan=True, err_msg=key)
        if n == 256:
            begin = RAW_FIRST[key]
            diff = abs(actual[begin:] - raw[key][begin:])
            delta = abs(actual[start:] - aligned[key][start:])
            if key == "macd_histogram" and kind == "gap":
                opposite = ((actual > ATOL) & (raw[key] < -ATOL)) | (
                    (actual < -ATOL) & (raw[key] > ATOL))
                print("opposite histogram signs (1-based)", np.flatnonzero(opposite) + 1)
            print(kind, key, "raw", diff.max(), "aligned", delta.max(),
                  "last_raw", diff[-1])
