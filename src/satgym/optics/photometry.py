"""Photon counts from V magnitudes and B-V colours."""

from __future__ import annotations

import torch
from torch import Tensor

SUN_MAGNITUDE = -26.74  # V at 1 AU
SUN_COLOR = 0.65
PLANCK, LIGHT, BOLTZMANN = 6.62607015e-34, 299792458.0, 1.380649e-23
V_WAVELENGTH = 545e-9
V_ZERO = 3.631e-11 / (PLANCK * LIGHT / V_WAVELENGTH)  # photons / s / m^2 / nm at V = 0


def temperature(color: Tensor) -> Tensor:
    """Blackbody temperature (K) for a B-V colour (Ballesteros 2012)."""
    return 4600 * (1 / (0.92 * color + 1.7) + 1 / (0.92 * color + 0.62))


def photon_flux(magnitude: Tensor, color: Tensor, band_nm: tuple[float, float]) -> Tensor:
    """Photons / s / m^2 inside a wavelength band.

    The star is a blackbody of the right colour, scaled to its V magnitude. Red stars are
    therefore brighter to a silicon detector than their V magnitude suggests.
    """
    low, high = band_nm
    edges = torch.linspace(low, high, 65, dtype=torch.float64, device=color.device)
    wavelength = (edges[1:] + edges[:-1]) / 2 * 1e-9
    k = PLANCK * LIGHT / (BOLTZMANN * temperature(color.double()))[..., None]

    def photons(lam):
        return lam**-4 / torch.expm1(k / lam)

    v = torch.as_tensor(V_WAVELENGTH, dtype=torch.float64, device=color.device)
    shape = (photons(wavelength) / photons(v)).mean(-1)
    return V_ZERO * (high - low) * shape * 10 ** (-0.4 * magnitude.double())
