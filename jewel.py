"""Gold rings & earrings: decide if a lot qualifies, and classify it.

classify(desc) -> dict or None
  kind   : 'ring' | 'earrings'
  gender : 'men' | 'women'   (rings only, earrings -> '')
  gsure  : True if the gender came from words like "gents"/"ladies", False if guessed
  type   : short type key used for the eBay comparison (see TYPES)
  carat  : '9ct' | '14ct' | '18ct' | '22ct' | 'gold'
  w      : stated weight in grams (or None), size: ring size letter (or '')
"""
import re
from judge import clean, weights

CARAT = re.compile(r'(?<![\d.,])(9|10|14|15|18|22|24)\s?(?:ct|k|kt|carat|karat)\b|(?<![\d.])(375|585|750|916|999)(?![\d.])|\b(nine|fourteen|eighteen|twenty[- ]two)[- ]carat', re.I)
GOLDWORD = re.compile(r'\b(?:yellow|white|rose|red|tri[- ]colou?r|two[- ]tone|bi[- ]colou?r)[- ]gold\b|\bgold\b', re.I)
FAKE = re.compile(r'plated|rolled gold|gold[- ]?tone|\bgilt\b|gilded|gold[- ]colou?r|gold[- ]filled|\brgp\b|vermeil|costume|gold effect|pinchbeck|base metal|white metal|yellow metal|\bcore\b|stainless|tungsten|titanium|\bsteel\b|\bbrass\b|copper|\bfaux\b|\bfake\b|replica|simulated gold|gold wash|electroplate|\bep\b', re.I)
SILVER = re.compile(r'\bsilver\b|sterling|\b925\b', re.I)
MIXED = re.compile(r'\bcollection\b|\bgroup\b|\bvarious\b|\bmixed\b|\bassorted\b|\bquantity\b|\bselection\b|\bbox of\b|\btray of\b|\bbag of\b|\bjob lot\b|\blot of\b|\band another\b|\band other\b|\btogether with\b|\bwith another\b|\boddments\b|\bscrap\b|\bbroken\b|\bodd earring|\bsingle earring|\bodd\b|\bparts?\b|\bspares\b', re.I)
MULTI = re.compile(r'\b(?:two|three|four|five|six|seven|eight|nine|ten|\d{1,2})\s+(?:x\s+)?(?:[\w\'-]+\s+){0,4}?(?:rings|pairs)\b|\brings\b|\bpairs of\b|\bboth\b|\(\s*[2-9]\s*\)|\bfinger sizes\b|; and an? \b', re.I)
OTHERITEM = re.compile(r'necklace|necklet|pendant|\bchain\b|bracelet|bangle|brooch|cufflink|cuff link|\bwatch\b|\bcharm\b|locket|tie pin|stick pin|\bset of\b|jewellery set|matching set|gift set|\bsuite\b|parure|\bcoin\b(?! ring)|medal|\bfob\b|wrist ?watch|chapter ring|\bbezel ring\b', re.I)
RING = re.compile(r'\brings?\b|\bband\b|\bsignet\b|\bsolitaire\b|\beternity\b', re.I)
NOTRING = re.compile(r'\b(?:key|jump|split|bolt|napkin|spring|curtain|o)[- ]rings?\b|\brings? (?:box|stand|holder|tray|sizer|mandrel|gauge|clasp)\b', re.I)
EARR = re.compile(r'ear[- ]?rings?|ear ?studs?|\bear (?:pendants|drops|clips)\b|\bhoops\b|\bsleepers\b|\bcreoles\b|\bhuggies?\b|\bstud earrings\b', re.I)
MEN = re.compile(r"\bgents?\b|\bgent'?s\b|gentlem[ae]n'?s?|\bmen'?s\b|\bmans\b|\bman'?s\b|\bmale\b|\bboys?'?\b", re.I)
WOMEN = re.compile(r"\bladies\b|\blady'?s\b|\bladys\b|\bwom[ae]n'?s?\b|\bfemale\b|\bgirls?'?\b|\bbridal\b|\bengagement\b", re.I)
SIZE = re.compile(r'\bsize[:\s]*([A-Z])(?![a-z])(?:\s?(?:1/2|½|and a half))?', re.I)
WIDTH = re.compile(r'(\d{1,2}(?:\.\d)?)\s?mm\b(?:\s*(?:wide|width|band))?', re.I)
GEM = re.compile(r'\d\.\d+\s?(?:ct|carat)s?\b|diamond|sapphire|ruby|emerald|opal|amethyst|garnet|topaz|aquamarine|peridot|citrine|tanzanite|tourmaline|morganite|onyx|jade|pearl|cz\b|cubic zirconia|zircon|moissanite|\bstones?\b|gem|paste|spinel|turquoise|coral|moonstone|lapis|bloodstone', re.I)

# design words that point to a men's ring / a women's ring when no "gents"/"ladies" wording is given
KEEPBUCK = re.compile(r'\bkeepers?\b|\bbuckles?\b|\bbelt ring\b|\bstrap ring\b', re.I)
MENDESIGN = re.compile(r"sovereign|\bgypsy\b|\bgipsy\b|\bnugget\b|krugerrand|\bsignet\b|\bkeeper\b|\bbuckle\b|basket[- ]?weave|\bbark\b|\bcurb\b|\bbelcher\b|\bcuban\b|\brope\b|\bchunky\b|\bheavy\b|\bsubstantial\b|\bonyx\b|tiger'?s?[- ]eye|bloodstone|\blion\b|horse ?shoe|\bdice\b|\bskull\b|masonic|boxing glove|\bpanther\b|\beagle\b|\bhorse\b|\bdollar\b|st\.? christopher|\binitial\b|\bmonogram|\bseal\b|intaglio|flush[- ]set|\bstarburst\b|\btable\b|\bpanel\b|\bsquare[- ]top|\bwide band\b|\bbarrel\b|\bbark[- ]effect|\bsolid gold band\b", re.I)
WOMENDESIGN = re.compile(r"cluster|trilogy|three[- ]stone|3[- ]stone|five[- ]stone|5[- ]stone|seven[- ]stone|eternity|solitaire|single[- ]stone|half[- ]hoop|crossover|cross[- ]over|\bhalo\b|daisy|flower|floral|\bpetal|\bbow\b|\bheart|cocktail|\bdress ring|cameo|filigree|\bvine\b|\bleaf\b|\bbutterfly|\bstacking|\bstacker|\bmarquise|navette|\bboat\b|\btwist|\bwishbone|\bpromise\b|\bbridal|\bengagement|\bpearl|\bopal|\billusion|\bpav[eé]\b|\btiara|\bcrown\b|\bkeeper set|\bpuzzle|lovers?'? knot|\bmourning|\bdainty|\bdelicate|\bpetite", re.I)
STRONGMEN = re.compile(r"sovereign|\\bgypsy\\b|\\bgipsy\\b|\\bnugget\\b|krugerrand|\\bsignet\\b|\\bonyx\\b|tiger'?s?[- ]eye|masonic|\\blion\\b|horse ?shoe|boxing glove|\\bpanther\\b|\\bdollar\\b|\\binitial\\b", re.I)
COLOURGEM = re.compile(r'sapphire|ruby|rubies|emerald|opal|amethyst|garnet|topaz|aquamarine|peridot|citrine|tanzanite|tourmaline|morganite|pearl|spinel|turquoise|coral|moonstone|kyanite|diopside|alexandrite|tsavorite|iolite|chrysoprase|chalcedony|agate|hardstone|marcasite|quartz|pink|blue stone|green stone|red stone|purple', re.I)

# type key -> (label, eBay search phrase)
TYPES = {
    # women's rings
    'w_solitaire': ("Diamond solitaire ring", "diamond solitaire ring"),
    'w_eternity': ("Eternity / half eternity ring", "eternity ring"),
    'w_trilogy': ("Three stone (trilogy) ring", "three stone ring"),
    'w_halfhoop': ("Five stone / half hoop ring", "half hoop ring"),
    'w_cluster': ("Cluster ring", "cluster ring"),
    'w_diamond': ("Diamond ring", "ladies diamond ring"),
    'w_gem': ("Gemstone dress ring", "gemstone ring"),
    'w_band': ("Wedding band", "ladies wedding band"),
    'w_signet': ("Ladies signet ring", "ladies signet ring"),
    'w_plain': ("Plain / fancy gold ring", "ladies ring"),
    # men's rings
    'm_signet': ("Signet ring", "mens signet ring"),
    'm_sovereign': ("Sovereign / coin ring", "sovereign ring"),
    'm_gypsy': ("Gypsy / flush set ring", "mens gypsy ring"),
    'm_diamond': ("Men's diamond / stone ring", "mens diamond ring"),
    'm_band': ("Men's wedding band", "mens wedding band"),
    'm_nugget': ("Nugget ring", "nugget ring"),
    'm_plain': ("Men's gold ring", "mens ring"),
    # earrings
    'e_hoop': ("Hoop earrings", "hoop earrings"),
    'e_creole': ("Creole earrings", "creole earrings"),
    'e_huggie': ("Huggie / sleeper earrings", "huggie earrings"),
    'e_dstud': ("Diamond stud earrings", "diamond stud earrings"),
    'e_stud': ("Stud earrings", "stud earrings"),
    'e_drop': ("Drop earrings", "drop earrings"),
    'e_cluster': ("Cluster earrings", "cluster earrings"),
    'e_other': ("Gold earrings", "earrings"),
}
CARATS = ['9ct', '14ct', '18ct', '22ct', 'gold']


def ebay_query(type_key, carat):
    phrase = TYPES[type_key][1]
    return (f'{carat} gold {phrase}' if carat != 'gold' else f'gold {phrase}').replace('  ', ' ')


def carat_of(t):
    m = CARAT.search(t)
    if not m:
        return None
    g = (m.group(1) or m.group(2) or m.group(3) or '').lower()
    return {'9': '9ct', '10': '9ct', '375': '9ct', 'nine': '9ct',
            '14': '14ct', '585': '14ct', 'fourteen': '14ct', '15': '14ct',
            '18': '18ct', '750': '18ct', 'eighteen': '18ct',
            '22': '22ct', '916': '22ct', '24': '22ct', '999': '22ct', 'twenty two': '22ct', 'twenty-two': '22ct'}.get(g, 'gold')


def candidate(snippet):
    """Cheap filter on the 60-char search-card snippet."""
    s = snippet or ''
    if FAKE.search(s) or SILVER.search(s):
        return False
    if not (RING.search(s) or EARR.search(s) or re.search(r'gold|\d\s?ct|\d\s?k\b|375|750', s, re.I)):
        return False
    if NOTRING.search(s) and not EARR.search(s):
        return False
    return True


def classify(desc):
    t = clean(desc)
    if not t:
        return None
    head = t[:220]
    car = carat_of(t)
    if not car:
        # no carat mark: accept only "yellow/white/rose gold" style wording
        if not re.search(r'\b(?:yellow|white|rose|red)[- ]gold\b|\bsolid gold\b|\bhallmarked gold\b|\bgold ring\b|\bgold earrings\b', t, re.I):
            return None
        car = 'gold'
    if FAKE.search(t) or (SILVER.search(t) and not re.search(r'silver (?:and|&) (?:\d+ct )?gold|gold (?:and|&) silver', t, re.I)) or SILVER.search(t[:80]):
        return None
    if MIXED.search(t):
        return None
    is_e = bool(EARR.search(head))
    is_r = bool(RING.search(head)) and not NOTRING.search(head)
    if is_e and is_r:
        # "hoop earrings" contain no 'ring' word; both -> ring + earrings set, skip
        if re.search(r'ear[- ]?rings?', head, re.I) and re.search(r'\bring\b', head, re.I):
            return None
        is_r = False
    if not (is_e or is_r):
        return None
    if OTHERITEM.search(head):
        return None
    if is_r and MULTI.search(re.sub(r'ear[- ]?rings', '', head, flags=re.I)):
        return None
    if is_e and re.search(r'\b(?:two|three|four|five|six|\d)\s+pairs\b|\bpairs\b|\bboth\b|\(\s*[2-9]\s*\)|^\s*(?:[3-9]|three|four|five)\s', head, re.I):
        return None
    ws = [w for w in weights(t) if w < 200]
    w = max(ws) if ws else None
    sz = SIZE.search(t)
    size = sz.group(1).upper() if sz else ''
    if is_e:
        return dict(kind='earrings', gender='', gsure=True, type=earring_type(t), carat=car, w=w, size='')
    gender, sure = ring_gender(t, size, w)
    return dict(kind='ring', gender=gender, gsure=sure, type=ring_type(t, gender), carat=car, w=w, size=size)


def ring_gender(t, size, w):
    men, women = MEN.search(t), WOMEN.search(t)
    if men and not women:
        return 'men', True
    if women and not men:
        return 'women', True
    if men and women:
        return ('men' if men.start() < women.start() else 'women'), True
    # no gents/ladies wording: decide from the design first, then size and weight
    tiny = bool(size) and size <= 'N'
    small = bool(size) and size <= 'P'
    if (KEEPBUCK.search(t) or STRONGMEN.search(t)) and not tiny:
        return 'men', False
    if small:
        return 'women', False
    wd, md = WOMENDESIGN.search(t), MENDESIGN.search(t)
    if wd or COLOURGEM.search(t):
        return 'women', False
    big = size >= 'S' if size else False
    if GEM.search(t):
        # stone-set rings are only men's when clearly big and heavy
        if (size and size >= 'U') or (size and size >= 'S' and w and w >= 4.5) or (not size and w and w >= 8) or (md and (not size or size >= 'R')):
            return 'men', False
        return 'women', False
    if md or big or (w and w >= 7):
        return 'men', False
    m = WIDTH.search(t)
    if m and re.search(r'band|wedding|court|d[- ]shape', t, re.I):
        try:
            if float(m.group(1)) >= 6:
                return 'men', False
        except ValueError:
            pass
    return 'women', False


def ring_type(t, g):
    r = lambda p: re.search(p, t, re.I)
    gem = r(GEM.pattern)
    if g == 'men':
        if r(r'sovereign|coin|krugerrand'):
            return 'm_sovereign'
        if r(r'signet|seal|intaglio|monogram|initial'):
            return 'm_signet'
        if r(r'gypsy|gipsy|flush[- ]set'):
            return 'm_gypsy'
        if r(r'nugget'):
            return 'm_nugget'
        if KEEPBUCK.search(t):
            return 'm_plain'
        if gem:
            return 'm_diamond'
        if r(r'wedding|\bband\b|court|d[- ]shape|russian|keeper'):
            return 'm_band'
        return 'm_plain'
    if r(r'signet|seal|intaglio'):
        return 'w_signet'
    if KEEPBUCK.search(t) and not gem:
        return 'w_plain'
    if r(r'eternity'):
        return 'w_eternity'
    if r(r'solitaire|single[- ]stone'):
        return 'w_solitaire'
    if r(r'three[- ]stone|3[- ]stone|trilogy|trio'):
        return 'w_trilogy'
    if r(r'five[- ]stone|5[- ]stone|seven[- ]stone|half[- ]hoop|boat'):
        return 'w_halfhoop'
    if r(r'cluster|halo|daisy|flower ?head|marquise[- ]shaped|navette|target'):
        return 'w_cluster'
    if gem:
        if r(r'diamond|\d\.\d+\s?(?:ct|carat)') and not r(r'sapphire|ruby|emerald|opal|amethyst|garnet|topaz|aquamarine|peridot|citrine|tanzanite|tourmaline|morganite|onyx|jade|pearl|spinel|turquoise|coral|moonstone|lapis'):
            return 'w_diamond'
        return 'w_gem'
    if r(r'wedding|\bband\b|court|d[- ]shape|russian|keeper'):
        return 'w_band'
    return 'w_plain'


def earring_type(t):
    r = lambda p: re.search(p, t, re.I)
    if r(r'huggie|sleeper'):
        return 'e_huggie'
    if r(r'creole'):
        return 'e_creole'
    if r(r'\bhoops?\b'):
        return 'e_hoop'
    if r(r'drop|dangle|pendant earrings|ear pendants|chandelier|tassel|\bfringe'):
        return 'e_drop'
    if r(r'cluster|halo|flower ?head|daisy'):
        return 'e_cluster'
    if r(r'\bstuds?\b|solitaire'):
        return 'e_dstud' if r(r'diamond') else 'e_stud'
    return 'e_other'
