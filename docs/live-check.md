# M-03 owner-assisted live check
Prototype only: BTC-USDT Spot, 1hour, classic public KuCoin API. No credentials or orders. Python 3.13.5 tested; pytest 9.0.2 for offline tests only.
From repository root (clone via authorized GitHub access or git pull --ff-only):
```sh
python --version
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m tools.kucoin --count 2
```
The last command alone calls the public API. Owner executes it, not the assistant. Use python3 if appropriate. Installation is optional for live command; standard library only. Run away from hour boundary with synchronized system clock. Return sanitized JSON and exit code (PowerShell: $LASTEXITCODE; Bash: echo $?). Do not share credentials. Expected: status OK, exactly two consecutive closed candles, UTC timestamps, positive OHLC and nonnegative volumes, units BTC and USDT, newest candle closes at latest completed hour. Exit 0 OK, 2 incomplete/stale, 1 handled error. Compare same closed candle OHLC with KuCoin chart or raw official response; document timestamp and discrepancies. If failure, report once, no repeated retries or bypassing restrictions. Live gate pending until evidence reviewed. No trade readiness implied.
Source: https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-klines
Limitations: fixed instrument and interval; batch-specific contract, not full architecture schema; local clock dependence; no independent validation or other venues.
