"""Private memory for the engine: which wins are logged and invoice status.
Stored in a private Notion page (code block), never in the public repo."""
import json, os, requests

LOG_PAGE = os.environ.get('NOTION_LOG_PAGE', '42b966a1-d4cb-81f7-b16e-e5093b9536de')
CH = 1900


def _h():
    return {'Authorization': 'Bearer ' + os.environ['NOTION_TOKEN'], 'Notion-Version': '2022-06-28',
            'Content-Type': 'application/json'}


def _req(m, path, body=None):
    r = requests.request(m, 'https://api.notion.com/v1' + path, headers=_h(), json=body, timeout=60)
    if r.status_code >= 300:
        raise RuntimeError(f'Notion {m} {path}: {r.status_code} {r.text[:300]}')
    return r.json()


def _code_block():
    cur = None
    while True:
        r = _req('GET', f'/blocks/{LOG_PAGE}/children?page_size=100' + (f'&start_cursor={cur}' if cur else ''))
        for b in r['results']:
            if b['type'] == 'code':
                return b
        if not r.get('has_more'):
            return None
        cur = r['next_cursor']


def load():
    b = _code_block()
    if not b:
        return {}
    txt = ''.join(t['plain_text'] for t in b['code']['rich_text']).strip()
    return json.loads(txt) if txt else {}


def save(data):
    txt = json.dumps(data, indent=1, ensure_ascii=False)
    rt = [{'type': 'text', 'text': {'content': txt[i:i + CH]}} for i in range(0, len(txt), CH)] or \
         [{'type': 'text', 'text': {'content': '{}'}}]
    b = _code_block()
    if b:
        _req('PATCH', f'/blocks/{b["id"]}', {'code': {'rich_text': rt, 'language': 'json'}})
    else:
        _req('PATCH', f'/blocks/{LOG_PAGE}/children',
             {'children': [{'type': 'code', 'code': {'rich_text': rt, 'language': 'json'}}]})
