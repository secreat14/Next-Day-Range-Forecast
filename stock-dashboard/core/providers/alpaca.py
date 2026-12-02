"""Price provider for Alpaca's historical daily bars (SIP feed)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request

from core.models import NEW_YORK, Bar, Instrument, MarketError, normalize_symbol, utc_now
from core.providers.provider import PriceProvider
from core.providers.http import JsonHttpClient


@dataclass(frozen=True)
class AlpacaCredentials:
    """An Alpaca API key pair.

    The secret is left out of ``repr`` so it cannot leak into logs or tracebacks.

    Attributes:
        key_id: The API key ID.
        secret_key: The API secret key.

    Example:
        >>> AlpacaCredentials('PK123', 'very-secret')
        AlpacaCredentials(key_id='PK123')
    """

    key_id: str
    secret_key: str = field(repr=False)


class AlpacaDaily(PriceProvider):
    """Fetches about two years of adjusted daily bars from Alpaca's data API.

    Market data lives on ``data.alpaca.markets`` for paper and live keys alike.
    The bars endpoint returns prices only, so display names come from ``lookup``.

    Args:
        credentials: The API key pair.
        lookup: Returns a catalogued instrument for a symbol, or None.
        http: Client used for requests; a default one is created if omitted.
        clock: Returns the current UTC time; tests pass a fixed one.

    Example:
        >>> provider = AlpacaDaily(AlpacaCredentials('PK123', 'secret'), store.instrument)
        >>> provider.fetch('AAPL')[1][-1].session
        '2026-11-30'
    """

    name = 'Alpaca SIP'
    key = 'alpaca'
    url = 'https://data.alpaca.markets/v2/stocks/bars'

    def __init__(
        self,
        credentials: AlpacaCredentials,
        lookup: Callable[[str], Instrument | None] = lambda symbol: None,
        http: JsonHttpClient | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.credentials = credentials
        self.lookup = lookup
        self.http = http or JsonHttpClient()
        self.clock = clock

    def fetch(self, symbol: str) -> tuple[Instrument, list[Bar]]:
        """Download every page of daily bars for one symbol.

        Args:
            symbol: The symbol to fetch.

        Returns:
            The instrument and its bars in ascending session order.

        Raises:
            MarketError: ``invalid_api_keys`` (401), ``api_access_denied``
                (403), ``symbol_not_found`` (404), ``provider_unavailable`` or
                ``invalid_provider_data``.

        Example:
            >>> instrument, bars = provider.fetch('SPY')
            >>> len(bars) > 400
            True
        """
        symbol = normalize_symbol(symbol)
        # Stay 20 minutes behind now: the free plan only serves SIP data older than 15 minutes.
        end = self.clock() - timedelta(minutes=20)
        params: dict[str, Any] = {
            'symbols': symbol, 'timeframe': '1Day', 'start': (end - timedelta(days=731)).isoformat(),
            'end': end.isoformat(), 'adjustment': 'all', 'feed': 'sip', 'limit': 10000,
        }
        bars: dict[str, Bar] = {}
        while True:
            payload = self.request(params)
            bars.update({bar.session: bar for bar in self.parse(payload, symbol)})
            page = payload.get('next_page_token')
            if not page:
                break
            if page == params.get('page_token'):  # the same token twice would loop forever
                raise MarketError('invalid_provider_data')
            params['page_token'] = page
        ordered = self.finish(bars, MarketError('symbol_not_found', 404))
        instrument = self.lookup(symbol) or Instrument(symbol, symbol, 'US_EQUITY')
        return instrument, ordered

    def request(self, params: dict[str, Any]) -> dict[str, Any]:
        """Fetch one page of bars.

        Args:
            params: Query parameters, including ``page_token`` after page one.

        Returns:
            The decoded page, which has a ``bars`` object.

        Raises:
            MarketError: As listed for ``fetch()``.

        Example:
            >>> provider.request({'symbols': 'AAPL', 'timeframe': '1Day'})['bars'].keys()
            dict_keys(['AAPL'])
        """
        request = Request(self.url + '?' + urlencode(params), headers={'Accept': 'application/json'})
        # Unredirected headers are not forwarded if the server redirects elsewhere.
        request.add_unredirected_header('APCA-API-KEY-ID', self.credentials.key_id)
        request.add_unredirected_header('APCA-API-SECRET-KEY', self.credentials.secret_key)
        payload = self.http.get(request, {401: ('invalid_api_keys', 401), 403: ('api_access_denied', 403)})
        if not isinstance(payload, dict) or not isinstance(payload.get('bars'), dict):
            raise MarketError('invalid_provider_data')
        return payload

    @staticmethod
    def parse(payload: dict[str, Any], symbol: str) -> Iterator[Bar]:
        """Yield the valid bars of one symbol from a page.

        Records with missing or malformed fields, or that fail
        ``Bar.is_valid()``, are skipped.

        Args:
            payload: One decoded page.
            symbol: The symbol whose bars to read.

        Yields:
            Bars in the order Alpaca returned them.

        Example:
            >>> list(AlpacaDaily.parse({'bars': {'AAPL': [record]}}, 'AAPL'))
            [Bar(session='2026-11-24', open=100.0, high=105.0, low=98.0, close=102.0, volume=2000)]
        """
        for record in payload['bars'].get(symbol, []):
            try:
                session = datetime.fromisoformat(record['t']).astimezone(NEW_YORK).date().isoformat()
                bar = Bar(session, float(record['o']), float(record['h']), float(record['l']), float(record['c']), int(record['v']))
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
            if bar.is_valid():
                yield bar
