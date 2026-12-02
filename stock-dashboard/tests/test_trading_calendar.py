from datetime import UTC, datetime


def test_calendar_handles_thanksgiving_and_early_close(calendar):
    assert calendar.next_session('2026-11-25') == '2026-11-27'
    # The day after Thanksgiving closes at 13:00 New York (18:00 UTC); +20 min buffer.
    assert calendar.completed_session(datetime(2026, 11, 27, 18, 19, tzinfo=UTC)) == '2026-11-25'
    assert calendar.completed_session(datetime(2026, 11, 27, 18, 20, tzinfo=UTC)) == '2026-11-27'


def test_next_session_skips_the_weekend(calendar):
    assert calendar.next_session('2026-11-20') == '2026-11-23'


def test_recent_sessions_lists_trading_days_up_to_the_date(calendar):
    assert calendar.recent_sessions('2026-11-30', 4) == ['2026-11-24', '2026-11-25', '2026-11-27', '2026-11-30']
