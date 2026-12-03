"""Historical backtest on the Kaggle daily price files, and the History view's data files.

Pipeline: ``HistoricalDataset`` loads and cleans each file with pandas,
``Backtester`` runs a yearly walk-forward evaluation with the shared
``NextSessionForecaster``, and ``HistoryBuilder`` writes the JSON files the page
loads, rebuilding them only when an input changed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading
from typing import Any, Literal

import numpy as np
import pandas as pd
import sklearn

from core.models import MarketError
from core.prediction import NextSessionForecaster


log = logging.getLogger(__name__)

KAGGLE_SYMBOLS: dict[str, str] = {
    'AAPL': 'stocks', 'MSFT': 'stocks', 'AMZN': 'stocks',
    'SPY': 'etfs', 'QQQ': 'etfs', 'IWM': 'etfs',
}
"""Backtested symbols and the dataset folder each file is in."""

BACKTEST_YEARS: tuple[int, ...] = (2015, 2016, 2017)
TRAINING_START = '2010-01-01'
HISTORY_FILES = ('backtest', 'quotes', 'models')
MODEL_COLUMNS = ('actual', 'forest', 'five_day', 'prior_day')
"""Per-day columns: the actual amplitude, the forest's forecast and two naive baselines."""

HistoryState = Literal['missing', 'building', 'ready', 'failed']


class HistoricalDataset:
    """Loads daily prices from the Kaggle "Huge Stock Market Dataset" files.

    Files are ``<folder>/<stocks|etfs>/<symbol>.us.txt``, CSV with columns
    ``Date, Open, High, Low, Close, Volume, OpenInt``. Prices are already
    split- and dividend-adjusted.

    Args:
        folder: Folder holding ``stocks/`` and ``etfs/``.
        symbols: Symbol to sub-folder, for example ``{'SPY': 'etfs'}``.

    Example:
        >>> dataset = HistoricalDataset(Path('data/kaggle'))
        >>> dataset.load('AAPL').loc['2015-01-02'].close
        103.5
    """

    def __init__(self, folder: Path, symbols: Mapping[str, str] = KAGGLE_SYMBOLS) -> None:
        self.folder = Path(folder)
        self.symbols = dict(symbols)

    def path(self, symbol: str) -> Path:
        """Return the file path for a symbol.

        Args:
            symbol: A symbol in ``symbols``.

        Returns:
            The path, which may not exist.

        Example:
            >>> dataset.path('SPY')
            PosixPath('data/kaggle/etfs/spy.us.txt')
        """
        return self.folder / self.symbols[symbol] / f'{symbol.lower()}.us.txt'

    def available(self) -> bool:
        """Return True if every symbol's file exists.

        Example:
            >>> HistoricalDataset(Path('missing')).available()
            False
        """
        return all(self.path(symbol).is_file() for symbol in self.symbols)

    def load(self, symbol: str) -> pd.DataFrame:
        """Read and clean one symbol's history.

        Cleaning sorts by date, keeps the last row of a repeated date, and drops
        rows whose prices cannot describe a real session. Zero-volume rows are
        kept: the 2010-04-26 rows of AAPL, MSFT and AMZN have real prices but
        no volume, volume is not a model input, and dropping them would leave a
        gap inside the rolling windows.

        Args:
            symbol: A symbol in ``symbols``.

        Returns:
            Columns ``open, high, low, close, volume`` indexed by ``'YYYY-MM-DD'``.

        Raises:
            ValueError: If the file is empty or lacks the expected columns.

        Example:
            >>> dataset.load('SPY').columns.tolist()
            ['open', 'high', 'low', 'close', 'volume']
        """
        try:
            raw = pd.read_csv(self.path(symbol))
        except pd.errors.EmptyDataError as error:
            raise ValueError(f'{self.path(symbol)} is empty') from error
        frame = raw.rename(columns=str.lower)
        missing = {'date', 'open', 'high', 'low', 'close', 'volume'} - set(frame.columns)
        if missing:
            raise ValueError(f'{self.path(symbol)} lacks columns {sorted(missing)}')
        frame = (
            frame.assign(date=pd.to_datetime(frame.date).dt.strftime('%Y-%m-%d'))
            .sort_values('date')
            .drop_duplicates('date', keep='last')
            .set_index('date')[['open', 'high', 'low', 'close', 'volume']]
        )
        prices = frame[['open', 'high', 'low', 'close']]
        valid = (
            np.isfinite(prices).all(axis=1)
            & (prices > 0).all(axis=1)
            & (frame.low <= frame[['open', 'close']].min(axis=1))
            & (frame.high >= frame[['open', 'close']].max(axis=1))
            & (frame.volume >= 0)
        )
        if not valid.all():
            log.info('%s: dropped %d invalid rows', symbol, int((~valid).sum()))
        return frame[valid]


@dataclass(frozen=True)
class BacktestResult:
    """Walk-forward output for one symbol.

    Attributes:
        predictions: One row per predicted session, columns ``MODEL_COLUMNS``.
        models: Per year, the training window and the first exported trees.
    """

    predictions: pd.DataFrame
    models: dict[str, dict[str, Any]]


class Backtester:
    """Yearly walk-forward evaluation with an expanding training window.

    For each year, the forecaster is trained on every row from ``start`` up to
    the end of the previous year, then predicts every session of that year.
    The forecaster is injected, so the backtest uses exactly the live model.

    Args:
        forecaster: The model shared with the live service.
        years: Years to predict.
        start: First predicted session allowed in training.

    Example:
        >>> result = Backtester(NextSessionForecaster()).run(dataset.load('SPY'))
        >>> result.models['2015']['trainingRows']
        1257
    """

    def __init__(self, forecaster: NextSessionForecaster, years: Sequence[int] = BACKTEST_YEARS, start: str = TRAINING_START) -> None:
        self.forecaster = forecaster
        self.years = tuple(years)
        self.start = start

    def run(self, prices: pd.DataFrame) -> BacktestResult:
        """Backtest one symbol.

        Features are built on the full history, so the first training rows
        already have complete rolling windows. Each training row is then
        re-dated from the session the forecast is made on to the session it
        predicts, which is how the History view labels rows.

        Args:
            prices: Columns ``high``, ``low`` and ``close``, in date order.

        Returns:
            Predictions and per-year model summaries.

        Example:
            >>> Backtester(forecaster).run(prices).predictions.columns.tolist()
            ['actual', 'forest', 'five_day', 'prior_day']
        """
        table = self.forecaster.training_table(prices)
        next_session = pd.Series(prices.index, index=prices.index).shift(-1)
        table.index = pd.Index(next_session.loc[table.index], name='date')
        table = table[table.index >= self.start]
        names = self.forecaster.feature_names
        five_day = f'range{self.forecaster.windows[0]}' if self.forecaster.windows else 'range1'

        predictions, models = [], {}
        for year in self.years:
            train = table[table.index < f'{year}-01-01']
            test = table[table.index.str.startswith(str(year))]
            model = self.forecaster.fit(train)
            predictions.append(pd.DataFrame({
                'actual': test.target,
                'forest': model.predict(test[names]),
                'five_day': test[five_day],
                'prior_day': test.range1,
            }, index=test.index))
            models[str(year)] = {
                'trainingRows': len(train),
                'trainingStart': train.index[0],
                'trainingEnd': train.index[-1],
                'estimators': len(model.estimators_),
                'trees': self.forecaster.explain(model),
            }
        return BacktestResult(pd.concat(predictions), models)

    @staticmethod
    def error_table(predictions: pd.DataFrame) -> pd.DataFrame:
        """Summarize forecast errors per year for the forest and both baselines.

        Args:
            predictions: ``BacktestResult.predictions`` for one or more symbols.
                A ``symbol`` column, if present, adds a grouping level.

        Returns:
            MAE and RMSE in percentage points, one row per group and model.

        Example:
            >>> Backtester.error_table(result.predictions).loc[('2015', 'forest'), 'mae']
            0.512
        """
        errors = predictions[['forest', 'five_day', 'prior_day']].sub(predictions.actual, axis=0)
        long = errors.assign(year=predictions.index.str[:4]).melt(id_vars='year', var_name='model', value_name='error')
        groups = ['year', 'model']
        if 'symbol' in predictions:
            long['symbol'] = np.tile(predictions.symbol.to_numpy(), 3)
            groups = ['symbol', *groups]
        return long.groupby(groups).error.agg(
            mae=lambda error: error.abs().mean(),
            rmse=lambda error: float(np.sqrt((error ** 2).mean())),
        )


class HistoryBuilder:
    """Builds the History view's JSON files and keeps them up to date.

    A fingerprint of every input (data files, pipeline code, forecaster
    settings, symbols, years and library versions) is stored in
    ``manifest.json``. ``ensure_fresh()`` rebuilds only when it changed.

    Args:
        dataset: Source of the price files.
        backtester: Runs the evaluation with the shared forecaster.
        out_dir: Folder the page loads the files from.

    Example:
        >>> builder = HistoryBuilder(dataset, Backtester(forecaster), Path('app/static/history'))
        >>> builder.ensure_fresh()
        >>> builder.state
        'ready'
    """

    def __init__(self, dataset: HistoricalDataset, backtester: Backtester, out_dir: Path) -> None:
        self.dataset = dataset
        self.backtester = backtester
        self.out_dir = Path(out_dir)
        self.state: HistoryState = 'ready' if self.files_present() else 'missing'
        self._lock = threading.Lock()

    def files_present(self) -> bool:
        """Return True if every output file and the manifest exist.

        Example:
            >>> builder.files_present()
            True
        """
        return all((self.out_dir / f'{name}.json').is_file() for name in (*HISTORY_FILES, 'manifest'))

    def fingerprint(self) -> str:
        """Hash every input that changes the output.

        Returns:
            A hex SHA-256 digest.

        Example:
            >>> len(builder.fingerprint())
            64
        """
        digest = hashlib.sha256()
        for symbol in sorted(self.dataset.symbols):
            digest.update(symbol.encode())
            digest.update(self.dataset.path(symbol).read_bytes())
        for module in ('backtest.py', 'prediction.py'):
            digest.update((Path(__file__).parent / module).read_bytes())
        digest.update(json.dumps({
            'forecaster': self.backtester.forecaster.config(),
            'years': self.backtester.years,
            'start': self.backtester.start,
            'versions': [sklearn.__version__, pd.__version__, np.__version__],
        }, sort_keys=True).encode())
        return digest.hexdigest()

    def is_stale(self) -> bool:
        """Return True if the files are missing or were built from other inputs.

        Example:
            >>> builder.is_stale()
            False
        """
        if not self.files_present():
            return True
        manifest = self.out_dir / 'manifest.json'
        try:
            info = json.loads(manifest.read_text())
        except json.JSONDecodeError:
            return True
        return not isinstance(info, dict) or info.get('fingerprint') != self.fingerprint()

    def build(self) -> dict[str, Any]:
        """Run the backtest for every symbol and shape the three payloads.

        Returns:
            ``{'backtest': ..., 'quotes': ..., 'models': ...}`` in the formats
            the page reads.

        Raises:
            ValueError: If a file cannot be read or symbols cover different dates.

        Example:
            >>> builder.build()['backtest']['dates'][0]
            '2015-01-02'
        """
        backtest: dict[str, Any] = {'dates': None, 'symbols': {}}
        quotes: dict[str, list[list[float]]] = {}
        models: dict[str, dict[str, Any]] = {}
        for symbol in self.dataset.symbols:
            prices = self.dataset.load(symbol)
            result = self.backtester.run(prices)
            dates = result.predictions.index.tolist()
            if backtest['dates'] is None:
                backtest['dates'] = dates
            elif dates != backtest['dates']:
                raise ValueError(f'{symbol} covers different dates from the other symbols')
            backtest['symbols'][symbol] = result.predictions[list(MODEL_COLUMNS)].round(6).to_numpy().tolist()
            candles = prices.assign(previous=prices.close.shift()).loc[dates]
            quotes[symbol] = [
                [row.open, row.high, row.low, row.close, int(row.volume), row.previous]
                for row in candles.itertuples()
            ]
            models[symbol] = result.models
        return {'backtest': backtest, 'quotes': quotes, 'models': models}

    def write(self, payloads: Mapping[str, Any], fingerprint: str) -> None:
        """Write the payloads atomically, then the manifest.

        Each file is written to a temporary name and moved into place, so the
        page never reads half a file. The manifest goes last: if the build
        stops part-way, the old manifest no longer matches and the next start
        rebuilds.

        Args:
            payloads: Output of ``build()``.
            fingerprint: Output of ``fingerprint()`` for the same inputs.

        Example:
            >>> builder.write(builder.build(), builder.fingerprint())
        """
        self.out_dir.mkdir(parents=True, exist_ok=True)
        entries = [(name, payloads[name]) for name in HISTORY_FILES]
        entries.append(('manifest', {'fingerprint': fingerprint, 'symbols': list(self.dataset.symbols), 'years': list(self.backtester.years)}))
        for name, value in entries:
            with NamedTemporaryFile('w', dir=self.out_dir, suffix='.tmp', delete=False, encoding='utf-8') as output:
                json.dump(value, output, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
            os.chmod(output.name, 0o644)  # temporary files start owner-only
            os.replace(output.name, self.out_dir / f'{name}.json')

    def ensure_fresh(self) -> None:
        """Rebuild the files if an input changed; safe to run on a background thread.

        Existing files keep being served while a rebuild runs. Without the
        Kaggle files, existing files are kept as they are.

        Example:
            >>> threading.Thread(target=builder.ensure_fresh, daemon=True).start()
        """
        with self._lock:
            if not self.dataset.available():
                log.warning('Kaggle files not found in %s; keeping the existing history files', self.dataset.folder)
                self.state = 'ready' if self.files_present() else 'missing'
                return
            try:
                if not self.is_stale():
                    self.state = 'ready'
                    return
                self.state = 'building'
                log.info('building history files in %s', self.out_dir)
                fingerprint = self.fingerprint()
                self.write(self.build(), fingerprint)
                self.state = 'ready'
                log.info('history files are up to date')
            except (OSError, ValueError, MarketError):
                log.exception('history build failed')
                self.state = 'ready' if self.files_present() else 'failed'
