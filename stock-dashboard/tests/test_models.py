import math

import pytest

from core.models import Bar, MarketError, normalize_symbol


@pytest.mark.parametrize(('raw', 'expected'), [(' brk.b ', 'BRK-B'), ('aapl', 'AAPL'), ('SPY', 'SPY')])
def test_normalize_symbol_cleans_valid_tickers(raw, expected):
    assert normalize_symbol(raw) == expected


@pytest.mark.parametrize('raw', [None, '', '   ', '../AAPL', 'A' * 13, '1ABC', 'AA PL', 42])
def test_normalize_symbol_rejects_invalid_input(raw):
    with pytest.raises(MarketError) as error:
        normalize_symbol(raw)
    assert (error.value.code, error.value.status) == ('invalid_symbol', 400)


def test_bar_is_valid_accepts_a_normal_session_and_zero_volume():
    assert Bar('2026-11-23', 100, 104, 98, 102, 50).is_valid()
    assert Bar('2026-11-23', 100, 104, 98, 102, 0).is_valid()


@pytest.mark.parametrize('bar', [
    Bar('2026-11-23', 100, 99, 98, 102, 50),         # high below open and close
    Bar('2026-11-23', 100, 104, 101, 102, 50),       # low above open
    Bar('2026-11-23', 0, 104, 98, 102, 50),          # zero price
    Bar('2026-11-23', math.nan, 104, 98, 102, 50),   # not a number
    Bar('2026-11-23', 100, math.inf, 98, 102, 50),   # infinite
    Bar('2026-11-23', 100, 104, 98, 102, -1),        # negative volume
])
def test_bar_is_valid_rejects_impossible_sessions(bar):
    assert not bar.is_valid()


def test_bar_quote_appends_previous_close():
    assert Bar('2026-11-23', 100, 104, 98, 102, 50).quote(101) == [100, 104, 98, 102, 50, 101]
