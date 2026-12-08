from core.models import Bar, Instrument
from core.storage import MarketStore


def test_same_bars_keep_the_revision_and_changed_bars_bump_it(tmp_path):
    store = MarketStore(tmp_path / 'market.sqlite3')
    instrument = Instrument('AAPL', 'Apple', 'EQUITY')
    bar = Bar('2026-11-23', 100, 104, 98, 102, 50)
    store.save(instrument, [bar], 1)
    store.save(instrument, [bar], 2)
    assert store.sync_status('AAPL') == (2, 1)
    assert store.bars('AAPL', '2026-11-23') == [bar]
    changed = Bar('2026-11-23', 100, 104, 98, 103, 60)
    store.save(instrument, [changed], 3)
    assert store.sync_status('AAPL') == (3, 2)
    assert store.bars('AAPL', '2026-11-23') == [changed]


def test_bars_respects_limit_and_through_and_returns_oldest_first(tmp_path):
    store = MarketStore(tmp_path / 'market.sqlite3')
    sessions = ['2026-11-19', '2026-11-20', '2026-11-23', '2026-11-24']
    store.save(Instrument('AAPL', 'Apple', 'EQUITY'), [Bar(day, 100, 104, 98, 102, 50) for day in sessions], 1)
    assert [bar.session for bar in store.bars('AAPL', '2026-11-23', limit=2)] == ['2026-11-20', '2026-11-23']


def test_new_store_is_seeded_and_merge_keeps_existing_names(tmp_path):
    store = MarketStore(tmp_path / 'market.sqlite3')
    assert store.instrument('SPY').name == 'S&P 500 ETF'
    assert store.sync_status('SPY') is None
    store.merge_catalog([Instrument('SPY', 'Renamed', 'ETF'), Instrument('NVDA', 'NVIDIA', 'EQUITY')])
    assert store.instrument('SPY').name == 'S&P 500 ETF'
    assert store.instrument('NVDA').name == 'NVIDIA'
    assert store.instrument('ZZZZ') is None
