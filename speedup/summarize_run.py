#!/usr/bin/env python3
"""Print where a Muller T-matrix run spent its time.

Usage: summarize_run.py RUN_DIR [RUN_DIR ...] [--json OUT]

RUN_DIR is the --out folder of `./bem solve` (it holds result/summary.json) or
the result folder itself. The per-packet timing fields written by the worker
are summed, so two runs of the same case can be compared line by line.
"""
import argparse
import json
from pathlib import Path


def load(run):
    run = Path(run)
    for candidate in (run / 'result' / 'summary.json', run / 'summary.json'):
        if candidate.is_file():
            return json.loads(candidate.read_text()), candidate
    raise FileNotFoundError(f'no summary.json under {run}')


def summarize(run):
    data, path = load(run)
    pairs = data.get('pairs_this_run') or []
    sums, kinds = {}, {}
    for status in pairs:
        kinds[status.get('rhs_kind')] = kinds.get(status.get('rhs_kind'), 0) + 1
        for key, value in status.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if key.endswith('_s') or key in ('iterations', 'iterations_x', 'iterations_y',
                                             'host_strict_checks_x', 'host_strict_checks_y'):
                sums[key] = sums.get(key, 0.0) + value
    operator = data.get('operator') or {}
    parameters = data.get('parameters') or {}
    setup = {k: v for k, v in operator.items()
             if k.endswith('_s') and isinstance(v, (int, float)) and v >= 0.05}
    result = dict(
        summary=str(path), ka=parameters.get('ka'), ref=parameters.get('ref'), order=parameters.get('order'),
        tol=parameters.get('tol'), dofs=operator.get('system_dofs'), modes=data.get('mode_count'),
        complete=data.get('complete'), pairs=len(pairs), kinds=kinds,
        end_to_end_s=data.get('end_to_end_s'), elapsed_this_run_s=data.get('elapsed_this_run_s'),
        analytic_so3_s=data.get('analytic_so3_s'), setup_s=setup,
        maximum_strict_residual=data.get('maximum_strict_residual'),
        new_direction_field_error=data.get('new_direction_field_error'),
        sums={k: sums[k] for k in sorted(sums, key=lambda k: -sums[k]) if sums[k] >= 0.05})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('runs', nargs='+')
    parser.add_argument('--json', type=Path, help='also write the summaries to this file')
    args = parser.parse_args()
    results = [summarize(run) for run in args.runs]
    for r in results:
        print('==', r['summary'])
        print(f"   ka={r['ka']} ref={r['ref']} L={r['order']} tol={r['tol']} dofs={r['dofs']} modes={r['modes']}"
              f" complete={r['complete']} packets={r['pairs']} {r['kinds']}")
        print(f"   end_to_end_s={r['end_to_end_s']:.1f} worker_loop_s={r['elapsed_this_run_s']:.1f}"
              f" so3_s={r['analytic_so3_s']} max_strict_residual={r['maximum_strict_residual']}"
              f" new_direction_error={r['new_direction_field_error']}")
        print('   setup:', ', '.join(f'{k}={v:.1f}' for k, v in r['setup_s'].items()))
        print('   packet sums:', ', '.join(f'{k}={v:.1f}' for k, v in r['sums'].items()))
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
