"""Offline domain checks. Contextual interpretations belong to the authenticated analyst."""
from datetime import timedelta
import re
from decimal import Decimal
from tools.indicators import calculate, corr
from tools.m04_contract import _time
from tools.m05_assessments import _decimal
from tools.market_data import INTERVALS


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def text(value):
    return isinstance(value, str) and bool(value.strip())


FIELDS = {
    'fundamental': 'primary_disclosure unlock_schedule revenue_unit',
    'on_chain': 'network contract flow_definition aggregation',
    'derivatives': 'venue contract funding_window open_interest_unit volume_unit liquidation_source',
    'news': 'official_source secondary_source reach likelihood',
    'macro': 'calendar transmission competing_explanation',
    'regime': 'benchmark instability',
}


def context(row, identity):
    d, x = row['domain'], row['analysis']
    require(all(text(x[k]) for k in FIELDS[d].split()), 'INCOMPLETE_CONTEXT')
    require(text(x['rationale']) and text(x['limitations']) and
            x['direction'] in ('neutral', 'bullish', 'bearish', 'mixed') and
            x['uncertainty'] in ('low', 'moderate', 'high'), 'INVALID_INTERPRETATION')
    observed = _time(row['observed_at'])
    if d == 'fundamental':
        require(_decimal(x['circulating']) <= _decimal(x['supply']) and
                _time(x['disclosed_at']) <= observed, 'INVALID_DISCLOSURE')
        number(x['revenue'])
    elif d == 'on_chain':
        require(x['finalized'] is True and x['network'] == identity['network']
                and x['contract'] == identity['contract'], 'CHAIN_MISMATCH')
        number(x['net_flow'])
    elif d == 'derivatives':
        require(x['market'] == 'perpetual' and x['gaps'] == [] and
                x['venue'] == row['source_id'] and
                x['contract'] == identity['derivative_contracts'][row['source_id']], 'DERIVATIVE_GAP')
        number(x['funding_rate'])
        _decimal(x['open_interest'])
        _decimal(x['volume'])
    elif d == 'news':
        require(x['official_source'].strip() != x['secondary_source'].strip() and
                _time(x['event_at']) <= _time(x['published_at']) <= observed,
                'UNCORROBORATED_NEWS')
    elif d == 'macro':
        require(_time(x['period_end']) <= _time(x['released_at']) <= observed,
                'MACRO_LOOKAHEAD')
        number(x['release'])
    else:
        samples = x['returns']
        require(x['return_unit'] == 'percent' and len(samples) >= 20 and re.fullmatch(r'[A-Z0-9]+-[A-Z0-9]+', x['benchmark'])
                and x['benchmark'].split('-')[0] != row['asset'].split('-')[0]
                and x['benchmark'].split('-')[1] == row['asset'].split('-')[1]
                and x['missing_markets'] == [], 'REGIME_SAMPLE')
        for i, (at, a, b) in enumerate(reversed(samples)):
            require(number(a) > -100 and number(b) > -100, 'INVALID_SIMPLE_RETURN')
            require(_time(at) == observed - timedelta(seconds=i*INTERVALS[row['interval']]),
                    'RETURN_ALIGNMENT')
        coefficient = corr([number(a) for _, a, _ in samples],
                           [number(b) for _, _, b in samples])
        require(coefficient is not None, 'UNDEFINED_CORRELATION')
        return x['direction'], f"{x['rationale']} n={len(samples)}, r={coefficient}"
    return x['direction'], x['rationale']


def number(s):
    if s in ('0', '0.0'):
        return Decimal(0)
    return -_decimal(s[1:]) if isinstance(s, str) and s.startswith('-') else _decimal(s)


def technical(data, rows, identity, request):
    base, quote = request['asset'].split('-')
    require(data['pair'] == request['asset'] and data['as_of'] == request['as_of']
            and data['price_unit'] == quote+'/'+base and data['base_volume_unit'] == base
            and data['canonical_asset_id'] == identity['canonical_asset_id']
            and data['canonical_quote_id'] == identity['canonical_quote_id']
            and data['identity_status'] == 'METADATA_MATCHED_PROVENANCE_UNVERIFIED',
            'MARKET_BINDING_MISMATCH')
    raw = {s['source_id']: s for s in data['sources']}
    require({k for k, s in raw.items() if s['status'] == 'OK'} == set(rows)
            and len(rows) == len(request['coverage']['successful']), 'PARTIAL_CANDLES')
    require(len(data['sources']) == len(raw), 'DUPLICATE_SOURCE')
    for stream in data['sources']:
        if stream['status'] == 'OK':
            for bar in stream['candles']:
                for key in ('open', 'high', 'low', 'close'):
                    _decimal(bar[key])
                require(number(bar['base_volume']) >= 0, 'INVALID_VOLUME')
    results = {}
    for result in calculate(data)['sources']:
        source = result['source_id']
        if source not in rows:
            require(source in request['coverage']['failed'] + request['coverage']['excluded'],
                    'UNKNOWN_CANDLE_SOURCE')
            continue
        row, stream = rows[source], raw[source]
        candles = stream['candles']
        require(result['status'] == 'OK' and row['closed'] is True
                and row['candles_count'] == len(candles) and not stream['missing_intervals']
                and stream['venue_symbol'] == row['instrument']
                and stream['source_locator'] == row['source_locator']
                and stream['retrieved_at'] == row['retrieved_at']
                and candles[-1]['close_at'] == row['observed_at'], 'CANDLE_LINEAGE')
        m = result['metrics']
        close = _decimal(candles[-1]['close'])
        keys = ('ema20', 'atr14', 'rsi14', 'macd_histogram')
        require(all(m[k][-1] is not None for k in keys), 'INDICATOR_WARMUP')
        ema, atr, rsi, hist = (Decimal(m[k][-1]) for k in keys)
        require(atr > 0 and _decimal(candles[-1]['base_volume']) > 0, 'NO_VOLATILITY_OR_VOLUME')
        previous = _decimal(candles[-2]['close'])
        direction = 'mixed'
        if close > max(previous, ema) and hist > 0 and rsi > 50:
            direction = 'bullish'
        elif close < min(previous, ema) and hist < 0 and rsi < 50:
            direction = 'bearish'
        results[source] = (direction, close, atr,
                           f"{data['interval']} close={close} previous={previous} EMA20={ema} "
                           f"MACD histogram={hist} RSI14={rsi} ATR14={atr}")
    return results


def sweep(levels, size, sign):
    """Price-time ordered displayed depth. Return VWAP and adverse impact percent."""
    require(size > 0 and sign in (-1, 1) and levels, 'INVALID_BOOK')
    parsed = [(_decimal(p), _decimal(q)) for p, q in levels]
    require(all(sign*(b[0]-a[0]) > 0 for a, b in zip(parsed, parsed[1:])), 'INVALID_BOOK')
    left, gross = size, Decimal(0)
    for price, qty in parsed:
        take = min(left, qty)
        gross += take*price
        left -= take
        if not left:
            break
    require(not left, 'INSUFFICIENT_DEPTH')
    top = parsed[0][0]
    return gross/size, abs(gross/size-top)*100/top


def book_metrics(row):
    book = row['book']
    size = _decimal(book['size_base'])
    prices = []
    for side, sign in [('asks', 1), ('bids', -1)]:
        levels = [(_decimal(p), _decimal(q)) for p, q in book[side]]
        require(levels and all(sign*(b[0]-a[0]) > 0 for a, b in zip(levels, levels[1:])),
                'INVALID_BOOK')
        # Conservative depth: require the entire test size at the best level.
        require(levels[0][1] >= size, 'INSUFFICIENT_DEPTH')
        prices.append(levels[0][0])
    ask, bid = prices
    require(ask > bid, 'CROSSED_BOOK')
    return ask, bid, size, _decimal(book['fee_pct']), _decimal(book['slippage_pct'])


def hypothesis(level, book, expiry, refs, venue):
    _, close, atr, _ = level
    ask, bid, size, fee, slip = book
    trigger = max(close, ask)
    stop, target = trigger-atr, trigger+2*atr
    require(0 < stop < trigger < target and abs(close-ask) <= atr, 'INVALID_RISK_LEVELS')
    # Full spread plus both legs at the higher exit notional, per base unit.
    cost = ask-bid + (trigger+target)*(fee+slip)/100
    risk, reward = trigger-stop+cost, target-trigger-cost
    require(reward > 0 and risk > 0 and stop > cost, 'NONPOSITIVE_NET_REWARD')
    return dict(direction='BUY', reference_venue=venue, trigger_price=format(trigger, 'f'),
                entry_condition=f'Next confirmation close above {trigger}, then require a fresh price at trigger and revalidate depth, costs and risk',
                invalidation=f'Price at or below {stop} or loss of evidence validity',
                stop=format(stop, 'f'), target=format(target, 'f'), fee_pct=format(fee, 'f'),
                slippage_pct=format(slip, 'f'),
                spread=str(ask-bid), size_base=str(size), cost_per_base=str(cost),
                risk_per_base=str(risk), reward_per_base=str(reward),
                reward_to_risk=str(reward/risk), expiry=expiry, evidence_ids=refs)


def verify_economics(scenario, venue, level, book, expiry, refs):
    """Cross-check derived Decimal levels and cash flows using exact rationals."""
    from fractions import Fraction

    if (scenario['reference_venue'] != venue or scenario['expiry'] != expiry
            or scenario['evidence_ids'] != sorted(refs)):
        return False
    ask, bid, size, fee, slip = map(Fraction, book)
    price, stop, target, spread, quantity, fees, slippage, cost, risk, reward = (
        Fraction(scenario[k]) for k in ('trigger_price', 'stop', 'target', 'spread',
                                        'size_base', 'fee_pct', 'slippage_pct',
                                        'cost_per_base', 'risk_per_base', 'reward_per_base'))
    if (price != max(ask, Fraction(level[1])) or price-stop != Fraction(level[2])
            or target-price != 2*(price-stop) or spread != ask-bid
            or (quantity, fees, slippage) != (size, fee, slip)):
        return False
    rate = (fees+slippage)/100
    outlay = price*(1+rate) + spread
    proceeds = target*(1-rate)
    liquidation = stop-target*rate
    return (outlay-liquidation == risk > 0 and proceeds-outlay == reward > 0
            and cost == target-price-reward and
            abs(Fraction(scenario['reward_to_risk']) - reward/risk) < Fraction(1, 10**55))
