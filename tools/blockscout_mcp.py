"""Explicit U-03 only. Compare one previously validated ERC-20 packet via Blockscout."""
import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from tools import api_keys
from tools.blockscout_review import review, uint
from tools.m05_public import NoRedirect
from tools.m05_domains import require

KEY = 'BLOCKSCOUT_PRO_API_KEY'
URL = 'https://mcp.blockscout.com/mcp'


def response(raw, ident):
    text = raw.decode('utf8')
    parts = [text] if text.lstrip().startswith('{') else (
        line[5:] for line in text.splitlines() if line.startswith('data:'))
    for part in parts:
        obj = json.loads(part)
        if obj.get('id') == ident:
            if 'error' in obj:
                api_keys.notice(KEY, None, obj)
                raise ValueError('MCP_ERROR')
            result = obj['result']
            if result.get('isError'):
                for entry in result.get('content', []):
                    api_keys.notice(KEY, None, {'message': entry.get('text')})
                raise ValueError('TOOL_ERROR')
            return result
    raise ValueError('MISSING_RESPONSE')


def connect():
    token = api_keys.get(KEY)
    require(token and token.isascii() and token.isprintable(), 'MISSING_KEY')
    headers = {'User-Agent': 'CMISS-U03-verification/1.0', 'Content-Type': 'application/json',
               'Accept': 'application/json, text/event-stream'}
    opener = build_opener(NoRedirect)

    def send(method, params, ident):
        msg = dict(jsonrpc='2.0', method=method, params=params)
        if ident:
            msg['id'] = ident
        req = Request(URL, json.dumps(msg).encode(), headers=headers)
        req.add_unredirected_header('Blockscout-MCP-Pro-Api-Key', token)
        try:
            with opener.open(req, timeout=25) as result:
                if ident == 1 and result.headers.get('Mcp-Session-Id'):
                    headers['Mcp-Session-Id'] = result.headers['Mcp-Session-Id']
                if ident:
                    return response(result.read(5000000), ident)
        except HTTPError as exc:
            with exc:
                delay = exc.headers.get('Retry-After', '')
                api_keys.notice(KEY, exc.code, retry=int(delay) if delay.isdigit() and len(delay)<10 else None)
            raise ValueError('HTTP_ERROR') from None

    init = send('initialize', dict(protocolVersion='2025-06-18', capabilities={},
                                   clientInfo=dict(name='CMISS', version='1')), 1)
    headers['MCP-Protocol-Version'] = init['protocolVersion']
    send('notifications/initialized', {}, None)

    def read(name, args, ident):
        result = send('tools/call', dict(name=name, arguments=args), ident)
        return result['structuredContent']['data']
    return read


def compare(asset, tx_hash, log_index, packet, as_of):
    require(packet['schema_version'] == 'evm-rpc-review-v1', 'RPC_ONLY')
    ref = review(asset, tx_hash, log_index, packet, as_of)
    require(ref['status'] == 'CONSISTENT_REPORTED_FINALITY' and ref['kind'] == 'ERC20_LOG', 'FINAL_ONLY')
    chain, height = str(ref['chain_id']), ref['block']
    read = connect()
    tx = read('get_transaction_info', dict(chain_id=chain, transaction_hash=ref['transaction_hash']), 2)
    require(tx['status'] == 'ok' and uint(tx['block_number']) == height
            and uint(tx['position']) == int(packet['transaction']['transactionIndex'], 16), 'TX')
    event, = (e for e in tx['token_transfers'] if uint(e['log_index']) == log_index)
    log, = (e for e in packet['receipt']['logs'] if int(e['logIndex'], 16) == log_index)
    require(event['token']['address_hash'].lower() == ref['contract'].lower()
            and uint(event['total']['value']) == int(ref['raw'])
            and all(event[k].lower() == '0x'+log['topics'][i][-40:].lower()
                    for i, k in enumerate(('from', 'to'), 1)), 'EVENT')
    block = read('get_block_info', dict(chain_id=chain, number_or_hash=str(height),
                                        include_transactions=False), 3)['block_details']
    require(uint(block['height']) == height and block['hash'].lower() == ref['block_hash'], 'BLOCK')
    abi = dict(type='function', name='decimals', inputs=[], outputs=[dict(name='', type='uint8')],
               stateMutability='view')
    getter = read('read_contract', dict(chain_id=chain, address=ref['contract'], abi=abi,
                                        function_name='decimals', args='[]', block=height), 4)
    require(uint(getter['result'], 255) == ref['decimals'], 'DECIMALS')
    return 'MCP_MATCH_RPC_REPORTED_FINALITY'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('asset', choices=['LINK', 'UNI', 'ARB'])
    parser.add_argument('transaction')
    parser.add_argument('log_index', type=int)
    parser.add_argument('packet', type=Path)
    parser.add_argument('as_of')
    args = parser.parse_args()
    try:
        print(compare(args.asset, args.transaction, args.log_index,
                      json.loads(args.packet.read_bytes()), args.as_of))
    except Exception:
        parser.exit(1, 'U-03 MCP_CHECK_INCOMPLETE\n')


if __name__ == '__main__':
    main()
