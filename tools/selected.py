"""Owner-maintained market identity. Never infer membership from moving ranks."""
import re

LIMIT = 20
LINK = '0x514910771AF9Ca656af840dff83E8264EcF986CA'


def profile(symbol, name, aliases, cmc, slug, coin, network, official, explorer,
            releases, supply, focus, contract=None, platform=None, unlocks=None):
    return dict(symbol=symbol, name=name, aliases=aliases, cmc_id=cmc,
                cmc_url=f'https://coinmarketcap.com/currencies/{slug}/', reviewed='2026-12-21',
                coingecko=coin, coinmetrics=symbol.lower(), network=network,
                kind='token' if contract else 'native', contract=contract, platform=platform,
                scope='reference network only, no wrapped, bridged or pegged substitutes',
                official=official, explorer=explorer, official_feed=releases,
                supply_model=supply, focus=focus, unlocks=unlocks,
                spot=symbol+'-USDT', benchmark='ETH' if symbol=='BTC' else 'BTC')


PROFILES = [
    profile('BTC','Bitcoin',['بیت کوین','بیتکوین','XBT'],1,'bitcoin','bitcoin','Bitcoin',
            'https://github.com/bitcoin/bitcoin','https://mempool.space/',
            'https://bitcoincore.org/en/rss.xml','پاداش استخراج با هاوینگ و سقف ۲۱ میلیون',
            'کارمزد، انتقال و تقاضای فضای بلوک'),
    profile('ETH','Ether',['Ethereum','اتریوم','اتر'],1027,'ethereum','ethereum','Ethereum',
            'https://github.com/ethereum/go-ethereum','https://etherscan.io/',
            'https://blog.ethereum.org/feed.xml','انتشار اعتبارسنجی در برابر سوزاندن کارمزد پایه',
            'کارمزد، سهام‌گذاری و ارزش قفل‌شده'),
    profile('SOL','Solana',['سولانا','سول'],5426,'solana','solana','Solana',
            'https://solana.com/docs','https://explorer.solana.com/',
            'https://solana.com/news/rss.xml','تورم و پاداش سهام‌گذاری',
            'عرضه نهایی، تورم و فعالیت شبکه',unlocks='تغییر عرضه قفل‌شده و واگذاری‌ها'),
    profile('BNB','BNB',['Binance Coin','بایننس کوین','بی ان بی','بی‌ان‌بی'],1839,'bnb','binancecoin',
            'BNB Smart Chain','https://docs.bnbchain.org/bnb-smart-chain/','https://bscscan.com/',
            'https://www.bnbchain.org/en/blog/rss/','سوزاندن خودکار و بخشی از کارمزد',
            'سوزاندن و استفاده از BSC'),
    profile('ADA','Cardano',['کاردانو','آدا','ادا'],2010,'cardano','cardano','Cardano',
            'https://cardano.org/','https://cardanoscan.io/',
            'https://github.com/IntersectMBO/cardano-node/releases.atom',
            'پرداخت پاداش از ذخایر محدود و کارمزد','انتقال، ذخایر و تفویض سهام'),
    profile('LINK','Chainlink',['Chain Link','چین لینک','چینلینک','لینک'],1975,'chainlink','chainlink',
            'Ethereum','https://github.com/smartcontractkit/documentation/blob/main/src/content/resources/link-token-contracts.mdx',
            'https://etherscan.io/token/'+LINK,'https://blog.chain.link/feed/',
            'عرضه ثابت یک میلیارد، توزیع از ذخایر','انتقال خود توکن و توزیع ذخایر، مستقل از فعالیت عمومی اتریوم',
            LINK,'ethereum','ورود ذخایر به گردش'),
    profile('XRP','XRP',['Ripple','ریپل','ایکس آر پی','ایکس ار پی'],52,'xrp','ripple','XRP Ledger',
            'https://github.com/XRPLF/rippled','https://livenet.xrpl.org/',
            'https://github.com/XRPLF/rippled/releases.atom','عرضه اولیه ثابت و سوزاندن کارمزد',
            'پرداخت و تغییر موجودی امانی',unlocks='آزادسازی امانی و قفل مجدد'),
]


def normalize(name):
    return ' '.join(name.casefold().replace('ي','ی').replace('ك','ک').replace('‌',' ').split())


def index(profiles):
    if len(profiles)>LIMIT:
        raise ValueError('OWNER_LIMIT')
    names={}
    for field in ('symbol','cmc_id','coingecko'):
        if len({p[field] for p in profiles})!=len(profiles):
            raise ValueError('DUPLICATE_ID')
    for p in profiles:
        if bool(p['contract'])!=bool(p['platform']) or not re.fullmatch('[A-Z0-9]{1,20}',p['symbol']):
            raise ValueError('PROFILE')
        for label in [p['name'],p['symbol'],p['symbol']+'USDT',*p['aliases']]:
            if names.setdefault(normalize(label),p)!=p:
                raise ValueError('AMBIGUOUS_ALIAS')
    return names


NAMES=index(PROFILES)
REGISTRY={p['symbol']:p for p in PROFILES}


def lookup(asset):
    name=normalize(asset)
    if name.endswith(('/usdt','-usdt')):
        name=name[:-5]
        if name.endswith('usdt'):
            return None
    return NAMES.get(name)
