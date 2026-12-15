"""Sequence inference utilities without pattern knowledge."""

from __future__ import annotations

from collections import Counter
from typing import Iterable, List, Optional, Tuple


def match_fraction(seq: Iterable[Optional[int]], lag: int, min_pairs: int = 5) -> float:
    """Compute match fraction between seq and seq shifted by lag."""
    arr = list(seq)
    if lag <= 0 or lag >= len(arr):
        return 0.0
    matches = 0
    pairs = 0
    for i in range(len(arr) - lag):
        a = arr[i]
        b = arr[i + lag]
        if a is None or b is None:
            continue
        pairs += 1
        if a == b:
            matches += 1
    if pairs < min_pairs:
        return 0.0
    return matches / pairs


def estimate_period_from_matches(
    seq: Iterable[Optional[int]],
    max_period: Optional[int] = None,
    min_period: int = 1,
    min_pairs: int = 5,
) -> Tuple[int, float]:
    """Estimate period via match fraction peaks."""
    arr = list(seq)
    if not arr:
        return 0, 0.0
    if max_period is None or max_period >= len(arr):
        max_period = len(arr) // 2 if len(arr) > 1 else 1
    best_period = 0
    best_score = 0.0
    for lag in range(min_period, max_period + 1):
        score = match_fraction(arr, lag, min_pairs=min_pairs)
        if score > best_score:
            best_score = score
            best_period = lag
    return best_period, best_score


def infer_pattern(seq: Iterable[Optional[int]], period: int) -> List[int]:
    """Infer a repeating pattern using the most common label per offset."""
    arr = list(seq)
    if period <= 0:
        return []
    pattern: List[int] = []
    for offset in range(period):
        counter: Counter[int] = Counter()
        for idx in range(offset, len(arr), period):
            val = arr[idx]
            if val is not None:
                counter[int(val)] += 1
        if not counter:
            pattern.append(-1)
        else:
            pattern.append(counter.most_common(1)[0][0])
    return pattern


def fill_sequence_with_pattern(
    seq: Iterable[Optional[int]],
    pattern: List[int],
) -> List[int]:
    """Fill missing values in seq with the inferred pattern."""
    arr = list(seq)
    if not pattern:
        return [(-1 if v is None else int(v)) for v in arr]
    filled = []
    for idx, val in enumerate(arr):
        if val is None:
            filled.append(pattern[idx % len(pattern)])
        else:
            filled.append(int(val))
    return filled
