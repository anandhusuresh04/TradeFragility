"""Create a separate, editable Deneb pilot. Never modifies native V5 or permanent project."""
from pathlib import Path
import argparse,hashlib,json,shutil,re
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--choice',choices=['concentration','discoveries','bilateral','forecast-lens','benchmark','waterfall','all'],default='concentration');a=p.parse_args();root=Path(__file__).resolve().parents[1];dest=a.output.resolve();assert not dest.exists(),f'Destination exists: {dest}';assert root.resolve() not in dest.parents,'Destination must be outside native project';assert dest not in root.resolve().parents,'Destination must not contain native project'
sha=lambda b:hashlib.sha256(b).hexdigest();read=lambda p:json.loads(p.read_text(encoding='utf-8'))
def write(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
manifest=read(root/'package_manifest.json')
for n,h in manifest['files'].items():
 f=root/n;assert f.is_file() and f.stat().st_size==h['bytes'] and sha(f.read_bytes())==h['sha256'],f'Native input changed: {n}'
reg=read(root/'optional_deneb/pilot_registry.json');names=['concentration','discoveries','bilateral','forecast-lens','benchmark','waterfall'];chosen=reg['candidates'] if a.choice=='all' else [reg['candidates'][names.index(a.choice)]]
shutil.copytree(root,dest,ignore=shutil.ignore_patterns('.pbi','__pycache__','*.pbix'))
rp=dest/'TradeFragility.Report/definition/report.json';report=read(rp);guid=reg['appsource_guid'];report['publicCustomVisuals']=list(dict.fromkeys(report.get('publicCustomVisuals',[])+[guid]));write(rp,report)
for c in chosen:
 src=dest/'optional_deneb/pilot_visuals'/c['spec'];tgt=dest/'TradeFragility.Report/definition/pages'/c['page']/'visuals'/c['visual']/'visual.json';v=read(src);assert v['name']==read(tgt)['name'] and v['position']==read(tgt)['position'];shutil.copyfile(src,tgt)
# Open the first selected pilot's page; original page order and navigation unchanged.
pm=dest/'TradeFragility.Report/definition/pages/pages.json';m=read(pm);m['activePageName']=chosen[0]['page'];write(pm,m)
# DataRoot points to the separate pilot copy, never to the immutable native V5 data folder.
mp=dest/'TradeFragility.SemanticModel/definition/expressions.tmdl';text=mp.read_text(encoding='utf-8');path=str(dest/'dashboard_data').replace('"','""');text=re.sub(r'(?m)^expression DataRoot = "[^"]*"',lambda _:f'expression DataRoot = "{path}"',text);mp.write_text(text,encoding='utf-8')
# Pilot fingerprint manifest; original native manifest stays untouched.
write(dest/'DENEB_PILOT_STATUS.json',{'status':'PILOT_GENERATED_DESKTOP_REQUIRED','choice':a.choice,'custom_visual_count':len(chosen),'original_native_path':str(root),'desktop_tested':False,'selected_replacements':chosen,'data_unchanged':True})
(dest/'READ_ME_FIRST.md').write_text('# Deneb isolated compatibility pilot\n\nThis is a separate generated copy. Open TradeFragility.pbip in Desktop with AppSource access enabled. If a custom visual fails, close this copy without saving; the native V5 project is untouched. The visual is read-only during pilot (selection disabled) and does not replace native interaction acceptance. Verify hover, labels, colors, denominators and refresh before promoting it.\n',encoding='utf-8')
files={f.relative_to(dest).as_posix():{'bytes':f.stat().st_size,'sha256':sha(f.read_bytes())} for f in sorted(dest.rglob('*')) if f.is_file() and f.name!='package_manifest.json'};write(dest/'package_manifest.json',{'status':'DENEB_PILOT_DESKTOP_PENDING','files':files});print('DENEB PILOT GENERATED:',dest);print('CUSTOM VISUAL DEFINITIONS:',len(chosen));print('Open:',dest/'TradeFragility.pbip')
