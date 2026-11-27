"""Run Phase 02A locally; no network access."""
import argparse
import logging
from pathlib import Path
from tradefragility.exploration.inventory import run_inventory
from tradefragility.acquisition.manifest import verify_folder


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--baci-snapshot'); p.add_argument('--wdi-snapshot')
    p.add_argument('--verify',type=Path,help='Verify a published inventory output directory')
    a=p.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    try:
        if a.verify:
            verify_folder(a.verify); print('Inventory artifact integrity: PASS'); return 0
        print('Verifying raw snapshots and scanning actual files; no raw data is modified.',flush=True)
        path,r=run_inventory(a.root,a.baci_snapshot,a.wdi_snapshot)
        print(f"Status: {r['status']}\nOutputs: {path}")
        print('Archive years:',r['baci']['archive_years'])
        for t in r['baci']['trade_tables']:
            print(t['file'], 'rows:',t['rows'],'issues:',t['issues'])
        print('WDI indicators:',len(r['world_bank']['indicators']))
        print('Country match:',r['integration'].get('counts',r['integration']['status']))
        print('Blockers:',r['blockers'])
        print('Warnings:',r['warnings'])
        return 2 if r['blockers'] else 0
    except Exception as e:
        print(f'Inventory failed: {type(e).__name__}: {e}'); return 1

if __name__=='__main__': raise SystemExit(main())
