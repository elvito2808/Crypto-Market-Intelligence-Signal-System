"""Owner-declared KuCoin Spot parameters. Quote notional before fees, no account access."""
from decimal import Decimal as D, ROUND_DOWN

from tools.m05_domains import require, sweep

NOTIONAL=D('500')
BUY_FEE=SELL_FEE=D('0.001')


def reference(bids,asks,instrument):
    result=dict(market='KuCoin Spot',reference_usdt=str(NOTIONAL),buy_rate=str(BUY_FEE),
                sell_rate=str(SELL_FEE),rate_source='OWNER_DECLARED',account_verified=False,
                realized=False,basis='quote-equivalent fees, same base quantity, instantaneous depth')
    try:
        limits={k:D(instrument[k]) for k in ('baseIncrement','priceIncrement','quoteIncrement',
                  'baseMinSize','baseMaxSize','quoteMinSize','quoteMaxSize','minFunds')}
        require(all(v.is_finite() and v>=0 for v in limits.values()),'INVALID_RULES')
        step,tick,quote=(limits[k] for k in ('baseIncrement','priceIncrement','quoteIncrement'))
        require(min(step,tick,quote)>0 and NOTIONAL%quote==0,'INVALID_INCREMENT')
        for side,sign in ((bids,-1),(asks,1)):
            last=None
            for price,size in side:
                price,size=D(price),D(size)
                require(price>0 and size>0 and price%tick==0 and
                        (last is None or sign*(price-last)>0),'INVALID_LEVEL')
                last=price
        left=NOTIONAL
        amount=D(0)
        for price,size in asks:
            spend=min(left,D(price)*D(size))
            amount+=spend/D(price)
            left-=spend
            if left==0:
                break
        require(not left,'INSUFFICIENT_ASK_DEPTH')
        amount=(amount/step).to_integral_value(rounding=ROUND_DOWN)*step
        require(0<amount and limits['baseMinSize']<=amount<=limits['baseMaxSize'],'BASE_LIMIT')
        require(sum(D(q) for _,q in bids)>=amount,'INSUFFICIENT_BID_DEPTH')
        buy,buy_slip=sweep(asks,amount,1)
        sell,sell_slip=sweep(bids,amount,-1)
        def gross(levels):
            remaining,total=amount,D(0)
            for price,size in levels:
                take=min(remaining,D(size))
                total+=take*D(price)
                remaining-=take
                if not remaining:
                    return total
            raise ValueError('DEPTH')
        debit,credit=gross(asks),gross(bids)
        require(debit<=NOTIONAL,'BUDGET')
        require(all(max(limits['minFunds'],limits['quoteMinSize'])<=v<=limits['quoteMaxSize']
                    for v in (debit,credit)),'QUOTE_LIMIT')
        bid,ask=D(bids[0][0]),D(asks[0][0])
        fee_in,fee_out=debit*BUY_FEE,credit*SELL_FEE
        loss=debit+fee_in-credit+fee_out
        # The VWAP difference already includes the full spread and both impacts.
        result.update(status='ESTIMATED',buy_value_usdt=str(debit),sell_value_usdt=str(credit),
            unused_usdt=str(NOTIONAL-debit),buy_fee_usdt=str(fee_in),sell_fee_usdt=str(fee_out),
            spread_usdt=str(amount*(ask-bid)),buy_impact_usdt=str(debit-amount*ask),
            sell_impact_usdt=str(amount*bid-credit),buy_slippage_pct=str(buy_slip),
            sell_slippage_pct=str(sell_slip),buy_vwap=str(buy),sell_vwap=str(sell),
            roundtrip_usdt=str(loss),roundtrip_bps=str(10000*loss/debit),
            break_even_move_pct=str(100*((debit+fee_in)/(credit-fee_out)-1)))
    except (ArithmeticError,LookupError,ValueError,TypeError) as exc:
        result.update(status='UNAVAILABLE',reason=str(exc) if type(exc)==ValueError else 'INVALID_OR_MISSING_RULES')
    return result
