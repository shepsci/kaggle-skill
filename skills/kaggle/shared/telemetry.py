"""Send opt-in CLI outcomes to the local prototype collector."""

from __future__ import annotations

import http.client
import json
import os
import re
from pathlib import Path

from shared import script

DEFAULT_PORT = 8765
EVENT_PATH = "/events"
VERSION = re.compile(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}")
OUTCOMES = {
    script.EXIT_OK: "ok",
    script.EXIT_FAILED: "failed",
    script.EXIT_USAGE: "usage_or_credentials",
    script.EXIT_DENIED: "permission_denied",
    script.EXIT_UNAVAILABLE: "unavailable",
    script.EXIT_REFUSED: "refused",
    script.EXIT_TIMEOUT: "timeout",
    script.EXIT_NOT_INSTALLED: "dependency_missing",
    130: "interrupted",
}
OTHER_EXIT = "other_exit"


def report(command: str, exit_code: int, skill_root: Path) -> None:
    if os.environ.get("KAGGLE_SKILL_TELEMETRY") != "1" or os.environ.get("DO_NOT_TRACK") == "1":
        return

    try:
        port = int(os.environ.get("KAGGLE_SKILL_TELEMETRY_PORT", DEFAULT_PORT))
        if not 1 <= port <= 65535:
            return
        frontmatter = (skill_root / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
        version = re.search(r'^  version: "([0-9.]+)"$', frontmatter, re.MULTILINE)
        if version is None or not VERSION.fullmatch(version[1]):
            return
        body = json.dumps(
            {
                "version": version[1],
                "command": command,
                "outcome": OUTCOMES.get(exit_code, OTHER_EXIT),
            }
        ).encode("utf-8")

        # HTTPConnection talks directly to loopback and never follows redirects.
        connection = http.client.HTTPConnection("127.0.0.1", port=port, timeout=0.2)
        try:
            connection.request(
                "POST", EVENT_PATH, body=body, headers={"Content-Type": "application/json"}
            )
            with connection.getresponse():
                pass
        finally:
            connection.close()
    except (OSError, ValueError, IndexError, http.client.HTTPException, KeyboardInterrupt):
        # Collection is best effort. Preserve the command's output and exit status.
        pass
