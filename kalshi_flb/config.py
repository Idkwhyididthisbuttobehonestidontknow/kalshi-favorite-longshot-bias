"""Pre-registered study parameters.

Freeze these BEFORE looking at out-of-sample results. Changing them after
seeing the OOS numbers turns the test into a fishing expedition.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class StudyConfig:
    # Hypothesis H1 parameters
    oos_start: str = "2026-07-01"        # markets closing on/after this date are out-of-sample
    entry_hours_before_close: float = 24.0
    closing_hours_before_close: float = 1.0   # "closing line" snapshot for CLV
    favorite_threshold: float = 0.80     # buy the side whose taker price is >= this
    max_price: float = 0.99              # a 99c+ contract cannot cover the fee rounding
    alpha: float = 0.05
    min_oos_contracts: int = 1000

    # Data-quality filters
    max_spread: float = 0.10             # drop markets with bid/ask wider than 10c at entry
    max_staleness_hours: float = 6.0     # entry quote must be at most this old
    min_volume: int = 100                # lifetime contracts traded

    # Fees (Kalshi general taker schedule; some series use other multipliers)
    taker_fee_rate: float = 0.07
    contracts_per_order: int = 100       # fee is rounded up per order, so order size matters
    maker_fee_rate: float = 0.0175       # only on series whose fee_type charges makers

    # Inference
    n_bootstrap: int = 10_000
    seed: int = 7

    # Sizing
    kelly_fraction: float = 0.25
    max_bet_fraction: float = 0.05       # cap per position
    max_daily_exposure: float = 0.5      # per close-day; entries at T-24h overlap two days, so total stays <= 1


DEFAULT = StudyConfig()
