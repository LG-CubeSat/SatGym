"""Fault injection: when faults act, and what they do to sensors and actuators."""

from satgym.config.faults import FAULT_TYPES, Fault
from satgym.faults.engine import Effects, FaultEngine

__all__ = ["FAULT_TYPES", "Effects", "Fault", "FaultEngine"]
