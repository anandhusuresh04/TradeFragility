"""Explicit concentration generation and verification modes."""

import argparse
import logging
from pathlib import Path

from tradefragility.exploration.concentration import (
    PILOT,
    HISTORICAL_AUTHORIZATION,
    run_pilot,
    verify_pilot,
    run_historical,
    verify_historical,
)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)

    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--historical',action='store_true')
    mode.add_argument('--verify-historical',type=Path)

    p.add_argument(
        '--root',type=Path,
        default=Path(__file__).resolve().parents[1],
    )

    p.add_argument('--coverage-run',required=True,type=Path)
    p.add_argument('--integration-run',required=True,type=Path)
    p.add_argument('--notebook01-run',required=True,type=Path)

    p.add_argument('--years',nargs='+',type=int)
    p.add_argument('--chunk-size',type=int,default=100000)
    p.add_argument('--authorize-historical')

    a = p.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s',
    )

    if a.pilot and tuple(a.years or ())!=PILOT:
        p.error('--pilot requires --years 1999 2000 2023 2024')

    if not a.pilot and a.years is not None:
        p.error('--years is valid only with --pilot')

    if a.historical:
        if a.authorize_historical!=HISTORICAL_AUTHORIZATION:
            p.error(
                'Explicit historical authorization token required'
            )
    elif a.authorize_historical is not None:
        p.error('Authorization token is valid only with --historical')

    inputs = (
        a.coverage_run,a.integration_run,a.notebook01_run
    )

    try:
        if a.verify:
            s=verify_pilot(a.verify,*inputs)
            print('Pilot artifact integrity and reconciliation: PASS')
        elif a.verify_historical:
            s=verify_historical(
                a.verify_historical,*inputs,root=a.root
            )
            print('Historical artifact integrity and reconciliation: PASS')
        elif a.pilot:
            out,s=run_pilot(
                a.root,*inputs,a.years,a.chunk_size
            )
            print('Outputs:',out)
        else:
            out,s=run_historical(
                a.root,*inputs,
                authorization=a.authorize_historical,
                chunk_size=a.chunk_size,
            )
            print('Outputs:',out)

        print('Status:',s['status'])
        print('Run ID:',s['run_id'])
        print('Years:',s['selected_years'])
        print('Scientific readiness:',s['scientific_readiness'])
        return 0

    except Exception:
        logging.exception(
            'Concentration operation failed; no successful '
            'generation should be inferred'
        )
        return 1


if __name__=='__main__':
    raise SystemExit(main())
