"""Shared fixtures: a real NYSE calendar and a fake price provider."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.models import Bar, Instrument, MarketError
from core.providers import PriceProvider
from core.trading_calendar import TradingCalendar


@pytest.fixture(scope='session')
def calendar() -> TradingCalendar:
    """One calendar for the whole run; building it is slow."""
    return TradingCalendar()


class FakeProvider(PriceProvider):
    """Serves synthetic daily bars for every NYSE session of 2026 up to ``end``.

    Args:
        calendar: Used to list real sessions.
        end: Last session to return.
        skip: Sessions to leave out, to simulate a data gap.
    """

    name = 'Fake'
    key = 'fake'

    def __init__(self, calendar: TradingCalendar, end: str = '2026-11-24', skip: tuple[str, ...] = ()) -> None:
        self.calendar = calendar
        self.end = end
        self.skip = skip
        self.fail = False
        self.calls: list[str] = []

    def fetch(self, symbol: str) -> tuple[Instrument, list[Bar]]:
        """Return the bars, or raise ``provider_unavailable`` when ``fail`` is set."""
        self.calls.append(symbol)
        if self.fail:
            raise MarketError('provider_unavailable')
        schedule = self.calendar.calendar.schedule(start_date='2026-01-02', end_date=self.end)
        bars = [
            Bar(day.date().isoformat(), 100, 102 + (index % 7), 98, 101, 1000)
            for index, day in enumerate(schedule.index)
            if day.date().isoformat() not in self.skip
        ]
        return Instrument(symbol, f'{symbol} Inc.', 'EQUITY'), bars


@pytest.fixture
def provider(calendar: TradingCalendar) -> FakeProvider:
    return FakeProvider(calendar)


AFTER_CLOSE_NOV_24 = datetime(2026, 11, 24, 21, 21, tzinfo=UTC)
"""16:21 New York on 2026-11-24: that session is complete."""

BEFORE_CLOSE_NOV_24 = datetime(2026, 11, 24, 20, 0, tzinfo=UTC)
"""15:00 New York on 2026-11-24: the latest complete session is 2026-11-23."""
