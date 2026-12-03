"""Find auction invoices in the HoH Gmail and file them in Notion.

For every won lot in data/won_logged.json that still needs an invoice, this looks
through recent Gmail messages (IMAP, app password) for an invoice from that auction
house that mentions the lot number. When found, the invoice (PDF/image attachment,
or a picture of the email itself) is added under the item's line in
Receipts & Expenses, and the stock page's "Cost:" line is set to the invoice total.

Secrets: GMAIL_ADDRESS, GMAIL_APP_PASSWORD, NOTION_TOKEN.
"""
import email, imaplib, io, json, os, re, sys, html, datetime as dt
from email.header import decode_header, make_header
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_F = os.path.join(HERE, 'data', 'won_logged.json')
RECEIPTS_PAGE = os.environ.get('NOTION_RECEIPTS_PAGE', 'e4f966a1-d4cb-82d2-a4b7-81289a5c4da4')
NV = {'Notion-Version': '2022-06-28'}
DRY = os.environ.get('DRY_RUN') == '1'


def H():
    return {'Authorization': 'Bearer ' + os.environ['NOTION_TOKEN'], **NV}


def notion(method, path, body=None):
    r = requests.request(method, 'https://api.notion.com/v1' + path, headers={**H(), 'Content-Type': 'application/json'},
                         json=body, timeout=60)
    if r.status_code >= 300:
        raise RuntimeError(f'Notion {method} {path}: {r.status_code} {r.text[:300]}')
    return r.json()


def children(bid):
    out, cur = [], None
    while True:
        r = notion('GET', f'/blocks/{bid}/children?page_size=100' + (f'&start_cursor={cur}' if cur else ''))
        out += r['results']
        if not r.get('has_more'):
            return out
        cur = r['next_cursor']


def text_of(b):
    t = b.get(b['type'], {})
    return ''.join(x.get('plain_text', '') for x in t.get('rich_text', []))


def upload(name, data, ctype):
    f = notion('POST', '/file_uploads', {'filename': name, 'content_type': ctype})
    r = requests.post(f'https://api.notion.com/v1/file_uploads/{f["id"]}/send', headers=H(),
                      files={'file': (name, data, ctype)}, timeout=120)
    if r.status_code >= 300:
        raise RuntimeError(f'upload failed {r.status_code} {r.text[:300]}')
    return f['id']


def para(t):
    return {'object': 'block', 'type': 'paragraph',
            'paragraph': {'rich_text': [{'type': 'text', 'text': {'content': t[:1900]}}] if t else []}}

# ------------------------------------------------------------------ gmail

def dec(s):
    try:
        return str(make_header(decode_header(s or '')))
    except Exception:
        return s or ''


def pdf_text(data):
    try:
        from pypdf import PdfReader
        return '\n'.join((p.extract_text() or '') for p in PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return ''


def html_to_png(markup):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--no-sandbox'])
        pg = b.new_page(viewport={'width': 900, 'height': 1200}, device_scale_factor=2)
        pg.set_content(markup, wait_until='load', timeout=30000)
        png = pg.screenshot(full_page=True)
        b.close()
        return png


def fetch_mail(days):
    M = imaplib.IMAP4_SSL('imap.gmail.com')
    M.login(os.environ['GMAIL_ADDRESS'], os.environ['GMAIL_APP_PASSWORD'].replace(' ', ''))
    M.select('"[Gmail]/All Mail"', readonly=True)
    q = f'newer_than:{days}d -in:sent (invoice OR receipt OR "amount due" OR "total due" OR paid OR purchase OR won)'
    typ, data = M.search(None, 'X-GM-RAW', '"' + q.replace('"', '\\"') + '"')
    ids = data[0].split()[-300:]
    mails = []
    for i in ids:
        typ, d = M.fetch(i, '(RFC822)')
        msg = email.message_from_bytes(d[0][1])
        body_txt, body_html, files = '', '', []
        for part in msg.walk():
            ct = part.get_content_type()
            fn = dec(part.get_filename() or '')
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            if fn or ct == 'application/pdf' or ct.startswith('image/') and part.get('Content-Disposition', '').startswith('attachment'):
                if ct == 'application/pdf' or fn.lower().endswith('.pdf'):
                    files.append(dict(name=fn or 'invoice.pdf', data=payload, ctype='application/pdf', text=pdf_text(payload)))
                elif ct.startswith('image/') and len(payload) > 20000:
                    files.append(dict(name=fn or 'invoice.jpg', data=payload, ctype=ct, text=''))
            elif ct == 'text/plain':
                body_txt += payload.decode(part.get_content_charset() or 'utf-8', 'ignore')
            elif ct == 'text/html':
                body_html += payload.decode(part.get_content_charset() or 'utf-8', 'ignore')
        if not body_txt and body_html:
            body_txt = html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?is)<(script|style).*?</\1>', '', body_html)))
        mails.append(dict(mid=msg.get('Message-ID', i.decode()), frm=dec(msg.get('From')), subj=dec(msg.get('Subject')),
                          date=msg.get('Date', ''), text=body_txt, html=body_html, files=files))
    M.logout()
    return mails


STOP = {'auctioneers', 'auction', 'auctions', 'house', 'ltd', 'and', 'valuers', 'sons', 'the', 'co', 'limited'}


def house_keys(w):
    words = re.findall(r'[a-z]+', (w.get('house') or '').lower()) + [w.get('house_slug', '')]
    keys = {x for x in words if len(x) > 3 and x not in STOP}
    slug = (w.get('house') or '').lower()
    for a, b in (('hansons', 'hanson'), ('richardwinterton', 'winterton'), ('wilfordsauctioneers', 'wilfords'),
                 ('arthurjohnson', 'arthurjohnson'), ('churchillauctions', 'churchill'), ('lilybidsauctionhouse', 'lily'),
                 ('kinghamauctioneers', 'kingham')):
        if a in slug.replace(' ', '') or a == w.get('house_slug'):
            keys.add(b)
    return keys


TOTAL = re.compile(r'(?:total\s*due|invoice\s*total|grand\s*total|amount\s*due|total\s*paid|total\s*payable|total)\s*:?\s*£\s*([\d,]+\.\d\d)', re.I)


def match(w, mails):
    keys = house_keys(w)
    lot = re.escape(str(w['lot']))
    best = None
    for m in mails:
        cands = [(f, f['text']) for f in m['files']] + [(None, m['text'])]
        allt = (m['frm'] + ' ' + m['subj'] + ' ' + m['text'] + ' ' + ' '.join(f['text'] for f in m['files'])).lower()
        if not any(k in allt.replace(' ', '') or k in allt for k in keys):
            continue
        if not re.search(r'invoice|receipt|amount due|total due', allt):
            continue
        for f, t in cands:
            if f is not None and not f['text']:
                t = m['text']          # image attachment: rely on the email text
            t2 = (t or '') + ' ' + m['subj']
            if not re.search(r'(?<![\d.£/])' + lot + r'(?![\d.])', t2):
                continue
            if re.search(r'hammer\W*:?\W*£\s*0\.00', t2, re.I) and not re.search(r'hammer\W*:?\W*£\s*[1-9]', t2, re.I):
                continue               # charges-only invoice (delivery/packing)
            tot = TOTAL.search(t2) or TOTAL.search(m['text'])
            cand = dict(mail=m, file=f, total=tot.group(1) if tot else '')
            if f is not None:
                return cand
            best = best or cand
    return best
    return best


def receipt_block(w):
    """Find the '1 x <description>' line for this lot in Receipts & Expenses."""
    if w.get('receipt_block') and w.get('month_page'):
        return w['month_page'], w['receipt_block']
    want = (w.get('desc') or '').strip().lower()[:60]
    for mp in children(RECEIPTS_PAGE):
        if mp['type'] != 'child_page':
            continue
        for b in children(mp['id']):
            t = text_of(b).strip().lower()
            if t.startswith('1 x') and want and t[4:].strip()[:60] == want:
                return mp['id'], b['id']
    return None, None


def stock_cost(page_url, total):
    pid = re.search(r'([0-9a-f]{32})', page_url.replace('-', ''))
    if not pid or not total:
        return
    for b in children(pid.group(1)):
        if b['type'] == 'paragraph' and text_of(b).strip().lower().startswith('cost'):
            notion('PATCH', f'/blocks/{b["id"]}', {'paragraph': {'rich_text': [{'type': 'text', 'text': {'content': f'Cost: £{total}'}}]}})
            return


def main():
    for k in ('GMAIL_ADDRESS', 'GMAIL_APP_PASSWORD', 'NOTION_TOKEN'):
        if not os.environ.get(k):
            print(f'Missing secret {k}; skipping invoice search')
            return
    logged = json.load(open(LOG_F))
    todo = {i: w for i, w in logged.items() if w.get('invoice') not in ('done', 'n/a')}
    if not todo:
        print('All won lots already have invoices')
        return
    mails = fetch_mail(int(os.environ.get('INVOICE_DAYS', '120')))
    print(f'{len(todo)} lots waiting for invoices; {len(mails)} candidate emails in Gmail')
    for i, w in todo.items():
        m = match(w, mails)
        if not m:
            print(f'  no invoice yet for {w.get("page")} (lot {w["lot"]}, {w.get("house")})')
            continue
        mail, f = m['mail'], m['file']
        print(f'  found invoice for {w.get("page")}: "{mail["subj"]}" from {mail["frm"]} total £{m["total"] or "?"}')
        if DRY:
            continue
        month, rb = receipt_block(w)
        if not rb:
            print('    could not find its line in Receipts & Expenses; skipping')
            continue
        if f is None:
            data, name, ctype = html_to_png(mail['html'] or '<pre>' + html.escape(mail['text']) + '</pre>'), 'invoice.png', 'image/png'
        else:
            data, name, ctype = f['data'], f['name'], f['ctype']
        fid = upload(name, data, ctype)
        kind = 'pdf' if ctype == 'application/pdf' else 'image'
        notion('PATCH', f'/blocks/{month}/children', {'after': rb, 'children': [
            {'object': 'block', 'type': kind, kind: {'type': 'file_upload', 'file_upload': {'id': fid}}}]})
        stock_cost(w.get('notion', ''), m['total'])
        w['invoice'] = 'done'
        w['invoice_from'] = mail['subj'][:120]
        w['invoice_total'] = m['total']
        json.dump(logged, open(LOG_F, 'w'), indent=1, ensure_ascii=False)


if __name__ == '__main__':
    main()
