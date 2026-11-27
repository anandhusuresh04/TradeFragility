import json, hashlib
from pathlib import Path
r=Path(__file__).resolve().parent
m=json.loads((r/'package_manifest.json').read_text(encoding='utf-8'))
for k,v in m['files'].items():
 p=r/k
 if not p.is_file() or p.stat().st_size != v['bytes'] or hashlib.sha256(p.read_bytes()).hexdigest()!=v['sha256']: raise SystemExit('FAIL: '+k)
print('PACKAGE INTEGRITY PASS:',len(m['files']),'registered files')
