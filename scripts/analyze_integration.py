"""Phase 02D: temporal crosswalk, controlled integration and selection evidence."""
import argparse
import logging
from pathlib import Path
from tradefragility.exploration.integration import run_integration, verify_integration


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]); p.add_argument('--coverage-run',type=Path); p.add_argument('--audit-run',type=Path)
    p.add_argument('--baci-snapshot'); p.add_argument('--wdi-snapshot'); p.add_argument('--years',type=int,nargs='+'); p.add_argument('--verify',type=Path)
    a=p.parse_args(); logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    try:
        if a.verify:
            s=verify_integration(a.verify,a.coverage_run); print('Integration artifact integrity and reconciliation: PASS'); print('Years:',s['selected_years']); return 0
        if not a.coverage_run or not a.audit_run: p.error('--coverage-run and --audit-run required for execution')
        out,s=run_integration(a.root,a.coverage_run,a.audit_run,a.baci_snapshot,a.wdi_snapshot,a.years)
        print('Status:',s['status'],'\nOutputs:',out,'\nScientific readiness:',s['scientific_readiness'])
        print('Years:',s['selected_years'],'\nRecords conserved:',sum(r['rows'] for r in s['checks']),'\nPrior coverage rows reconciled:',sum(r['prior_coverage_rows'] for r in s['checks']))
        return 0
    except Exception:
        logging.exception('Integration analysis failed'); return 1

if __name__=='__main__': raise SystemExit(main())
