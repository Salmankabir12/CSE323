"""Explicit recovery policy with a bounded budget per manual launch."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RecoveryPolicy:
    enabled: bool = False
    max_restarts: int = 3
    base_delay: float = 1.0

    def __post_init__(self):
        if not isinstance(self.max_restarts, int) or not 0 <= self.max_restarts <= 10:
            raise ValueError('Restart limit must be an integer from 0 to 10')
        if not math.isfinite(self.base_delay) or not .1 <= self.base_delay <= 30:
            raise ValueError('Initial delay must be between 0.1 and 30 seconds')


@dataclass(frozen=True)
class Decision:
    action: str
    delay: float = 0


class RecoveryBudget:
    def __init__(self):
        self.used = 0

    def decide(self, policy, returncode, intentional=False):
        if intentional:
            return Decision('stopped')
        if returncode == 0:
            return Decision('normal')
        if not policy.enabled:
            return Decision('disabled')
        if self.used >= policy.max_restarts:
            return Decision('limit')
        return Decision('restart', min(policy.base_delay * 2 ** self.used, 30))
