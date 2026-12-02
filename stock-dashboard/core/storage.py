"""SQLite cache of instruments, daily bars and sync status."""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import closing
from pathlib import Path
import sqlite3
from typing import NamedTuple

from core.models import DEFAULT_INSTRUMENTS, Bar, Instrument


# Catalog, one bar per symbol per session, one sync record per symbol; WAL lets reads run during writes.
SCHEMA = '''
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS instruments (
        symbol TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bars (
        symbol TEXT NOT NULL REFERENCES instruments(symbol),
        session TEXT NOT NULL, open REAL NOT NULL, high REAL NOT NULL,
        low REAL NOT NULL, close REAL NOT NULL, volume INTEGER NOT NULL,
        PRIMARY KEY (symbol, session)
    );
    CREATE TABLE IF NOT EXISTS sync_status (
        symbol TEXT PRIMARY KEY REFERENCES instruments(symbol),
        fetched_at REAL NOT NULL, revision INTEGER NOT NULL
    );
'''


class SyncStatus(NamedTuple):
    """When a symbol was last synced, and how many times its data changed.

    Attributes:
        fetched_at: Unix time of the last successful sync.
        revision: Starts at 1 and goes up only when a sync changed stored bars.
    """

    fetched_at: float
    revision: int


class MarketStore:
    """Local SQLite store for one data source.

    Each method opens its own short-lived connection, so the store is safe to
    use from the server's request threads. ``with closing(...) as database,
    database:`` closes the connection afterwards and, for writes, wraps the
    block in one transaction that commits on success and rolls back on error.

    Args:
        path: Database file. Its folder is created if missing.

    Example:
        >>> store = MarketStore(Path('/tmp/market.sqlite3'))
        >>> [instrument.symbol for instrument in store.instruments()][:2]
        ['AAPL', 'AMZN']
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as database, database:
            # Create any missing tables.
            database.executescript(SCHEMA)
            # Seed the default instruments, keeping rows that already exist.
            database.executemany('INSERT OR IGNORE INTO instruments VALUES (?, ?, ?)', DEFAULT_INSTRUMENTS)

    def connect(self) -> sqlite3.Connection:
        """Open a connection with foreign keys on and an 8-second busy timeout.

        Returns:
            A new connection. The caller closes it.

        Example:
            >>> with closing(store.connect()) as database:
            ...     database.execute('SELECT 1').fetchone()
            (1,)
        """
        database = sqlite3.connect(self.path, timeout=8)
        # Foreign keys are off by default and must be enabled on every connection.
        database.execute('PRAGMA foreign_keys=ON')
        return database

    def instruments(self) -> list[Instrument]:
        """Return every catalogued instrument, sorted by symbol.

        Returns:
            The catalog.

        Example:
            >>> store.instruments()[0]
            Instrument(symbol='AAPL', name='Apple', kind='EQUITY')
        """
        with closing(self.connect()) as database:
            # Read the whole catalog in symbol order.
            rows = database.execute('SELECT symbol, name, kind FROM instruments ORDER BY symbol')
            return [Instrument(*row) for row in rows]

    def merge_catalog(self, instruments: Iterable[Instrument]) -> None:
        """Add instruments that are not catalogued yet; existing rows are kept.

        Args:
            instruments: Instruments to add.

        Example:
            >>> store.merge_catalog([Instrument('NVDA', 'NVIDIA', 'EQUITY')])
        """
        with closing(self.connect()) as database, database:
            # Insert each instrument, skipping symbols already in the catalog.
            database.executemany('INSERT OR IGNORE INTO instruments VALUES (?, ?, ?)', [
                (instrument.symbol, instrument.name, instrument.kind) for instrument in instruments
            ])

    def instrument(self, symbol: str) -> Instrument | None:
        """Look up one instrument.

        Args:
            symbol: A normalized symbol.

        Returns:
            The instrument, or None if it is not catalogued.

        Example:
            >>> store.instrument('SPY')
            Instrument(symbol='SPY', name='S&P 500 ETF', kind='ETF')
        """
        with closing(self.connect()) as database:
            # Fetch this symbol's catalog row, if any.
            row = database.execute('SELECT symbol, name, kind FROM instruments WHERE symbol = ?', (symbol,)).fetchone()
            return Instrument(*row) if row else None

    def sync_status(self, symbol: str) -> SyncStatus | None:
        """Return when a symbol was last synced and its data revision.

        Args:
            symbol: A normalized symbol.

        Returns:
            The status, or None if the symbol has never been synced.

        Example:
            >>> store.sync_status('AAPL')
            SyncStatus(fetched_at=1796083200.5, revision=7)
        """
        with closing(self.connect()) as database:
            # Fetch this symbol's sync record; no row means it was never synced.
            row = database.execute('SELECT fetched_at, revision FROM sync_status WHERE symbol = ?', (symbol,)).fetchone()
            return SyncStatus(*row) if row else None

    def save(self, instrument: Instrument, bars: Iterable[Bar], fetched_at: float) -> None:
        """Store a sync result in one transaction.

        The instrument row is upserted first (bars reference it). Each bar is
        inserted, or updated only if a value differs. The revision goes up only
        when at least one bar was new or changed, so the forecaster retrains
        only on real data changes.

        Args:
            instrument: The synced instrument; its name and kind are refreshed.
            bars: Completed bars to store.
            fetched_at: Unix time of the sync.

        Example:
            >>> store.save(Instrument('AAPL', 'Apple', 'EQUITY'), [Bar('2026-11-23', 100, 104, 98, 102, 50)], 1.0)
        """
        with closing(self.connect()) as database, database:
            # Add the instrument or refresh its name and kind; bars below must reference it.
            database.execute('''
                INSERT INTO instruments VALUES (?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET name = excluded.name, kind = excluded.kind
            ''', (instrument.symbol, instrument.name, instrument.kind))
            # Insert new bars and update changed ones; rowcount counts only those.
            changed = database.executemany('''
                INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol, session) DO UPDATE SET open = excluded.open, high = excluded.high,
                    low = excluded.low, close = excluded.close, volume = excluded.volume
                WHERE bars.open != excluded.open OR bars.high != excluded.high OR bars.low != excluded.low
                    OR bars.close != excluded.close OR bars.volume != excluded.volume
            ''', [
                (instrument.symbol, bar.session, bar.open, bar.high, bar.low, bar.close, bar.volume)
                for bar in bars
            ]).rowcount
            # Record the sync time; bump the revision only if some bar was new or changed.
            database.execute('''
                INSERT INTO sync_status VALUES (?, ?, 1)
                ON CONFLICT(symbol) DO UPDATE SET fetched_at = excluded.fetched_at, revision = revision + ?
            ''', (instrument.symbol, fetched_at, int(changed > 0)))

    def bars(self, symbol: str, through: str, limit: int = 505) -> list[Bar]:
        """Return the latest stored bars up to a session, oldest first.

        Args:
            symbol: A normalized symbol.
            through: Last session to include, as ``'YYYY-MM-DD'``.
            limit: Maximum number of bars; 505 is about two years.

        Returns:
            Up to ``limit`` bars in ascending session order.

        Example:
            >>> [bar.session for bar in store.bars('AAPL', '2026-11-23', limit=2)]
            ['2026-11-20', '2026-11-23']
        """
        with closing(self.connect()) as database:
            # Take the newest `limit` bars on or before `through`; reversed below into date order.
            rows = database.execute('''
                SELECT session, open, high, low, close, volume FROM bars
                WHERE symbol = ? AND session <= ? ORDER BY session DESC LIMIT ?
            ''', (symbol, through, limit)).fetchall()
            return [Bar(*row) for row in reversed(rows)]
