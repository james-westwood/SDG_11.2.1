"""Largest-remainder rounding: whole numbers that add up to a stated total."""
import math

EPSILON = 1e-9  # float noise tolerated when flooring (2.9999999999 counts as 3)


def round_half_up(x):
    """Round to the nearest whole number, halves upward, as an int."""
    return int(math.floor(x + 0.5))


def largest_remainder(values, total=None):
    """Round non-negative ``values`` to ints that sum to ``total``.

    Each value is floored, then the largest fractional remainders get one extra
    each (ties: earlier index first) until the sum equals ``total``. ``total``
    defaults to the rounded sum of ``values``.

    Raises ValueError on a negative or NaN value, a negative total, or a total
    that no rounding of ``values`` can reach.
    """
    values = [float(v) for v in values]
    if any(math.isnan(v) or v < 0 for v in values):
        raise ValueError(f"values must be non-negative numbers, got {values}")
    if total is None:
        total = round_half_up(sum(values))
    if total < 0:
        raise ValueError(f"total must not be negative, got {total}")
    floors = [int(math.floor(v + EPSILON)) for v in values]
    extra = int(total) - sum(floors)
    if extra < 0 or extra > len(values):
        raise ValueError(
            f"total {total} cannot be reached by rounding {values} "
            f"(floors sum to {sum(floors)})")
    order = sorted(range(len(values)), key=lambda i: (-(values[i] - floors[i]), i))
    for i in order[:extra]:
        floors[i] += 1
    return floors
