"""Independent, fixture-only conformance checks for the prescribed 15m research."""
import json
import unittest
from decimal import Decimal as D, localcontext
from research.pullback15 import core as m
from research.pullback15 import input as source


def bar(t, o='100', h='100.25', l='99.75', c='100', v='1'):
    return m.Bar(t, *(D(x) for x in (o,h,l,c,v)))


def bars_for_day(overrides=None):
    overrides=overrides or {}
    return [overrides.get(t,bar(t)) for t in range(m.STEP,m.DAY+m.STEP,m.STEP)]


def replay(overrides=None, events=None, side=1):
    seq=bars_for_day(overrides)
    f={b.end:((),(),D(2)) for b in seq}
    for t,hit in (events or {}).items():
        f[t]=(hit,hit,D(2))
    regimes={b.end:'UP4' for b in seq}
    return m.simulate({'BTC':seq},{'BTC':f},{'BTC':regimes},0,m.DAY,'B',side,D(1))


class PullbackIndependent(unittest.TestCase):
    def setUp(self):
        self.ctx=localcontext(m.CTX)
        self.ctx.__enter__()
    def tearDown(self):
        self.ctx.__exit__(None,None,None)

    def test_partitions_and_embargo(self):
        self.assertEqual(m.phase_bounds('development'),(1767052800,1785974400))
        self.assertEqual(m.phase_bounds('validation'),(1785974400,1792281600))
        for phase,slots in [('development',20975),('validation',6959)]:
            a,z=m.phase_bounds(phase)
            self.assertEqual(sum(m.actionable(t,a,z) for t in range(a,z+m.STEP,m.STEP)), slots)
            self.assertFalse(m.actionable(z-43200,a,z))
            self.assertTrue(m.actionable(z-43200-m.STEP,a,z))
            self.assertFalse(m.actionable(a,a,z))
        with self.assertRaises(ValueError): m.phase_bounds('holdout')

    def test_ohlc_reject_and_duplicate(self):
        for args in [(900,'100','101','0','100','1'),(901,'100','101','99','100','1'),
                     (900,'100','101','99','102','1'),(900,'100','101','99','100','-1'),
                     (900,'100','NaN','99','100','1')]:
            with self.subTest(args=args), self.assertRaises(ValueError): bar(*args)
        with self.assertRaises(ValueError): m.features([bar(900),bar(900)])
        with self.assertRaises(ValueError): m.features([bar(900),bar(2700)])

    def test_wilder_seed_and_direction(self):
        for slope,expected_rsi,expected_adx in [(0,50,0),(1,100,100),(-1,0,100)]:
            seq=[bar(900*(i+1),str(100+i*slope),str(101+i*slope),
                     str(99+i*slope),str(100+i*slope)) for i in range(60)]
            f=m.features(seq)
            self.assertIsNone(f[13][3]); self.assertEqual(f[14][3],expected_rsi)
            self.assertIsNone(f[13][-1]); self.assertEqual(f[14][-1],2)
            self.assertIsNone(f[26][4]); self.assertEqual(f[27][4],expected_adx)
            self.assertEqual(f[-1][-1],2)
            if slope==0: self.assertEqual(f[-1][:3],(D(100),)*3)
            else: self.assertEqual(f[-1][0]>f[-1][1]>f[-1][2],slope>0)

    def test_sma_seed(self):
        values=list(map(D,range(1,11)))
        f=m.smooth(values,9,True)
        self.assertEqual(f[:8],[None]*8)
        self.assertEqual(f[8],5)
        self.assertEqual(f[9],6)

    def test_prefix_and_warmup(self):
        seq=[bar(900*(i+1),str(100+i%7),str(102+i%7),str(98+i%7),str(100+i%7)) for i in range(620)]
        full=m.features(seq)
        self.assertEqual(full[:610],m.features(seq[:610]))
        variant=m.signals(seq,'C')
        self.assertNotIn(seq[598].end,variant)
        self.assertIn(seq[599].end,variant)
        seq[-1]=bar(seq[-1].end,'10000','10001','9999','10000')
        self.assertEqual(m.features(seq)[:-1],full[:-1])

    def test_raw_long_and_confirmed_variant(self):
        prev=bar(900,'103','105','101','102')
        now=bar(1800,'104','106','103','105')
        pf=(D(103),D(101),D(99),D(55),D(30),D(2))
        f=(D(104),D(102),D(100),D(60),D(26),D(2))
        for v in m.VARIANTS: self.assertTrue(m.predicates(prev,now,pf,f,v,1))
        self.assertFalse(m.predicates(prev,now,pf,f,'A',-1))
        pf2=(D(101),*pf[1:])
        self.assertTrue(m.predicates(prev,now,pf2,f,'B',1))
        self.assertFalse(m.predicates(prev,now,pf2,f,'C',1))
        for i,value in [(0,102),(1,100),(3,50),(4,25)]:
            g=list(f); g[i]=D(value)
            self.assertFalse(m.predicates(prev,now,pf,tuple(g),'A',1))

    def test_raw_short_and_confirmed_variant(self):
        prev=bar(900,'97','99','95','98')
        now=bar(1800,'96','97','94','95')
        pf=(D(97),D(99),D(101),D(45),D(30),D(2))
        f=(D(96),D(98),D(100),D(40),D(26),D(2))
        for v in m.VARIANTS: self.assertTrue(m.predicates(prev,now,pf,f,v,-1))
        self.assertFalse(m.predicates(prev,now,pf,f,'A',1))
        pf2=(D(99),*pf[1:])
        self.assertTrue(m.predicates(prev,now,pf2,f,'A',-1))
        self.assertFalse(m.predicates(prev,now,pf2,f,'C',-1))
        for i,value in [(0,98),(1,100),(3,50),(4,25)]:
            g=list(f); g[i]=D(value)
            self.assertFalse(m.predicates(prev,now,pf,tuple(g),'A',-1))

    def test_prices_costs_and_cap_long(self):
        pa=m.entry_calc('BTC',1,900,D(100),D(2),'A',D(1),D(10000),'UP4')
        pb=m.entry_calc('BTC',1,900,D(100),D(2),'B',D(1),D(10000),'UP4')
        self.assertEqual((pa.entry,pa.stop,pa.target,pb.target),(D('100.1'),D('98.098'),D('106.1'),D('104.104')))
        self.assertEqual(pa.qty*pa.entry,D(500))
        for p,ref,expect in [(pa,pa.stop,'-11.479510'),(pa,pa.target,'28.41061988011988011988'),
                             (pb,pb.target,'18.460520')]:
            r=m.settlement(p,ref,D(1))
            self.assertAlmostEqual(r['net'],D(expect),places=19)
            self.assertAlmostEqual(r['gross']-r['costs'],r['net'],places=24)
            self.assertEqual(r['friction'],r['spread']+r['slippage'])

    def test_prices_costs_and_cap_short(self):
        pa=m.entry_calc('BTC',-1,900,D(100),D(2),'A',D(1),D(10000),'DOWN4')
        pb=m.entry_calc('BTC',-1,900,D(100),D(2),'B',D(1),D(10000),'DOWN4')
        self.assertEqual((pa.entry,pa.stop,pa.target,pb.target),(D('99.9'),D('101.898'),D('93.9'),D('95.904')))
        self.assertAlmostEqual(pa.qty*pa.entry,D(500),places=25)
        for p,ref,expect in [(pa,pa.stop,'-11.520510'),(pa,pa.target,'28.58962012012012012012'),
                             (pb,pb.target,'18.539520')]:
            r=m.settlement(p,ref,D(1))
            self.assertAlmostEqual(r['net'],D(expect),places=19)
            self.assertAlmostEqual(r['gross']-r['costs'],r['net'],places=24)

    def test_same_targets_without_cap(self):
        for side in (1,-1):
            self.assertEqual(m.levels(D(100),D(1),'A',side),m.levels(D(100),D(1),'B',side))
            self.assertEqual(m.levels(D(100),D(2),'B',side),m.levels(D(100),D(2),'C',side))

    def test_gates_sizing_and_tiny_target(self):
        self.assertEqual(m.entry_calc('BTC',1,900,D(100),D('.05'),'B',D(1),D(10000),'UP4'),'LEVEL_GEOMETRY')
        self.assertEqual(m.entry_calc('BTC',1,900,D(100),D('.2'),'B',D(1),D(10000),'UP4'),'NET_RISK_REWARD')
        p=m.entry_calc('BTC',1,900,D(100),D(2),'B',D(1),D(100),'UP4')
        self.assertLessEqual(p.risk,D('.5'))
        self.assertLess(p.qty*p.entry,D(500))

    def test_both_hit_and_gap_priority(self):
        for side in (1,-1):
            p=m.entry_calc('BTC',side,900,D(100),D(2),'A',D(1),D(10000),'UP4')
            ambiguous=bar(1800,'100','107','93','100')
            self.assertEqual(m.intrabar(p,ambiguous),(p.stop,'BOTH_STOP'))
            p.pending=True
            gap=p.stop-side
            self.assertEqual(m.gap_or_pending(p,gap),(gap,'GAP_STOP'))
            self.assertEqual(m.gap_or_pending(p,p.target+side),(p.target,'GAP_TARGET'))
            self.assertEqual(m.gap_or_pending(p,D(100)),(D(100),'OPPOSITE'))

    def test_signal_next_open_no_overlap(self):
        met,trades,marks=replay({2700:bar(2700,'101','101.25','100.75','101')},
                              {900:(1,),1800:(1,),2700:(-1,)})
        self.assertEqual(met['signals'],2)
        self.assertEqual(met['nonfills'],{'SYMBOL_CAP':1})
        self.assertEqual(len(trades),1)
        self.assertEqual((trades[0]['signal_at'],trades[0]['entry_at'],trades[0]['exit_at'],
                          trades[0]['exit_reason'],trades[0]['holding_minutes']),(900,900,2700,'OPPOSITE',30))
        self.assertEqual(trades[0]['exit_ref'],100)
        self.assertAlmostEqual(marks[-1][1],D(10000)+trades[0]['net'],places=24)

    def test_boundary_no_forced_exit_and_embargo(self):
        met,trades,marks=replay(events={900:(1,),m.DAY-43200:(1,)})
        self.assertEqual(met['signals'],1)
        self.assertEqual(met['unresolved'],1)
        self.assertEqual(trades,[])
        self.assertIn('UNRESOLVED',m.gate(met,100))
        self.assertLess(marks[-1][1],D(10000))

    def test_short_cash_reconciliation_and_no_live_exposure(self):
        met,trades,marks=replay({2700:bar(2700,'96','100','95','96')},
                              {900:(-1,)},side=-1)
        self.assertEqual(len(trades),1)
        self.assertEqual(trades[0]['exit_reason'],'TARGET')
        self.assertGreater(trades[0]['net'],D(0))
        self.assertAlmostEqual(marks[-1][1],D(10000)+trades[0]['net'],places=24)

    def test_post_stop_only_later_bars(self):
        seq=[bar(900),bar(1800,'100','110','90','100'),
             bar(2700),bar(3600),bar(4500),bar(5400,'100','107','99','100'),bar(6300)]
        p=m.entry_calc('BTC',1,900,D(100),D(2),'A',D(1),D(10000),'UP4')
        result=m.post_stop(p,seq,1,6300)
        self.assertEqual(result,{'post_stop_3':False,'post_stop_5':True})
        self.assertEqual(m.post_stop(p,seq,1,4500),{'post_stop_3':False,'post_stop_5':None})

    def test_no_trades_undefined(self):
        met=m.summarize([],[(m.DAY,D(10000))],0,0,{},[])
        self.assertIsNone(met['win_rate']); self.assertIsNone(met['profit_factor'])
        self.assertIsNone(met['expectancy']); self.assertEqual(met['daily_mean'],0)
        self.assertEqual(m.gate(met,100),['TRADE_FLOOR','NONPOSITIVE_OR_UNDEFINED_MEAN'])

    def test_provider_rows_reverse_and_no_substitute(self):
        def row(t):
            return [str(t),'100','101','102','99','3','300']
        good={'code':'200000','data':[row(900),row(0)]}
        seq=source.parse(json.dumps(good).encode(),0,1800)
        self.assertEqual([x.end for x in seq],[900,1800])
        self.assertEqual((seq[0].h,seq[0].l,seq[0].c,seq[0].v),(D(102),D(99),D(101),D(3)))
        for data in [[row(0),row(900)],[row(900),row(900)],[row(900)]]:
            with self.assertRaises(ValueError):
                source.parse(json.dumps({'code':'200000','data':data}).encode(),0,1800)
        windows=list(source.windows())
        self.assertEqual(set(x[0] for x in windows),{'BTC','ETH','BNB'})
        for symbol in ('BTC','ETH','BNB'):
            pages=[x[1:] for x in windows if x[0]==symbol]
            self.assertEqual(pages[0][0],m.START); self.assertEqual(pages[-1][1],m.VAL_END)
            self.assertTrue(all(x[1]==y[0] for x,y in zip(pages,pages[1:])))

if __name__=='__main__': unittest.main()
