"""K1: API keys in Settings (docs/10-api-keys.md, "Tests" and "Manager decisions").

No network, never the real `.env`: `make_config` points `env_path` at the temp folder.
The PUT is guarded to this computer, so tests that save keys talk to `http://127.0.0.1`
(Manager decision 4); the shared `client` fixture's `http://testserver` would be refused.
"""

import os
import stat

import pytest
from fastapi.testclient import TestClient

from app import providers
from app.main import create_app
from conftest import FAKE_GEMINI_KEY, make_config

KEYS_URL = "/api/settings/keys"


def local(config, host: str = "127.0.0.1") -> TestClient:
    return TestClient(create_app(config), base_url=f"http://{host}")


def gemini_check(client: TestClient) -> dict:
    [check] = [c for c in client.get("/api/status").json()["checks"] if c["name"] == "gemini"]
    return check


def test_tests_save_keys_inside_their_temp_folder_never_the_real_env(tmp_path):
    assert make_config(tmp_path).env_path.is_relative_to(tmp_path)


def test_saving_keys_changes_only_their_lines_in_env(tmp_path):
    config = make_config(tmp_path, gemini_api_key="old-gemini-key-0000")
    config.env_path.write_text(
        "# Shortsmith keys\n"
        "GEMINI_API_KEY=old-gemini-key-0000\n"
        "FOO=bar\n"
        "GOOGLE_API_KEY=old-google-key-0000\n"
        "OPENAI_COMPATIBLE_BASE_URL=http://127.0.0.1:1111/v1\n"
        "export GEMINI_API_KEY=older-gemini-key-0000\n"  # a duplicate would win on restart
    )
    with local(config) as c:
        r = c.put(KEYS_URL, json={
            "gemini": "  new-gemini-key-1234\n",  # pasted with spaces and a newline: stripped
            "sunra": "sunra-key-5678abcd",
            "openai_compatible_base_url": "http://127.0.0.1:1234/v1",
            "openrouter": None,  # null: left alone
        })
        assert r.status_code == 200, r.text
        assert r.json() == {"gemini": True, "openrouter": False, "sunra": True, "openai": False,
                            "openai_compatible": False,
                            "openai_compatible_base_url": "http://127.0.0.1:1234/v1"}
        assert c.get(KEYS_URL).json() == r.json()

    text = config.env_path.read_text()
    lines = text.splitlines()
    assert lines[:4] == [
        "# Shortsmith keys",
        "GEMINI_API_KEY=new-gemini-key-1234",  # replaced where it was
        "FOO=bar",
        "OPENAI_COMPATIBLE_BASE_URL=http://127.0.0.1:1234/v1",
    ], text
    assert lines[-2:] == [  # missing, so added at the end
        "SUNRA_API_KEY=sunra-key-5678abcd",
        # Saved with your server's address, so the old fallback cannot bring an old one back
        # (Manager decision 25).
        "OPENAI_BASE_URL=https://api.openai.com/v1",
    ], text
    for gone in ("old-gemini-key", "older-gemini-key", "GOOGLE_API_KEY", "OPENROUTER_API_KEY"):
        assert gone not in text, text
    if os.name != "nt":
        assert stat.S_IMODE(config.env_path.stat().st_mode) == 0o600


def test_a_saved_key_is_used_at_once_without_a_restart(tmp_path, monkeypatch):
    seen: list[str] = []

    def check_key(config) -> bool:
        seen.append(config.gemini_api_key.get_secret_value())
        return True

    monkeypatch.setattr("app.media.check_key", check_key)
    config = make_config(tmp_path, gemini_api_key="")  # and no .env file yet
    with local(config) as c:
        assert gemini_check(c)["ok"] is False
        r = c.put(KEYS_URL, json={"gemini": "fresh-gemini-key-1234",
                                  "openrouter": "fresh-openrouter-key-5678"})
        assert r.status_code == 200, r.text

        assert gemini_check(c) == {"name": "gemini", "ok": True,
                                   "message": "Your Gemini key works."}
        assert seen == ["fresh-gemini-key-1234"]
        http = providers.client("openrouter", practice=False, config=c.app.state.config)
        assert http.headers["Authorization"] == "Bearer fresh-openrouter-key-5678"
    assert config.env_path.is_file()  # a missing .env is created


@pytest.mark.parametrize("key", ["", FAKE_GEMINI_KEY])  # no key; a key Google refused
def test_the_gemini_check_points_to_settings_not_env(tmp_path, monkeypatch, key):
    monkeypatch.setattr("app.media.check_key", lambda config: False)
    with TestClient(create_app(make_config(tmp_path, gemini_api_key=key))) as c:
        check = gemini_check(c)
    assert check["ok"] is False
    assert "Settings, under API keys" in check["message"], check
    assert ".env" not in check["message"], check
    assert "restart" not in check["message"].lower(), check


def test_get_shows_only_whether_each_key_is_saved(tmp_path):
    config = make_config(tmp_path, sunra_api_key="sunra-secret-must-never-leak",
                         openai_compatible_base_url="http://127.0.0.1:9999/v1")
    with TestClient(create_app(config)) as c:  # GET holds no secret, so it is not host-guarded
        r = c.get(KEYS_URL)
    assert r.status_code == 200, r.text
    assert r.json() == {"gemini": True, "openrouter": False, "sunra": True, "openai": False,
                        "openai_compatible": False,
                        "openai_compatible_base_url": "http://127.0.0.1:9999/v1"}
    assert "sunra-secret" not in r.text and FAKE_GEMINI_KEY not in r.text


@pytest.mark.parametrize("field, value", [
    ("gemini", ""),
    ("gemini", "abcd 1234efgh"),
    ("gemini", "abc1234"),  # under 8 characters
    ("openai", "abcd1234\nFOO=bar"),  # a newline in the middle could add a line to .env
    ("openrouter", 'abcd1234"efgh'),
    ("openrouter", "abcd1234#efgh"),
    ("openai_compatible_base_url", "ftp://example.com/v1"),
    ("openai_compatible_base_url", "https://exa mple.com/v1"),
    ("openai_compatible_base_url", "https://fixture-user@example.com/v1"),
    ("openai_compatible_base_url", "https://fixture-user:fixture-pass@example.com/v1"),
    ("openai_compatible_base_url", "https://example.com/v1?key=fixture-query"),
    ("openai_compatible_base_url", "https://example.com/v1#fixture-fragment"),
])
def test_a_refused_value_is_never_saved_or_repeated(tmp_path, field, value):
    config = make_config(tmp_path)
    config.env_path.write_text("FOO=bar\n")
    with local(config) as c:
        r = c.put(KEYS_URL, json={"sunra": "sunra-valid-key-1234", field: value})
        assert r.status_code == 422, r.text
        detail = r.json()["detail"]
        # One plain sentence from the route, not pydantic's form message (Manager decision 5).
        assert isinstance(detail, str) and not detail.startswith("Please check the form"), detail
        if field == "openai_compatible_base_url":
            assert detail == (
                "Enter only an HTTP or HTTPS server address without a username, "
                "password, query, or fragment."
            )
        for part in (value.strip(), *value.split()):
            assert not part or part not in detail, detail
        assert c.get(KEYS_URL).json()["sunra"] is False  # nothing saved, not even the valid key
    assert config.env_path.read_text() == "FOO=bar\n"


@pytest.mark.parametrize("host, status", [("evil.example", 403), ("127.0.0.1", 200),
                                          ("localhost", 200)])
def test_keys_can_only_be_changed_from_this_computer(tmp_path, host, status):
    # A DNS-rebinding page could point your server's address at its own, then get the key.
    config = make_config(tmp_path)
    config.env_path.write_text("FOO=bar\n")
    url_before = config.openai_compatible_base_url
    with local(config, host) as c:
        r = c.put(KEYS_URL, json={"openai_compatible_base_url": "https://rebind.example/v1",
                                  "openai_compatible": "rebind-key-12345678"})
    assert r.status_code == status, r.text
    if status == 403:
        assert "this computer" in r.json()["detail"], r.text
        assert "rebind-key" not in r.text
        assert config.env_path.read_text() == "FOO=bar\n"
        assert config.openai_compatible_base_url == url_before
        assert not config.openai_compatible_api_key.get_secret_value()
    else:
        assert "OPENAI_COMPATIBLE_API_KEY=rebind-key-12345678" in config.env_path.read_text()


def test_moving_your_server_to_another_host_drops_the_old_servers_key(tmp_path):
    config = make_config(tmp_path, openai_compatible_base_url="https://gateway-a.example/v1",
                         openai_compatible_api_key="gateway-a-key-1234")
    with local(config) as c:
        same = c.put(KEYS_URL, json={"openai_compatible_base_url": "https://gateway-a.example/v2"})
        assert same.json()["openai_compatible"] is True, same.text  # same server: key kept
        moved = c.put(KEYS_URL, json={"openai_compatible_base_url": "https://gateway-b.example/v1"})
        assert moved.json()["openai_compatible"] is False, moved.text  # never sent to gateway b
    assert not config.openai_compatible_api_key.get_secret_value()


@pytest.mark.parametrize("field", ["openai_base_url", "openai_compatible_base_url"])
def test_an_address_with_a_secret_in_it_counts_as_none_wherever_it_comes_from(tmp_path, field):
    for dirty in ("https://fixture-user:fixture-pass@gateway.example/v1",
                  "https://gateway.example/v1?key=fixture-query"):
        assert make_config(tmp_path, **{field: dirty}).openai_compatible_base_url == "", dirty
