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
            'https://github.com/XRPLF/xrpld','https://livenet.xrpl.org/',
            'https://github.com/XRPLF/xrpld/releases.atom','عرضه اولیه ثابت و سوزاندن کارمزد',
            'پرداخت و تغییر موجودی امانی',unlocks='آزادسازی امانی و قفل مجدد'),
]


# Keep unattended collection at its original scope unless --assets is supplied.
DEFAULT_COLLECTION = tuple(p['symbol'] for p in PROFILES)


def additional(symbol, name, fa, cmc, slug, coin, site, explorer, repo, supply,
               unlocks=None, *, network=None, contract=None, platform=None):
    item = profile(symbol, name, [fa], cmc, slug, coin, network or name, site, explorer,
                   'https://github.com/'+repo+'/releases.atom', supply,
                   'فعالیت و گردش توکن در شبکه مرجع' if contract else 'فعالیت شبکه و تغییر عرضه',
                   contract, platform, unlocks)
    item['reviewed'] = None  # Owner selection, no online identity review.
    return item


PROFILES.extend([
    additional('TRX','TRON','ترون',1958,'tron','tron','https://tron.network/','https://tronscan.org/',
               'tronprotocol/java-tron','پاداش بلوک و سوزاندن کارمزد'),
    additional('DOGE','Dogecoin','دوج کوین',74,'dogecoin','dogecoin','https://dogecoin.com/',
               'https://dogechain.info/','dogecoin/dogecoin','انتشار با پاداش استخراج'),
    additional('LTC','Litecoin','لایت کوین',2,'litecoin','litecoin','https://litecoin.org/',
               'https://blockchair.com/litecoin','litecoin-project/litecoin','پاداش استخراج با هاوینگ'),
    additional('SUI','Sui','سویی',20947,'sui','sui','https://sui.io/','https://suiscan.xyz/',
               'MystenLabs/sui','عرضه محدود و توزیع تدریجی','آزادسازی توکن'),
    additional('HBAR','Hedera','هدرا',4642,'hedera','hedera-hashgraph','https://hedera.com/',
               'https://hashscan.io/','hiero-ledger/hiero-consensus-node','عرضه محدود','توزیع خزانه'),
    additional('UNI','Uniswap','یونی سواپ',7083,'uniswap','uniswap','https://uniswap.org/',
               'https://etherscan.io/token/0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984',
               'Uniswap/governance','توکن حاکمیتی','تغییرات خزانه',network='Ethereum',
               contract='0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984',platform='ethereum'),
    additional('ICP','Internet Computer','اینترنت کامپیوتر',8916,'internet-computer','internet-computer',
               'https://internetcomputer.org/','https://dashboard.internetcomputer.org/',
               'dfinity/ic','پاداش و تبدیل به چرخه‌های محاسباتی','پایان قفل حاکمیتی'),
    additional('ARB','Arbitrum','آربیتروم',11841,'arbitrum','arbitrum','https://arbitrum.io/',
               'https://arbiscan.io/token/0x912CE59144191C1204E64559FE8253a0e49E6548',
               'OffchainLabs/nitro','توکن حاکمیتی','آزادسازی توکن',network='Arbitrum One',
               contract='0x912CE59144191C1204E64559FE8253a0e49E6548',platform='arbitrum-one'),
    additional('FIL','Filecoin','فایل کوین',2280,'filecoin','filecoin','https://filecoin.io/',
               'https://filfox.info/','filecoin-project/lotus','پاداش ذخیره‌سازی و وثیقه','آزادسازی وثیقه و پاداش'),
    additional('VET','VeChain','وی چین',3077,'vechain','vechain','https://vechain.org/',
               'https://explore.vechain.org/','vechain/thor','تفکیک VET از توکن کارمزد VTHO',network='VeChainThor'),
    additional('SEI','Sei','سی',23149,'sei','sei-network','https://www.sei.io/',
               'https://seiscan.io/','sei-protocol/sei-chain','توزیع تدریجی','آزادسازی توکن'),
    additional('TIA','Celestia','سلستیا',22861,'celestia','celestia','https://celestia.org/',
               'https://celenium.io/','celestiaorg/celestia-app','انتشار و پاداش سهام‌گذاری','آزادسازی توکن'),
])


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


def explorer_api(p):
    host = {'ethereum':'eth', 'arbitrum-one':'arbitrum'}[p['platform']]
    return f"https://{host}.blockscout.com/api/v2/tokens/{p['contract']}"


def matches_network(p, chain):
    names = {'ethereum': {'eth','ethereum','erc20'},
             'arbitrum-one': {'arb','arbitrum','arbitrum one','arbitrum-one','arbitrumone'}}
    return any(str(chain.get(field,'')).lower() in names[p['platform']]
               for field in ('chainId','chainName'))


def request_assets(prompt):
    """Only explicit comma lists are batches. Never mine a sentence for tickers."""
    text = normalize(prompt)
    text = re.sub(r'^(?:تحلیل(?: جامع)?|analyze)\s*[:：]\s*', '', text)
    text = text.removesuffix(' را تحلیل کن')
    labels = re.split('[,،]', text)
    if len(labels) > LIMIT or any(not item.strip() for item in labels):
        raise ValueError('INVALID_ASSET_LIST')
    unique = {}
    for item in labels:
        label = item.strip()
        asset = lookup(label)
        unique.setdefault(asset['symbol'] if asset else label, label)
    return list(unique.values())
