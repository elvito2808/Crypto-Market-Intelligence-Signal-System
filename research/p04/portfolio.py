"""Chronological accounting with next-open entries and conservative ambiguous exits."""
from dataclasses import dataclass
from decimal import Decimal as D

from .data import STEP

CASH = D(10000)
COSTS = (D(1),D('1.5'),D(2))
LATENCIES = (0,1800,3600)


@dataclass
class Position:
    symbol: str
    time: int
    buy: D
    qty: D
    payment: D
    estimated_risk: D
    decision: dict
    high: D
    low: D
    pending: bool = False

    def observe(self, low, high):
        self.low = min(self.low,low)
        self.high = max(self.high,high)


class Portfolio:
    def __init__(self, partition, cost=1, latency=0):
        self.partition = partition
        self.friction = self.fee = D('.001')*cost
        self.latency = latency
        self.cash = CASH
        self.positions = {}
        self.unresolved = []

    def liquidation(self,mid):
        return mid*(1-self.friction)*(1-self.fee)

    def equity(self,prices):
        if self.unresolved or any(symbol not in prices for symbol in self.positions):
            return None
        return self.cash+sum(pos.qty*self.liquidation(prices[s])
                             for s,pos in self.positions.items())

    def close(self,pos,t,ref,reason):
        sell = ref*(1-self.friction)
        fee = sell*pos.qty*self.fee
        proceeds = sell*pos.qty-fee
        self.cash += proceeds
        pos.observe(ref,ref)
        pnl = proceeds-pos.payment
        return dict(event='EXIT', id=pos.decision['id'], symbol=pos.symbol, entry_at=pos.time,
                    exit_at=t, reason=reason, ref=ref, sell=sell, fee=fee, pnl=pnl,
                    risk_units=pnl/pos.estimated_risk,
                    regime=pos.decision['regime'], turnover=sell*pos.qty,
                    mfe=pos.high/pos.buy-1, mae=pos.low/pos.buy-1)

    def unresolved_event(self,pos,t):
        self.unresolved.append(pos)
        return dict(event='UNRESOLVED',symbol=pos.symbol,id=pos.decision['id'],
                    entry_at=pos.time,time=t,pnl_lower=-pos.payment,pnl_upper=None,
                    reason='MISSING_OR_UNCLOSED_PATH')

    def at_open(self,t,opens):
        for symbol,pos in list(self.positions.items()):
            mid = opens.get(symbol)
            d = pos.decision
            if mid is None:
                yield self.unresolved_event(pos,t)
            elif mid<=d['stop']:
                yield self.close(pos,t,mid,'GAP_STOP')
            elif mid>=d['target']:
                yield self.close(pos,t,d['target'],'GAP_TARGET')
            elif pos.pending:
                yield self.close(pos,t,mid,'CLOSE_RULE')
            elif t>=pos.time+d['hours']*3600:
                yield self.close(pos,t,mid,'TIME')
            else:
                continue
            del self.positions[symbol]

    def entry(self,t,symbol,decision,opens):
        event = dict(event='NONFILL',symbol=symbol,id=decision['id'],time=t)
        mid = opens.get(symbol)
        if self.latency>=STEP:
            return event | {'reason':'EXPIRED','observed_at':t+self.latency}
        if not self.partition.contains_trade(t,decision['hours']):
            return event | {'reason':'BOUNDARY'}
        if mid is None:
            return event | {'reason':'MISSING_OPEN'}
        stop,target = decision['stop'],decision['target']
        buy = mid*(1+self.friction)
        if mid<=max(decision['invalidate'],stop) or mid>=target or not stop<buy<target:
            return event | {'reason':'INVALIDATED'}
        unit_loss = buy*(1+self.fee)-self.liquidation(stop)
        unit_reward = self.liquidation(target)-buy*(1+self.fee)
        if unit_loss<=0 or unit_reward<=0 or unit_reward<unit_loss:
            return event | {'reason':'NET_RISK_REWARD'}
        equity = self.equity(opens)
        if equity is None:
            return event | {'reason':'UNRESOLVED_EQUITY'}
        qty = min(D(500)/buy,max(D(0),equity)*D('.005')/unit_loss)
        fee = qty*buy*self.fee
        payment = qty*buy+fee
        if not qty:
            return event | {'reason':'RISK_BUDGET'}
        pos = Position(symbol,t,buy,qty,payment,qty*unit_loss,decision,mid,mid)
        if symbol in self.positions:
            return event | {'reason':'SYMBOL_CAP'},pos
        if len(self.positions)>=5:
            return event | {'reason':'POSITION_CAP'},pos
        if self.cash<payment:
            return event | {'reason':'CASH'},pos
        self.positions[symbol] = pos
        self.cash -= payment
        return dict(event='ENTRY',symbol=symbol,id=decision['id'],time=t,ref=mid,
                    buy=buy,qty=qty,turnover=qty*buy,fee=fee,risk=pos.estimated_risk,
                    marked_equity=equity,regime=decision['regime'])

    def path(self,t,bars,close_rules):
        for symbol,pos in list(self.positions.items()):
            if symbol not in bars:
                yield self.unresolved_event(pos,t)
            else:
                _,h,low,_ = bars[symbol]
                stop,target = pos.decision['stop'],pos.decision['target']
                if low<=stop:
                    yield self.close(pos,t+STEP,stop,'BOTH_STOP' if h>=target else 'STOP')
                elif h>=target:
                    yield self.close(pos,t+STEP,target,'TARGET')
                else:
                    pos.observe(low,h)
                    pos.pending = (symbol in close_rules)
                    continue
            del self.positions[symbol]
