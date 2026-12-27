"""Fault injection: when faults act, and what they do to sensors and actuators."""

from cubesat_adcs.config.faults import FAULT_TYPES, Fault
from cubesat_adcs.faults.engine import Effects, FaultEngine

__all__ = ["FAULT_TYPES", "Effects", "Fault", "FaultEngine"]
