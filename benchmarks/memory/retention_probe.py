"""MEM-006: pure experimental accessibility policy; no storage or truth updates."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Accessibility:
    priority: float
    state: str
    half_life_days: float
    protected: bool
    deletion_allowed: bool = False


def assess(*, age_days, importance, reactivations, pinned=False, dependency=False):
    """Rank accessibility only; inputs are host metadata, not model confidence.

    age_days is time since the last eligible reactivation (or acquisition).
    Only deduplicated, policy-eligible reactivations should be counted by a host.
    Parameters are an uncalibrated heuristic, not biological retention estimates.
    Protected evidence remains recoverable regardless of the resulting priority.
    """
    for value in (age_days, importance):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError('INVALID_METADATA')
    if age_days < 0 or not 0 <= importance <= 1:
        raise ValueError('INVALID_METADATA')
    if type(reactivations) is not int or reactivations < 0:
        raise ValueError('INVALID_REACTIVATIONS')
    if type(pinned) is not bool or type(dependency) is not bool:
        raise ValueError('INVALID_PROTECTION')
    half_life = 7 + 83 * importance + 14 * math.log2(1 + min(reactivations, 32))
    priority = math.exp2(-age_days / half_life)
    state = ('ACTIVE' if priority >= .8 else 'ACCESSIBLE' if priority >= .4
             else 'LATENT' if priority >= .1 else 'COLD')
    return Accessibility(priority, state, half_life, pinned or dependency)
