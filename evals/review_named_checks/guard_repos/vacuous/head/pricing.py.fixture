"""Price calculation for checkout."""


def _money(value):
    """Round to cents. A price is never negative."""
    if value < 0:
        raise ValueError("invalid discount")
    return round(value, 2)


def apply_discount(price, percent):
    if percent > 100:
        raise ValueError("invalid discount")
    return _money(price - price * percent / 100)
