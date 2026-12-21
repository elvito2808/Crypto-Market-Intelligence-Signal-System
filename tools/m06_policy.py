"""Interpretation only. This module has no admission or trading authority."""
from tools.m04_contract import DOMAINS

BASELINE = 'cmiss-technical-v1'


def technical_view(close, previous, ema, hist, rsi, *, version=BASELINE):
    if version != BASELINE:
        raise ValueError('UNKNOWN_POLICY')
    direction = 'mixed'
    if close > max(previous, ema) and hist > 0 and rsi > 50:
        direction = 'bullish'
    elif close < min(previous, ema) and hist < 0 and rsi < 50:
        direction = 'bearish'
    return direction


def priorities(horizon, material):
    """Research planning labels only. Context remains visible without granting exemptions."""
    if horizon not in ('intraday','swing') or not set(material)<=set(DOMAINS):
        raise ValueError('SCOPE')
    essential={'technical','liquidity'}
    focus={'news','regime'} if horizon=='intraday' else {'fundamental','macro'}
    return {d:'essential' if d in essential else 'material' if d in material else
            'review' if d in focus else 'context' for d in DOMAINS}
