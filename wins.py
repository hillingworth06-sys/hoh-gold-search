"""Log new Easy Live Auction wins into Notion: a STOCK page per item, plus a line in
Receipts & Expenses (under the month) with blank space for the invoice.

Needs these GitHub secrets: ELA_EMAIL, ELA_PASSWORD, NOTION_TOKEN.
Each new win becomes a sub-page of STOCK named like "🪙#A010", in the same
layout as the existing stock items. Already-logged lots are kept in
data/won_logged.json so nothing is ever added twice.
"""
import asyncio, json, os, re, sys, html, datetime as dt
import urllib.request

from judge import clean

BASE = 'https://www.easyliveauction.com'
HERE = os.path.dirname(os.path.abspath(__file__))
LOG_F = os.path.join(HERE, 'data', 'won_logged.json')
STOCK_PAGE = os.environ.get('NOTION_STOCK_PAGE', '39a966a1-d4cb-83ca-afef-01719d4f98ca')
RECEIPTS_PAGE = os.environ.get('NOTION_RECEIPTS_PAGE', 'e4f966a1-d4cb-82d2-a4b7-81289a5c4da4')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36'
WON_PAGES = ['/my-won-lots/', '/my-won-lots/?type=L&bidtype=auto', '/my-won-lots/?type=T', '/my-won-lots/?type=L&bidtype=absentee']

# ---------------------------------------------------------------- notion api

def notion(method, path, body=None):
    req = urllib.request.Request('https://api.notion.com/v1' + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + os.environ['NOTION_TOKEN'],
                                          'Notion-Version': '2022-06-28', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def next_number():
    best, cursor = 0, None
    while True:
        q = '?page_size=100' + (f'&start_cursor={cursor}' if cursor else '')
        r = notion('GET', f'/blocks/{STOCK_PAGE}/children{q}')
        for b in r['results']:
            if b['type'] == 'child_page':
                m = re.search(r'A\s*0*(\d+)', b['child_page']['title'])
                if m:
                    best = max(best, int(m.group(1)))
        if not r.get('has_more'):
            return best + 1
        cursor = r['next_cursor']


def children(page):
    out, cursor = [], None
    while True:
        q = '?page_size=100' + (f'&start_cursor={cursor}' if cursor else '')
        r = notion('GET', f'/blocks/{page}/children{q}')
        out += r['results']
        if not r.get('has_more'):
            return out
        cursor = r['next_cursor']


def month_page(date_str):
    """Find (or create) the month page under Receipts & Expenses, e.g. '🗓️November'."""
    d = dt.datetime.strptime(date_str, '%d %b %Y') if date_str else dt.datetime.now()
    name = d.strftime('%B') + ('' if d.year == 2026 else f' {d.year}')
    for b in children(RECEIPTS_PAGE):
        if b['type'] == 'child_page' and b['child_page']['title'].replace('🗓️', '').strip().lower() == name.lower():
            return b['id']
    r = notion('POST', '/pages', {'parent': {'page_id': RECEIPTS_PAGE},
                                  'properties': {'title': {'title': [{'text': {'content': '🗓️' + name}}]}}})
    return r['id']


def add_receipt(desc, date_str):
    pid = month_page(date_str)
    r = notion('PATCH', f'/blocks/{pid}/children', {'children': [para(''), para(f'1 x {desc}'), para(''), para(''), para('')]})
    return pid, r['results'][1]['id']


def para(text, bold=False, link=None):
    rt = {'type': 'text', 'text': {'content': text[:1900]}, 'annotations': {'bold': bold}}
    if link:
        rt['text']['link'] = {'url': link}
    return {'object': 'block', 'type': 'paragraph', 'paragraph': {'rich_text': [rt] if text else []}}


def image(url):
    return {'object': 'block', 'type': 'image', 'image': {'type': 'external', 'external': {'url': url}}}

# ---------------------------------------------------------------- describing the piece

CARAT = re.compile(r'(?<![\d.])(9|10|14|15|18|22|24)\s?(?:ct|k|kt|carat)\b|(?<![\d.])(375|585|750|916)(?![\d.])', re.I)
CARAT_MAP = {'375': '9', '585': '14', '750': '18', '916': '22'}
STYLES = ['prince of wales', 'byzantine', 'belcher', 'curb', 'figaro', 'rope', 'cable', 'rolo', 'trace', 'box', 'snake',
          'mariner', 'anchor', 'fancy link', 'gate', 'flat link', 'fetter', 'cuban', 'bismark', 'herringbone', 'albert',
          'serpentine', 'wheat', 'twist', 't-bar', 'king', 'bark', 'identity', 'charm', 'tennis', 'link']
KINDS = [('bracelet', 'Bracelet'), ('bangle', 'Bangle'), ('earring', 'Earrings'), ('ring', 'Ring'), ('pendant', 'Pendant'),
         ('necklace', 'Necklace'), ('necklet', 'Necklace'), ('chain', 'Chain')]
CLASPS = [('lobster', 'Lobster Clasp'), ('bolt', 'Bolt Ring Clasp'), ('spring', 'Spring Ring Clasp'), ('parrot', 'Parrot Clasp'),
          ('box clasp', 'Box Clasp'), ('t-bar', 'T-Bar'), ('barrel', 'Barrel Clasp')]


def carat_of(t):
    m = CARAT.search(t)
    if m:
        return (m.group(1) or CARAT_MAP.get(m.group(2), '9')) + 'ct'
    if re.search(r'yellow metal', t, re.I):
        return '9ct (yellow metal, check)'
    return ''


def weight_of(t):
    m = re.search(r'(\d{1,4}(?:\.\d{1,3})?)\s?(?:g\b|gs\b|gms?\b|grams?\b|grammes?\b|grms?\b|gr\b)', t, re.I)
    return m.group(1) if m else ''


def length_of(t):
    m = re.search(r'(\d{1,3}(?:\.\d)?)\s?(cm|mm|"|”|inch(?:es)?|in\b)', t, re.I)
    if not m:
        return ''
    n, u = float(m.group(1)), m.group(2).lower()
    if u == 'cm':
        return f'{n / 2.54:.1f}”'.replace('.0”', '”') + f' ({m.group(1)}cm)'
    if u == 'mm':
        return f'{n / 25.4:.1f}”'.replace('.0”', '”') + f' ({m.group(1)}mm)'
    return f'{m.group(1)}”'


def title_of(desc):
    t = desc.lower()
    carat = carat_of(desc).split(' ')[0] or 'Gold'
    style = next((s for s in STYLES if s in t), '')
    kind = next((k for w, k in KINDS if re.search(r'\b' + w, t)), 'Piece')
    parts = [' '.join(x for x in ['Heavy' if 'heavy' in t or 'substantial' in t else '', carat,
                                   'Gold' if 'gold' in t or 'yellow metal' in t or carat != 'Gold' else '',
                                   style.title(), kind] if x)]
    w = weight_of(desc)
    if w:
        parts.append(f'{w}g')
    ln = length_of(desc)
    if ln:
        parts.append(ln.split(' ')[0])
    clasp = next((c for w2, c in CLASPS if w2 in t), '')
    if clasp:
        parts.append(clasp)
    if 'hallmark' in t:
        parts.append('Hallmarked')
    return re.sub(r'\s+', ' ', ', '.join(parts)).replace('Gold Gold', 'Gold')

# ---------------------------------------------------------------- easy live

def parse_won(t):
    out = []
    idx = [m.start() for m in re.finditer(r'class="grid-lot"', t)] + [len(t)]
    for a, b in zip(idx, idx[1:]):
        c = t[a:b]
        m = re.search(r'href="(/catalogue/lot/([0-9a-f]{32})/[0-9a-f]+/[^"?]+/)', c)
        if not m:
            continue
        txt = clean(re.sub(r'<[^>]+>', ' ', c))
        lot = re.search(r'Lot\s+(\w+)', txt)
        ham = re.search(r'Hammer\s*£\s*([\d,]+(?:\.\d\d)?)', txt)
        date = re.search(r'(?:Start|End) Date:\s*(\d{1,2} \w{3} \d{4})', txt)
        house = re.search(r'href="/auctioneers/([^"/]+)/', c)
        out.append(dict(id=m.group(2), url=BASE + m.group(1), lot=lot.group(1) if lot else '',
                        hammer=ham.group(1) if ham else '', date=date.group(1) if date else '',
                        house_slug=house.group(1) if house else ''))
    return out


async def main():
    for k in ('ELA_EMAIL', 'ELA_PASSWORD', 'NOTION_TOKEN'):
        if not os.environ.get(k):
            print(f'Missing secret {k} - add it in GitHub > Settings > Secrets and variables > Actions')
            sys.exit(1)
    logged = json.load(open(LOG_F)) if os.path.exists(LOG_F) else {}
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        br = await pw.chromium.launch(headless=True, args=['--disable-blink-features=AutomationControlled', '--no-sandbox'])
        pg = await (await br.new_context(user_agent=UA, locale='en-GB')).new_page()
        await pg.goto(BASE + '/login/', wait_until='domcontentloaded', timeout=90000)
        for _ in range(30):
            if 'moment' not in (await pg.title()).lower():
                break
            await asyncio.sleep(2)
        form = pg.locator('form:has(#j_password):visible').first
        await form.locator('#j_username').fill(os.environ['ELA_EMAIL'])
        await form.locator('#j_password').fill(os.environ['ELA_PASSWORD'])
        await form.locator('button[type=submit]').click()
        await pg.wait_for_load_state('domcontentloaded')
        await asyncio.sleep(4)

        async def get(u):
            return await pg.evaluate("async(u)=>{const r=await fetch(u,{credentials:'include'});return await r.text()}", u)

        wins = {}
        for p in WON_PAGES:
            t = await get(BASE + p)
            if 'j_password' in t and 'Logout' not in t:
                print('Easy Live login failed - check ELA_EMAIL / ELA_PASSWORD secrets')
                sys.exit(1)
            for w in parse_won(t):
                wins.setdefault(w['id'], w)
        print(f'{len(wins)} won lots on Easy Live, {len(logged)} already logged')
        new = [w for i, w in wins.items() if i not in logged]
        new.sort(key=lambda w: dt.datetime.strptime(w['date'], '%d %b %Y') if w['date'] else dt.datetime.max)
        if not new:
            print('Nothing new to log')
            await br.close()
            return
        num = next_number()
        for w in new:
            t = await get(w['url'])
            d = re.search(r'<p[^>]*class="[^"]*translate[^"]*"[^>]*>(.*?)</p>', t, re.S)
            desc = clean(html.unescape(re.sub(r'<br\s*/?>', ' ', d.group(1)))) if d else ''
            hn = re.search(r'"position":\s*3,\s*"name":\s*"([^"]+)"', t)
            house = clean(html.unescape(hn.group(1))) if hn else w['house_slug']
            imgs = []
            for u in re.findall(r'https://content\.easyliveauction\.com/auctions/images_lots/[^"\' ]+?_PREVIEW\.JPG', t, re.I):
                full = re.sub(r'_PREVIEW\.', '.', u, flags=re.I)
                if full in imgs:
                    continue
                if not imgs or imgs[0].split('/')[-2] == full.split('/')[-2]:
                    imgs.append(full)
            imgs = imgs[:6]
            name = f'🪙#A{num:03d}'
            blocks = [para(title_of(desc), bold=True), para(''),
                      para(f'Purity: {carat_of(desc)}'), para(f'Weight: {weight_of(desc)}g' if weight_of(desc) else 'Weight:'),
                      para(f'Length: {length_of(desc)}'), para(f'Hammer: £{w["hammer"]}'),
                      para('Cost:'), para('Retail:'), para(''),
                      para(f'Bought: {house} – Lot {w["lot"]} – {w["date"]}'),
                      para('View lot on Easy Live Auction', link=w['url']),
                      para(f'Auction description: {desc}'), para(''), para('Pics:')] + [image(u) for u in imgs] + [
                      para(''), para('SOLD FOR:'), para(''), para('TRACKING:')]
            r = notion('POST', '/pages', {'parent': {'page_id': STOCK_PAGE},
                                          'properties': {'title': {'title': [{'text': {'content': name}}]}},
                                          'children': blocks})
            mp, rb = add_receipt(desc, w['date'])
            logged[w['id']] = {'page': name, 'notion': r.get('url', ''), 'lot': w['lot'], 'house': house,
                               'house_slug': w['house_slug'], 'desc': desc, 'month_page': mp, 'receipt_block': rb,
                               'invoice': 'waiting',
                               'date': w['date'], 'hammer': w['hammer'], 'logged': dt.date.today().isoformat()}
            json.dump(logged, open(LOG_F, 'w'), indent=1, ensure_ascii=False)
            print(f'Logged {name}: {title_of(desc)} (£{w["hammer"]}, {house})')
            num += 1
        await br.close()


if __name__ == '__main__':
    asyncio.run(main())
