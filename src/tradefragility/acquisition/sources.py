import json
from .config import AcquisitionError
from .validation import require_space

TIMEOUT = (15, 90)

def check_response(r):
    r.raise_for_status()
    if not r.url.startswith('https://'):
        raise AcquisitionError('Insecure redirect')
    if 'text/html' in r.headers.get('Content-Type','').lower():
        raise AcquisitionError('HTML response instead of data')

def bounded_body(r, cap):
    buf = bytearray()
    for chunk in r.iter_content(65536):
        buf.extend(chunk)
        if len(buf) > cap: raise AcquisitionError('API response exceeds limit')
    return bytes(buf)

def read_page(session, url, params, cap):
    with session.get(url, params=params, stream=True, timeout=TIMEOUT) as r:
        check_response(r)
        raw = bounded_body(r, cap)
        final_url = r.url
    try:
        payload = json.loads(raw)
        if not isinstance(payload, list) or len(payload)!=2 or not isinstance(payload[0],dict) or not isinstance(payload[1],list):
            raise ValueError('invalid response shape')
        meta, rows = payload
        page,pages,total = (int(meta[k]) for k in ('page','pages','total'))
        if page < 1 or pages < page or total < 1 or not rows or any(not isinstance(x,dict) for x in rows):
            raise ValueError('invalid page metadata')
        return raw, rows, page, pages, total, final_url
    except (ValueError, TypeError, KeyError) as e:
        raise AcquisitionError(f'Invalid World Bank response: {url}: {e}') from e

def wdi_queries(s):
    yield 'countries', s['url']+'/country', {}, ('id','name','region')
    for code in s['indicators']:
        yield code+'_metadata', s['url']+'/indicator/'+code, {'source':2}, ('id','name','source')
        yield code, s['url']+'/country/all/indicator/'+code, {'source':2,'date':':'.join(map(str,s['years']))}, ('indicator','country','countryiso3code','date','value')

def fetch_wdi(session, s, dest, settings):
    requests_log = []
    for name,url,params,keys in wdi_queries(s):
        page=1; count=0; expected=None; seen=set()
        while True:
            raw, rows, actual, pages, total, final = read_page(session,url,{**params,'format':'json','per_page':1000,'page':page}, settings['max_api_bytes'])
            if actual != page or pages > settings['max_pages'] or (expected and expected != (pages,total)):
                raise AcquisitionError('Inconsistent API pagination')
            expected=(pages,total)
            for row in rows:
                if not set(keys).issubset(row): raise AcquisitionError(f'Unexpected schema: {name}')
                if 'value' in keys:
                    if row['indicator']['id'] != name or not str(row['date']).isdigit() or not s['years'][0]<=int(row['date'])<=s['years'][1]: raise AcquisitionError('Unexpected indicator or year')
                    key=(row['country']['id'],row['date'])
                else:
                    key=row['id']
                    if name.endswith('_metadata') and key != name.removesuffix('_metadata'): raise AcquisitionError('Wrong indicator metadata')
                if key in seen: raise AcquisitionError(f'Duplicate API record: {name}')
                seen.add(key)
            count+=len(rows)
            require_space(dest,len(raw),settings['reserve_bytes'])
            filename=f'{name}_page{page:03}.json'
            (dest/filename).write_bytes(raw)
            requests_log.append({'file':filename,'url':final})
            if page==pages: break
            page+=1
        if count!=total: raise AcquisitionError(f'API record count mismatch: {name}')
    return requests_log
