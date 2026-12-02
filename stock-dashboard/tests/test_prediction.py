import math

import pandas as pd
import pytest

from core.models import Bar
from core.prediction import NextSessionForecaster


SMALL_FOREST = {'n_estimators': 5, 'max_depth': 3, 'min_samples_leaf': 1, 'random_state': 0}


def make_bars(count: int) -> list[Bar]:
    """Bars on consecutive fake dates with ranges that vary from day to day."""
    return [Bar(f'2026-01-{day + 1:02d}', 100, 102 + day % 3, 98, 100, 10) for day in range(count)]


def test_features_compute_amplitude_against_the_previous_close():
    prices = pd.DataFrame({'high': [102, 104, 103], 'low': [98, 99, 100], 'close': [100, 103, 101]})
    features = NextSessionForecaster(windows=(2,)).features(prices)
    assert math.isnan(features.range1.iloc[0])
    assert features.range1.iloc[1:].tolist() == pytest.approx([5.0, 100 * 3 / 103])
    assert features.range2.iloc[2] == pytest.approx((5.0 + 100 * 3 / 103) / 2)


def test_training_table_pairs_each_day_with_the_next_days_range():
    forecaster = NextSessionForecaster(windows=(2,))
    prices = forecaster.prices_from_bars(make_bars(6))
    features = forecaster.features(prices)
    table = forecaster.training_table(prices)
    # Day 0 has no previous close and day 1 no full 2-day window; the last day has no next day.
    assert table.index.tolist() == ['2026-01-03', '2026-01-04', '2026-01-05']
    assert table.target.tolist() == features.range1.loc[['2026-01-04', '2026-01-05', '2026-01-06']].tolist()


def test_forecast_needs_min_rows_of_training_data():
    forecaster = NextSessionForecaster(windows=(2,), parameters=SMALL_FOREST, min_rows=5)
    assert forecaster.forecast(make_bars(7)) is None       # 7 bars give 4 training rows
    result = forecaster.forecast(make_bars(8))             # 8 bars give exactly 5
    assert result is not None
    assert result['trainingRows'] == 5
    assert result['trainingEnd'] < '2026-01-08'
    assert set(result['features']) == {'range1', 'range2'}


def test_model_declines_to_train_on_short_history():
    assert NextSessionForecaster().forecast([Bar('2026-11-23', 100, 104, 98, 102, 50)]) is None


def test_explain_marks_one_path_and_leaves_have_no_split():
    forecaster = NextSessionForecaster(windows=(2,), parameters=SMALL_FOREST, min_rows=5, display_trees=2)
    prices = forecaster.prices_from_bars(make_bars(30))
    model = forecaster.fit(forecaster.training_table(prices))
    trees = forecaster.explain(model, forecaster.features(prices).iloc[[-1]])
    assert [tree['index'] for tree in trees] == [1, 2]
    for tree in trees:
        nodes = {node['id']: node for node in tree['nodes']}
        assert nodes[0]['active']
        leaves = [node for node in nodes.values() if 'left' not in node]
        assert all('feature' not in leaf and 'threshold' not in leaf for leaf in leaves)
        assert sum(leaf['active'] for leaf in leaves) == 1
        for node in nodes.values():
            if 'left' in node:
                assert node['left'] in nodes and node['right'] in nodes
                assert node['feature'] in forecaster.feature_names


def test_custom_windows_change_the_feature_names_and_config():
    forecaster = NextSessionForecaster(windows=(3, 10))
    assert forecaster.feature_names == ['range1', 'range3', 'range10']
    assert forecaster.longest_window == 10
    assert forecaster.config()['windows'] == [3, 10]
