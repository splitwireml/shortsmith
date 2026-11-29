"""Y1: the Google sign-in details in the app (docs/13-youtube-sign-in-details.md, "Tests"
and "Manager decisions").

No network, never the real `.env` or `credentials.json`: `make_config` points `env_path` and
`credentials_path` into the temp folder (decision 3). Saving keys is guarded to this computer,
so those tests talk to `http://127.0.0.1` (K1 decision 4). Google's sign-in flow is replaced by
a fake on `app.youtube.InstalledAppFlow`, and any connect thread is joined before the test ends
(decision 6). New names are reached through the module so each test fails on its own.
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import youtube
from app.main import create_app
from conftest import make_config

KEYS_URL = "/api/settings/keys"
CLIENT_ID = "123456789-abc.apps.googleusercontent.com"
CLIENT_SECRET = "GOCSPX-test-secret-must-never-leak"
NEEDS_DETAILS = "Add your Google client ID and secret first, under Your YouTube channel in Settings."
BAD_ID = "That doesn't look like a Google client ID. It ends in .apps.googleusercontent.com."
BAD_SECRET = "That doesn't look like a Google client secret. Paste only the secret itself."
DETAILS_CHECK = (
    "YouTube needs your Google client ID and secret before it can connect. "
    "Add them under Your YouTube channel in Settings."
)
# Decision 7: what a downloaded Desktop-app credentials.json holds.
INSTALLED = {"installed": {
    "client_id": CLIENT_ID,
    "client_secret": CLIENT_SECRET,
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token",
}}
WITH_PAIR = {"google_client_id": CLIENT_ID, "google_client_secret": CLIENT_SECRET}


def local(config) -> TestClient:
    return TestClient(create_app(config), base_url="http://127.0.0.1")


class FakeCreds:
    def to_json(self) -> str:
        return '{"token": "fake-signed-in"}'


class FakeFlow:
    """Stands in for InstalledAppFlow: records how it was built and run, opens nothing."""

    calls: list = []

    @classmethod
    def from_client_config(cls, client_config, scopes):
        cls.calls.append(("from_client_config", client_config, scopes))
        return cls()

    @classmethod
    def from_client_secrets_file(cls, path, scopes):
        cls.calls.append(("from_client_secrets_file", path, scopes))
        return cls()

    def run_local_server(self, **kwargs):
        self.calls.append(("run_local_server", kwargs))
        return FakeCreds()


@pytest.fixture
def fake_flow(monkeypatch):
    FakeFlow.calls = []
    monkeypatch.setattr(youtube, "InstalledAppFlow", FakeFlow)
    monkeypatch.setattr(youtube, "_connect_thread", None)  # no window left open by another test
    yield FakeFlow.calls
    if youtube._connect_thread is not None:  # no thread outlives the test
        youtube._connect_thread.join(timeout=5)


def test_tests_keep_credentials_json_inside_their_temp_folder(tmp_path):
    config = make_config(tmp_path)
    assert config.credentials_path == tmp_path / "credentials.json"
    assert config.credentials_path.is_relative_to(tmp_path)
    assert config.google_client_id == ""
    assert config.google_client_secret.get_secret_value() == ""


def test_saving_the_google_sign_in_details_writes_env_and_works_at_once(tmp_path):
    config = make_config(tmp_path)
    config.env_path.write_text("FOO=bar\nGEMINI_API_KEY=kept-gemini-key-1234\n")
    with local(config) as c:
        assert c.get("/api/youtube/status").json()["can_connect"] is False
        r = c.put(KEYS_URL, json={"google_client_id": f"  {CLIENT_ID}\n",  # pasted: stripped
                                  "google_client_secret": CLIENT_SECRET})
        assert r.status_code == 200, r.text
        # KeyStatus is unchanged: the YouTube card reads can_connect instead.
        assert set(r.json()) == {"gemini", "openrouter", "sunra", "openai", "openai_compatible",
                                 "openai_compatible_base_url"}
        assert CLIENT_ID not in r.text and CLIENT_SECRET not in r.text
        status = c.get("/api/youtube/status")
        assert status.json()["can_connect"] is True  # no restart needed
        assert CLIENT_ID not in status.text and CLIENT_SECRET not in status.text

    lines = config.env_path.read_text().splitlines()
    assert lines[:2] == ["FOO=bar", "GEMINI_API_KEY=kept-gemini-key-1234"], lines
    assert f"GOOGLE_CLIENT_ID={CLIENT_ID}" in lines, lines
    assert f"GOOGLE_CLIENT_SECRET={CLIENT_SECRET}" in lines, lines
    assert config.google_client_id == CLIENT_ID
    assert isinstance(config.google_client_secret, SecretStr)  # never a plain str in memory
    assert config.google_client_secret.get_secret_value() == CLIENT_SECRET


@pytest.mark.parametrize("field, value", [
    ("google_client_id", ""),
    ("google_client_id", "123456789-abc"),  # not the .apps.googleusercontent.com kind
    ("google_client_id", "123 456.apps.googleusercontent.com"),
    ("google_client_id", "abc.apps.googleusercontent.com\nFOO=bar"),  # would add a .env line
    ("google_client_id", "${GEMINI_API_KEY}.apps.googleusercontent.com"),  # dotenv would expand
    ("google_client_secret", "short"),
    ("google_client_secret", "GOCSPX-abcd efgh"),
    ("google_client_secret", "GOCSPX-abcd\nFOO=bar"),
    ("google_client_secret", 'GOCSPX-abcd"efgh'),
], ids=lambda v: v.encode("unicode_escape").decode())
def test_a_refused_google_detail_is_never_saved_or_repeated(tmp_path, field, value):
    config = make_config(tmp_path)
    config.env_path.write_text("FOO=bar\n")
    with local(config) as c:
        # Every other field is valid; none of it may be written (all or nothing).
        r = c.put(KEYS_URL, json={"sunra": "sunra-valid-key-1234", **WITH_PAIR, field: value})
        assert r.status_code == 422, r.text
        assert r.json()["detail"] == (BAD_ID if field == "google_client_id" else BAD_SECRET)
        for part in (value.strip(), *value.split()):
            assert not part or part not in r.text, r.text
        assert CLIENT_ID not in r.text and CLIENT_SECRET not in r.text
        assert c.get("/api/youtube/status").json()["can_connect"] is False
    assert config.env_path.read_text() == "FOO=bar\n"
    assert config.google_client_id == ""
    assert config.google_client_secret.get_secret_value() == ""
    assert config.sunra_api_key.get_secret_value() == ""


@pytest.mark.parametrize("details, has_file, expected", [
    ({}, False, False),
    (WITH_PAIR, False, True),
    ({}, True, True),  # keep legacy: an existing credentials.json still works
    ({"google_client_id": CLIENT_ID}, False, False),  # one alone is not enough (decision 5)
    ({"google_client_secret": CLIENT_SECRET}, False, False),
], ids=["nothing", "pair", "file-only", "id-only", "secret-only"])
def test_youtube_status_says_whether_connect_can_work(tmp_path, details, has_file, expected):
    config = make_config(tmp_path, **details)
    if has_file:
        config.credentials_path.write_text('{"installed": {}}')
    assert youtube.can_connect(config) is expected
    with TestClient(create_app(config)) as c:
        status = c.get("/api/youtube/status")
        assert status.status_code == 200, status.text
        assert status.json()["can_connect"] is expected
        # Disconnect answers the same shape (decision 8).
        assert c.post("/api/youtube/disconnect").json()["can_connect"] is expected


def test_connect_with_nothing_set_names_settings_and_starts_no_sign_in(client, fake_flow):
    r = client.post("/api/youtube/connect")
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == NEEDS_DETAILS
    assert youtube._connect_thread is None
    assert fake_flow == []


@pytest.mark.parametrize("details, has_file", [
    (WITH_PAIR, False),
    ({}, True),
    (WITH_PAIR, True),  # both: the saved pair wins
], ids=["pair", "file-only", "both"])
def test_connect_builds_the_sign_in_from_the_saved_details_or_the_file(
    tmp_path, fake_flow, details, has_file
):
    config = make_config(tmp_path, **details)
    if has_file:
        config.credentials_path.write_text('{"installed": {}}')

    youtube.connect(config)

    # Decision 6: the flow is built before connect returns; the thread only runs it.
    if details:
        expected = ("from_client_config", INSTALLED, youtube.SCOPES)
    else:
        expected = ("from_client_secrets_file", str(config.credentials_path), youtube.SCOPES)
    assert fake_flow[:1] == [expected]
    youtube._connect_thread.join(timeout=5)
    assert fake_flow[1:] == [("run_local_server", {
        "port": 0, "access_type": "offline", "prompt": "consent", "timeout_seconds": 600,
    })]
    assert config.youtube_token_path.read_text() == FakeCreds().to_json()


@pytest.mark.parametrize("connection, details, message", [
    ({"connected": False, "channel_title": None, "needs_reconnect": False}, {}, DETAILS_CHECK),
    # Reconnect cannot work without the details either (decision 9).
    ({"connected": False, "channel_title": None, "needs_reconnect": True}, {}, DETAILS_CHECK),
    # A saved token carries its own client, so a connected channel needs no details.
    ({"connected": True, "channel_title": "Space Facts", "needs_reconnect": False}, {},
     "YouTube is connected to Space Facts."),
    ({"connected": False, "channel_title": None, "needs_reconnect": False}, WITH_PAIR,
     "YouTube is not connected yet. You can connect it when you are ready to publish."),
], ids=["not-connected", "needs-reconnect", "connected-without-details", "details-saved"])
def test_the_home_youtube_check_asks_for_the_details_first(
    tmp_path, monkeypatch, connection, details, message
):
    monkeypatch.setattr("app.media.check_key", lambda config: True)  # /status must not call out
    monkeypatch.setattr(youtube, "status", lambda config: dict(connection))
    with TestClient(create_app(make_config(tmp_path, **details))) as c:
        r = c.get("/api/status")
    assert r.status_code == 200, r.text
    [check] = [c for c in r.json()["checks"] if c["name"] == "youtube"]
    assert check == {"name": "youtube", "ok": connection["connected"], "message": message}
    assert CLIENT_ID not in r.text and CLIENT_SECRET not in r.text
