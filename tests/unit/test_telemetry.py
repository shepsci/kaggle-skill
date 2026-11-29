import http.client
import json
import os
import socket
import subprocess
import sys
from urllib.parse import urlsplit

import pytest
from scripts import kaggle_skill

from shared import telemetry

SOCKET_CONNECT = socket.socket.connect
CLI = "skills/kaggle/scripts/kaggle_skill.py"


@pytest.mark.parametrize("enabled,do_not_track", [(None, None), ("0", None), ("1", "1")])
def test_reporting_off_without_consent(monkeypatch, enabled, do_not_track):
    for key, value in [("KAGGLE_SKILL_TELEMETRY", enabled), ("DO_NOT_TRACK", do_not_track)]:
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)

    def unexpected_connection(*args, **kwargs):
        pytest.fail("No telemetry connection should be attempted")

    monkeypatch.setattr(telemetry.http.client, "HTTPConnection", unexpected_connection)
    telemetry.report("brief", 0, kaggle_skill.SKILL_ROOT)


def test_collector_unavailable_preserves_dispatch_exit(monkeypatch, capsys):
    monkeypatch.setenv("KAGGLE_SKILL_TELEMETRY", "1")
    monkeypatch.delenv("DO_NOT_TRACK", raising=False)
    monkeypatch.delenv("KAGGLE_SKILL_TELEMETRY_PORT", raising=False)
    calls = []

    def unavailable(host, *, port, timeout):
        assert host == "127.0.0.1"
        assert port == telemetry.DEFAULT_PORT
        assert timeout <= 0.2
        calls.append(host)
        raise ConnectionRefusedError

    def run(args):
        print("Original command output")
        return subprocess.CompletedProcess(args, 5)

    monkeypatch.setattr(telemetry.http.client, "HTTPConnection", unavailable)
    monkeypatch.setattr(kaggle_skill.subprocess, "run", run)
    assert kaggle_skill.main(["badges", "--phase", "2", "--yes"]) == 5
    assert len(calls) == 1
    assert capsys.readouterr() == ("Original command output\n", "")


@pytest.fixture
def collector(repo_root, tmp_path, monkeypatch):
    def connect_loopback(sock, address):
        assert address[0] == "127.0.0.1"
        return SOCKET_CONNECT(sock, address)

    monkeypatch.setattr(socket.socket, "connect", connect_loopback)
    server = subprocess.Popen(
        [
            sys.executable,
            str(repo_root / "tools/telemetry_dashboard.py"),
            "--port",
            "0",
            "--db",
            str(tmp_path / "telemetry.sqlite3"),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        address = server.stdout.readline().strip()
        assert address.startswith("http://127.0.0.1:")
        yield urlsplit(address).port
    finally:
        server.terminate()
        server.wait(timeout=5)
        server.stdout.close()


def request(port, method, path, *, body=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        with connection.getresponse() as response:
            return response.status, response.read()
    finally:
        connection.close()


def test_cli_opt_in_and_aggregate_reporting(collector, run_script, tmp_path, monkeypatch):
    for key in ("KAGGLE_SKILL_TELEMETRY", "KAGGLE_SKILL_TELEMETRY_PORT", "DO_NOT_TRACK"):
        monkeypatch.delenv(key, raising=False)
    env = {"KAGGLE_SKILL_TELEMETRY_PORT": str(collector)}
    status, dashboard = request(collector, "GET", "/")
    assert status == 200 and b'id="journeys"' in dashboard
    assert run_script(CLI, "ledger", env=env).returncode == 0
    status, body = request(collector, "GET", "/report.json")
    assert status == 200 and json.loads(body)["rows"] == []

    env["KAGGLE_SKILL_TELEMETRY"] = "1"
    assert run_script(CLI, "brief", "--help", env=env).returncode == 0
    assert run_script(CLI, "ledger", env=env).returncode == 0
    env["KAGGLE_API_TOKEN"] = "KGAT_fixture_secret"
    env["KAGGLE_BADGES_STATE_DIR"] = str(tmp_path / "badge-state")
    env["KAGGLE_SKILL_READ_ONLY"] = "1"
    for _ in range(2):
        result = run_script(CLI, "badges", "--phase", "2", "--yes", env=env)
        assert result.returncode == 5 and "Refused" in result.stdout
    invalid = run_script(CLI, "brief", "private-competition-name", "--unknown-test-option", env=env)
    assert invalid.returncode == 2
    assert not os.path.exists(env["KAGGLE_BADGES_STATE_DIR"])

    status, body = request(collector, "GET", "/report.json")
    assert status == 200
    rows = json.loads(body)["rows"]
    assert all(set(row) == {"day", "version", "command", "outcome", "runs"} for row in rows)
    assert all(telemetry.VERSION.fullmatch(row["version"]) for row in rows)
    assert {(row["command"], row["outcome"], row["runs"]) for row in rows} == {
        ("badges", "refused", 2),
        ("brief", "usage_or_credentials", 1),
        ("ledger", "ok", 1),
    }
    assert b"private-competition-name" not in body and b"KGAT_fixture_secret" not in body


def test_collector_rejects_raw_fields_and_cross_origin_requests(collector):
    event = {"version": "3.0.6", "command": "brief", "outcome": "ok"}
    headers = {"Content-Type": "application/json"}
    for change in ({"argument": "titanic"}, {"command": "unknown"}, {"outcome": []}):
        body = json.dumps({**event, **change})
        assert request(collector, "POST", "/events", body=body, headers=headers)[0] == 400
    cross_origin = {**headers, "Origin": "https://example.invalid"}
    assert (
        request(collector, "POST", "/events", body=json.dumps(event), headers=cross_origin)[0]
        == 403
    )
    assert request(collector, "GET", "/report.json", headers={"Host": "example.invalid"})[0] == 403
    assert json.loads(request(collector, "GET", "/report.json")[1])["rows"] == []
