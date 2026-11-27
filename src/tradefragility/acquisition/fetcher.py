"""Public API: explicit project root; no network activity at import."""
import logging
import shutil
import tempfile
import uuid
from pathlib import Path
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from .config import load_config, AcquisitionError
from .manifest import now, write_json, file_records, verify_folder
from .validation import require_space, extract_selected
from .sources import check_response, read_page, fetch_wdi, wdi_queries, TIMEOUT

log = logging.getLogger(__name__)

def _session():
    s=requests.Session()
    s.headers['User-Agent']='TradeFragility/0.1 (research dataset acquisition)'
    s.headers['Accept-Encoding']='identity'
    s.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=(429,500,502,503,504), allowed_methods={'GET','HEAD'}, respect_retry_after_header=False)))
    return s

def _source(root, source_id):
    cfg=load_config(root)
    if source_id not in cfg['sources']: raise AcquisitionError(f'Unknown source: {source_id}')
    return cfg['sources'][source_id],cfg['settings']

def list_datasets(root):
    return load_config(root)['sources']

def _probe_zip(session,s):
    # Range probe reads only a few bytes, even if the server ignores Range.
    with session.get(s['url'],headers={'Range':'bytes=0-3'},stream=True,timeout=TIMEOUT) as r:
        check_response(r)
        if r.status_code not in (200,206): raise AcquisitionError('Unexpected probe status')
        if r.raw.read(4)!=b'PK\x03\x04': raise AcquisitionError('Not a ZIP signature')
        size=None
        if r.status_code==206:
            import re
            match=re.fullmatch(r'bytes 0-3/(\d+)',r.headers.get('Content-Range',''))
            if not match: raise AcquisitionError('Invalid Content-Range')
            size=int(match[1])
        elif r.headers.get('Content-Length','').isdigit(): size=int(r.headers['Content-Length'])
        return {'bytes':size,'url':r.url,'http_status':r.status_code,'etag':r.headers.get('ETag')}

def preflight(source_id, *, root):
    root=Path(root).resolve(); s,settings=_source(root,source_id)
    with _session() as session:
        if s['kind']=='zip':
            result=_probe_zip(session,s)
        else:
            checks=[]
            for name,url,params,keys in wdi_queries(s):
                _,rows,page,_,total,final=read_page(session,url,{**params,'format':'json','per_page':1,'page':1},settings['max_api_bytes'])
                if page!=1 or not set(keys).issubset(rows[0]):
                    raise AcquisitionError(f'Unexpected preflight schema: {name}')
                checks.append({'name':name,'url':final,'reported_total':total})
            result={'checks':checks,'bytes':None}
    result.update(source=source_id,free_bytes=shutil.disk_usage(root).free, reserve_bytes=settings['reserve_bytes'])
    if result['bytes'] is not None:
        result['compressed_fits']=result['free_bytes']>=result['bytes']+settings['reserve_bytes']
    result['extraction_size_verified']=False if s['kind']=='zip' else None
    return result

def _download_zip(session,s,dest,settings,max_bytes):
    probe=_probe_zip(session,s)
    size=probe['bytes']
    if size is None: raise AcquisitionError('Remote archive size unknown; download blocked')
    if max_bytes is None or size>max_bytes: raise AcquisitionError(f'Archive is {size} bytes; explicit max_archive_bytes >= size required')
    require_space(dest,size,settings['reserve_bytes'])
    target=dest/s['filename']; count=0
    with session.get(s['url'],stream=True,timeout=TIMEOUT) as r:
        check_response(r)
        if r.status_code!=200 or r.headers.get('Content-Encoding','identity')!='identity': raise AcquisitionError('Unexpected download response')
        if probe['etag'] and r.headers.get('ETag')!=probe['etag']: raise AcquisitionError('Remote archive changed after probe')
        with target.open('xb') as f:
            for chunk in r.iter_content(1024*1024):
                count+=len(chunk)
                if count>size or count>max_bytes: raise AcquisitionError('Archive exceeds approved size')
                require_space(dest,len(chunk),settings['reserve_bytes'])
                f.write(chunk)
        if count!=size: raise AcquisitionError('Incomplete archive')
        meta={'url':r.url,'etag':r.headers.get('ETag'),'last_modified':r.headers.get('Last-Modified'),'bytes':count}
    extract_selected(target,dest,s['members'],settings['reserve_bytes'])
    return [meta]

def _snapshots(base):
    return sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith('.')) if base.exists() else []

def verify_dataset(source_id, *, root):
    s,_=_source(root,source_id)
    base=Path(root).resolve()/'data/raw'/source_id
    paths=_snapshots(base)
    if not paths: raise AcquisitionError(f'No acquired snapshots: {source_id}')
    return [verify_folder(p) for p in paths]

def fetch_dataset(source_id, *, root, max_archive_bytes=None, refresh=False):
    root=Path(root).resolve(); s,settings=_source(root,source_id)
    base=root/'data/raw'/source_id; base.mkdir(parents=True,exist_ok=True)
    # Exclusive lock per source; crash leaves a lock requiring deliberate removal.
    lock=base/'.acquisition.lock'
    try: lock.mkdir()
    except FileExistsError as e: raise AcquisitionError(f'Source locked: {lock}') from e
    stage=None
    try:
        paths=_snapshots(base)
        for p in reversed(paths):
            m=verify_folder(p)
            if m['configuration']==s and not refresh:
                return {**m,'reused':True}
        if refresh and s['kind']=='zip': raise AcquisitionError('Pinned archive cannot be refreshed; change release explicitly')
        stamp=now().replace(':','').replace('+','_')+'-'+uuid.uuid4().hex[:8]
        final=base/(s['version']+'-'+stamp)
        stage=Path(tempfile.mkdtemp(prefix='.stage-',dir=base))
        with _session() as session:
            requests_log=(_download_zip(session,s,stage,settings,max_archive_bytes) if s['kind']=='zip' else fetch_wdi(session,s,stage,settings))
        m={'source':source_id,'status':'success','acquired_at':now(),'configuration':s,'snapshot':final.relative_to(root).as_posix(),'requests':requests_log,'files':file_records(stage),'validation':'file integrity and basic source schema only'}
        write_json(stage/'manifest.json',m)
        stage.rename(final); stage=None
        log.info('Acquired %s at %s',source_id,final)
        return m
    except Exception:
        log.exception('Acquisition failed for %s',source_id)
        raise
    finally:
        if stage is not None: shutil.rmtree(stage,ignore_errors=True)
        lock.rmdir()
