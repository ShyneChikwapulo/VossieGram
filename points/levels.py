"""Levels derived from XP. Nothing here is stored, so the curve can be tuned later.

Level n starts at 100 * (n - 1) ** 2 XP: level 2 at 100, level 3 at 400, level 4 at
900. Early levels come quickly, and each one takes a little more effort than the last.
"""
from dataclasses import dataclass
from math import isqrt

STEP = 100


def xp_for_level(level):
    """The XP at which `level` begins."""
    if level < 1:
        raise ValueError('Levels start at 1.')
    return STEP * (level - 1) ** 2


def level_for(xp):
    if xp < 0:
        raise ValueError('XP cannot be negative.')
    return 1 + isqrt(xp // STEP)


@dataclass(frozen=True)
class Progress:
    level: int
    xp: int
    level_start: int
    next_level_at: int

    @property
    def into_level(self):
        return self.xp - self.level_start

    @property
    def span(self):
        return self.next_level_at - self.level_start

    @property
    def to_next(self):
        return self.next_level_at - self.xp

    @property
    def percent(self):
        """Whole percent through the level, rounded down."""
        return self.into_level * 100 // self.span


def progress(xp):
    level = level_for(xp)
    return Progress(
        level=level,
        xp=xp,
        level_start=xp_for_level(level),
        next_level_at=xp_for_level(level + 1),
    )
