"""Phase 02C: scan historical trade and evaluate conditional coverage."""
import argparse
import logging
from pathlib import Path
from tradefragility.exploration.coverage import run_coverage, verify_coverage


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]); p.add_argument('--audit-run',type=Path)
    p.add_argument('--baci-snapshot'); p.add_argument('--wdi-snapshot'); p.add_argument('--years',type=int,nargs='+',help='Optional pilot years; omit for complete archive')
    p.add_argument('--verify',type=Path); a=p.parse_args()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    try:
        if a.verify:
            verify_coverage(a.verify); print('Coverage artifact integrity and table reconciliation: PASS'); return 0
        if not a.audit_run: p.error('--audit-run is required unless verifying')
        path,s=run_coverage(a.root,a.audit_run,a.years,a.baci_snapshot,a.wdi_snapshot)
        print('Status:',s['status'],'\nOutputs:',path,'\nScientific readiness:',s['scientific_readiness'])
        print('Years:',s['selected_years'],'\nStructural review years:',s['structural_review_years'],'\n2024 reconciliation:',s['checks'].get('2024','not scanned'))
        for r in s['annual']:
            print(r['year'],'rows:',r['rows'],'products:',r['distinct_products'],'entities:',r['distinct_entities'],'q_blank_share:',r['blank_q_row_share'],'scope:',r['integration_scope'],'duplicate_evidence:',r['duplicate_evidence'])
        return 0
    except Exception:
        logging.exception('Coverage analysis failed'); return 1

if __name__=='__main__': raise SystemExit(main())
