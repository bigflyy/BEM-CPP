#!/usr/bin/env python3
"""Compare the results of two T-matrix runs of the same case.

Usage: compare_runs.py REFERENCE_RUN OTHER_RUN [OTHER_RUN ...]

Prints, for each other run, the relative difference of the T-matrix and the
largest difference of the 16 orientation-averaged Mueller elements, each
normalized by the reference M11 at the same angle (the metric of AGENTS.md).
"""
import json
import sys
from pathlib import Path

import numpy as np


def result_dir(run):
    run = Path(run)
    return run / 'result' if (run / 'result').is_dir() else run


def load(run):
    folder = result_dir(run)
    matrix = np.load(folder / 'tmatrix.npy', mmap_mode='r') if (folder / 'tmatrix.npy').is_file() else None
    mueller = None
    if (folder / 'average.json').is_file():
        mueller = np.asarray(json.loads((folder / 'average.json').read_text())['mueller'], float)
    return matrix, mueller


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    reference_matrix, reference_mueller = load(sys.argv[1])
    for other in sys.argv[2:]:
        matrix, mueller = load(other)
        line = [f'{other} vs {sys.argv[1]}:']
        if reference_matrix is not None and matrix is not None and matrix.shape == reference_matrix.shape:
            difference = np.linalg.norm(np.asarray(matrix) - np.asarray(reference_matrix))
            line.append(f'T relative difference {difference / np.linalg.norm(reference_matrix):.3e}')
        else:
            line.append('T not comparable')
        if reference_mueller is not None and mueller is not None and mueller.shape == reference_mueller.shape:
            # average.json stores [angle][row][column]; M11 is element [0][0].
            m11 = reference_mueller[:, 0, 0][:, None, None]
            relative = np.abs(mueller - reference_mueller) / m11
            worst = np.unravel_index(np.argmax(relative), relative.shape)
            line.append(f'max |dM_ij|/M11 {100 * relative.max():.3e} % at angle index {worst[0]}, '
                        f'element {worst[1] + 1}{worst[2] + 1}')
        else:
            line.append('Mueller not comparable')
        print(' '.join(line))


if __name__ == '__main__':
    main()
