"""Today's gold spot prices per gram, taken from Hatton Jewellers' spot gold page.
Writes site/data/gold.json (and data/gold.json). Falls back to the market price if the page can't be read."""
import json, os, re, sys, html, datetime as dt
import urllib.request

URL = 'https://www.hatton-jewellers.com/spot-gold'
PUR = {'9ct': 9/24, '14ct': 14/24, '18ct': 18/24, '22ct': 22/24, '24ct': 1.0}  # Hatton's method: spot/oz / 31.1035 x carat/24


def get(u):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36',
                                             'Accept-Language': 'en-GB,en;q=0.9'})
    return urllib.request.urlopen(req, timeout=40).read().decode('utf-8', 'ignore')


def hatton():
    t = get(URL)
    t = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', t, flags=re.S)
    t = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t)))
    m = re.search(r"Today's Spot Gold Price\s*Gold\s*([\d,.]+)/oz.*?(\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d)?)\s*9ct\s*14ct\s*18ct\s*22ct\s*24ct\s*"
                  r"£\s*([\d,.]+)\s*£\s*([\d,.]+)\s*£\s*([\d,.]+)\s*£\s*([\d,.]+)\s*£\s*([\d,.]+)", t)
    if not m:
        raise RuntimeError('spot table not found')
    f = lambda s: float(s.replace(',', ''))
    spot = dict(zip(['9ct', '14ct', '18ct', '22ct', '24ct'], map(f, m.groups()[2:7])))
    pay = {}
    for c in ['9ct', '14ct', '18ct', '22ct']:
        p = re.search(c + r' Gold Weight Price \(per gram\) Value ' + c + r' Gold g £\s*([\d,.]+)', t)
        if p:
            pay[c] = f(p.group(1))
    return dict(source='Hatton Jewellers spot gold', url=URL, oz=f(m.group(1)), updated=m.group(2), spot=spot, pay=pay)


def market():
    j = json.loads(get('https://api.gold-api.com/price/XAU/GBP'))
    g = j['price'] / 31.1035
    return dict(source='live spot, Hatton method', url='', oz=j['price'], updated=j.get('updatedAt', ''),
                spot={c: round(g * p, 2) for c, p in PUR.items()}, pay={})


def main():
    try:
        d = hatton()
    except Exception as e:
        print('Hatton spot page failed:', e)
        d = market()
    d['gbp_per_g'] = d['spot']['24ct']
    d['fetched'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    for p in ['data/gold.json', 'site/data/gold.json']:
        if os.path.isdir(os.path.dirname(p)):
            json.dump(d, open(p, 'w'), indent=1)
    print(json.dumps(d))


if __name__ == '__main__':
    main()
