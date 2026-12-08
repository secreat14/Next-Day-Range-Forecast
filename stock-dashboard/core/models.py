"""Value objects and validation rules shared by every core module.

The dashboard works with two kinds of value: an ``Instrument`` (what is traded)
and a ``Bar`` (one completed trading day of prices for one instrument). Errors
that are safe to show in the browser are raised as ``MarketError``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import math
import re
from zoneinfo import ZoneInfo


NEW_YORK = ZoneInfo('America/New_York')
"""Time zone of the NYSE. Every session date in the app is a New York date."""

MAX_SYMBOL_LENGTH = 12
SYMBOL_PATTERN = re.compile(r'[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)?')

DEFAULT_INSTRUMENTS: tuple[tuple[str, str, str], ...] = (
    ('AAPL', 'Apple', 'EQUITY'),
    ('MSFT', 'Microsoft', 'EQUITY'),
    ('AMZN', 'Amazon', 'EQUITY'),
    ('SPY', 'S&P 500 ETF', 'ETF'),
    ('QQQ', 'Nasdaq-100 ETF', 'ETF'),
    ('IWM', 'Russell 2000 ETF', 'ETF'),
)
"""Instruments seeded into every new price store as ``(symbol, name, kind)``."""


class MarketError(Exception):
    """An error whose code is safe to return to the browser.

    The web layer turns it into ``{"error": code}`` with ``status`` as the HTTP
    status. Internal details belong in the log, never in ``code``.

    Args:
        code: Short machine-readable reason, for example ``'symbol_not_found'``.
        status: HTTP status the web layer should send. Defaults to 503.

    Example:
        >>> error = MarketError('symbol_not_found', 404)
        >>> (error.code, error.status)
        ('symbol_not_found', 404)
    """

    def __init__(self, code: str, status: int = 503) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def utc_now() -> datetime:
    """Return the current time as an aware UTC datetime.

    This is the default clock. Classes that depend on time accept a clock
    argument so tests can pass a fixed one instead.

    Returns:
        The current time in UTC.

    Example:
        >>> utc_now().tzinfo is UTC
        True
    """
    return datetime.now(UTC)


def normalize_symbol(value: object) -> str:
    """Clean a ticker symbol typed by a user or sent by the browser.

    Upper-cases the value, trims spaces and turns a class-share dot into a dash
    (``BRK.B`` becomes ``BRK-B``, Yahoo's spelling). Anything that is not a plain
    ticker is rejected, which also blocks path tricks such as ``../AAPL``.

    Args:
        value: The raw value. Non-strings are rejected.

    Returns:
        The normalized symbol.

    Raises:
        MarketError: ``invalid_symbol`` (400) if the value is not a valid ticker.

    Example:
        >>> normalize_symbol(' brk.b ')
        'BRK-B'
    """
    symbol = value.strip().upper().replace('.', '-') if isinstance(value, str) else ''
    if len(symbol) > MAX_SYMBOL_LENGTH or not SYMBOL_PATTERN.fullmatch(symbol):
        raise MarketError('invalid_symbol', 400)
    return symbol


@dataclass(frozen=True)
class Bar:
    """One completed trading session for one instrument.

    Attributes:
        session: New York trading date as ``'YYYY-MM-DD'``. Strings in this
            format sort in date order, which the store and service rely on.
        open: Opening price.
        high: Highest price of the session.
        low: Lowest price of the session.
        close: Closing price (split- and dividend-adjusted where available).
        volume: Shares traded.
    """

    session: str
    open: float
    high: float
    low: float
    close: float
    volume: int

    def is_valid(self) -> bool:
        """Check that the bar's prices and volume can describe a real session.

        Every price must be finite and positive, the low must not exceed the
        open or close, the high must not be below them, and volume must not be
        negative. Both price providers drop bars that fail this check.

        Returns:
            True if the bar is usable.

        Example:
            >>> Bar('2026-11-23', 100, 104, 98, 102, 50).is_valid()
            True
            >>> Bar('2026-11-23', 100, 99, 98, 102, 50).is_valid()
            False
        """
        prices = (self.open, self.high, self.low, self.close)
        return (
            all(math.isfinite(price) and price > 0 for price in prices)
            and self.low <= min(self.open, self.close)
            and max(self.open, self.close) <= self.high
            and self.volume >= 0
        )

    def quote(self, previous_close: float) -> list[float]:
        """Return the bar in the compact list form the chart expects.

        Args:
            previous_close: Close of the session before this one.

        Returns:
            ``[open, high, low, close, volume, previous_close]``.

        Example:
            >>> Bar('2026-11-23', 100, 104, 98, 102, 50).quote(101)
            [100, 104, 98, 102, 50, 101]
        """
        return [self.open, self.high, self.low, self.close, self.volume, previous_close]


@dataclass(frozen=True)
class Instrument:
    """A stock or ETF the dashboard can track.

    Attributes:
        symbol: Normalized ticker, for example ``'AAPL'``.
        name: Display name, for example ``'Apple Inc.'``.
        kind: ``'EQUITY'`` or ``'ETF'`` (Alpaca-only symbols use ``'US_EQUITY'``).
    """

    symbol: str
    name: str
    kind: str
