"""NYSE trading calendar: which days are sessions, and when a session is final.

Named ``trading_calendar`` rather than ``calendar`` so it never shadows Python's
built-in ``calendar`` module.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache

import pandas as pd
import pandas_market_calendars as market_calendars

from core.models import NEW_YORK


CLOSE_BUFFER = timedelta(minutes=20)
"""How long after the closing bell a session's daily bar counts as final."""


class TradingCalendar:
    """Answers session questions for the New York Stock Exchange.

    Weekends, holidays and early closes come from ``pandas_market_calendars``,
    which works offline. Dates are passed and returned as ``'YYYY-MM-DD'``
    strings in New York time.
    """

    def __init__(self) -> None:
        self.calendar = market_calendars.get_calendar('NYSE')

    @lru_cache(maxsize=24)
    def schedule(self, session_date: date) -> pd.DataFrame:
        """Return the sessions around a date: about 95 days back and 15 forward.

        The window covers the 23 recent sessions the service checks plus room
        for holidays, and always contains the next session. Cached per date
        because every request asks for it.

        Args:
            session_date: The date to centre the window on.

        Returns:
            One row per trading day with ``market_open`` and ``market_close``
            as UTC timestamps.

        Example:
            >>> TradingCalendar().schedule(date(2026, 11, 25)).loc['2026-11-27'].market_close
            Timestamp('2026-11-27 18:00:00+0000', tz='UTC')
        """
        return self.calendar.schedule(
            start_date=session_date - timedelta(days=95),
            end_date=session_date + timedelta(days=15),
        )

    @lru_cache(maxsize=24)
    def sessions_between(self, start: str, end: str) -> tuple[str, ...]:
        """Return the NYSE sessions in an inclusive date range, oldest first."""
        return tuple(self.calendar.valid_days(start, end).strftime('%Y-%m-%d'))

    def completed_session(self, now: datetime) -> str:
        """Return the latest session whose close plus 20 minutes has passed.

        Args:
            now: An aware datetime, usually the current time.

        Returns:
            The session date as ``'YYYY-MM-DD'``.

        Example:
            >>> from datetime import UTC
            >>> TradingCalendar().completed_session(datetime(2026, 11, 27, 18, 20, tzinfo=UTC))
            '2026-11-27'
        """
        schedule = self.schedule(now.astimezone(NEW_YORK).date())
        completed = schedule[schedule.market_close + CLOSE_BUFFER <= now]
        return completed.index[-1].date().isoformat()

    def next_session(self, session: str) -> str:
        """Return the first trading day after ``session``.

        Args:
            session: A date as ``'YYYY-MM-DD'``.

        Returns:
            The next session date, skipping weekends and holidays.

        Example:
            >>> TradingCalendar().next_session('2026-11-25')
            '2026-11-27'
        """
        schedule = self.schedule(date.fromisoformat(session))
        return next(day.isoformat() for day in schedule.index.date if day.isoformat() > session)

    def recent_sessions(self, session: str, count: int) -> list[str]:
        """Return the last ``count`` trading days up to and including ``session``.

        Args:
            session: The latest date to include, as ``'YYYY-MM-DD'``.
            count: How many sessions to return.

        Returns:
            Session dates in ascending order.

        Example:
            >>> TradingCalendar().recent_sessions('2026-11-27', 2)
            ['2026-11-25', '2026-11-27']
        """
        schedule = self.schedule(date.fromisoformat(session))
        dates = [day.isoformat() for day in schedule.index.date if day.isoformat() <= session]
        return dates[-count:]
