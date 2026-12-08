"""End-to-end HTTP tests: a real DashboardServer on a free port, called with urllib."""

import http.client
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from app.http_handler import DashboardServer
from conftest import AFTER_CLOSE_NOV_24
from core.prediction import NextSessionForecaster
from core.service import ForecastService
from core.storage import MarketStore


class FakeHistory:
    state = 'ready'


@pytest.fixture
def server(tmp_path, calendar, provider):
    page = tmp_path / 'index.html'
    page.write_text('<!doctype html><title>Dashboard</title>')
    static = tmp_path / 'static'
    (static / 'css').mkdir(parents=True)
    (static / 'css' / 'app.css').write_text('body {}')
    service = ForecastService(MarketStore(tmp_path / 'market.sqlite3'), provider, calendar,
                              NextSessionForecaster(), clock=lambda: AFTER_CLOSE_NOV_24)
    server = DashboardServer(('127.0.0.1', 0), service, FakeHistory(), page, static)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def call(server, path, body=None, content_type='application/json'):
    """Return (status, headers, decoded body) for a request, including error responses."""
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    request = Request(f'http://127.0.0.1:{server.server_port}{path}', data=data,
                      headers={'Content-Type': content_type} if data is not None else {})
    try:
        with urlopen(request, timeout=30) as response:
            raw, status, headers = response.read(), response.status, response.headers
    except HTTPError as error:
        raw, status, headers = error.read(), error.code, error.headers
    is_json = headers.get_content_type() == 'application/json'
    return status, headers, json.loads(raw) if is_json else raw.decode()


def test_root_serves_the_page_with_security_headers(server):
    status, headers, body = call(server, '/')
    assert status == 200 and '<title>Dashboard</title>' in body
    assert headers['Cache-Control'] == 'no-store'
    assert headers['X-Content-Type-Options'] == 'nosniff'


def test_catalog_and_forecast_routes(server):
    status, _, catalog = call(server, '/api/instruments')
    assert status == 200 and catalog[0]['symbol'] == 'AAPL'
    status, _, forecast = call(server, '/api/forecast?symbol=aapl')
    assert status == 200 and forecast['latestSession'] == '2026-11-24'


@pytest.mark.parametrize(('path', 'status', 'code'), [
    ('/api/forecast?symbol=ZZZZ', 404, 'symbol_not_found'),
    ('/api/forecast?symbol=..%2Fx', 400, 'invalid_symbol'),
    ('/api/forecast', 400, 'invalid_symbol'),
    ('/nowhere', 404, 'not_found'),
])
def test_bad_requests_get_json_errors(server, path, status, code):
    assert call(server, path)[0::2] == (status, {'error': code})


def test_refresh_and_add_read_a_small_json_body(server):
    status, _, forecast = call(server, '/api/refresh', {'symbol': 'SPY'})
    assert status == 200 and forecast['instrument']['symbol'] == 'SPY'
    assert call(server, '/api/instruments', {'symbol': 'nvda'})[0::2] == (200, {'symbol': 'NVDA', 'name': 'NVDA Inc.', 'kind': 'EQUITY'})


@pytest.mark.parametrize(('body', 'content_type'), [
    (b'symbol=AAPL', 'application/x-www-form-urlencoded'),
    (b'{"symbol": "' + b'A' * 2000 + b'"}', 'application/json'),
    (b'{"ticker": "AAPL"}', 'application/json'),
    (b'not json', 'application/json'),
])
def test_malformed_bodies_are_rejected(server, body, content_type):
    assert call(server, '/api/refresh', body, content_type)[0::2] == (400, {'error': 'invalid_request'})


def test_static_files_are_served_with_their_type(server):
    status, headers, body = call(server, '/static/css/app.css')
    assert status == 200 and body == 'body {}'
    assert headers['Content-Type'].startswith('text/css')


def test_static_route_refuses_paths_outside_the_folder(server):
    connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=10)
    connection.request('GET', '/static/../index.html')  # sent as-is, without client-side normalization
    response = connection.getresponse()
    assert (response.status, json.loads(response.read())) == (404, {'error': 'not_found'})
    connection.close()


def test_history_files_report_503_while_building(server):
    server.history.state = 'building'
    status, headers, body = call(server, '/static/history/backtest.json')
    assert (status, body) == (503, {'error': 'history_building'})
    assert headers['Retry-After'] == '5'
    assert call(server, '/api/history/status')[2] == {'state': 'building'}


def test_unexpected_errors_become_500(server, monkeypatch):
    def broken():
        raise RuntimeError('boom')

    monkeypatch.setattr(server.service, 'catalog', broken)
    assert call(server, '/api/instruments')[0::2] == (500, {'error': 'internal_error'})
