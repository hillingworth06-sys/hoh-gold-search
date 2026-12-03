import asyncio, json, math, os, re, html, time, datetime as dt, traceback
from urllib.parse import quote
import sys
from judge import judge, candidate, clean

BASE = 'https://www.easyliveauction.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('DATA_DIR') or os.path.join(HERE, 'data')
DEADLINE = {'t': None}  # stop fetching after this (monotonic seconds) so the job always finishes and saves
LOTS_F = os.path.join(DATA, 'lots.json')
DET_F = os.path.join(DATA, 'details.json')
META_F = os.path.join(DATA, 'meta.json')
CONC = 6
PACE = {'gap': 0.15, 'next': 0.0, 'pause_until': 0.0, 'blocks': 0}
CATS_F = os.path.join(DATA, 'catalogues.json')

TERMS = """9ct chain|heavy 9ct|curb chain|belcher chain|9ct heavy|heavy yellow metal|9ct gold chain|9ct bracelet|9ct gold bracelet|gold curb|gold belcher|rope chain|figaro|byzantine|gold bracelet|yellow metal chain|yellow metal bracelet|gold chain|heavy gold|9 carat|9k|identity bracelet|gate bracelet|fancy link|fetter|flat link|cuban|prince of wales|box chain|heavy chain|heavy bracelet|scrap gold|albert chain|double albert|watch chain|gents bracelet|link bracelet|anchor chain|trace chain|bark|mariner|bismark|hollow|gold necklace|gold link|nine carat|gold scrap|chain necklace|neck chain|gents chain|t-bar|solid gold|heavy link|chunky|belcher|yellow gold|bangle|heavy|weight|9ct curb|9ct belcher|9ct rope|9ct figaro|9ct byzantine|9ct albert|9ct fancy link|9ct necklace|9ct necklet|yellow metal curb|yellow metal belcher|unmarked gold|tested gold|assessed as 9ct|tests as 9ct|stamped 375|marked 375|hallmarked 9ct|9ct bangle|gross weight|approx weight|gate link|king link|hollow curb|solid curb|gents 9ct|mens 9ct|fob chain|guard chain|muff chain|longuard|scrap|oddments""".split('|')
BIG = ['9ct', '9ct gold', '9 ct', 'bracelet', 'grams', 'chain', 'necklace', 'gold', 'curb', 'yellow metal', '375']
SORTS = ['', 'hiest', 'lowest', 'newest', 'auctiondate']

status = {'running': False, 'stage': 'idle', 'done': 0, 'total': 0, 'message': '', 'started': None,
          'finished': None, 'removed': 0, 'added': 0, 'kept': 0, 'error': None}


def load(f, default):
    try:
        with open(f) as fh:
            return json.load(fh)
    except Exception:
        return default


def save(f, obj):
    tmp = f + '.tmp'
    with open(tmp, 'w') as fh:
        json.dump(obj, fh)
    os.replace(tmp, f)


sem = None


async def pace():
    loop = asyncio.get_running_loop()
    while True:
        now = loop.time()
        if now < PACE['pause_until']:
            await asyncio.sleep(PACE['pause_until'] - now)
            continue
        if now >= PACE['next']:
            PACE['next'] = now + PACE['gap']
            return
        await asyncio.sleep(PACE['next'] - now)


EXE = '/home/user/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome'
BR = {'pw': None, 'browser': None, 'page': None}
JS_FETCH = """async(u)=>{try{const r=await fetch(u,{credentials:'include'});return [r.status, r.status==200? await r.text():'']}catch(e){return [0,'']}}"""


async def browser_open():
    from playwright.async_api import async_playwright
    BR['pw'] = await async_playwright().start()
    kw = {'executable_path': EXE} if os.path.exists(EXE) else {}
    BR['browser'] = await BR['pw'].chromium.launch(headless=True, args=['--disable-blink-features=AutomationControlled', '--no-sandbox'], **kw)
    ctx = await BR['browser'].new_context(user_agent=UA.replace('124.0', '147.0.0.0'), locale='en-GB')
    BR['page'] = await ctx.new_page()
    await warm()


async def warm():
    pg = BR['page']
    try:
        await pg.goto(BASE + '/catalogue/?searchTerm=9ct&searchOption=3', wait_until='domcontentloaded', timeout=60000)
        for _ in range(20):
            if 'moment' not in (await pg.title()).lower():
                break
            await asyncio.sleep(2)
    except Exception:
        pass


async def browser_close():
    try:
        if BR['browser']:
            await BR['browser'].close()
        if BR['pw']:
            await BR['pw'].stop()
    except Exception:
        pass
    BR.update(pw=None, browser=None, page=None)


async def fetch(url, tries=6):
    async with sem:
        for i in range(tries):
            if DEADLINE['t'] and asyncio.get_running_loop().time() > DEADLINE['t']:
                status['message'] = 'Time limit reached, saving what was found'
                return None
            await pace()
            try:
                code, body = await BR['page'].evaluate(JS_FETCH, url)
                code = str(code)
                if code == '200':
                    return body
                if code == '404':
                    return ''
                if code in ('429', '403', '503'):
                    loop = asyncio.get_running_loop()
                    PACE['blocks'] += 1
                    PACE['gap'] = min(3.0, PACE['gap'] * 1.4)
                    if loop.time() > PACE['pause_until']:
                        PACE['pause_until'] = loop.time() + 20
                        status['message'] = 'Site asked us to slow down, pausing briefly'
                        await warm()
                    continue
            except Exception:
                pass
            await asyncio.sleep(1.5 * (i + 1))
        return None


CARD_SPLIT = re.compile(r'class="[^"]*\bgrid-lot\b(?!-)[^"]*"')


def parse_cards(t):
    out = []
    idx = [m.start() for m in CARD_SPLIT.finditer(t)] + [len(t)]
    for a, b in zip(idx, idx[1:]):
        c = t[a:b]
        m = re.search(r'href="(/catalogue/lot/([0-9a-f]{32})/[0-9a-f]+/[^"?]+/)', c)
        if not m:
            continue
        img = re.search(r'<img[^>]+src="([^"]+)"', c)
        ps = re.findall(r'<p[^>]*>(.*?)</p>', c, re.S)
        snippet = clean(ps[0]) if ps else ''
        info = ' | '.join(x for x in (clean(p) for p in ps[1:]) if x)
        house = re.search(r'href="/auctioneers/[^"]+"[^>]*>([^<]+)<', c)
        lot = re.search(r'<h4>\s*<a[^>]*>([^<]+)<', c)
        out.append(dict(id=m.group(2), url=BASE + m.group(1), img=img.group(1) if img else '', snippet=snippet,
                        info=info, house=clean(house.group(1)) if house else '', lotno=clean(lot.group(1)) if lot else ''))
    return out


def parse_detail(t):
    v = {k: html.unescape(x).strip() for k, x in re.findall(r'<var class="(atc_\w+)">\s*([^<]*?)\s*</var>', t)}
    d = re.search(r'<p[^>]*class="[^"]*translate[^"]*"[^>]*>(.*?)</p>', t, re.S)
    desc = clean(d.group(1)) if d else ''
    if not desc:
        d = re.search(r'<h1[^>]*lot-desc-h1[^>]*>(.*?)</h1>', t, re.S)
        desc = clean(d.group(1)) if d else ''
    cat = re.search(r'href="(/catalogue/[0-9a-f]{32}/[0-9a-f]+/[^"/?]+/)"', t)
    est = re.search(r'Estimate\s*(?:&pound;|£)\s*[\d,]+\s*-\s*(?:&pound;|£)\s*[\d,]+', t)
    sold = bool(re.search(r'<strong>\s*(?:Hammer|Unsold|Not Sold|Passed|Withdrawn|Sold)\s*</strong>', t, re.I))
    return dict(sold=sold, desc=desc, title=v.get('atc_title', ''), start=v.get('atc_date_start', ''), end=v.get('atc_date_end', ''),
                loc=v.get('atc_location', ''), cat=cat.group(1) if cat else '', est=clean(est.group(0)) if est else '')


def pdate(s):
    for f in ('%d %b %Y', '%d %B %Y'):
        try:
            return dt.datetime.strptime(s.strip(), f).date()
        except Exception:
            pass
    return None


def sell_info(info, det, today):
    m = re.search(r'End Date:\s*(\d{1,2} \w+ \d{4})', info)
    if m and pdate(m.group(1)):
        d = pdate(m.group(1))
        return d.isoformat(), 'Closes: ' + d.strftime('%a %-d %b %Y')
    if 'Time Left' in info:
        return today.isoformat(), 'Closes: today (' + today.strftime('%a %-d %b %Y') + ')'
    m = re.search(r'Start Date:\s*(\d{1,2} \w+ \d{4})', info)
    if m and pdate(m.group(1)):
        d = pdate(m.group(1))
        return d.isoformat(), 'Auction day: ' + d.strftime('%a %-d %b %Y')
    e = (det.get('end') or '')[:10]
    if e:
        d = dt.date.fromisoformat(e)
        return e, 'Ends: ' + d.strftime('%a %-d %b %Y')
    return '', ''


def ended(det, now):
    if det.get('sold'):
        return True  # lot page shows a hammer price / unsold: the sale is over
    e = det.get('end') or ''
    try:
        return dt.datetime.fromisoformat(e) < now
    except Exception:
        return False


def set_stage(stage, total=0, msg=''):
    status.update(stage=stage, done=0, total=total, message=msg)
    print(dt.datetime.now().strftime('%H:%M:%S'), stage, total, msg, flush=True)


async def tick(coro):
    try:
        return await coro
    finally:
        status['done'] += 1


async def run_refresh():
    global sem
    sem = asyncio.Semaphore(CONC)
    PACE.update(gap=0.15, next=0.0, pause_until=0.0, blocks=0)
    now = dt.datetime.now()
    today = now.date()
    status.update(running=True, started=now.isoformat(timespec='seconds'), finished=None, removed=0, added=0, kept=0, error=None)
    try:
        set_stage('Starting browser', 1)
        await browser_open()
        lots = load(LOTS_F, [])
        det = load(DET_F, {})

        # 1. drop ended lots
        set_stage('Checking which saved lots have ended', len(lots))

        async def check(l):
            t = await fetch(l['url'])
            if t:
                full = l['url'].split('/catalogue/lot/')[1].split('/')[0]
                det[full] = parse_detail(t)
                return full
            return None
        fulls = await asyncio.gather(*[tick(check(l)) for l in lots])
        keep = []
        for l, full in zip(lots, fulls):
            d = det.get(full) if full else None
            past = bool(l.get('sd')) and l['sd'] < today.isoformat()
            if d and (d.get('sold') or d.get('end')):
                gone = ended(d, now)
            else:
                # lot page missing or no longer shows an end date (sale finished) -> use the sale date
                gone = past
            if gone:
                continue
            l.pop('isNew', None)
            keep.append(l)
        status['removed'] = len(lots) - len(keep)
        known = {l['url'].split('/catalogue/lot/')[1].split('/')[0] for l in keep}

        # 2. searches
        cards = {}
        jobs = [(t, '') for t in TERMS + BIG]
        set_stage('Searching (first pages)', len(jobs))

        def surl(term, sort, page):
            u = f'{BASE}/catalogue/?searchTerm={quote(term)}&searchOption=3&currentPage={page}'
            return u + (f'&sortBy={sort}' if sort else '')

        async def first(term, sort):
            t = await fetch(surl(term, sort, 1))
            if not t:
                return 0
            for c in parse_cards(t):
                cards.setdefault(c['id'], c)
            m = re.search(r'([0-9,]+) Lots', t)
            return int(m.group(1).replace(',', '')) if m else 0
        totals = await asyncio.gather(*[tick(first(t, s)) for t, s in jobs])
        extra = [(t, so) for (t, s), n in zip(jobs, totals) if n > 3000 for so in SORTS[1:]]
        if extra:
            set_stage('Searching (extra sort orders for big terms)', len(extra))
            totals += await asyncio.gather(*[tick(first(t, so)) for t, so in extra])
            jobs += extra
        more = []
        for (t, s), n in zip(jobs, totals):
            for p in range(2, min(50, math.ceil(n / 60)) + 1):
                more.append(surl(t, s, p))
        set_stage('Searching (more result pages)', len(more))

        async def page(u):
            t = await fetch(u)
            if t:
                for c in parse_cards(t):
                    cards.setdefault(c['id'], c)
        await asyncio.gather(*[tick(page(u)) for u in more])
        status['message'] = f'{len(cards)} lots seen in searches'

        # 3. details for candidates
        async def details(ids):
            todo = [i for i in ids if i not in det]
            set_stage('Reading lot descriptions', len(todo), status['message'])

            async def one(i):
                t = await fetch(cards[i]['url'])
                if t:
                    det[i] = parse_detail(t)
            await asyncio.gather(*[tick(one(i)) for i in todo])
            save(DET_F, det)

        cand = [i for i, c in cards.items() if candidate(c['snippet']) and i not in known]
        await details(cand)

        def hits_from(ids):
            res = {}
            for i in ids:
                d = det.get(i)
                if not d or i in known:
                    continue
                r = judge(d.get('desc') or cards[i]['snippet'])
                if r and not ended(d, now):
                    res[i] = r
            return res
        hits = hits_from(cand)

        # 4. browse full catalogues of auctions with hits
        cats = set()
        browsed = load(CATS_F, {})
        for i in list(hits) + list(known):
            c = det.get(i, {}).get('cat')
            if c and browsed.get(c, '') < (today - dt.timedelta(days=3)).isoformat():
                cats.add(c)
        set_stage('Browsing full auction catalogues', len(cats))
        cpages = []

        async def cfirst(c):
            t = await fetch(BASE + c)
            if not t:
                return
            for x in parse_cards(t):
                cards.setdefault(x['id'], x)
            m = re.search(r'([0-9,]+) Lots', t)
            n = int(m.group(1).replace(',', '')) if m else 0
            for p in range(2, math.ceil(n / 60) + 1):
                cpages.append(f'{BASE}{c}?currentPage={p}')
        await asyncio.gather(*[tick(cfirst(c)) for c in cats])
        set_stage('Browsing full auction catalogues (all pages)', len(cpages))
        await asyncio.gather(*[tick(page(u)) for u in cpages])
        if not (DEADLINE['t'] and asyncio.get_running_loop().time() > DEADLINE['t']):
            for c in cats:
                browsed[c] = today.isoformat()
        save(CATS_F, browsed)
        cand2 = [i for i, c in cards.items() if candidate(c['snippet']) and i not in known and i not in det]
        await details(cand2)
        hits.update(hits_from(cand2))

        # 5. merge
        set_stage('Saving results', 1)
        new = []
        for i, (cat, w, note) in hits.items():
            c, d = cards[i], det[i]
            sd, when = sell_info(c['info'], d, today)
            if (sd and sd < today.isoformat()) or 'Hammer' in c['info']:
                continue
            m = re.search(r'(Current Bid|Starting Bid):\s*([^|]+)', c['info'])
            bid = (m.group(1) + ': ' + m.group(2).strip()) if m else ''
            me = re.search(r'Estimate\s*£[\d,]+\s*-\s*£[\d,]+', c['info'])
            est = d.get('est') or (me.group(0) if me else ('No estimate' if 'No Estimate' in c['info'] else ''))
            new.append(dict(id=i[:8], cat=cat, w=w, desc=d['desc'], url=c['url'], img=c['img'],
                            big=c['img'].replace('_PREVIEW', ''), house=d.get('loc') or c['house'], sale=d.get('title', ''),
                            lot=c['lotno'], start=(d.get('start') or '')[:10], when=when, est=est, bid=bid, note=note,
                            sd=sd, added=today.isoformat(), isNew=True))
        result = keep + new
        save(LOTS_F, result)
        save(DET_F, det)
        status.update(added=len(new), kept=len(keep))
        meta = {'last_refresh': dt.datetime.now().isoformat(timespec='seconds'), 'removed': status['removed'],
                'added': len(new), 'kept': len(keep), 'seen': len(cards)}
        save(META_F, meta)
        set_stage('done', 0, f"Removed {status['removed']} ended, added {len(new)} new, {len(result)} total")
    except Exception as e:
        status['error'] = 'The scan stopped unexpectedly: ' + repr(e)
        status['stage'] = 'error'
        traceback.print_exc()
    finally:
        await browser_close()
        status['running'] = False
        status['finished'] = dt.datetime.now().isoformat(timespec='seconds')


def main():
    hours = float(os.environ.get('MAX_HOURS', '5'))
    async def go():
        DEADLINE['t'] = asyncio.get_running_loop().time() + hours * 3600
        await run_refresh()
    asyncio.run(go())
    print(json.dumps(status, indent=1))
    if status.get('error'):
        sys.exit(1)


if __name__ == '__main__':
    main()
