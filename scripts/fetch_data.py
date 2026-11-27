import argparse
import json
import logging
from pathlib import Path
from tradefragility.acquisition import fetch_dataset, preflight, verify_dataset, list_datasets
from tradefragility.acquisition.config import load_config

def main():
    p=argparse.ArgumentParser(description='TradeFragility acquisition')
    p.add_argument('action',choices=['list','check','fetch','verify'])
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    group=p.add_mutually_exclusive_group()
    group.add_argument('--source'); group.add_argument('--profile')
    p.add_argument('--max-archive-bytes',type=int)
    p.add_argument('--refresh',action='store_true')
    args=p.parse_args(); root=args.root.resolve()
    (root/'logs').mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[logging.FileHandler(root/'logs/acquisition.log',encoding='utf-8'),logging.StreamHandler()])
    try:
        if args.action=='list':
            print(json.dumps(list_datasets(root),indent=2)); return 0
        cfg=load_config(root)
        if not (args.source or args.profile): p.error('--source or --profile required')
        ids=[args.source] if args.source else cfg['profiles'][args.profile]
        for sid in ids:
            if args.action=='check': result=preflight(sid,root=root)
            elif args.action=='verify': result=verify_dataset(sid,root=root)
            else: result=fetch_dataset(sid,root=root,max_archive_bytes=args.max_archive_bytes,refresh=args.refresh)
            print(json.dumps(result,indent=2))
        return 0
    except Exception as e:
        logging.error('%s: %s',type(e).__name__,e); return 1

if __name__=='__main__': raise SystemExit(main())
