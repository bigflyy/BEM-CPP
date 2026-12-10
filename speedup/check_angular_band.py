#!/usr/bin/env python3
"""Check on the CPU that fewer far-field directions give the same T-matrix columns.

The builder samples the far field on a Gauss-Legendre x uniform grid with
`band` latitudes and 2*band longitudes and projects it onto vector spherical
harmonics up to order L. Its default is band = 2L+4. The quadrature is exact
when (field degree) + L <= 2*band-1, and the far field of sources inside a
sphere of radius R has no content above about kR + 10.5*(kR)^(1/3).

This script radiates random electric and magnetic point currents placed on a
hexagonal column (the worst case: sources at the enclosing radius), projects
the far field with the default band and with the reduced band of
`reduced_band`, and prints the largest difference of the coefficients.

Usage: check_angular_band.py [--ka KA ...] [--sources N]
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from tmatrix_projection import SphericalProjector  # noqa: E402
from tmatrix_reference import tangent_frame  # noqa: E402
from bem_cli import SCIICE_ASPECT, reduced_band  # noqa: E402


def column_points(count, aspect, rng):
    """Random points on a hexagonal column of unit volume-equivalent radius."""
    width = (8*math.pi/(3*math.sqrt(3)*aspect))**(1/3)
    half_height = aspect*width/2
    points = []
    while len(points) < count:
        turn = rng.integers(6)*math.pi/3
        c, s = math.cos(turn), math.sin(turn)
        if rng.random() < .6:
            local = np.array([width/2, rng.uniform(-1, 1)*width/(2*math.sqrt(3)), rng.uniform(-1, 1)*half_height])
        else:
            radius = rng.uniform(0, width/2)
            local = np.array([radius, radius*rng.uniform(-1, 1)/math.sqrt(3), half_height*rng.choice([-1, 1])])
        points.append([c*local[0]-s*local[1], s*local[0]+c*local[1], local[2]])
    points = np.array(points)
    # Include the farthest corners, which set the enclosing radius.
    points[:12] = [[width/math.sqrt(3)*math.cos(i*math.pi/3), width/math.sqrt(3)*math.sin(i*math.pi/3), z]
                   for i in range(6) for z in (-half_height, half_height)]
    return points


def projected(order, band, ka, points, electric, magnetic):
    z, w = np.polynomial.legendre.leggauss(band)
    zz, pp = np.meshgrid(z, np.arange(2*band)*np.pi/band, indexing='ij')
    directions = np.stack((np.sqrt(1-zz*zz)*np.cos(pp), np.sqrt(1-zz*zz)*np.sin(pp), zz), axis=-1).reshape(-1, 3)
    _, _, et, ep = tangent_frame(directions)
    far = np.zeros((len(directions), 3), complex)
    for start in range(0, len(directions), 4096):
        r = directions[start:start+4096]
        phase = np.exp(-1j*ka*(r@points.T))
        j = phase@electric
        m = phase@magnetic
        far[start:start+4096] = j-r*np.sum(r*j, axis=1)[:, None]-np.cross(r, m)
    transverse = np.stack((np.einsum('ni,ni->n', et, far), np.einsum('ni,ni->n', ep, far)), axis=1).reshape(-1)
    return SphericalProjector(order, z, w)@transverse, len(directions)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--ka', type=float, nargs='+', default=[5., 10., 20.])
    parser.add_argument('--sources', type=int, default=600)
    args = parser.parse_args()
    rng = np.random.default_rng(11)
    points = column_points(args.sources, SCIICE_ASPECT, rng)
    enclosing = float(np.max(np.linalg.norm(points, axis=1)))
    electric = rng.normal(size=(len(points), 3))+1j*rng.normal(size=(len(points), 3))
    magnetic = rng.normal(size=(len(points), 3))+1j*rng.normal(size=(len(points), 3))
    worst = 0.
    for ka in args.ka:
        kr = ka*enclosing
        automatic = max(3, math.ceil(kr+4*kr**(1/3)+2))
        # The front end's own order, and a user-truncated order below kR.
        for order in (automatic, max(3, int(.6*kr))):
            full, full_count = projected(order, 2*order+4, ka, points, electric, magnetic)
            band = reduced_band(order, kr)
            small, small_count = projected(order, band, ka, points, electric, magnetic)
            error = float(np.linalg.norm(small-full)/np.linalg.norm(full))
            worst = max(worst, error)
            print(f'ka={ka:g} kR={kr:.2f} L={order}: band {2*order+4} -> {band}, directions {full_count} -> '
                  f'{small_count} ({small_count/full_count:.2f}x), relative coefficient difference {error:.2e}')
    print(f'largest difference {worst:.2e}')
    return 0 if worst < 1e-10 else 1


if __name__ == '__main__':
    raise SystemExit(main())
