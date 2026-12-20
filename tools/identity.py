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
