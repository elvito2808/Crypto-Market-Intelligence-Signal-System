"""Offline validation of supplied asset identity and per-venue instrument bindings.

Supplied evidence locators are assertions, not independently verified market facts.
"""
import re

_ID = re.compile(r'^[a-z][a-z0-9_-]*:[A-Za-z0-9._:/-]{1,120}$')
_SYMBOL = re.compile(r'^[A-Z0-9]{1,20}(?:-[A-Z0-9]{1,20})?$')

def validate_identity(base, quote, identity):
    """Return canonical IDs and per-venue bindings; fail closed on invalid input."""
    if not isinstance(identity, dict): raise ValueError('INVALID_ASSET_IDENTITY')
    aid=identity.get('canonical_asset_id')
    qid=identity.get('canonical_quote_id')
    venues=identity.get('venues')
    if not isinstance(aid,str) or not _ID.fullmatch(aid) or not isinstance(qid,str) or not _ID.fullmatch(qid):
        raise ValueError('INVALID_CANONICAL_ID')
    if aid==qid or not isinstance(venues,dict) or not venues:
        raise ValueError('INVALID_VENUE_BINDINGS')
    bindings={}
    for name,b in venues.items():
        if not isinstance(name,str) or not re.fullmatch(r'[a-z0-9_-]{1,60}',name) or not isinstance(b,dict):
            raise ValueError('INVALID_VENUE_BINDING')
        symbol=b.get('venue_symbol')
        locator=b.get('evidence_locator')
        if b.get('base')!=base or b.get('quote')!=quote or not isinstance(symbol,str) or not _SYMBOL.fullmatch(symbol):
            raise ValueError('INSTRUMENT_IDENTITY_MISMATCH')
        if symbol.replace('-','')!=base+quote:
            raise ValueError('INSTRUMENT_IDENTITY_MISMATCH')
        if not isinstance(locator,str) or not locator.startswith('https://') or len(locator)>2048:
            raise ValueError('MISSING_IDENTITY_PROVENANCE')
        bindings[name]={'venue_symbol':symbol,'evidence_locator':locator}
    return {'canonical_asset_id':aid,'canonical_quote_id':qid,'venues':bindings}

# Public Spot instrument-metadata endpoint contracts, per official venue documentation.
# This module DOES NOT fetch these endpoints: callers supply raw read-only observations.
from datetime import datetime
from urllib.parse import urlsplit, parse_qs


def _timestamp(value):
    if not isinstance(value, str) or not value.endswith('Z'):
        raise ValueError('METADATA_TIMESTAMP_REQUIRED')
    try:
        parsed = datetime.fromisoformat(value[:-1] + '+00:00')
    except ValueError as exc:
        raise ValueError('METADATA_TIMESTAMP_REQUIRED') from exc
    return parsed.timestamp()


def _metadata_contract(venue, symbol, url, payload):
    """Return venue symbol/base/quote if an official Spot response is structurally usable."""
    if not isinstance(url, str) or not isinstance(payload, dict):
        raise ValueError('METADATA_SOURCE_INVALID')
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.username or parts.password or parts.port is not None or parts.fragment:
        raise ValueError('METADATA_SOURCE_INVALID')
    params = parse_qs(parts.query, keep_blank_values=True)
    if venue == 'kucoin':
        if (parts.netloc, parts.path, params) != ('api.kucoin.com', '/api/v2/symbols/' + symbol, {}):
            raise ValueError('METADATA_SOURCE_INVALID')
        if payload.get('code') != '200000' or not isinstance(payload.get('data'), dict):
            raise ValueError('METADATA_SCHEMA_INVALID')
        row = payload['data']
        if row.get('enableTrading') is not True: raise ValueError('INSTRUMENT_NOT_ACTIVE')
        return row.get('symbol'), row.get('baseCurrency'), row.get('quoteCurrency')
    if venue == 'binance':
        if (parts.netloc, parts.path) not in (('api.binance.com','/api/v3/exchangeInfo'), ('data-api.binance.vision','/api/v3/exchangeInfo')) or params != {'symbol':[symbol]}:
            raise ValueError('METADATA_SOURCE_INVALID')
        records = payload.get('symbols')
        if not isinstance(records, list) or len(records) != 1 or not isinstance(records[0], dict):
            raise ValueError('METADATA_SCHEMA_INVALID')
        row = records[0]
        if row.get('status') != 'TRADING' or row.get('isSpotTradingAllowed') is not True:
            raise ValueError('INSTRUMENT_NOT_ACTIVE')
        return row.get('symbol'), row.get('baseAsset'), row.get('quoteAsset')
    if venue == 'coinbase':
        if (parts.netloc, parts.path, params) != ('api.exchange.coinbase.com','/products/'+symbol,{}):
            raise ValueError('METADATA_SOURCE_INVALID')
        if payload.get('status') != 'online' or payload.get('trading_disabled') is not False:
            raise ValueError('INSTRUMENT_NOT_ACTIVE')
        return payload.get('id'), payload.get('base_currency'), payload.get('quote_currency')
    if venue == 'okx':
        if (parts.netloc, parts.path) != ('www.okx.com','/api/v5/public/instruments') or params != {'instType':['SPOT'],'instId':[symbol]}:
            raise ValueError('METADATA_SOURCE_INVALID')
        rows = payload.get('data')
        if payload.get('code') != '0' or not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise ValueError('METADATA_SCHEMA_INVALID')
        row = rows[0]
        if row.get('instType') != 'SPOT' or row.get('state') != 'live':
            raise ValueError('INSTRUMENT_NOT_ACTIVE')
        return row.get('instId'), row.get('baseCcy'), row.get('quoteCcy')
    raise ValueError('METADATA_PROVIDER_UNSUPPORTED')


def verify_instrument_metadata(venue, binding, base, quote, observation, *, as_of, max_age_seconds=86400):
    """Validate supplied *untrusted* official-API-shaped evidence; no authenticity claim.

    This is a prerequisite for signal work, NOT proof the snapshot came from the venue.
    Caller must independently establish provenance and canonical token/chain identity.
    """
    if not isinstance(observation, dict) or not isinstance(max_age_seconds, int) or not 0 < max_age_seconds <= 86400:
        raise ValueError('METADATA_SCHEMA_INVALID')
    age = as_of - _timestamp(observation.get('retrieved_at'))
    if not 0 <= age <= max_age_seconds:
        raise ValueError('METADATA_STALE_OR_FUTURE')
    symbol = binding['venue_symbol']
    actual = _metadata_contract(venue, symbol, observation.get('source_url'), observation.get('payload'))
    if actual != (symbol, base, quote):
        raise ValueError('INSTRUMENT_IDENTITY_MISMATCH')
    return {'source_url': observation['source_url'], 'retrieved_at': observation['retrieved_at'],
            'status': 'METADATA_MATCHED_PROVENANCE_UNVERIFIED'}
