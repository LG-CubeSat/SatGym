"""Scenario configuration: YAML in, one fully resolved scenario out.

This package must not import torch, because Basilisk worker processes load it.
"""

from cubesat_adcs.config.loader import ScenarioTemplate, load_scenario
from cubesat_adcs.config.schema import Scenario

__all__ = ["Scenario", "ScenarioTemplate", "load_scenario"]
