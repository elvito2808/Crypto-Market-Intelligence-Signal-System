"""Reproduce the second SOL case offline from pinned factual extracts."""
import json
from decimal import Decimal as D
from pathlib import Path
from statistics import pstdev
from urllib.parse import parse_qs, urlsplit

from tools.identity import verify_instrument_metadata
from tools.indicators import corr, returns
from tools.instrument_metadata import endpoint
from tools.kucoin import utc
from tools.m04_contract import DOMAINS, _time, build_conservative_plan
from tools.m05_assessments import build_assessed_report
from tools.m05_domains import require, technical, sweep
from tools.m05_replay import evaluate_snapshot
from tools.m05_sol_case import digest, MINT
from tools.market_data import Query, normalize, REGISTRY

ROOT = Path(__file__).resolve().parents[1]/'docs/m05-validation'
PINS = {'manifest': '8ef53e57058b32178f0f1d6f05def6f977de3e28bb939153bb612550c29353a8',
        'facts': '2d6e8e03687c94ceafb5194e3a079b11e0c710f8d87a191b116d8c43f3019d64'}
CUTOFF = '2026-12-20T21:12:52.418334Z'
END = 1797801000


def load(root, name):
    body = (root/(name+'.json')).read_bytes()
    require(digest(body) == PINS[name], 'UNPINNED_'+name.upper())
    return json.loads(body)


def depth(book, ticker, cutoff, size=D('1')):
    require(ticker['symbol'] == 'SOL-USDT' and ticker['takerCoefficient'] == '1', 'FEE_BINDING')
    for item in (book, ticker):
        require(0 <= cutoff.timestamp()-item['time']/1000 <= 15, 'STALE_QUOTE')
    ask, buy = sweep(book['asks'], size, 1)
    bid, sell = sweep(book['bids'], size, -1)
    spread = D(book['asks'][0][0])-D(book['bids'][0][0])
    require(min(D(ticker['bestAskSize']), D(ticker['bestBidSize'])) >= size, 'TICKER_DEPTH_CONFLICT')
    fee = D(ticker['takerFeeRate'])
    require(spread > 0 and 0 < fee < 1 and
            (ticker['buy'], ticker['sell']) == (book['bids'][0][0], book['asks'][0][0]), 'BOOK_FEE_CONFLICT')
    # One tick per leg stress reserve, in addition to observed sweep impact.
    reserve = D('0.02')
    return dict(top_sizes_differ=(ticker['bestAskSize'], ticker['bestBidSize']) !=
                (book['asks'][0][1], book['bids'][0][1]), test_size_sol=str(size), ask_vwap=str(ask), bid_vwap=str(bid),
                spread=str(spread), buy_impact_pct=str(buy), sell_impact_pct=str(sell),
                assumed_public_taker_pct=str(100*fee), account_verified=False,
                stressed_round_trip_usdt=str(size*(ask-bid+(ask+bid)*fee+reserve)))


def bars(name, rows, record):
    base, minutes = name[:3], int(name[3:])
    step = minutes*60
    q = Query(base, 'USDT', str(minutes)+'m', END-64*step, END, int(_time(CUTOFF).timestamp()))
    url = urlsplit(record['url'])
    require(url.netloc == 'api.kucoin.com' and url.path == '/api/v1/market/candles'
            and parse_qs(url.query) == dict(symbol=[base+'-USDT'], type=[str(minutes)+'min'],
                                           startAt=[str(q.start)], endAt=[str(END-1)])
            and _time(utc(END)) <= _time(record['received_at']) <= _time(CUTOFF), 'SERIES_BINDING')
    return normalize(((int(t), o, h, low, c, v, a) for t, o, c, h, low, v, a in rows), q)


def replay(root=ROOT):
    manifest, extracts = load(root, 'manifest'), load(root, 'facts')
    cutoff = _time(CUTOFF)
    case = {k:r for k,r in manifest.items() if r['phase'] == 'case'}
    require(all(_time(r['started_at']) <= _time(r['received_at']) <= cutoff for r in case.values()),
            'TIME_BOUNDARY')
    f = {k:v for k,v in extracts.items() if k in case and case[k]['http'] == 200}
    venues = [v.name for v in REGISTRY]
    for v in venues:
        require(case[v]['url'] == endpoint(v, 'SOLUSDT' if v == 'binance' else 'SOL-USDT'),
                'WRONG_ENDPOINT')
    successful = [v for v in venues if case[v]['http'] == 200]
    require(successful == ['kucoin'], 'UNEXPECTED_COVERAGE')
    require(f['kucoin']['symbol'] == 'SOL-USDT' and f['kucoin']['enableTrading'] is True, 'MARKET')
    metadata = dict(source_url=case['kucoin']['url'], retrieved_at=case['kucoin']['received_at'],
                    payload=dict(code='200000', data=f['kucoin']))
    verify_instrument_metadata('kucoin', {'venue_symbol':'SOL-USDT'}, 'SOL', 'USDT', metadata,
                               as_of=cutoff.timestamp(), max_age_seconds=600)
    slot = f['epoch_final']['absoluteSlot']
    require(slot == f['mint_final']['context']['slot'] == f['supply_final']['context']['slot']
            == case['slot_time']['rpc']['params'][0] and f['slot_time'] <= cutoff.timestamp()
            and f['solana']['id'] == 'solana' and f['solana']['network'] is None
            and f['sol_currency'] == [dict(chain='sol', currency='SOL', contract='')]
            and f['usdt_currency'] == [dict(chain='sol', currency='USDT', contract=MINT)]
            and f['mint']['id'] == f['usdt']['id'] == 'tether'
            and f['mint']['mint'] == f['usdt']['mint'] == case['mint_final']['rpc']['params'][0] == MINT,
            'IDENTITY_CONFLICT')

    for key in ('solana', 'usdt', 'mint'):
        require(_time(f[key]['as_of']) <= _time(case[key]['received_at']), 'FUTURE_SOURCE')
    for key in ('mint_final','supply_final','epoch_final'):
        require(case[key]['rpc']['params'][-1]['commitment'] == 'finalized', 'UNFINALIZED')
    require(all(x <= cutoff.timestamp() for x in
                [f['chain'][-1]['date'], f['flows'][-1][0], f['fees'][0], f['revenue'][0]]),
            'FUTURE_DAILY')
    windows = {k:bars(k, f[k], case[k]) for k in ('SOL5','SOL1','BTC5','BTC1')}
    require(windows['SOL5'][0] == windows['BTC5'][0] == 'OK'
            and f['btc_symbol']['symbol'] == 'BTC-USDT' and f['btc_symbol']['enableTrading'] is True,
            'BENCHMARK_UNAVAILABLE')
    coverage = dict(registered=venues, selected=venues, attempted=venues, successful=successful,
                    failed=[v for v in venues if v not in successful], excluded=[], used_for_comparison=[])
    inventory = []
    metrics = {}
    identity = dict(canonical_asset_id='coingecko:solana', canonical_quote_id='coingecko:tether')
    for k in ('SOL5','SOL1'):
        status, candles, gaps = windows[k]
        metrics[k] = dict(count=len(candles), missing=gaps, status=status)
        if status != 'OK':
            continue
        r = case[k]
        obs = dict(id=k, source_id='kucoin', status='OK', domain='technical', observed_at=utc(END),
                   available_at=r['received_at'], retrieved_at=r['received_at'], source_locator=r['url'],
                   instrument='SOL-USDT', closed=True, candles_count=len(candles))
        inventory.append(obs)
        data = dict(**identity, pair='SOL-USDT', schema_version='0.2', market='spot',
                    identity_status='METADATA_MATCHED_PROVENANCE_UNVERIFIED', interval=k[3:]+'m',
                    as_of=CUTOFF, window_start=candles[0]['open_at'], window_end_exclusive=utc(END),
                    price_unit='USDT/SOL', base_volume_unit='SOL',
                    sources=[dict(**obs, venue_symbol='SOL-USDT', candles=candles, missing_intervals=[])])
        direction, _, _, detail = technical(data, {'kucoin':obs}, identity,
                                            dict(asset='SOL-USDT', as_of=CUTOFF, coverage=coverage))['kucoin']
        metrics[k].update(primary_view=direction, detail=detail)
    outcomes = [dict(source_id=v, status='OK' if v in successful else 'ERROR',
                     reason=None if v in successful else 'HTTP_'+str(case[v]['http'])) for v in venues]
    req = dict(request_id='sol-5m-'+PINS['manifest'], asset='SOL-USDT', market='SPOT', interval='5m', as_of=CUTOFF, max_age_seconds=300,
               observations=inventory, identity_status='REQUIRE_EXTERNAL_VERIFICATION',
               coverage=coverage, source_outcomes=outcomes)
    plan = build_conservative_plan(req)
    # No external envelope or key was supplied. Exercise the actual admission gate.
    admission = evaluate_snapshot(req, plan, {}, trusted_keys={}, evaluation_as_of=CUTOFF,
                                  reference_venue='kucoin')
    require(admission['missing_data'] == ['UNAUTHENTICATED_SNAPSHOT'], 'ADMISSION_DRIFT')
    require(f['kucoin']['priceIncrement'] == '0.01', 'TICK_SIZE')
    book = depth(f['latest_book'], f['ticker_fees'], cutoff)
    changes = [returns([D(x['close']) for x in windows[k][1]])[1:] for k in ('SOL5','BTC5')]
    regime = dict(samples=len(changes[0]), correlation=str(corr(*changes)),
                  sol_volatility_pct=str(pstdev(changes[0])),
                  split_correlations=[str(corr(a,b)) for a,b in
                                      [(changes[0][:31],changes[1][:31]), (changes[0][31:],changes[1][31:])]])
    supply = f['supply_final']['value']
    require(supply['circulating']+supply['nonCirculating'] == supply['total'], 'SUPPLY_MISMATCH')
    require(f['perp']['symbol'] == 'SOLUSDTM' and f['perp']['baseCurrency'] == 'SOL'
            and f['perp']['quoteCurrency'] == 'USDT' and f['perp']['status'] == 'Open'
            and f['funding']['symbol'] == '.SOLUSDTMFPI8H'
            and f['funding']['timePoint']/1000 <= cutoff.timestamp(), 'CONTRACT_MISMATCH')
    flow = D(f['flows'][1][1])-D(f['flows'][0][1])
    diagnostics = {
        'technical': (['SOL5','SOL1'], metrics, 'Missing confirmation bar. No interpolation.'),
        'liquidity': (['latest_book','ticker_fees'], book, 'Displayed depth only. Fee is a public assumption.'),
        'fundamental': (['solana','supply_final','fees','revenue','inflation','unlocks'],
                        dict(supply=supply, difference_sol=str(D(f['solana']['supply'])-D(supply['total'])/10**9),
                             fees=f['fees'], revenue=f['revenue']), 'No complete unlock evidence.'),
        'on_chain': (['epoch_final','slot_time','mint_final','chain','flows'],
                     dict(slot=slot, tvl=f['chain'], pegged_supply_usd_delta=str(flow)),
                     'Daily stock change cannot identify exchange transfers or sales.'),
        'derivatives': (['perp','funding','settlement'], dict(contract=f['perp'], funding=f['funding']['value']),
                        'Settlement response null. Liquidation coverage and units unresolved.'),
        'news': (['news','secondary','status'], dict(latest_official='2026-12-17T15:35:00Z'),
                 'No timely corroborated event in limited feeds. Coverage incomplete.'),
        'macro': (['bank','cpi','macro_schedule','policy'], dict(effr=f['bank'], cpi_yoy_pct='3.7'),
                  'Slow context only. No causal inference for this bar.'),
        'regime': (['SOL5','BTC5','btc_symbol'], regime, 'Single venue, short samples. No directional inference.')}
    rows = []
    for d in DOMAINS:
        names, facts, reason = diagnostics[d]
        require(all(name in case for name in names), 'UNKNOWN_SOURCE')
        if d == 'liquidity':
            reason += ' Historical capacity checked, no future fill or persistence assumed.'
        rows.append(dict(domain=d, status='INSUFFICIENT', applicability='applicable',
                         relevance='high' if d in ('technical','liquidity') else 'medium',
                         direction='unknown', uncertainty='unknown', source_directions={},
                         evidence_ids=[], rationale=reason, limitations=['Exploratory observations only.']))
    report = build_assessed_report(req, plan, rows, reference_venue='kucoin', evaluation_as_of=CUTOFF)
    for row in report['domain_assessments']:
        keys, facts, _ = diagnostics[row['domain']]
        row.update(candidates=keys, diagnostics=facts,
                   available_by=max(case[k]['received_at'] for k in keys),
                   disposition='DEFER' if row['domain'] not in ('technical','liquidity') else 'REQUIRED',
                   admission='EXPLORATORY_ONLY')
    report['source_counts'] = {k: len(v) for k,v in report['source_coverage'].items()}
    report.update(request_id=req['request_id'], external_producer_verified=False, offline_hypothesis=None, replay_scenario_status='NO_SIGNAL',
                  diagnostic_venue='kucoin', manifest_sha256=PINS['manifest'])
    report['admission'] = admission['missing_data']
    if windows['SOL1'][0] != 'OK':
        report['missing_data'].append('INCOMPLETE_CONFIRMATION')
    report['missing_data'].append('NO_INDEPENDENT_PRODUCER')
    require(report['scenario_status'] == 'NO_SIGNAL' and not report['production_authorized'], 'PROMOTION')
    return report


if __name__ == '__main__':
    print(json.dumps(replay(), indent=2))
