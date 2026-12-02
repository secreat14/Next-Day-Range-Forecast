"""Price providers: the base class the service depends on, and the factory that picks one."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from core.models import Instrument
from core.providers.alpaca import AlpacaCredentials, AlpacaDaily
from core.providers.provider import PriceProvider
from core.providers.yahoo import YahooFinance

if TYPE_CHECKING:
    from config import Settings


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
