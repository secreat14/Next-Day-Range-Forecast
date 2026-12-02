"""Price providers: the interface the service depends on, and the factory that picks one."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

from core.models import Bar, Instrument
from core.providers.alpaca import AlpacaCredentials, AlpacaDaily
from core.providers.yahoo import YahooFinance

if TYPE_CHECKING:
    from config import Settings


class PriceProvider(Protocol):
    """Anything that can fetch an instrument and its daily bars.

    ``YahooFinance``, ``AlpacaDaily`` and the tests' fake provider all match
    this shape without inheriting from it.

    Attributes:
        name: Display name shown in the dashboard.
        key: Short id used in the database file name.
    """

    name: str
    key: str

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
        ...


def build_provider(settings: Settings, lookup: Callable[[str], Instrument | None]) -> PriceProvider:
    """Choose the price provider from the settings.

    Alpaca is used when both keys are set in ``.env`` and the provider is not
    forced to Yahoo; otherwise Yahoo.

    Args:
        settings: Startup settings.
        lookup: Catalog lookup that gives Alpaca its display names.

    Returns:
        The provider to inject into the service.

    Example:
        >>> build_provider(Settings(), store.instrument).name
        'Yahoo Finance'
    """
    if settings.provider != 'yahoo' and settings.alpaca is not None:
        return AlpacaDaily(settings.alpaca, lookup)
    return YahooFinance()


__all__ = ['AlpacaCredentials', 'AlpacaDaily', 'PriceProvider', 'YahooFinance', 'build_provider']
