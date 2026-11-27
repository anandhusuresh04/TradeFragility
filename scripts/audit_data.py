"""Phase 02B: audit the exact snapshots accepted by Phase 02A."""
import argparse
import logging
from pathlib import Path
from tradefragility.exploration.quality import run_quality
from tradefragility.acquisition.manifest import verify_folder


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]); p.add_argument('--inventory-run',type=Path)
    p.add_argument('--baci-snapshot'); p.add_argument('--wdi-snapshot'); p.add_argument('--verify',type=Path)
    a=p.parse_args(); logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    try:
        if a.verify:
            verify_folder(a.verify); print('Quality artifact integrity: PASS'); return 0
        if not a.inventory_run: p.error('--inventory-run is required unless verifying')
        path,s=run_quality(a.root,a.inventory_run,a.baci_snapshot,a.wdi_snapshot)
        print('Status:',s['status'],'\nOutputs:',path,'\nBlockers:',s['blockers'],'\nScientific readiness:',s['scientific_readiness'])
        for t in s['trade']: print(t['file'],'rows:',t['rows'],'keys:',t['keys'],'quantity:',t['quantity'])
        print('Preliminary integration:',s['integration'])
        print('Reviewed mapping counts:',s['reviewed_mapping_counts_by_year'])
        print('Directional mapping coverage:',s['directional_mapping_coverage'])
        print('Encoding review:',s['encoding_review'])
        print('Measurement review:',s['measurement_review']['status'])
        print('Reviewed aggregate IDs:',[(r['nested_id'],r['candidate_metadata_id'],r['review_status']) for r in s['aggregate_mapping_review']])
        print('WDI reconciliation:',s['wdi_reconciliation_patterns'])
        return 2 if s['blockers'] else 0
    except Exception:
        logging.exception('Quality audit failed'); return 1

if __name__=='__main__': raise SystemExit(main())
