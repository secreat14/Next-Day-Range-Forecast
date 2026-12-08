"""Abstract base class for price providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping

from core.models import Bar, Instrument, MarketError


class PriceProvider(ABC):
    """A source of daily bars. Subclasses fetch the data; the base finishes it.

    ``ForecastService`` depends only on this class. A subclass that does not
    implement ``fetch()`` cannot be instantiated.

    Attributes:
        name: Display name shown in the dashboard.
        key: Short id used in the database file name.

    Example:
        >>> class Fixed(PriceProvider):
        ...     name, key = 'Fixed', 'fixed'
        ...     def fetch(self, symbol):
        ...         return Instrument(symbol, symbol, 'EQUITY'), []
        >>> Fixed().fetch('AAPL')[0].symbol
        'AAPL'
    """

    name: str
    key: str

    @abstractmethod
    def fetch(self, symbol: str) -> tuple[Instrument, list[Bar]]:
        """Return the instrument and its bars in ascending session order.

        Args:
            symbol: A normalized symbol.

        Returns:
            The instrument and its bars.

        Raises:
            MarketError: If the data cannot be fetched or is unusable.

        Example:
            >>> instrument, bars = provider.fetch('AAPL')
        """

    @staticmethod
    def finish(bars: Mapping[str, Bar], empty_error: MarketError) -> list[Bar]:
        """Shared last step of ``fetch()``: reject an empty result, then sort by session.

        Args:
            bars: Valid bars keyed by session; a later duplicate has already replaced an earlier one.
            empty_error: The error to raise when no bar is left.

        Returns:
            The bars in ascending session order.

        Raises:
            MarketError: ``empty_error`` if ``bars`` is empty.

        Example:
            >>> PriceProvider.finish({'2026-11-24': bar}, MarketError('symbol_not_found', 404))
            [Bar(session='2026-11-24', ...)]
        """
        if not bars:
            raise empty_error
        return sorted(bars.values(), key=lambda bar: bar.session)
