#!/usr/bin/env python3
"""Serve the mock collector and usage dashboard on loopback."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "kaggle"))

from scripts.kaggle_skill import COMMANDS  # noqa: E402

from shared import telemetry  # noqa: E402

DASHBOARD = Path(__file__).with_suffix(".html")
OUTCOMES = {*telemetry.OUTCOMES.values(), telemetry.OTHER_EXIT}


class Collector(ThreadingHTTPServer):
    def __init__(self, port: int, database: sqlite3.Connection):
        database.execute("""
            CREATE TABLE IF NOT EXISTS daily (
                day TEXT NOT NULL,
                version TEXT NOT NULL,
                command TEXT NOT NULL,
                outcome TEXT NOT NULL,
                runs INTEGER NOT NULL,
                PRIMARY KEY (day, version, command, outcome)
            )
        """)
        self.database = database
        self.database_lock = Lock()
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    server: Collector

    def setup(self):
        self.request.settimeout(2)
        super().setup()

    def log_message(self, *_args):
        # The mock collector keeps counts only, including when a request is rejected.
        pass

    def allowed_host(self) -> bool:
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def reply(self, status: int, body: bytes = b"", content_type: str = "text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if not self.allowed_host():
            self.reply(403)
        elif self.path == "/":
            self.reply(200, DASHBOARD.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/report.json":
            with self.server.database_lock:
                rows = self.server.database.execute(
                    """
                    SELECT day, version, command, outcome, runs FROM daily
                    ORDER BY day DESC, version, command, outcome
                    """
                ).fetchall()
            report = {"rows": [dict(row) for row in rows], "commands": list(COMMANDS)}
            self.reply(200, json.dumps(report).encode("utf-8"), "application/json")
        else:
            self.reply(404)

    def do_POST(self):
        if not self.allowed_host() or self.headers.get("Origin") is not None:
            self.reply(403)
            return
        if self.path != telemetry.EVENT_PATH:
            self.reply(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 1 <= length <= 512:
                self.reply(400)
                return
            event = json.loads(self.rfile.read(length))
        except (ValueError, TimeoutError):
            self.reply(400)
            return
        if (
            not isinstance(event, dict)
            or event.keys() != {"version", "command", "outcome"}
            or not all(isinstance(value, str) for value in event.values())
            or not telemetry.VERSION.fullmatch(event["version"])
            or event["command"] not in COMMANDS
            or event["outcome"] not in OUTCOMES
        ):
            self.reply(400)
            return
        day = datetime.now(UTC).date().isoformat()
        with self.server.database_lock, self.server.database as database:
            database.execute(
                """
                INSERT INTO daily (day, version, command, outcome, runs) VALUES (?, ?, ?, ?, 1)
                ON CONFLICT (day, version, command, outcome) DO UPDATE SET runs = runs + 1
                """,
                (day, event["version"], event["command"], event["outcome"]),
            )
        self.reply(204)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=telemetry.DEFAULT_PORT)
    parser.add_argument(
        "--db", type=Path, default=Path.home() / ".kaggle-skill" / "telemetry.sqlite3"
    )
    args = parser.parse_args()
    # Keep the database and its journal private to the local account.
    args.db.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    args.db.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(args.db, check_same_thread=False)) as database:
        database.row_factory = sqlite3.Row
        with Collector(args.port, database) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
