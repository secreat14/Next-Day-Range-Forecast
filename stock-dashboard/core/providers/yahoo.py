"""Price provider for Yahoo Finance's public daily chart endpoint."""

from __future__ import annotations

from datetime import UTC, datetime
import math
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request

from core.models import NEW_YORK, Bar, Instrument, MarketError
from core.providers.provider import PriceProvider
from core.providers.http import JsonHttpClient


class YahooFinance(PriceProvider):
    """Fetches about two years of split- and dividend-adjusted daily bars.

    Args:
        http: Client used for requests; a default one is created if omitted.

    Example:
        >>> instrument, bars = YahooFinance().fetch('AAPL')
        >>> instrument.name
        'Apple Inc.'
    """

    name = 'Yahoo Finance'
    key = 'yahoo'
    url = 'https://query1.finance.yahoo.com/v8/finance/chart/'

    def __init__(self, http: JsonHttpClient | None = None) -> None:
        self.http = http or JsonHttpClient()

    def fetch(self, symbol: str) -> tuple[Instrument, list[Bar]]:
        """Download and parse the daily history of one symbol.

        Args:
            symbol: A normalized symbol.

        Returns:
            The instrument and its bars in ascending session order.

        Raises:
            MarketError: ``symbol_not_found`` (404), ``unsupported_symbol``
                (400), ``provider_unavailable`` or ``invalid_provider_data``.

        Example:
            >>> YahooFinance().fetch('SPY')[0].kind
            'ETF'
        """
        query = urlencode({'range': '2y', 'interval': '1d', 'includePrePost': 'false'})
        request = Request(self.url + symbol + '?' + query, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
        payload = self.http.get(request, {404: ('symbol_not_found', 404)})
        try:
            return self.parse(symbol, payload)
        except (KeyError, TypeError, IndexError, ValueError) as error:
            raise MarketError('invalid_provider_data') from error

    @staticmethod
    def parse(symbol: str, payload: dict[str, Any]) -> tuple[Instrument, list[Bar]]:
        """Turn a Yahoo chart response into an instrument and adjusted bars.

        Only USD-priced equities and ETFs on a New York exchange are accepted.
        Rows with a missing or invalid price are skipped. Open, high and low
        are scaled by ``adjclose / close`` so splits and dividends do not show
        up as false ranges.

        Args:
            symbol: The symbol that was requested.
            payload: The decoded JSON response.

        Returns:
            The instrument and its bars in ascending session order.

        Raises:
            MarketError: ``symbol_not_found``, ``unsupported_symbol`` or
                ``invalid_provider_data`` when no usable row remains.
            KeyError: If the payload is missing a required field.

        Example:
            >>> YahooFinance.parse('AAPL', payload)[1][0]
            Bar(session='2026-11-23', open=50.0, high=55.0, low=47.5, close=52.5, volume=50)
        """
        chart = payload['chart']
        if not chart['result']:
            raise MarketError('symbol_not_found', 404)
        result = chart['result'][0]
        meta = result['meta']
        kind = meta.get('instrumentType')
        if kind not in {'EQUITY', 'ETF'} or meta.get('currency') != 'USD' or meta.get('exchangeTimezoneName') != NEW_YORK.key:
            raise MarketError('unsupported_symbol', 400)
        if meta.get('symbol') != symbol:
            raise MarketError('symbol_not_found', 404)
        instrument = Instrument(symbol, (meta.get('shortName') or meta.get('longName') or symbol)[:120], kind)
        prices = result['indicators']['quote'][0]
        adjustments = result['indicators']['adjclose'][0]['adjclose']
        bars: dict[str, Bar] = {}
        for timestamp, open_, high, low, close, volume, adjusted in zip(
            result['timestamp'], prices['open'], prices['high'], prices['low'], prices['close'], prices['volume'], adjustments,
            strict=True,
        ):
            if None in (open_, high, low, close, volume, adjusted) or not (math.isfinite(adjusted) and adjusted > 0):
                continue
            session = datetime.fromtimestamp(timestamp, UTC).astimezone(NEW_YORK).date().isoformat()
            raw = Bar(session, open_, high, low, close, int(volume))
            # Validate the raw prices; the adjustment below scales them all by one positive factor.
            if not raw.is_valid():
                continue
            factor = adjusted / close
            bars[session] = Bar(session, open_ * factor, high * factor, low * factor, adjusted, raw.volume)
        return instrument, PriceProvider.finish(bars, MarketError('invalid_provider_data'))
