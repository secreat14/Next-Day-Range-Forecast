from datetime import UTC, datetime
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from config import Settings
from core.models import Bar, MarketError
from core.providers import AlpacaCredentials, AlpacaDaily, PriceProvider, YahooFinance, build_provider
from core.providers.http import JsonHttpClient


def test_yahoo_skips_missing_close_and_adjusts_ohlc():
    payload = {'chart': {'result': [{
        'meta': {'instrumentType': 'EQUITY', 'currency': 'USD', 'exchangeTimezoneName': 'America/New_York',
                 'symbol': 'AAPL', 'shortName': 'Apple Inc.'},
        'timestamp': [1795444200, 1795530600],
        'indicators': {
            'quote': [{'open': [100, 105], 'high': [110, 112], 'low': [95, 102], 'close': [105, None],
                       'volume': [50, 80]}],
            'adjclose': [{'adjclose': [52.5, None]}],
        },
    }]}}
    instrument, bars = YahooFinance.parse('AAPL', payload)
    assert instrument.name == 'Apple Inc.'
    assert bars == [Bar('2026-11-23', 50, 55, 47.5, 52.5, 50)]


def test_yahoo_rejects_non_usd_listings():
    payload = {'chart': {'result': [{'meta': {'instrumentType': 'EQUITY', 'currency': 'EUR',
                                              'exchangeTimezoneName': 'Europe/Berlin', 'symbol': 'SAP'}}]}}
    with pytest.raises(MarketError, match='unsupported_symbol'):
        YahooFinance.parse('SAP', payload)


def test_alpaca_parse_drops_impossible_bars():
    payload = {'bars': {'AAPL': [
        {'t': '2026-11-24T05:00:00Z', 'o': 100, 'h': 105, 'l': 98, 'c': 102, 'v': 2000},
        {'t': '2026-11-25T05:00:00Z', 'o': 100, 'h': 99, 'l': 98, 'c': 102, 'v': 2000},
        {'t': '2026-11-26T05:00:00Z', 'o': 'x', 'h': 105, 'l': 98, 'c': 102, 'v': 2000},
    ]}}
    assert list(AlpacaDaily.parse(payload, 'AAPL')) == [Bar('2026-11-24', 100, 105, 98, 102, 2000)]


class FakeOpener:
    """Stands in for ``urlopen``: returns a body or raises a prepared error."""

    def __init__(self, body: bytes = b'{}', error: Exception | None = None) -> None:
        self.body, self.error = body, error

    def __call__(self, request, timeout):
        if self.error:
            raise self.error
        return BytesIO(self.body)


REQUEST = Request('https://data.example.com/v2/bars?symbols=AAPL')


def test_json_client_returns_decoded_json():
    assert JsonHttpClient(opener=FakeOpener(b'{"ok": true}')).get(REQUEST) == {'ok': True}


@pytest.mark.parametrize(('status', 'code', 'http_status'), [
    (401, 'invalid_api_keys', 401), (403, 'api_access_denied', 403), (500, 'provider_unavailable', 503),
])
def test_json_client_maps_http_errors(status, code, http_status):
    error = HTTPError(REQUEST.full_url, status, 'error', {}, None)
    client = JsonHttpClient(opener=FakeOpener(error=error))
    with pytest.raises(MarketError) as raised:
        client.get(REQUEST, {401: ('invalid_api_keys', 401), 403: ('api_access_denied', 403)})
    assert (raised.value.code, raised.value.status) == (code, http_status)


@pytest.mark.parametrize('opener', [
    FakeOpener(error=URLError('certificate verify failed')),
    FakeOpener(error=TimeoutError()),
    FakeOpener(b'not json'),
])
def test_json_client_maps_network_and_format_errors_and_logs_them(opener, caplog):
    with pytest.raises(MarketError, match='provider_unavailable'):
        JsonHttpClient(opener=opener).get(REQUEST)
    assert 'data.example.com/v2/bars' in caplog.text
    assert 'symbols=AAPL' not in caplog.text


class PagedHttp:
    """Fake client that returns prepared pages in order."""

    def __init__(self, pages):
        self.pages = list(pages)

    def get(self, request, status_errors=None):
        return self.pages.pop(0)


def record(day: str) -> dict:
    return {'t': f'{day}T05:00:00Z', 'o': 100, 'h': 105, 'l': 98, 'c': 102, 'v': 2000}


def alpaca(pages) -> AlpacaDaily:
    return AlpacaDaily(AlpacaCredentials('PK', 'secret'), http=PagedHttp(pages),
                       clock=lambda: datetime(2026, 11, 30, 22, 0, tzinfo=UTC))


def test_alpaca_fetch_follows_pages_and_uses_catalog_names():
    pages = [{'bars': {'AAPL': [record('2026-11-24')]}, 'next_page_token': 'p2'},
             {'bars': {'AAPL': [record('2026-11-25')]}, 'next_page_token': None}]
    instrument, bars = alpaca(pages).fetch('aapl')
    assert instrument.name == 'AAPL' and instrument.kind == 'US_EQUITY'
    assert [bar.session for bar in bars] == ['2026-11-24', '2026-11-25']


def test_alpaca_fetch_refuses_a_repeated_page_token():
    pages = [{'bars': {}, 'next_page_token': 'p2'}, {'bars': {}, 'next_page_token': 'p2'}]
    with pytest.raises(MarketError, match='invalid_provider_data'):
        alpaca(pages).fetch('AAPL')


def test_provider_without_fetch_cannot_be_created():
    class Incomplete(PriceProvider):
        name, key = 'Incomplete', 'incomplete'

    with pytest.raises(TypeError, match='fetch'):
        Incomplete()


def test_both_providers_are_price_providers():
    assert isinstance(YahooFinance(), PriceProvider)
    assert isinstance(AlpacaDaily(AlpacaCredentials('PK', 'secret')), PriceProvider)


def test_finish_sorts_bars_and_rejects_an_empty_result():
    late, early = Bar('2026-11-25', 100, 105, 98, 102, 1), Bar('2026-11-24', 100, 105, 98, 102, 1)
    assert PriceProvider.finish({late.session: late, early.session: early}, MarketError('x')) == [early, late]
    with pytest.raises(MarketError, match='symbol_not_found'):
        PriceProvider.finish({}, MarketError('symbol_not_found', 404))


def test_alpaca_credentials_hide_the_secret():
    assert 'secret' not in repr(AlpacaCredentials('PK123', 'very-secret'))


def test_build_provider_prefers_alpaca_only_when_keys_are_set():
    keys = AlpacaCredentials('PK', 'secret')
    assert isinstance(build_provider(Settings(), lambda symbol: None), YahooFinance)
    assert isinstance(build_provider(Settings(alpaca=keys), lambda symbol: None), AlpacaDaily)
    assert isinstance(build_provider(Settings(alpaca=keys, provider='yahoo'), lambda symbol: None), YahooFinance)
