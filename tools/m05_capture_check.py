"""Reconcile local, non-redistributed response bodies with the new case's public extracts."""
import json
from pathlib import Path

from tools.m05_validation import ROOT, load
from tools.m05_sol_case import digest
from tools.m05_domains import require


def extract(key, data):
    if key in ('perp', 'ticker_fees'):
        if key == 'perp':
            row = data['data']
            fields = ('symbol','baseCurrency','quoteCurrency','openInterest','volumeOf24h',
                      'multiplier','fundingFeeRate','status')
        else:
            row, = [x for x in data['data']['ticker'] if x['symbol'] == 'SOL-USDT']
            row = dict(row, time=data['data']['time'])
            fields = ('symbol','takerCoefficient','takerFeeRate','makerFeeRate','buy','sell','time','bestAskSize','bestBidSize')
        return {k: row[k] for k in fields}
    if key in ('sol_currency','usdt_currency'):
        return [dict(currency=data['data']['currency'], chain=c['chainId'], contract=c['contractAddress'])
                for c in data['data']['chains'] if c['chainId'] == 'sol']
    if key in ('solana','usdt','mint'):
        return dict(id=data['id'], symbol=data['symbol'], network=data['asset_platform_id'],
                    mint=data['platforms'].get('solana'), as_of=data['last_updated'],
                    supply=data['market_data']['total_supply'])
    if key in ('fees','revenue'):
        return data['totalDataChart'][-1]
    if key == 'flows':
        return [[int(x['date']), x['totalCirculatingUSD']['peggedUSD']] for x in data[-2:]]
    if key == 'chain':
        return data[-2:]
    if key == 'bank':
        return data['refRates'][0]
    if 'jsonrpc' in data:
        return data['result']
    return data['data']


def check(workspace=Path('/workspace')):
    records, facts = load(ROOT, 'manifest'), load(ROOT, 'facts')
    unavailable = []
    for key, row in records.items():
        path = workspace/row['archive']/(row['name']+'.raw')
        if not path.is_file():
            unavailable.append(key)
            continue
        raw = path.read_bytes()
        require(len(raw) == row['size'] and digest(raw) == row['sha256'], 'RAW_MISMATCH:'+key)
        if key in facts:
            data = json.loads(raw, parse_float=str)
            if 'kucoin.com' in row['url']:
                require(data['code'] == '200000', 'KUCOIN_ERROR')
            require(extract(key, data) == facts[key], 'EXTRACT_MISMATCH:'+key)
    return dict(confirmed=len(records)-len(unavailable), unavailable=unavailable)


if __name__ == '__main__':
    print(json.dumps(check()))
