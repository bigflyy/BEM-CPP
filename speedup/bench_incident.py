#!/usr/bin/env python3
"""Time the incident-field preparation of T-matrix packets, CPU only.

Compares what `./bem solve` uses today (RegularFieldCache, one thread) with the
separable cache and the optional native packet library, on the same packets,
and checks that all variants produce the same fields.

Usage: bench_incident.py [--points N] [--order L] [--ka KA] [--threads T]
                         [--library bin/libtmatrix_packet.so] [--positions FILE.npy]
"""
import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def prism_points(count, aspect=1.6495721976846451, seed=7):
    """Points on a regular hexagonal prism, with the D6h repetition of a real mesh."""
    rng = np.random.default_rng(seed)
    per_wedge = max(1, count // 24)
    # One fundamental wedge of the side face and of the cap, then all 24 images.
    half_width, half_height = 0.5, 0.5 * aspect
    side = np.column_stack((np.full(per_wedge // 2, half_width),
                            rng.uniform(0, half_width / np.sqrt(3), per_wedge // 2),
                            rng.uniform(0, half_height, per_wedge // 2)))
    radius = rng.uniform(0, half_width, per_wedge - per_wedge // 2)
    cap = np.column_stack((radius, radius * rng.uniform(0, 1 / np.sqrt(3), len(radius)),
                           np.full(len(radius), half_height)))
    wedge = np.vstack((side, cap))
    images = []
    for turn in range(6):
        c, s = np.cos(turn * np.pi / 3), np.sin(turn * np.pi / 3)
        rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        for mirror_y in (1, -1):
            for mirror_z in (1, -1):
                images.append((wedge * [1, mirror_y, mirror_z]) @ rotation.T)
    return np.ascontiguousarray(np.vstack(images))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--points', type=int, default=330000)
    parser.add_argument('--order', type=int, default=36)
    parser.add_argument('--ka', type=float, default=20.)
    parser.add_argument('--threads', type=int, default=3)
    parser.add_argument('--library', type=Path, default=ROOT / 'bin' / 'libtmatrix_packet.so')
    parser.add_argument('--positions', type=Path)
    parser.add_argument('--packets', type=int, default=3)
    args = parser.parse_args()

    from tmatrix_reference import modes
    import tmatrix_c6

    positions = np.load(args.positions) if args.positions else prism_points(args.points)
    # The solver scales the particle so that the wave number is ka in its units.
    modal = modes(args.order)
    degree = max(1, args.order // 2)
    wanted = [i for i, (p, l, m) in enumerate(modal) if l in (degree, degree + 1) and m >= 0]
    groups = tmatrix_c6.packets(modal, wanted, reflection=True)[:args.packets]
    print(f'points={len(positions)} order={args.order} packets={len(groups)} '
          f'modes_per_packet={[len(g) for g in groups]} threads={args.threads}')

    def run(label, separable, threads, library):
        os.environ['BEM_INCIDENT_THREADS'] = str(threads)
        if library:
            os.environ['BEM_TMATRIX_INCIDENT_LIBRARY'] = str(library)
        else:
            os.environ.pop('BEM_TMATRIX_INCIDENT_LIBRARY', None)
        import tmatrix_incident
        import tmatrix_pipeline
        fields = np.empty((2, len(positions), 6), np.complex128)
        start = time.perf_counter()
        preparation = tmatrix_pipeline.IncidentPreparation(positions, modal, args.ka, fields,
                                                           cache=True, prefetch=False, separable=separable)
        setup = time.perf_counter() - start
        times, outputs = [], []
        for group in groups:
            scales, combined, seconds, wait, _ = preparation.get('packed', group, True)
            times.append(seconds)
            outputs.append((np.array(scales), np.array(combined), fields.copy()))
        preparation.close()
        print(f'{label:34s} setup_s={setup:6.2f} per_packet_s={np.mean(times):7.3f} (each: '
              + ' '.join(f'{t:.2f}' for t in times) + ')')
        return np.mean(times), outputs

    reference_time, reference = run('regular cache, 1 thread (default)', False, 1, None)
    variants = [('separable cache, 1 thread', True, 1, None),
                (f'separable cache, {args.threads} threads', True, args.threads, None)]
    if args.library.is_file():
        variants.append((f'separable + native, {args.threads} threads', True, args.threads, args.library))
        variants.append(('separable + native, 1 thread', True, 1, args.library))
    else:
        print(f'native library not found: {args.library}')
    for label, separable, threads, library in variants:
        seconds, outputs = run(label, separable, threads, library)
        worst = 0.
        for (scales_a, combined_a, fields_a), (scales_b, combined_b, fields_b) in zip(reference, outputs):
            # Compare the physical packet: normalized field times its scale.
            a = fields_a * combined_a[:, None, None]
            b = fields_b * combined_b[:, None, None]
            worst = max(worst, float(np.max(np.abs(a - b)) / np.max(np.abs(a))),
                        float(np.max(np.abs(scales_a - scales_b) / np.abs(scales_a))))
        print(f'{"":34s} speedup={reference_time / seconds:6.2f}x max_relative_difference={worst:.2e}')


if __name__ == '__main__':
    main()
