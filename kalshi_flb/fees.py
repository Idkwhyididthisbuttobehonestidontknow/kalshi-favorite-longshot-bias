"""Kalshi trading fees.

General taker schedule: fee = ceil_to_cent(rate * C * P * (1 - P)) per order,
where C = contracts and P = price in dollars. Check Kalshi's current fee
schedule: some series (e.g. index markets) use a lower rate, and some charge
maker fees.
"""
import numpy as np


def taker_fee_per_contract(price, contracts: int = 100, rate: float = 0.07):
    """Fee in dollars per contract, with the per-order round-up spread over C contracts."""
    p = np.asarray(price, dtype=float)
    raw_cents = rate * contracts * p * (1.0 - p) * 100.0
    # tiny epsilon so float noise like 175.00000001 does not round up an extra cent
    order_fee_cents = np.ceil(raw_cents - 1e-9)
    return order_fee_cents / 100.0 / contracts
