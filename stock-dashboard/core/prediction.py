"""Next-session range model: features, training, prediction and tree export.

One ``NextSessionForecaster`` instance is shared by the live service and the
backtest, so both use the same feature definition and forest settings.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, NotRequired, TypedDict

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from core.models import Bar


FEATURE_WINDOWS: tuple[int, ...] = (5, 22)
"""Rolling-mean windows, in sessions, added beside today's amplitude."""

MODEL_PARAMETERS: dict[str, int] = {
    'n_estimators': 200,
    'max_depth': 5,
    'min_samples_leaf': 20,
    'random_state': 42,
    'n_jobs': 2,
}
MIN_TRAINING_ROWS = 120
DISPLAY_TREES = 3


class TreeNode(TypedDict):
    """One node of an exported decision tree. Leaves have no split keys."""

    id: int
    samples: int
    value: float
    active: bool
    feature: NotRequired[str]
    threshold: NotRequired[float]
    left: NotRequired[int]
    right: NotRequired[int]


class TreeExplanation(TypedDict):
    """One exported tree, numbered from 1."""

    index: int
    nodes: list[TreeNode]


class Forecast(TypedDict):
    """A next-session forecast as returned to the browser."""

    amplitude: float
    baseline: float
    features: dict[str, float]
    trainingRows: int
    trainingStart: str
    trainingEnd: str
    estimators: int
    trees: list[TreeExplanation]


class NextSessionForecaster:
    """Predicts the next session's amplitude, ``100 * (high - low) / previous close``.

    The inputs are today's amplitude (``range1``) and its rolling means over the
    configured windows (``range5`` and ``range22`` by default). A random forest
    learns the next session's amplitude from them.

    Args:
        windows: Rolling-mean windows in sessions.
        parameters: Keyword arguments for ``RandomForestRegressor``.
        min_rows: Fewest training rows needed before a forecast is made.
        display_trees: How many trees ``explain()`` exports.

    Example:
        >>> forecaster = NextSessionForecaster()
        >>> forecaster.feature_names
        ['range1', 'range5', 'range22']
    """

    def __init__(
        self,
        windows: Sequence[int] = FEATURE_WINDOWS,
        parameters: Mapping[str, Any] | None = None,
        min_rows: int = MIN_TRAINING_ROWS,
        display_trees: int = DISPLAY_TREES,
    ) -> None:
        self.windows = tuple(windows)
        self.parameters = dict(MODEL_PARAMETERS if parameters is None else parameters)
        self.min_rows = min_rows
        self.display_trees = display_trees

    @property
    def feature_names(self) -> list[str]:
        """Feature column names, in the order the forest sees them.

        Example:
            >>> NextSessionForecaster(windows=(10,)).feature_names
            ['range1', 'range10']
        """
        return ['range1', *(f'range{window}' for window in self.windows)]

    @property
    def longest_window(self) -> int:
        """Sessions the longest rolling mean covers; a gap inside it corrupts features.

        Example:
            >>> NextSessionForecaster().longest_window
            22
        """
        return max(self.windows, default=1)

    def config(self) -> dict[str, Any]:
        """Return the settings that change the model's output.

        Used in the backtest fingerprint so a settings change triggers a rebuild.

        Returns:
            Windows, forest parameters, minimum rows and exported tree count.

        Example:
            >>> NextSessionForecaster().config()['windows']
            [5, 22]
        """
        return {
            'windows': list(self.windows),
            'parameters': self.parameters,
            'min_rows': self.min_rows,
            'display_trees': self.display_trees,
        }

    @staticmethod
    def prices_from_bars(bars: Sequence[Bar]) -> pd.DataFrame:
        """Turn bars into the price table the other methods take.

        Args:
            bars: Bars in ascending session order.

        Returns:
            Columns ``high``, ``low`` and ``close``, indexed by session.

        Example:
            >>> NextSessionForecaster.prices_from_bars([Bar('2026-11-23', 100, 104, 98, 102, 50)]).columns.tolist()
            ['high', 'low', 'close']
        """
        return pd.DataFrame.from_records(
            [(bar.session, bar.high, bar.low, bar.close) for bar in bars],
            columns=['session', 'high', 'low', 'close'],
        ).set_index('session')

    def features(self, prices: pd.DataFrame) -> pd.DataFrame:
        """Compute the model inputs for every session.

        The first session has no previous close, and each rolling mean is NaN
        until its window is full.

        Args:
            prices: Columns ``high``, ``low`` and ``close`` in session order.

        Returns:
            One column per name in ``feature_names``, same index as ``prices``.

        Example:
            >>> prices = pd.DataFrame({'high': [102, 104], 'low': [98, 99], 'close': [100, 103]})
            >>> NextSessionForecaster(windows=()).features(prices).range1.tolist()
            [nan, 5.0]
        """
        amplitude = 100 * (prices.high - prices.low) / prices.close.shift()
        return pd.DataFrame({
            'range1': amplitude,
            **{f'range{window}': amplitude.rolling(window).mean() for window in self.windows},
        })

    def training_table(self, prices: pd.DataFrame) -> pd.DataFrame:
        """Pair each session's features with the next session's amplitude.

        Rows without full features (the start of the history) or without a next
        session (the last row) are dropped. Each row is labelled by the session
        the features come from, so the target always lies one session later.

        Args:
            prices: Columns ``high``, ``low`` and ``close`` in session order.

        Returns:
            The feature columns plus ``target``.

        Example:
            >>> table = forecaster.training_table(prices)
            >>> table.columns.tolist()
            ['range1', 'range5', 'range22', 'target']
        """
        features = self.features(prices)
        return features.assign(target=features.range1.shift(-1)).dropna()

    def fit(self, table: pd.DataFrame) -> RandomForestRegressor:
        """Train a forest on a training table.

        Args:
            table: Output of ``training_table()``, or any subset of its rows.

        Returns:
            The fitted forest.

        Example:
            >>> model = forecaster.fit(forecaster.training_table(prices))
            >>> len(model.estimators_)
            200
        """
        return RandomForestRegressor(**self.parameters).fit(table[self.feature_names], table.target)

    def explain(self, model: RandomForestRegressor, prediction_row: pd.DataFrame | None = None) -> list[TreeExplanation]:
        """Export the first trees of a forest as JSON-ready nodes.

        Each node records its sample count and mean target; split nodes also
        record the feature, threshold and child ids. When a prediction row is
        given, the nodes it passes through are marked ``active``.

        Args:
            model: A fitted forest.
            prediction_row: A one-row frame of features, or None.

        Returns:
            Up to ``display_trees`` trees, numbered from 1.

        Example:
            >>> trees = forecaster.explain(model, forecaster.features(prices).iloc[[-1]])
            >>> trees[0]['nodes'][0]['active']
            True
        """
        names = self.feature_names
        results: list[TreeExplanation] = []
        for index, estimator in enumerate(model.estimators_[:self.display_trees], start=1):
            tree = estimator.tree_
            # The trees were fitted on a bare array, so pass one to avoid a feature-name warning.
            path = set() if prediction_row is None else set(estimator.decision_path(
                np.asarray(prediction_row[names], dtype=np.float32)
            ).indices)
            nodes: list[TreeNode] = []
            for node in range(tree.node_count):
                left, right = int(tree.children_left[node]), int(tree.children_right[node])
                entry: TreeNode = {
                    'id': node,
                    'samples': int(tree.n_node_samples[node]),
                    'value': round(float(tree.value[node, 0, 0]), 6),
                    'active': node in path,
                }
                if left != right:  # leaves have both children set to -1
                    entry['feature'] = names[tree.feature[node]]
                    entry['threshold'] = round(float(tree.threshold[node]), 6)
                    entry['left'] = left
                    entry['right'] = right
                nodes.append(entry)
            results.append({'index': index, 'nodes': nodes})
        return results

    def forecast(self, bars: Sequence[Bar], *, sessions: Sequence[str] | None = None) -> Forecast | None:
        """Train on the given history and predict the session after the last bar.

        Args:
            bars: Completed bars in ascending session order, about two years.
            sessions: Expected calendar sessions. Missing bars are left empty so
                rolling features and targets that cross a gap are excluded.

        Returns:
            The forecast with its inputs, training window and first trees, or
            None when fewer than ``min_rows`` training rows are available.

        Example:
            >>> result = NextSessionForecaster().forecast(bars)
            >>> round(result['amplitude'], 2)
            1.87
        """
        prices = self.prices_from_bars(bars)
        if sessions is not None:
            prices = prices.reindex(sessions)
        table = self.training_table(prices)
        if len(table) < self.min_rows:
            return None
        model = self.fit(table)
        prediction_row = self.features(prices)[self.feature_names].iloc[[-1]]
        prediction = model.predict(prediction_row)[0]
        baseline_column = f'range{self.windows[0]}' if self.windows else 'range1'
        return {
            'amplitude': float(prediction),
            'baseline': float(prediction_row[baseline_column].iloc[0]),
            'features': {name: float(prediction_row[name].iloc[0]) for name in self.feature_names},
            'trainingRows': len(table),
            'trainingStart': str(table.index[0]),
            'trainingEnd': str(table.index[-1]),
            'estimators': len(model.estimators_),
            'trees': self.explain(model, prediction_row),
        }
