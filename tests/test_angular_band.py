"""The reduced far-field grid of the unified front end projects like the default one."""
import math
from pathlib import Path
import sys
import numpy as np
import pytest
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R/'scripts'))
from bem_cli import reduced_band
from tmatrix_projection import SphericalProjector
from tmatrix_reference import tangent_frame


def project(order,band,ka,points,electric,magnetic):
    z,w=np.polynomial.legendre.leggauss(band)
    zz,pp=np.meshgrid(z,np.arange(2*band)*np.pi/band,indexing='ij')
    r=np.stack((np.sqrt(1-zz*zz)*np.cos(pp),np.sqrt(1-zz*zz)*np.sin(pp),zz),axis=-1).reshape(-1,3)
    _,_,et,ep=tangent_frame(r)
    phase=np.exp(-1j*ka*(r@points.T))
    j,m=phase@electric,phase@magnetic
    far=j-r*np.sum(r*j,axis=1)[:,None]-np.cross(r,m)
    transverse=np.stack((np.einsum('ni,ni->n',et,far),np.einsum('ni,ni->n',ep,far)),axis=1).reshape(-1)
    return SphericalProjector(order,z,w)@transverse


@pytest.mark.parametrize('ka,order', [(3.,9), (6.,14), (6.,5)])
def test_reduced_band_reproduces_projection_of_sources_on_the_enclosing_sphere(ka,order):
    rng=np.random.default_rng(5)
    points=rng.normal(size=(80,3));points/=np.linalg.norm(points,axis=1)[:,None]
    points[40:]*=rng.uniform(.2,1,size=(40,1))
    electric=rng.normal(size=(80,3))+1j*rng.normal(size=(80,3))
    magnetic=rng.normal(size=(80,3))+1j*rng.normal(size=(80,3))
    band=reduced_band(order,ka)
    assert order<band<=2*order+4
    reference=project(order,2*order+4,ka,points,electric,magnetic)
    reduced=project(order,band,ka,points,electric,magnetic)
    assert np.linalg.norm(reduced-reference)<=1e-11*np.linalg.norm(reference)


def test_reduced_band_never_exceeds_the_builder_default_and_saves_at_automatic_order():
    for kr in (1.,7.,29.,58.,115.):
        automatic=max(3,math.ceil(kr+4*kr**(1/3)+2))
        for order in (3,automatic//2,automatic,2*automatic):
            band=reduced_band(order,kr)
            assert order<band<=2*order+4
        if kr>=7:assert reduced_band(automatic,kr)<.75*(2*automatic+4)
