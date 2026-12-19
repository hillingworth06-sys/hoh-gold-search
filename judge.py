import re, html

WRE = re.compile(r'(?<![\d.,])(\d{1,4}(?:[.,]\d{1,3})?)\s?(?:g\b|g\.|gs\b|gms?\b|grams?\b|grammes?\b|grms?\b|gr\b|gm\.)', re.I)
METAL = re.compile(r'9\s?ct|9\s?k\b|9\s?carat|nine carat|\b375\b|yellow metal|yellow gold|\bgold\b', re.I)
NINE = re.compile(r'9\s?ct|9\s?k\b|9\s?carat|nine carat|\b375\b|yellow metal|tests? as 9|assessed as 9', re.I)
CHAIN = re.compile(r'chain|necklace|necklet|\balbert\b|\bcollar\b|guard|longuard|\bcurb\b|belcher|figaro|byzantine|rope twist|\brope\b|fetter|cuban|mariner|bismark|bismarck|prince of wales|t-bar|tbar', re.I)
BRACE = re.compile(r'bracelet|\bbangle\b', re.I)
CHARM = re.compile(r'\bcharms?\b|sovereign|\bcoins?\b|krugerrand|ingot', re.I)
HIGHER = re.compile(r'\b(?:10|14|15|18|20|21|22|24)(?:\.\d)?\s?(?:ct|k|kt|carat)\b|\b(?:750|585|916|999|417)\b|eighteen carat|fourteen carat|twenty two|marked [\x27"]?(?:22|18|14)\b', re.I)
FAKE = re.compile(r'plated|rolled gold|gold[- ]?tone|\bgilt\b|gold[- ]colou?red|gold[- ]filled|\brgp\b|vermeil|costume|gold effect|pinchbeck|base metal|white metal|\bcore\b', re.I)
OTHER = re.compile(r'\bpearls?\b|\bbeads?\b|beaded|\bamber\b|\bglass\b|\bcoral\b|cameo|\bjade\b|turquoise|\bagate\b|\bhardstone|lapis|(?:gem|stone)s?[- ]set|riviere|cabochon|multi-gem|jewellery set|\bsuite\b|parure|earrings?|brooch', re.I)
WATCH = re.compile(r'wrist ?watch|\bwatch\b(?! ?(?:chain|guard|or muff|conversion))|rolex|omega|tudor|\bseiko\b|longines|\btissot\b|cartier', re.I)
MIXED = re.compile(r'\bcollection\b|\bgroup of\b|\ba group\b|\bvarious\b|\bmixed\b|\bassorted\b|\bquantity of\b|\bselection\b|\bbox of\b|\btray of\b|\bbag of\b|\bjob lot\b', re.I)
PEND = re.compile(r'pendant|locket|\bcross\b|crucifix|medallion|\bfob\b(?! chain)', re.I)
SILVER = re.compile(r'\bsilver\b|sterling|\b925\b', re.I)
COMBINED = re.compile(r'\btwo\b|\bthree\b|\bpair\b|\bboth\b|\btotal\b|combined|\band a\b|\btogether with\b|\bwith a\b|\bplus\b|\bx ?2\b|\b2 x\b', re.I)


def clean(s):
    s = html.unescape(s or '')
    s = re.sub(r'<[^>]+>', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def weights(t):
    out = []
    for m in WRE.finditer(t):
        try:
            out.append(float(m.group(1).replace(',', '.')))
        except ValueError:
            pass
    return out


def candidate(snippet):
    """Cheap filter on the search-card snippet (first ~60 chars)."""
    s = snippet or ''
    if not METAL.search(s):
        return False
    if CHAIN.search(s) or BRACE.search(s) or re.search(r'heavy|grams?|\dg\b|link|9\s?ct|375|yellow metal', s, re.I):
        return True
    return False


def judge(desc):
    """Return (cat, weight, note) or None."""
    t = clean(desc)
    if not t:
        return None
    nine = bool(NINE.search(t))
    # Plain "gold chain 55g" with no carat given: keep it, flagged, unless a higher carat is named
    if not nine and not (re.search(r'\bgold\b', t, re.I) and not HIGHER.search(t)):
        return None
    if FAKE.search(t) or OTHER.search(t):
        return None
    ws = [w for w in weights(t) if w < 2000]
    if not ws:
        return None
    w = max(ws)
    head = t[:140]
    is_br = bool(BRACE.search(t))
    is_ch = bool(CHAIN.search(t))
    charmy = bool(is_br and CHARM.search(t))
    hm = HIGHER.search(t)
    if hm and (not charmy or hm.start() < 40):
        return None
    mm = MIXED.search(t)
    if mm and (not charmy or mm.start() < 20):
        return None
    wm = WATCH.search(t)
    if wm:
        am = re.search(r'albert|guard chain|watch chain', t, re.I)
        if not am or am.start() > wm.start():
            return None
    if SILVER.search(t) and not re.search(r'silver (?:clasp|fittings?)', t, re.I):
        return None
    bh, chh = BRACE.search(head), CHAIN.search(head)
    pm = PEND.search(t)
    if pm and not charmy:
        first = min([m.start() for m in (CHAIN.search(t), BRACE.search(t)) if m] or [9999])
        if pm.start() < first:
            return None
    if bh or (is_br and not chh):
        cat = 'charm' if charmy else 'bracelet'
        need = 20
    elif is_ch:
        cat = 'chain'
        need = 25
    else:
        return None
    n = 1
    m = re.match(r'(?:an? )?(two|three|four|five|six|pair of)\b', t, re.I)
    if m:
        n = {'two': 2, 'pair of': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6}[m.group(1).lower()]
    m = re.search(r'\((\d)\)\s*$', t)
    if m:
        n = max(n, int(m.group(1)))
    if re.search(r'necklace (?:and|&) (?:matching )?bracelet|bracelet (?:and|&) (?:matching )?necklace', t, re.I):
        n = max(n, 2)
    if w < (need if len(ws) > 1 else need * n):
        return None
    note = ''
    if len(ws) > 1 or COMBINED.search(t):
        note = 'Check listing: weight may be combined for more than one item.'
    if not re.search(r'9\s?ct|9\s?k\b|9\s?carat|nine carat|\b375\b', t, re.I):
        if re.search(r'yellow metal|tests? as 9|assessed as 9', t, re.I):
            note = (note + ' ' if note else '') + 'Described as yellow metal (unmarked/tested), not hallmarked 9ct.'
        else:
            note = (note + ' ' if note else '') + 'Carat not stated in the description. Check before bidding.'
    return cat, w, note
