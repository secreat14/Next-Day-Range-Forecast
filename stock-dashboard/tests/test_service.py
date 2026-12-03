import threading

import pytest

from conftest import AFTER_CLOSE_NOV_24, BEFORE_CLOSE_NOV_24, FakeProvider
from core.models import MarketError
from core.prediction import NextSessionForecaster
from core.service import ForecastService
from core.storage import MarketStore


def make_service(tmp_path, provider, calendar, now):
    clock = {'now': now}
    service = ForecastService(MarketStore(tmp_path / 'market.sqlite3'), provider, calendar,
                              NextSessionForecaster(), clock=lambda: clock['now'])
    return service, clock


def test_service_filters_open_bar_and_marks_stale_cache(tmp_path, calendar, provider):
    service, clock = make_service(tmp_path, provider, calendar, BEFORE_CLOSE_NOV_24)
    prediction = service.forecast('AAPL')
    assert prediction['latestSession'] == '2026-11-23'
    assert prediction['targetSession'] == '2026-11-24'
    assert prediction['provider'] == 'Fake'
    assert prediction['forecast']['trainingEnd'] < prediction['latestSession']
    for tree in prediction['forecast']['trees']:
        assert tree['nodes'][0]['active']
        assert len([node for node in tree['nodes'] if node['active'] and 'feature' not in node]) == 1

    clock['now'] = AFTER_CLOSE_NOV_24
    provider.fail = True
    cached = service.forecast('AAPL', force=True)
    assert cached['sourceState'] == 'delayed'
    assert cached['expectedSession'] == '2026-11-24'
    assert cached['latestSession'] == '2026-11-23'
    assert cached['forecast']['amplitude'] == prediction['forecast']['amplitude']


def test_recent_sync_is_reused_until_five_minutes_pass(tmp_path, calendar, provider):
    service, _ = make_service(tmp_path, provider, calendar, AFTER_CLOSE_NOV_24)
    service.forecast('AAPL')
    service.forecast('AAPL')
    assert provider.calls == ['AAPL']


def test_gap_in_recent_sessions_refuses_to_forecast(tmp_path, calendar):
    provider = FakeProvider(calendar, skip=('2026-11-18',))
    service, _ = make_service(tmp_path, provider, calendar, AFTER_CLOSE_NOV_24)
    result = service.forecast('AAPL')
    assert result['forecast'] is None
    assert result['reason'] == 'missing_sessions'


def test_older_gap_excludes_training_rows_across_it(tmp_path, calendar):
    full, _ = make_service(tmp_path / 'full', FakeProvider(calendar), calendar, AFTER_CLOSE_NOV_24)
    partial, _ = make_service(tmp_path / 'partial', FakeProvider(calendar, skip=('2026-03-24',)),
                              calendar, AFTER_CLOSE_NOV_24)
    baseline = full.forecast('AAPL')['forecast']
    result = partial.forecast('AAPL')
    assert result['reason'] is None
    assert result['forecast']['features'] == pytest.approx(baseline['features'])
    # The missing bar, the following return, and every overlapping window or label are unusable.
    assert result['forecast']['trainingRows'] == baseline['trainingRows'] - 24


def test_uncatalogued_symbol_is_not_found(tmp_path, calendar, provider):
    service, _ = make_service(tmp_path, provider, calendar, AFTER_CLOSE_NOV_24)
    with pytest.raises(MarketError) as error:
        service.forecast('ZZZZ')
    assert (error.value.code, error.value.status) == ('symbol_not_found', 404)
    assert provider.calls == []


def test_first_sync_failure_is_reported(tmp_path, calendar, provider):
    provider.fail = True
    service, _ = make_service(tmp_path, provider, calendar, AFTER_CLOSE_NOV_24)
    with pytest.raises(MarketError, match='provider_unavailable'):
        service.forecast('AAPL')


def test_add_fetches_new_symbols_once(tmp_path, calendar, provider):
    service, _ = make_service(tmp_path, provider, calendar, AFTER_CLOSE_NOV_24)
    assert service.add('nvda') == {'symbol': 'NVDA', 'name': 'NVDA Inc.', 'kind': 'EQUITY'}
    assert service.add('AAPL')['name'] == 'Apple'
    assert provider.calls == ['NVDA']
    assert 'NVDA' in [entry['symbol'] for entry in service.catalog()]


def test_a_slow_symbol_does_not_block_another(tmp_path, calendar):
    release = threading.Event()

    class SlowForOneSymbol(FakeProvider):
        def fetch(self, symbol):
            if symbol == 'IWM':
                release.wait(10)
            return super().fetch(symbol)

    service, _ = make_service(tmp_path, SlowForOneSymbol(calendar), calendar, AFTER_CLOSE_NOV_24)
    slow = threading.Thread(target=service.forecast, args=('IWM',))
    slow.start()
    try:
        assert service.forecast('AAPL')['latestSession'] == '2026-11-24'
        assert slow.is_alive()
    finally:
        release.set()
        slow.join(10)
