"""Workarounds for Basilisk 2.12 behaviour that would otherwise bite at a distance."""

from __future__ import annotations


def illumination(payload) -> float:
    """Sunlit fraction from an eclipse message: 0 is full shadow, 1 is full sun.

    Basilisk is renaming shadowFactor to illuminationFactor, but 2.12 adds the new name to
    only one of several generated copies of the class. Which copy ``read()`` returns depends
    on import order, so neither name is safe to use directly.
    """
    try:
        return payload.illuminationFactor
    except AttributeError:
        return payload.shadowFactor
