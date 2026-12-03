"""The live forecast service: when to sync, what to store, when to retrain."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
import logging
from threading import Lock, RLock
from typing import Literal, TypedDict

from core.models import Bar, MarketError, normalize_symbol, utc_now
from core.prediction import Forecast, NextSessionForecaster
from core.providers import PriceProvider
from core.storage import MarketStore
from core.trading_calendar import TradingCalendar


log = logging.getLogger(__name__)

SYNC_INTERVAL = timedelta(minutes=5)
"""Minimum time between provider calls for one symbol, and the wait after a failure."""

QUOTE_DAYS = 60
"""Number of recent sessions returned for the candlestick chart."""

Reason = Literal['missing_sessions', 'insufficient_history']
"""Why a forecast is missing."""


class QuoteBar(TypedDict):
    """One candle for the chart: ``[open, high, low, close, volume, previous close]``."""

    date: str
    values: list[float]


class ForecastResponse(TypedDict):
    """Everything the live view needs for one symbol."""

    instrument: dict[str, str]
    provider: str
    sourceState: Literal['current', 'cached', 'delayed']
    dataRevision: int
    syncedAt: str
    expectedSession: str
    latestSession: str
    targetSession: str
    currency: str
    bar: QuoteBar | None
    quotes: list[QuoteBar]
    forecast: Forecast | None
    reason: Reason | None


class ForecastService:
    """Serves live forecasts, syncing prices and retraining only when needed.

    Each symbol has its own lock: two requests for the same symbol share one
    fetch and one model fit, and a slow symbol never blocks another. Fitted
    models are cached per symbol under ``(data revision, latest session)``.

    Args:
        store: The price store for the active provider.
        provider: Where prices come from.
        calendar: NYSE sessions.
        forecaster: The model; the backtest holds the same instance.
        clock: Returns the current UTC time; tests pass a fixed one.

    Example:
        >>> service = ForecastService(store, YahooFinance(), TradingCalendar(), NextSessionForecaster())
        >>> service.forecast('AAPL')['targetSession']
        '2026-12-01'
    """

    def __init__(
        self,
        store: MarketStore,
        provider: PriceProvider,
        calendar: TradingCalendar,
        forecaster: NextSessionForecaster,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.store = store
        self.provider = provider
        self.calendar = calendar
        self.forecaster = forecaster
        self.clock = clock
        self._models: dict[str, tuple[tuple[int, str], Forecast | None, Reason | None]] = {}
        self._failed_at: dict[str, datetime] = {}
        self._locks: defaultdict[str, RLock] = defaultdict(RLock)
        self._locks_guard = Lock()

    def _lock(self, symbol: str) -> RLock:
        """Return the lock for one symbol, creating it on first use."""
        with self._locks_guard:
            return self._locks[symbol]

    def catalog(self) -> list[dict[str, str]]:
        """Return every catalogued instrument as JSON-ready dicts.

        Returns:
            ``{'symbol', 'name', 'kind'}`` per instrument, sorted by symbol.

        Example:
            >>> service.catalog()[0]
            {'symbol': 'AAPL', 'name': 'Apple', 'kind': 'EQUITY'}
        """
        return [asdict(instrument) for instrument in self.store.instruments()]

    def add(self, value: object) -> dict[str, str]:
        """Add a symbol to the catalog, fetching its history on first add.

        Args:
            value: The symbol as typed.

        Returns:
            The instrument as a dict.

        Raises:
            MarketError: ``invalid_symbol`` or any provider error.

        Example:
            >>> service.add('nvda')
            {'symbol': 'NVDA', 'name': 'NVIDIA Corporation', 'kind': 'EQUITY'}
        """
        symbol = normalize_symbol(value)
        with self._lock(symbol):
            existing = self.store.instrument(symbol)
            if existing:
                return asdict(existing)
            instrument, bars = self.provider.fetch(symbol)
            now = self.clock()
            completed = self.calendar.completed_session(now)
            self.store.save(instrument, [bar for bar in bars if bar.session <= completed], now.timestamp())
            return asdict(instrument)

    def forecast(self, value: object, force: bool = False) -> ForecastResponse:
        """Return the latest forecast for a symbol, syncing first if due.

        A sync is due when forced, when the symbol was never synced, or when the
        last sync is at least 5 minutes old and no sync failed in the last 5
        minutes. If a sync fails but cached bars exist, the cached forecast is
        returned and marked ``cached`` or ``delayed``.

        Args:
            value: The symbol.
            force: Sync even if the last sync is recent (the Refresh button).

        Returns:
            Prices, freshness, the forecast and why it is missing, if it is.

        Raises:
            MarketError: ``symbol_not_found`` for an uncatalogued symbol, or a
                provider error when nothing is cached yet.

        Example:
            >>> service.forecast('AAPL')['sourceState']
            'current'
        """
        symbol = normalize_symbol(value)
        with self._lock(symbol):
            instrument = self.store.instrument(symbol)
            if instrument is None:
                raise MarketError('symbol_not_found', 404)
            now = self.clock()
            expected = self.calendar.completed_session(now)
            status = self.store.sync_status(symbol)
            failed_at = self._failed_at.get(symbol)
            recent_failure = failed_at is not None and now - failed_at < SYNC_INTERVAL
            stale = status is None or now.timestamp() - status.fetched_at >= SYNC_INTERVAL.total_seconds()
            if force or (stale and not recent_failure):
                try:
                    instrument, received = self.provider.fetch(symbol)
                    now = self.clock()
                    expected = self.calendar.completed_session(now)
                    # Keep only finished sessions; today's bar is still changing until the close.
                    completed = [bar for bar in received if bar.session <= expected]
                    if not completed:
                        raise MarketError('invalid_provider_data')
                    self.store.save(instrument, completed, now.timestamp())
                except MarketError as error:
                    log.warning('sync failed for %s: %s', symbol, error.code)
                    self._failed_at[symbol] = self.clock()
                    if status is None:
                        raise
                else:
                    self._failed_at.pop(symbol, None)
                    status = self.store.sync_status(symbol)
            if status is None:
                raise MarketError('provider_unavailable')

            bars = self.store.bars(symbol, expected)
            if not bars:
                raise MarketError('invalid_provider_data')
            latest = bars[-1].session
            state: Literal['current', 'cached', 'delayed'] = (
                'delayed' if latest < expected else 'cached' if symbol in self._failed_at else 'current'
            )
            model, reason = self._model_for(symbol, status.revision, bars)
            recent = bars[-(QUOTE_DAYS + 1):]
            quotes: list[QuoteBar] = [
                {'date': bar.session, 'values': bar.quote(previous.close)}
                for previous, bar in zip(recent, recent[1:])
            ]
            return {
                'instrument': asdict(instrument),
                'provider': self.provider.name,
                'sourceState': state,
                'dataRevision': status.revision,
                'syncedAt': datetime.fromtimestamp(status.fetched_at, UTC).isoformat(),
                'expectedSession': expected,
                'latestSession': latest,
                'targetSession': self.calendar.next_session(latest),
                'currency': 'USD',
                'bar': quotes[-1] if quotes else None,
                'quotes': quotes,
                'forecast': model,
                'reason': reason,
            }

    def _model_for(self, symbol: str, revision: int, bars: list[Bar]) -> tuple[Forecast | None, Reason | None]:
        """Return the cached forecast for this data, fitting a new one if the data changed.

        The fit is refused when the last ``longest_window + 1`` stored sessions
        do not match the NYSE calendar, because a gap would distort the rolling
        means.

        Args:
            symbol: The symbol.
            revision: The store's data revision for the symbol.
            bars: Stored bars, oldest first.

        Returns:
            The forecast, or None with the reason it is missing.
        """
        model: Forecast | None
        reason: Reason | None
        key = (revision, bars[-1].session)
        cached = self._models.get(symbol)
        if cached is None or cached[0] != key:
            recent = [bar.session for bar in bars[-(self.forecaster.longest_window + 1):]]
            if recent != self.calendar.recent_sessions(bars[-1].session, len(recent)):
                model, reason = None, 'missing_sessions'
            else:
                sessions = self.calendar.sessions_between(bars[0].session, bars[-1].session)
                model = self.forecaster.forecast(bars, sessions=sessions)
                reason = None if model is not None else 'insufficient_history'
            self._models[symbol] = (key, model, reason)
        _, model, reason = self._models[symbol]
        return model, reason
