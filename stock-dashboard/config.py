"""Startup settings: command-line options, paths, and Alpaca keys from ``.env``."""

from __future__ import annotations

from argparse import ArgumentParser
from collections.abc import MutableMapping, Sequence
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Literal

from core.providers.alpaca import AlpacaCredentials


ROOT = Path(__file__).resolve().parent
ENV_KEY_ID = 'ALPACA_API_KEY_ID'
ENV_SECRET_KEY = 'ALPACA_API_SECRET_KEY'

ProviderChoice = Literal['auto', 'yahoo', 'alpaca']


class SettingsError(ValueError):
    """Raised when the startup configuration is unusable; the message names the problem."""


@dataclass(frozen=True)
class Settings:
    """Everything ``server.py`` needs to build the app.

    Attributes:
        port: Local port to listen on.
        provider: ``'auto'`` uses Alpaca when keys are set, else Yahoo.
        alpaca: The Alpaca key pair, or None.
        root: Project folder; every path below is relative to it.

    Example:
        >>> settings = Settings.from_args(['--port', '8000'])
        >>> settings.port
        8000
    """

    port: int = 18765
    provider: ProviderChoice = 'auto'
    alpaca: AlpacaCredentials | None = None
    root: Path = ROOT

    @property
    def live_dir(self) -> Path:
        """Folder of the live SQLite caches (git-ignored)."""
        return self.root / 'data' / '.live'

    @property
    def kaggle_dir(self) -> Path:
        """Folder of the Kaggle price files used by the backtest."""
        return self.root / 'data' / 'kaggle'

    @property
    def static_dir(self) -> Path:
        """Folder served under ``/static/``."""
        return self.root / 'app' / 'static'

    @property
    def history_dir(self) -> Path:
        """Folder of the History view's generated JSON files."""
        return self.static_dir / 'history'

    @property
    def page_path(self) -> Path:
        """The dashboard page served at ``/``."""
        return self.root / 'app' / 'templates' / 'index.html'

    def database_path(self, provider_key: str) -> Path:
        """Return the SQLite file for a provider; each provider has its own.

        Args:
            provider_key: ``'yahoo'`` or ``'alpaca'``.

        Returns:
            ``market.sqlite3`` for Yahoo, ``market-<key>.sqlite3`` otherwise.

        Example:
            >>> Settings().database_path('alpaca').name
            'market-alpaca.sqlite3'
        """
        name = 'market.sqlite3' if provider_key == 'yahoo' else f'market-{provider_key}.sqlite3'
        return self.live_dir / name

    @staticmethod
    def load_env_file(path: Path, environ: MutableMapping[str, str] = os.environ) -> None:
        """Copy ``KEY=value`` lines from a ``.env`` file into the environment.

        Blank lines and ``#`` comments are skipped, and surrounding quotes are
        removed. Variables already set are not overwritten, so a real
        environment variable wins over the file. A missing file is ignored.

        Args:
            path: The ``.env`` file.
            environ: Where to store the values; tests pass a plain dict.

        Example:
            >>> env = {}
            >>> Settings.load_env_file(Path('.env'), env)
            >>> sorted(env)
            ['ALPACA_API_KEY_ID', 'ALPACA_API_SECRET_KEY']
        """
        if not path.is_file():
            return
        for line in path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            name, value = (part.strip() for part in line.split('=', 1))
            if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
                value = value[1:-1]
            environ.setdefault(name, value)

    @staticmethod
    def alpaca_from_env(environ: MutableMapping[str, str] = os.environ) -> AlpacaCredentials | None:
        """Read the Alpaca key pair from the environment.

        Args:
            environ: The environment; tests pass a plain dict.

        Returns:
            The key pair, or None if neither key is set.

        Raises:
            SettingsError: If only one key is set or one is blank. The message
                names the key; key values are never included.

        Example:
            >>> Settings.alpaca_from_env({}) is None
            True
        """
        key_id = environ.get(ENV_KEY_ID, '').strip()
        secret_key = environ.get(ENV_SECRET_KEY, '').strip()
        if not key_id and not secret_key:
            return None
        if not key_id or not secret_key:
            missing = ENV_KEY_ID if not key_id else ENV_SECRET_KEY
            raise SettingsError(f'{missing} is missing or blank in .env; set both Alpaca keys or neither.')
        return AlpacaCredentials(key_id, secret_key)

    @classmethod
    def from_args(cls, argv: Sequence[str] | None = None, env_file: Path | None = None,
                  environ: MutableMapping[str, str] = os.environ) -> Settings:
        """Build settings from command-line options and ``.env``.

        Args:
            argv: Command-line arguments; ``sys.argv`` when None.
            env_file: The ``.env`` file; ``<root>/.env`` when None.
            environ: The environment; tests pass a plain dict.

        Returns:
            The settings.

        Raises:
            SystemExit: With a message if the keys are half set, or if
                ``--provider alpaca`` is given without keys.

        Example:
            >>> Settings.from_args(['--provider', 'yahoo']).provider
            'yahoo'
        """
        parser = ArgumentParser(description='Run the local stock forecast dashboard.')
        parser.add_argument('--port', type=int, default=18765)
        parser.add_argument('--provider', choices=('auto', 'yahoo', 'alpaca'), default='auto')
        arguments = parser.parse_args(argv)
        if arguments.provider == 'yahoo':
            return cls(port=arguments.port, provider='yahoo')
        cls.load_env_file(env_file or ROOT / '.env', environ)
        try:
            alpaca = cls.alpaca_from_env(environ)
        except SettingsError as error:
            parser.error(str(error))
        if arguments.provider == 'alpaca' and alpaca is None:
            parser.error(f'--provider alpaca needs {ENV_KEY_ID} and {ENV_SECRET_KEY} in .env.')
        return cls(port=arguments.port, provider=arguments.provider, alpaca=alpaca)
