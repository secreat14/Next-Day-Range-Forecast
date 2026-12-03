"""Backtest tests. Those using the Kaggle files in data/kaggle/ skip if the files are missing."""

import json

import pytest

from config import Settings
from core.backtest import Backtester, HistoricalDataset, HistoryBuilder
from core.prediction import NextSessionForecaster


SETTINGS = Settings()
KAGGLE = HistoricalDataset(SETTINGS.kaggle_dir)
needs_kaggle = pytest.mark.skipif(not KAGGLE.available(), reason='Kaggle files not present in data/kaggle')


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('Date,Open,High,Low,Close,Volume,OpenInt\n' + ''.join(f'{row},0\n' for row in rows))


def test_load_cleans_sorts_and_keeps_zero_volume(tmp_path):
    write_csv(tmp_path / 'stocks' / 'abc.us.txt', [
        '2015-01-05,10,11,9,10.5,100',
        '2015-01-02,10,11,9,10.5,100',
        '2015-01-06,10,9.5,9,10.5,100',   # high below close: dropped
        '2015-01-07,10,11,9,10.5,0',      # zero volume: kept
    ])
    frame = HistoricalDataset(tmp_path, {'ABC': 'stocks'}).load('ABC')
    assert frame.index.tolist() == ['2015-01-02', '2015-01-05', '2015-01-07']
    assert frame.columns.tolist() == ['open', 'high', 'low', 'close', 'volume']


def test_load_rejects_an_empty_file(tmp_path):
    path = tmp_path / 'stocks' / 'abc.us.txt'
    path.parent.mkdir(parents=True)
    path.write_text('')
    with pytest.raises(ValueError, match='empty'):
        HistoricalDataset(tmp_path, {'ABC': 'stocks'}).load('ABC')


def test_missing_dataset_keeps_state_missing(tmp_path):
    builder = HistoryBuilder(HistoricalDataset(tmp_path), Backtester(NextSessionForecaster()), tmp_path / 'out')
    builder.ensure_fresh()
    assert builder.state == 'missing'


@needs_kaggle
def test_build_reproduces_the_committed_history_files():
    builder = HistoryBuilder(KAGGLE, Backtester(NextSessionForecaster()), SETTINGS.history_dir)
    built = json.loads(json.dumps(builder.build()))
    for name in ('backtest', 'quotes', 'models'):
        assert built[name] == json.loads((SETTINGS.history_dir / f'{name}.json').read_text()), name


@needs_kaggle
@pytest.mark.parametrize('damage', ['missing output', 'invalid manifest'])
def test_rebuild_recovers_a_missing_or_incomplete_history(tmp_path, monkeypatch, damage):
    builder = HistoryBuilder(KAGGLE, Backtester(NextSessionForecaster()), tmp_path)
    payloads = {name: {'test': name} for name in ('backtest', 'quotes', 'models')}
    monkeypatch.setattr(builder, 'build', lambda: payloads)
    builder.write(payloads, builder.fingerprint())

    if damage == 'missing output':
        (tmp_path / 'models.json').unlink()
    else:
        (tmp_path / 'manifest.json').write_text('{')

    builder.ensure_fresh()
    assert builder.state == 'ready'
    assert builder.files_present()
    assert not builder.is_stale()
    assert json.loads((tmp_path / 'models.json').read_text()) == payloads['models']


@needs_kaggle
def test_training_never_reaches_the_predicted_year():
    result = Backtester(NextSessionForecaster()).run(KAGGLE.load('SPY'))
    for year, summary in result.models.items():
        assert summary['trainingStart'] >= '2010-01-01'
        assert summary['trainingEnd'] < f'{year}-01-01'
    assert result.predictions.index.str[:4].isin(['2015', '2016', '2017']).all()


@needs_kaggle
def test_error_table_summarizes_each_model_per_year():
    predictions = Backtester(NextSessionForecaster()).run(KAGGLE.load('SPY')).predictions
    table = Backtester.error_table(predictions)
    assert set(table.index.get_level_values('model')) == {'forest', 'five_day', 'prior_day'}
    forest_2015 = predictions.loc[predictions.index.str.startswith('2015')]
    assert table.loc[('2015', 'forest'), 'mae'] == pytest.approx((forest_2015.forest - forest_2015.actual).abs().mean())
    assert (table.rmse >= table.mae).all()


@needs_kaggle
def test_fresh_files_are_not_rebuilt_and_a_setting_change_makes_them_stale(tmp_path):
    builder = HistoryBuilder(KAGGLE, Backtester(NextSessionForecaster()), tmp_path)
    builder.ensure_fresh()
    assert builder.state == 'ready' and not builder.is_stale()
    changed = HistoryBuilder(KAGGLE, Backtester(NextSessionForecaster(parameters={'max_depth': 3})), tmp_path)
    assert changed.is_stale()
    assert sorted(path.name for path in tmp_path.iterdir()) == ['backtest.json', 'manifest.json', 'models.json', 'quotes.json']
