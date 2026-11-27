"""Finalize the R3 archive only after both independent audits pass."""
from pathlib import Path
import hashlib, json, zipfile
r=Path(__file__).resolve().parent.parent
sha=lambda b:hashlib.sha256(b).hexdigest()
for f,status in [('static_validation.json','PAGE01_R3_STATIC_ACCEPTANCE_PASS_DESKTOP_PENDING'),('independent_readback.json','R2_INDEPENDENT_DATA_READBACK_PASS'),('r3_validation.json','R3_STATIC_AND_DATA_READBACK_PASS_DESKTOP_PENDING')]:
 d=json.loads((r/'validation'/f).read_text(encoding='utf-8'));assert d['status']==status,(f,d['status'])
files={}
for p in sorted(r.rglob('*')):
 if p.is_file() and p.name!='package_manifest.json' and not any(v in {'.pbi','__pycache__'} for v in p.relative_to(r).parts):
  b=p.read_bytes();files[p.relative_to(r).as_posix()]={'bytes':len(b),'sha256':sha(b)}
m={'status':'PAGE01_R3_CANDIDATE_DESKTOP_PENDING','files':files};mp=r/'package_manifest.json';mp.write_text(json.dumps(m,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
out=r.parent/(r.name+'.zip');assert not out.exists(),f'Destination exists: {out}'
with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for f in files:z.write(r/f,r.name+'/'+f)
 z.write(mp,r.name+'/package_manifest.json')
with zipfile.ZipFile(out) as z:
 assert z.testzip() is None;assert set(z.namelist())=={r.name+'/'+f for f in files}|{r.name+'/package_manifest.json'}
 assert json.loads(z.read(r.name+'/package_manifest.json'))==m
 for k,v in files.items():
  b=z.read(r.name+'/'+k);assert len(b)==v['bytes'] and sha(b)==v['sha256'],k
print(json.dumps({'zip':str(out),'sha256':sha(out.read_bytes()),'bytes':out.stat().st_size,'registered_members_verified':len(files)},indent=2))
