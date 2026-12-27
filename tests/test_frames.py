import pytest
import torch
from Basilisk.utilities import RigidBodyKinematics as rbk

from cubesat_adcs import frames as F


@pytest.fixture(autouse=True)
def double_precision():
    torch.set_default_dtype(torch.float64)
    yield
    torch.set_default_dtype(torch.float32)


G = torch.Generator().manual_seed(0)


def quats(n=200):
    return F.canonical(F.normalize(torch.randn(n, 4, generator=G)))


def test_matches_basilisk_conventions():
    for q, p in zip(quats(20), quats(20), strict=True):
        assert torch.allclose(F.to_dcm(q), torch.tensor(rbk.EP2C(q.numpy())), atol=1e-13)
        s = torch.tensor(rbk.C2MRP(F.to_dcm(q).numpy()))
        assert torch.allclose(F.from_mrp(s), q, atol=1e-12)
        both = torch.tensor(rbk.addEP(q.numpy(), p.numpy()))  # B from N, then S from B
        assert torch.allclose(F.canonical(F.mul(q, p)), F.canonical(both), atol=1e-12)


def test_composition_order_and_rotation():
    q_BN, q_SB, v = quats(), quats(), torch.randn(200, 3, generator=G)
    assert torch.allclose(F.to_dcm(F.mul(q_BN, q_SB)), F.to_dcm(q_SB) @ F.to_dcm(q_BN))
    assert torch.allclose(F.rotate(q_BN, v), F.matvec(F.to_dcm(q_BN), v))
    assert torch.allclose(F.rotate(F.conj(q_BN), F.rotate(q_BN, v)), v)


def test_round_trips():
    q = torch.cat([quats(), F.from_rotvec(torch.pi * torch.eye(3))])  # include half turns
    assert torch.allclose(F.to_dcm(F.from_dcm(F.to_dcm(q))), F.to_dcm(q), atol=1e-12)
    assert torch.allclose(F.to_dcm(F.from_mrp(F.to_mrp(q))), F.to_dcm(q), atol=1e-12)
    assert torch.allclose(F.to_dcm(F.from_rotvec(F.to_rotvec(q))), F.to_dcm(q), atol=1e-12)
    assert torch.equal(F.from_scalar_last(F.to_scalar_last(q)), q)


def test_error_angle_resolves_microarcseconds():
    angle = torch.tensor([1e-11, 1e-6, 1.0, 3.0])
    d = F.from_rotvec(angle[:, None] * F.normalize(torch.randn(4, 3, generator=G)))
    q = quats(4)
    assert torch.allclose(F.error_angle(q, F.mul(q, d)), angle, rtol=1e-4)


def test_kinematics_direction():
    # Spin about +z: after a quarter turn, inertial x has components (0, -1, 0) in the body.
    q = F.integrate(torch.tensor([1.0, 0, 0, 0]), torch.tensor([0, 0, torch.pi / 2]), 1.0)
    assert torch.allclose(F.rotate(q, torch.tensor([1.0, 0, 0])), torch.tensor([0, -1.0, 0]))


def test_slerp_halfway():
    a, b = quats(), quats()
    m = F.slerp(a, b, torch.full((200,), 0.5))
    assert torch.allclose(F.error_angle(a, m), F.error_angle(m, b), atol=1e-9)


def test_orbital_frame():
    r, v = torch.tensor([7e6, 0, 0]), torch.tensor([0, 7.5e3, 0])
    c = F.orbital_dcm(r, v)
    assert torch.allclose(c @ (-r / 7e6), torch.tensor([0, 0, 1.0]))
    assert torch.allclose(c @ (v / 7.5e3), torch.tensor([1.0, 0, 0]))
    assert torch.isclose(torch.linalg.det(c), torch.tensor(1.0))


def test_geodetic_matches_astropy():
    from astropy import units as u
    from astropy.coordinates import EarthLocation

    r = F.normalize(torch.randn(50, 3, generator=G)) * (6378e3 + 1.2e6 * torch.rand(50, 1))
    lat, lon, h = F.ecef_to_geodetic(r)
    ref = EarthLocation.from_geocentric(*r.T.numpy(), unit=u.m)
    assert torch.allclose(lat, torch.tensor(ref.lat.rad), atol=1e-9)
    assert torch.allclose(lon, torch.tensor(ref.lon.rad), atol=1e-12)
    assert torch.allclose(h, torch.tensor(ref.height.to_value(u.m)), atol=1e-2)
