#!/usr/bin/env python3
"""Run the T-matrix builder again with the command of an earlier `./bem solve` run.

`./bem solve` removes foreign BEM_* variables, so an experimental solver switch
cannot be tried through it. This script takes the saved command and
environment of a finished or failed run (RUN/launch.json), points it at a new
output folder, adds the given settings and options, and runs it.

Usage: replay.py RUN NEW_OUT [profile=production] [NAME=VALUE ...] [-- extra builder options]
Example: replay.py runs/base_k5 runs/k5_l2p64 BEM_FMM_L2P_FP32=0 -- --max-pairs-this-run 2

profile=production adds the settings of the repository's production launcher
(scripts/run_large_tmatrix.py: solver_profile(ref) and --fast-mlfma) before
the NAME=VALUE items, which can still override single settings.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main():
    arguments = sys.argv[1:]
    extra = []
    if '--' in arguments:
        split = arguments.index('--')
        arguments, extra = arguments[:split], arguments[split+1:]
    if len(arguments) < 2:
        raise SystemExit(__doc__)
    source, target = Path(arguments[0]), Path(arguments[1]).resolve()
    launch = json.loads((source / 'launch.json').read_text())
    command = list(launch['command'])
    root = Path(__file__).resolve().parents[1]
    # The saved command names the checkout it ran in; run this checkout's builder.
    command[1] = str(root / 'scripts' / Path(command[1]).name)
    command[command.index('--out') + 1] = str(target / 'result')
    command += extra
    environment = {k: v for k, v in os.environ.items() if not k.startswith('BEM_')}
    environment.update(launch['environment'])
    for item in arguments[2:]:
        name, value = item.split('=', 1)
        if name == 'profile':
            if value != 'production':
                raise SystemExit('unknown profile ' + value)
            sys.path.insert(0, str(root / 'scripts'))
            from run_large_tmatrix import solver_profile
            reference = int(command[command.index('--ref') + 1])
            threads = environment.get('OMP_NUM_THREADS')
            environment.update(solver_profile(reference))
            # The launcher's 16 host threads are its machine's choice, not a solver setting.
            if threads:
                environment['OMP_NUM_THREADS'] = threads
            if '--fast-mlfma' not in command:
                command.append('--fast-mlfma')
        else:
            environment[name] = value
    (target / 'result').mkdir(parents=True, exist_ok=True)
    (target / 'launch.json').write_text(json.dumps(dict(
        command=command, environment={k: v for k, v in environment.items()
                                      if k.startswith(('BEM_', 'OMP_', 'OPENBLAS_'))}), indent=2) + '\n')
    start = time.monotonic()
    with (target / 'builder.log').open('w') as log:
        status = subprocess.run(command, cwd=root, env=environment, stdout=log, stderr=subprocess.STDOUT).returncode
    print(f'exit {status} wall_s {time.monotonic() - start:.1f} log {target / "builder.log"}')
    return status


if __name__ == '__main__':
    raise SystemExit(main())
