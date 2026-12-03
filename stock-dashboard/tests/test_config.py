import pytest

from config import ENV_KEY_ID, ENV_SECRET_KEY, Settings, SettingsError


def test_env_file_fills_missing_variables_without_overwriting(tmp_path):
    env_file = tmp_path / '.env'
    env_file.write_text(f'# Alpaca keys\n{ENV_KEY_ID}="PK123"\n{ENV_SECRET_KEY}=from-file\n\nNOT A LINE\n')
    environ = {ENV_SECRET_KEY: 'from-shell'}
    Settings.load_env_file(env_file, environ)
    assert environ == {ENV_KEY_ID: 'PK123', ENV_SECRET_KEY: 'from-shell'}


def test_missing_env_file_is_ignored(tmp_path):
    environ: dict[str, str] = {}
    Settings.load_env_file(tmp_path / '.env', environ)
    assert environ == {}


def test_no_keys_means_yahoo():
    assert Settings.alpaca_from_env({}) is None


@pytest.mark.parametrize('environ', [{ENV_KEY_ID: 'PK123'}, {ENV_KEY_ID: 'PK123', ENV_SECRET_KEY: '  '}])
def test_half_set_keys_name_the_missing_key_but_not_the_value(environ):
    with pytest.raises(SettingsError) as error:
        Settings.alpaca_from_env(environ)
    assert ENV_SECRET_KEY in str(error.value)
    assert 'PK123' not in str(error.value)


def test_from_args_reads_keys_from_env_file(tmp_path):
    env_file = tmp_path / '.env'
    env_file.write_text(f'{ENV_KEY_ID}=PK123\n{ENV_SECRET_KEY}=secret\n')
    settings = Settings.from_args(['--port', '9000'], env_file=env_file, environ={})
    assert settings.port == 9000
    assert settings.alpaca.key_id == 'PK123'


def test_from_args_stops_on_half_set_keys(tmp_path):
    env_file = tmp_path / '.env'
    env_file.write_text(f'{ENV_KEY_ID}=PK123\n')
    with pytest.raises(SystemExit):
        Settings.from_args([], env_file=env_file, environ={})


def test_explicit_yahoo_ignores_incomplete_alpaca_credentials(tmp_path):
    env_file = tmp_path / '.env'
    env_file.write_text(f'{ENV_KEY_ID}=fixture-key\n')
    settings = Settings.from_args(['--provider', 'yahoo'], env_file=env_file, environ={})
    assert settings.provider == 'yahoo'
    assert settings.alpaca is None


def test_from_args_refuses_alpaca_without_keys(tmp_path):
    with pytest.raises(SystemExit):
        Settings.from_args(['--provider', 'alpaca'], env_file=tmp_path / '.env', environ={})


def test_each_provider_has_its_own_database():
    settings = Settings()
    assert settings.database_path('yahoo').name == 'market.sqlite3'
    assert settings.database_path('alpaca').name == 'market-alpaca.sqlite3'
    assert settings.database_path('yahoo').parent == settings.live_dir
