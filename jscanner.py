"""Daily scan for gold rings & earrings on Easy Live Auction.

Writes data/jewellery.json (the list shown on jewellery.html) and data/jmeta.json.
Ranking against eBay sold data happens in the page itself using data/ebay_demand.json,
so the eBay table can be updated on its own without re-running this scan.

Uses the same Playwright browser + polite pacing as scanner.py.
"""
import asyncio, json, math, os, re, sys, datetime as dt, traceback
from urllib.parse import quote
import scanner as S
from jewel import candidate, classify

DATA = S.DATA
J_F = os.path.join(DATA, 'jewellery.json')
JDET_F = os.path.join(DATA, 'jdetails.json')
JMETA_F = os.path.join(DATA, 'jmeta.json')

TERMS = """gold ring|9ct ring|9ct gold ring|18ct ring|18ct gold ring|14ct ring|14ct gold ring|22ct ring|22ct gold ring|gold earrings|9ct earrings|18ct earrings|14ct earrings|gold hoop earrings|hoop earrings|creole earrings|gold studs|stud earrings|diamond earrings|drop earrings|huggie|sleeper earrings|gold signet|signet ring|sovereign ring|gypsy ring|gents ring|gents gold ring|mens ring|gents signet|wedding band|wedding ring|gold band|22ct wedding|keeper ring|eternity ring|half eternity|solitaire ring|diamond solitaire|three stone ring|trilogy ring|five stone ring|half hoop ring|cluster ring|diamond ring|sapphire ring|ruby ring|emerald ring|dress ring|gem set ring|opal ring|white gold ring|rose gold ring|yellow gold ring|nugget ring|ladies ring|ladies gold ring|375 ring|750 ring|hallmarked ring|gold earring|white gold earrings|diamond stud|buckle ring|gold buckle ring|9ct keeper ring|keeper|gents signet ring|mens signet ring|gents diamond ring|mens diamond ring|gents gold band|mens wedding band|gents wedding band|heavy gold ring|heavy signet|chunky gold ring|large gold ring|onyx ring|onyx signet|tigers eye ring|bloodstone ring|lapis ring|horseshoe ring|lion ring|lions head ring|initial ring|masonic ring|half sovereign ring|full sovereign ring|krugerrand ring|coin ring|boxing glove ring|basket weave ring|bark ring|belcher ring|curb ring|rope ring|cuban ring|dice ring|st christopher ring|panther ring|eagle ring|gents 18ct ring|gents 9ct ring|gents 22ct ring|gentlemans ring|gents dress ring|gypsy set ring|flush set ring|nugget style ring""".split('|')


def surl(term, sort, page):
    u = f'{S.BASE}/catalogue/?searchTerm={quote(term)}&searchOption=3&currentPage={page}'
    return u + (f'&sortBy={sort}' if sort else '')


async def run():
    S.sem = asyncio.Semaphore(S.CONC)
    S.PACE.update(gap=0.15, next=0.0, pause_until=0.0, blocks=0)
    st = S.status
    now = dt.datetime.now()
    today = now.date().isoformat()
    st.update(running=True, started=now.isoformat(timespec='seconds'), error=None)
    try:
        S.set_stage('Starting browser', 1)
        await S.browser_open()
        old = S.load(J_F, [])
        det = S.load(JDET_F, {})
        # 1. drop ended lots (sale date before today; undated lots expire after 10 days)
        cutoff = (now.date() - dt.timedelta(days=10)).isoformat()
        keep = [l for l in old if (l.get('sd') and l['sd'] >= today) or (not l.get('sd') and l.get('added', '') >= cutoff)]
        # undated lots: open the lot page and drop any that now show a hammer price
        und = [l for l in keep if not l.get('sd')]
        S.set_stage('Checking undated lots', len(und))

        async def chk(l):
            t = await S.fetch(l['url'])
            if t and S.ended(S.parse_detail(t), now):
                l['_gone'] = 1
        await asyncio.gather(*[S.tick(chk(l)) for l in und])
        keep = [l for l in keep if not l.get('_gone')]
        for l in keep:
            l.pop('isNew', None)
        removed = len(old) - len(keep)
        known = {l['fid'] for l in keep}

        # 2. searches
        cards = {}
        jobs = [(t, '') for t in TERMS]
        S.set_stage('Searching (first pages)', len(jobs))

        async def first(term, sort):
            t = await S.fetch(surl(term, sort, 1))
            if not t:
                return 0
            for c in S.parse_cards(t):
                cards.setdefault(c['id'], c)
            m = re.search(r'([0-9,]+) Lots', t)
            return int(m.group(1).replace(',', '')) if m else 0
        totals = await asyncio.gather(*[S.tick(first(t, s)) for t, s in jobs])
        extra = [(t, so) for (t, s), n in zip(jobs, totals) if n > 3000 for so in S.SORTS[1:]]
        if extra:
            S.set_stage('Searching (extra sort orders)', len(extra))
            totals += await asyncio.gather(*[S.tick(first(t, so)) for t, so in extra])
            jobs += extra
        more = [surl(t, s, p) for (t, s), n in zip(jobs, totals) for p in range(2, min(50, math.ceil(n / 60)) + 1)]
        S.set_stage('Searching (more result pages)', len(more))

        async def page(u):
            t = await S.fetch(u)
            if t:
                for c in S.parse_cards(t):
                    cards.setdefault(c['id'], c)
        await asyncio.gather(*[S.tick(page(u)) for u in more])

        # 3. read descriptions of new candidates
        cand = [i for i, c in cards.items() if i not in known and i not in det and candidate(c['snippet'])]
        S.set_stage('Reading lot descriptions', len(cand), f'{len(cards)} lots seen')

        async def one(i):
            t = await S.fetch(cards[i]['url'])
            if t:
                d = S.parse_detail(t)
                r = classify(d.get('desc') or '')
                # remember non-matches cheaply so they are not fetched again
                det[i] = dict(d, ok=1) if r else {'ok': 0}
        await asyncio.gather(*[S.tick(one(i)) for i in cand])

        # 4. build new items
        new = []
        for i, c in cards.items():
            d = det.get(i)
            if i in known or not d or not d.get('ok'):
                continue
            r = classify(d.get('desc') or '')
            if not r or S.ended(d, now):
                continue
            sd, when = S.sell_info(c['info'], d, now.date())
            if (sd and sd < today) or 'Hammer' in c['info']:
                continue
            m = re.search(r'(Current Bid|Starting Bid):\s*([^|]+)', c['info'])
            bid = (m.group(1) + ': ' + m.group(2).strip()) if m else ''
            me = re.search(r'Estimate\s*£[\d,]+\s*-\s*£[\d,]+', c['info'])
            est = d.get('est') or (me.group(0) if me else ('No estimate' if 'No Estimate' in c['info'] else ''))
            new.append(dict(id=i[:10], fid=i, desc=d['desc'], url=c['url'], img=c['img'], big=c['img'].replace('_PREVIEW', ''),
                            house=d.get('loc') or c['house'], sale=d.get('title', ''), lot=c['lotno'], when=when, est=est,
                            bid=bid, sd=sd, added=today, isNew=True, **r))
        result = []
        for l in keep + new:
            # re-sort kept lots with the latest rules (men's/women's, type)
            r = classify(l.get('desc') or '')
            if r:
                l.update(gender=r['gender'], gsure=r['gsure'], type=r['type'])
                result.append(l)
        # keep the detail cache small: only lots still listed
        live = set(cards) | {l['fid'] for l in result}
        det = {k: v for k, v in det.items() if k in live}
        S.set_stage('Saving results', 1)
        S.save(J_F, result)
        S.save(JDET_F, det)
        meta = {'last_refresh': dt.datetime.now().isoformat(timespec='seconds'), 'removed': removed,
                'added': len(new), 'kept': len(keep), 'seen': len(cards), 'total': len(result)}
        S.save(JMETA_F, meta)
        st.update(added=len(new), kept=len(keep), removed=removed)
        S.set_stage('done', 0, f'Removed {removed} ended, added {len(new)} new, {len(result)} total')
    except Exception as e:
        st['error'] = 'The scan stopped unexpectedly: ' + repr(e)
        traceback.print_exc()
    finally:
        await S.browser_close()
        st['running'] = False


def main():
    hours = float(os.environ.get('MAX_HOURS', '5'))

    async def go():
        S.DEADLINE['t'] = asyncio.get_running_loop().time() + hours * 3600
        await run()
    asyncio.run(go())
    print(json.dumps(S.status, indent=1))
    if S.status.get('error'):
        sys.exit(1)


if __name__ == '__main__':
    main()
