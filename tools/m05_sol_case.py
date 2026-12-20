"""Historical capture replay only. No incoming payload, live clock, orders or production trust."""
import hashlib
import hmac
import json
import secrets
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from tools.identity import verify_instrument_metadata
from tools.indicators import corr, returns
from tools.kucoin import utc
from tools.m04_contract import _time, build_conservative_plan
from tools.m05_domains import require
from tools.m05_replay import ReplayLedger, canonical, evaluate_snapshot
from tools.market_data import KuCoin, Query, normalize

ROOT = Path(__file__).resolve().parents[1]/'docs/m05-sol'
PIN = '701f3ccb838b246ff950790c6d67854f23c33d7c5c56239c6c84f2e06a0af166'
MINT = 'Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB'
END = 1797800400
PAIR = 'SOL-USDT'


def digest(b):
    return hashlib.sha256(b).hexdigest()


def read_capture(root):
    manifest = (root/'manifest.json').read_bytes()
    require(digest(manifest) == PIN, 'UNPINNED_CAPTURE')
    records = json.loads(manifest)
    raw = {}
    for name, row in records.items():
        if row['retained']:
            body = (root/'raw'/(name+'.raw')).read_bytes()
            require(digest(body) == row['sha256'], 'RAW_INTEGRITY:'+name)
            raw[name] = body
    return records, raw


def replay_case(root=ROOT, *, authenticate=True):
    records, raw = read_capture(root)
    as_of = max(r['received_at'] for r in records.values())
    evaluated = _time(as_of)

    def value(name):
        require(records[name]['http'] == 200, 'HTTP_FAILURE')
        return json.loads(raw[name], parse_float=str)

    def lineage(name):
        r = records[name]
        return dict(source_locator=r['url'], retrieved_at=r['received_at'],
                    available_at=r['received_at'], sha256=r['sha256'])

    sol, usdt = value('solana'), value('usdt')
    require(sol['id'] == 'solana' and sol['symbol'] == 'sol' and sol['asset_platform_id'] is None
            and usdt['id'] == 'tether' and usdt['platforms']['solana'] == MINT
            and value('mint')['id'] == 'tether', 'CANONICAL_MISMATCH')
    for currency, contract in [('SOL', ''), ('USDT', MINT)]:
        entry = value(currency.lower()+'_currency')['data']
        require(entry['currency'] == currency and
                [c['contractAddress'] for c in entry['chains'] if c['chainId'] == 'sol'] == [contract],
                'NETWORK_MISMATCH')
    slot = value('epoch_final')['result']['absoluteSlot']
    supply, mint = (value(k)['result'] for k in ('supply_final','mint_final'))
    require(slot == mint['context']['slot'] == supply['context']['slot']
            == records['slot_time']['rpc']['params'][0] and mint['value']['decimals'] == 6
            and records['mint_final']['rpc']['params'][0] == MINT
            and value('slot_time')['result'] <= evaluated.timestamp(), 'FINALITY_MISMATCH')

    metadata = dict(source_url=records['kucoin']['url'], retrieved_at=records['kucoin']['received_at'],
                    payload=value('kucoin'))
    binding = dict(venue_symbol=PAIR, base='SOL', quote='USDT', evidence_locator=metadata['source_url'])
    verify_instrument_metadata('kucoin', binding, 'SOL', 'USDT', metadata,
                               as_of=evaluated.timestamp(), max_age_seconds=600)
    identity = dict(asset=PAIR, venue='kucoin', canonical_id='coingecko:solana',
                    canonical_asset_id='coingecko:solana', canonical_quote_id='coingecko:tether',
                    market='SPOT', network='solana', contract='native', tradable=True,
                    venues={'kucoin': binding}, metadata={'kucoin': metadata},
                    quote_mint=MINT, scope='historical market only, no transfer network inferred')

    def series(base, interval, step):
        name = base + ('1hour' if step == 3600 else '30min')
        query = Query(base, 'USDT', interval, END-64*step, END, int(evaluated.timestamp()))

        def offline(url, timeout):
            require(url == records[name]['url'] and records[name]['http'] == 200, 'URL_MISMATCH')
            return BytesIO(raw[name])

        status, bars, gaps = normalize(KuCoin().rows(query, offline), query)
        require(status == 'OK' and not gaps and len(bars) == 64, 'INCOMPLETE_SERIES')
        return bars

    def market(interval, step, name):
        return dict(schema_version='0.2', market='spot', pair=PAIR, interval=interval, as_of=as_of,
                    identity_status='METADATA_MATCHED_PROVENANCE_UNVERIFIED',
                    canonical_asset_id=identity['canonical_id'], canonical_quote_id=identity['canonical_quote_id'],
                    price_unit='USDT/SOL', base_volume_unit='SOL', window_start=utc(END-64*step),
                    window_end_exclusive=utc(END), sources=[dict(source_id='kucoin', status='OK',
                    venue_symbol=PAIR, missing_intervals=[], candles=series('SOL', interval, step),
                    **lineage(name))])

    hourly = market('1h', 3600, 'SOL1hour')
    half = market('30m', 1800, 'SOL30min')
    correlations = {}
    for market_data, step in [(hourly, 3600), (half, 1800)]:
        bars = market_data['sources'][0]['candles']
        benchmark = series('BTC', market_data['interval'], step)
        aligned = [returns([Decimal(c['close']) for c in series_rows])[1:]
                   for series_rows in (bars, benchmark)]
        correlations[market_data['interval']] = str(corr(*aligned))

    venues = ['kucoin','binance','coinbase','okx']
    coverage = dict(registered=venues, selected=venues, attempted=venues, successful=['kucoin'],
                    failed=venues[1:], excluded=[], used_for_comparison=[])
    outcomes = [dict(source_id=v, status='OK' if v == 'kucoin' else 'ERROR',
                     reason=None if v == 'kucoin' else 'HTTP_'+str(records[v]['http'])) for v in venues]
    row = dict(id='kucoin-closed-bars', source_id='kucoin', domain='technical',
               asset=PAIR, instrument=PAIR, market='SPOT', status='OK', interval='1h',
               canonical_asset_id=identity['canonical_id'], unit='USDT/SOL', horizon='intraday',
               applicability='applicable', relevance='high', observed_at=utc(END),
               candles_count=64, closed=True, quality_flags=[], unresolved_conflicts=[],
               confirmation=lineage('SOL30min'), **lineage('SOL1hour'))
    request = dict(request_id='archived-sol-'+PIN, as_of=as_of, asset=PAIR, market='SPOT',
                   identity_status='REQUIRE_EXTERNAL_VERIFICATION', max_age_seconds=600,
                   freshness_seconds={'technical':600}, coverage=coverage, source_outcomes=outcomes,
                   interval='1h', observations=[row])
    plan = build_conservative_plan(request)
    producer = 'local-archive-adapter'
    payload = dict(identity=identity, market_data=hourly, confirmation=half, producer=producer,
                   expires_at=utc(END+300), request_digest=digest(canonical(request)),
                   plan_digest=digest(canonical(plan)))
    # Session MAC authenticates this adapter only. No external attestation is inferred.
    key = secrets.token_bytes(32)
    envelope = dict(payload=payload, key_id=producer, mac=hmac.digest(key, canonical(payload), 'sha256').hex())
    report = evaluate_snapshot(request, plan, envelope, trusted_keys={producer:key} if authenticate else {},
                               evaluation_as_of=as_of, reference_venue='kucoin',
                               registry={PAIR:identity}, ledger=ReplayLedger())
    require(report['scenario_status'] == 'NO_SIGNAL' and report['offline_hypothesis'] is None,
            'UNEXPECTED_PROMOTION')
    report['capture_pin'] = PIN
    report['external_producer_verified'] = False
    report['benchmark_diagnostic'] = dict(pair='BTC-USDT', samples=63, correlations=correlations)
    if 'domain_assessments' not in report:
        return report

    # These are dated diagnostics, never extra selected references or verified directions.
    book = value('book_kucoin')['data']
    observed = utc(book['time']/1000)
    require(_time(observed) <= _time(records['book_kucoin']['received_at']), 'FUTURE_BOOK')
    bid, ask = Decimal(book['bids'][0][0]), Decimal(book['asks'][0][0])
    require(ask > bid > 0, 'INVALID_BOOK')
    perp = value('perp')['data']
    settled = value('settled')['data'][0]
    require(perp['symbol'] == settled['symbol'] == 'SOLUSDTM'
            and settled['timepoint']/1000 <= evaluated.timestamp(), 'DERIVATIVE_MISMATCH')
    amounts = supply['value']
    require(amounts['total'] == amounts['circulating'] + amounts['nonCirculating'], 'SUPPLY_MISMATCH')
    benchmark = value('btc_symbol')['data']
    require(benchmark['symbol'] == 'BTC-USDT' and benchmark['enableTrading'] is True,
            'BENCHMARK_UNAVAILABLE')
    rate = value('bank')['refRates'][0]
    require(rate['type'] == 'EFFR' and rate['effectiveDate'] < as_of[:10], 'FUTURE_RATE')
    diagnostics = {
        'fundamental': (
            ['solana', 'supply_final', 'inflation', 'fees'],
            dict(total_lamports=amounts['total'], circulating_lamports=amounts['circulating'],
                 snapshot_at=utc(value('slot_time')['result']), aggregator_as_of=sol['last_updated'],
                 aggregator_supply_sol=sol['market_data']['total_supply']),
            'Different supply snapshots. No complete dated unlock schedule or verified revenue attribution.'),
        'on_chain': (
            ['supply_final', 'mint_final', 'epoch_final', 'slot_time', 'chain'],
            dict(finalized_slot=slot, block_time=utc(value('slot_time')['result']),
                 solana_usdt=mint['value']['uiAmountString'], tvl_snapshot=value('chain')[-1]),
            'Finalized balances and TVL do not establish directional flows.'),
        'derivatives': (
            ['perp', 'funding', 'settled'],
            dict(contract=perp['symbol'], open_interest_raw=perp['openInterest'],
                 volume_24h_raw=perp['volumeOf24h'], multiplier=perp['multiplier'],
                 settled_rate=settled['fundingRate'], settled_at=utc(settled['timepoint']/1000)),
            'Missing liquidation coverage and verified volume units. Future settlement excluded.'),
        'liquidity': (
            ['book_kucoin', 'book_binance', 'book_coinbase', 'book_okx'],
            dict(observed_at=observed, best_bid=book['bids'][0], best_ask=book['asks'][0],
                 spread_usdt=str(ask-bid), sequence=book['sequence']),
            'Historical book only. No validated size, fee tier or slippage model. Other books blocked.'),
        'news': (
            ['news', 'secondary', 'status'],
            dict(latest_official_publication='2026-12-17T15:35:00Z'),
            'Dated Solana feed outside intraday window. No matching independent event evidence.'),
        'macro': (
            ['bank', 'policy', 'treasury', 'macro_schedule', 'cpi'],
            dict(effr_effective_date=rate['effectiveDate'], effr_pct=rate['percentRate'],
                 cpi_release='2026-12-10T13:30:00Z', cpi_november_2026_yoy_pct='3.7'),
            'Older releases. No identified intraday transmission to SOL versus alternative causes.'),
        'regime': (
            ['SOL1hour', 'SOL30min', 'BTC1hour', 'BTC30min', 'btc_symbol'],
            report['benchmark_diagnostic'],
            'Overlapping short samples on one venue. Co-movement alone gives no direction or regime stability.'),
    }
    for item in report['domain_assessments']:
        domain = item['domain']
        if domain == 'technical':
            continue
        names, facts, reason = diagnostics[domain]
        item.update(rationale=reason, partial_facts=facts,
                    candidate_sources=[dict(name=k, http=records[k]['http'], **lineage(k)) for k in names])
        item['limitations'].append('Partial evidence excluded from scenario synthesis.')
    report['missing_data'].append('EXTERNAL_PRODUCER_NOT_VERIFIED')
    report['identity_scope'] = 'Archived symbol, network and spot metadata only. No live verification.'
    return report


if __name__ == '__main__':
    print(json.dumps(replay_case(), indent=2))
