"""Odds conversions in plain functions (American odds throughout)."""
import math


def implied_prob(american):
    """Break-even win chance for American odds, including the book's cut."""
    a = float(american)
    return -a / (-a + 100) if a < 0 else 100 / (a + 100)


def to_decimal(american):
    a = float(american)
    return 1 + (100 / -a if a < 0 else a / 100)


def to_american(prob):
    """Fair American odds for a win probability."""
    if prob <= 0 or prob >= 1 or math.isnan(prob):
        return float("nan")
    return -100 * prob / (1 - prob) if prob >= 0.5 else 100 * (1 - prob) / prob


def no_vig(p_a, p_b):
    """Remove the book's cut from a two-way market: returns fair probabilities that sum to 1."""
    total = p_a + p_b
    return p_a / total, p_b / total


def hold(price_a, price_b):
    """The book's built-in margin for a two-way market (lower = better for bettors)."""
    return implied_prob(price_a) + implied_prob(price_b) - 1


def profit(american, stake):
    """Profit on a winning bet."""
    return stake * (to_decimal(american) - 1)


def fmt_american(a):
    if a is None or (isinstance(a, float) and math.isnan(a)):
        return "—"
    a = int(round(a))
    return f"+{a}" if a > 0 else str(a)


def better_price(a, b):
    """True if American price a pays more than b."""
    return to_decimal(a) > to_decimal(b)
