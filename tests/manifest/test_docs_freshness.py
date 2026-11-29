"""Documentation freshness guards for public project docs."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

DOC_PATHS = [
    REPO_ROOT / "README.md",
    REPO_ROOT / "docs",
    REPO_ROOT / "tests" / "e2e" / "INSTALL_CHECKLIST.md",
    REPO_ROOT / "skills" / "kaggle" / "SKILL.md",
]

STALE_STRINGS = [
    "PLACEHOLDER",
    "v2.1.0",
    "v2.4.0",
    "kaggle-skill@shepsci",
    "shepsci/" + "claude-" + "marketplace",
    "<claude-" + "marketplace-root>",
    "66 tools",
    "70 tools",
    "currently 2.2.0",
    "35+ agents",
    "check_registration" + ".py",
    "check_credentials" + ".py",
    "cli_competition" + ".sh",
    "SessionStart",
    "kagglesdk>=0.1.33",
    "kaggle>=2.2.3",
    "kagglehub>=1.0.0",
    "Legacy scoped API token",
    "kmcp-tools",
    "platform.claude.com/plugins/submit",
]

SECRET_PATTERNS = [
    re.compile(r"KGAT_"),
    re.compile(r"KGAT_[A-Za-z0-9_\-]{8,}"),
    re.compile(r"KAGGLE_API_TOKEN\s*="),
    re.compile(r"access_token\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{12,}"),
    re.compile(r"access_token"),
    re.compile(r"kaggle\.json"),
    re.compile(r'"key"\s*:\s*"[^"]+"'),
    re.compile(r'"username"\s*:\s*"[^"]+"'),
]

MARKDOWN_LINK_RE = re.compile(r"!?(?:\[[^\]]*\])\(([^)]+)\)")
ASCIINEMA_RE = re.compile(r"https://asciinema\.org/a/[A-Za-z0-9]+(?:\.svg)?")
ANSI_ESCAPE_RE = re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
REMOVED_CATALOG_COMMAND = "plugin marketplace add shepsci/" + "claude-" + "marketplace"
DIRECT_CLAUDE_MARKETPLACE_COMMAND = "plugin marketplace add shepsci/kaggle-skill"


def _iter_text_files(paths: list[Path]):
    for path in paths:
        if path.is_file():
            yield path
            continue
        for child in path.rglob("*"):
            if child.is_file() and child.suffix in {".md", ".sh", ".tape"}:
                yield child


@pytest.mark.parametrize("stale", STALE_STRINGS)
def test_public_docs_do_not_contain_stale_strings(stale: str):
    offenders: list[str] = []
    for path in _iter_text_files(DOC_PATHS):
        text = path.read_text(encoding="utf-8")
        if stale in text:
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f"{stale!r} appears in stale public docs: {offenders}"


def test_install_demo_has_a_committed_cast_and_gif_in_the_library():
    """Four recorded sessions fill the README; the install demos are in the demo library."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    library = (REPO_ROOT / "docs" / "demo" / "README.md").read_text(encoding="utf-8")
    cast = REPO_ROOT / "docs" / "demo" / "install-and-demo.cast"
    gif = REPO_ROOT / "docs" / "demo" / "media" / "install-and-demo.gif"

    assert cast.exists(), "the install demo's source cast must be committed"
    assert "install-and-demo.cast" in library and "media/install-and-demo.gif" in library
    assert "docs/demo/README.md" in readme, "the README points at the demo library"
    assert gif.exists() and gif.stat().st_size > 0
    assert not ASCIINEMA_RE.findall(readme), (
        "README must not link to public asciinema uploads unless the committed "
        "cast has been freshly uploaded and visually verified"
    )


def test_readme_first_embedded_image_shows_an_answer():
    """Most visitors see only the top of the README. The first demo there is the recorded
    agent session when there is one, and the competition brief until then: never an install."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    images = [
        image
        for image in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme)
        if image.startswith("docs/demo/")
    ]
    assert images, "README should embed at least one demo image"
    sessions = REPO_ROOT / "docs" / "demo" / "sessions"
    recorded = [
        name
        for name in ("agent-competitions", "agent-brief", "agent-solutions", "agent-submit")
        if (sessions / f"{name}.json").exists()
    ]
    expected = recorded[0] if recorded else "competition-brief"
    assert images[0] == f"docs/demo/media/{expected}.gif"
    assert len(images) <= 4, "a few demos; the rest are in the demo library"


def test_readme_demo_blocks_are_what_the_builder_writes():
    """The blocks between the markers are generated: run tools/build_casts.py --readme."""
    import sys

    sys.path.insert(0, str(REPO_ROOT / "tools"))
    import build_casts

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    recorded = {session["name"]: session for session in build_casts.sessions()}
    for name, body in build_casts.readme_blocks(recorded).items():
        assert build_casts._replace_block(readme, name, body) == readme, (
            f"the {name} block in README.md is stale"
        )


def test_recorded_sessions_say_what_they_are():
    for path in sorted((REPO_ROOT / "docs" / "demo" / "sessions").glob("*.json")):
        session = json.loads(path.read_text(encoding="utf-8"))
        assert path.stem == session["name"]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", session["recorded"])
        assert session["question"].strip() and session["answer"].strip() and session["steps"]
        for step in session["steps"]:
            assert "python3 " in step["command"] and "kaggle_skill.py" in step["command"], (
                "the command as it was run"
            )
            assert step["output"].strip()
            assert len(step["output"].splitlines()) <= 26, "only the lines a demo shows"
        assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", path.read_text(encoding="utf-8")), (
            f"{path.name} holds an email address"
        )
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(path.read_text(encoding="utf-8")), path.name


def test_vesuvius_demo_has_gif_preview_and_cast_source():
    """The README shows the recorded session about writeups; this one is in the library."""
    library = (REPO_ROOT / "docs" / "demo" / "README.md").read_text(encoding="utf-8")
    cast = REPO_ROOT / "docs" / "demo" / "vesuvius-top-writeups.cast"
    gif = REPO_ROOT / "docs" / "demo" / "media" / "vesuvius-top-writeups.gif"

    assert cast.exists(), "Vesuvius demo source cast must be committed"
    assert "vesuvius-top-writeups.cast" in library
    assert "media/vesuvius-top-writeups.gif" in library
    assert gif.exists() and gif.stat().st_size > 0


@pytest.mark.parametrize(
    "name", ["agent-competitions", "agent-brief", "agent-submit", "agent-solutions"]
)
def test_recorded_sessions_have_a_cast_a_gif_and_a_place_in_the_docs(name):
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    library = (REPO_ROOT / "docs" / "demo" / "README.md").read_text(encoding="utf-8")
    assert (REPO_ROOT / "docs" / "demo" / f"{name}.cast").exists()
    gif = REPO_ROOT / "docs" / "demo" / "media" / f"{name}.gif"
    assert gif.exists() and gif.stat().st_size > 0
    assert f"docs/demo/media/{name}.gif" in readme and f"docs/demo/sessions/{name}.json" in readme
    assert f"media/{name}.gif" in library and f"sessions/{name}.json" in library


def test_claude_install_docs_use_kaggle_skill_marketplace():
    primary_docs = [
        REPO_ROOT / "README.md",
        REPO_ROOT / "docs" / "README.md",
        REPO_ROOT / "docs" / "demo" / "demo-script.md",
        REPO_ROOT / "tests" / "e2e" / "INSTALL_CHECKLIST.md",
    ]
    for path in primary_docs:
        text = path.read_text(encoding="utf-8")
        assert DIRECT_CLAUDE_MARKETPLACE_COMMAND in text
        assert REMOVED_CATALOG_COMMAND not in text


@pytest.mark.parametrize("cast", sorted((REPO_ROOT / "docs" / "demo").glob("*.cast")))
def test_committed_asciinema_cast_contains_no_credentials(cast: Path):
    if not cast.exists():
        pytest.skip("no README demo casts have been recorded yet")

    text = cast.read_text(encoding="utf-8")
    offenders = [pattern.pattern for pattern in SECRET_PATTERNS if pattern.search(text)]
    assert not offenders, f"credential-looking material found in cast: {offenders}"


@pytest.mark.parametrize("cast", sorted((REPO_ROOT / "docs" / "demo").glob("*.cast")))
def test_committed_asciinema_cast_is_clean_and_watchable(cast: Path):
    lines = cast.read_text(encoding="utf-8").splitlines()
    assert lines, f"{cast.relative_to(REPO_ROOT)} is empty"

    header = json.loads(lines[0])
    assert header["version"] == 2
    # Narrow on purpose: the GIF has to be readable at a phone's width.
    assert 40 <= header["width"] <= 60
    assert header["height"] >= 16

    previous_time = -1.0
    duration = 0.0
    event_count = 0
    for line_number, line in enumerate(lines[1:], start=2):
        event = json.loads(line)
        assert isinstance(event, list) and len(event) == 3, (
            f"{cast.relative_to(REPO_ROOT)}:{line_number} must be an asciinema v2 event"
        )
        timestamp, stream, data = event
        assert stream in {"o", "i"}
        assert timestamp >= previous_time
        previous_time = timestamp
        duration = timestamp
        event_count += 1

        assert "\x1b" not in data
        assert not ANSI_ESCAPE_RE.search(data)
        bad_controls = [char for char in data if ord(char) < 32 and char not in {"\r", "\n", "\t"}]
        assert not bad_controls, (
            f"{cast.relative_to(REPO_ROOT)}:{line_number} contains terminal control characters"
        )

    assert event_count > 0
    # A recorded session holds each screen of the answer long enough to read it.
    longest = 25.0 if cast.stem.startswith("agent-") else 15.0
    assert 2.0 <= duration <= longest, (
        f"{cast.relative_to(REPO_ROOT)} should be short: about ten seconds, {longest:.0f} at most"
    )


@pytest.mark.parametrize("cast", sorted((REPO_ROOT / "docs" / "demo").glob("*.cast")))
def test_committed_asciinema_cast_uses_current_module_paths(cast: Path):
    text = cast.read_text(encoding="utf-8")
    forbidden = [
        "modules/kllm",
        "modules/comp-report",
        "modules/badge-collector",
        "modules/registration",
    ]
    offenders = [term for term in forbidden if term in text]
    assert not offenders, f"{cast.relative_to(REPO_ROOT)} contains old module paths: {offenders}"


@pytest.mark.parametrize("cast", sorted((REPO_ROOT / "docs" / "demo").glob("*.cast")))
def test_committed_asciinema_cast_has_no_placeholders_or_refusal_language(cast: Path):
    text = cast.read_text(encoding="utf-8").lower()
    forbidden = [
        "discussion/...",
        "placeholder",
        "returned only the links",
        "user-generated content",
        "too dangerous",
        "cannot retrieve",
        "can't access that",
        "couldn't do that",
        "could not retrieve",
    ]
    offenders = [term for term in forbidden if term in text]
    assert not offenders, f"{cast.relative_to(REPO_ROOT)} contains weak demo text: {offenders}"


def _cast_text(cast: Path) -> str:
    lines = cast.read_text(encoding="utf-8").splitlines()
    return "".join(json.loads(line)[2] for line in lines[1:])


def test_vesuvius_cast_demonstrates_top_three_writeup_previews():
    text = _cast_text(REPO_ROOT / "docs" / "demo" / "vesuvius-top-writeups.cast")
    required = [
        "vesuvius-challenge-surface-detection",
        "--top 3",
        "--preview",
        "#1",
        "#2",
        "#3",
        "solution writeups linked from",
        "/writeups/",
    ]
    missing = [term for term in required if term not in text]
    assert not missing, f"Vesuvius demo is missing expected proof points: {missing}"


def test_command_demos_run_the_entry_point():
    for name in ("vesuvius-top-writeups", "competition-brief", "install-and-demo"):
        text = _cast_text(REPO_ROOT / "docs" / "demo" / f"{name}.cast")
        assert "$ python3 scripts/kaggle_skill.py " in text, name


@pytest.mark.parametrize("cast", sorted((REPO_ROOT / "docs" / "demo").glob("*.cast")))
def test_cast_blocks_open_and_close_with_the_same_random_tag(cast: Path):
    """Casts show real output, so Kaggle text in them sits in properly closed blocks.

    A recorded session can leave its last block open: the agent itself cut the
    output there (``| head -c 6000``), so the closing tag was never printed.
    """
    text = _cast_text(cast)
    opened = re.findall(r"<untrusted-content-([0-9a-f]{8}) ", text)
    closed = re.findall(r"</untrusted-content-([0-9a-f]{8})>", text)
    if cast.stem.startswith("agent-"):
        assert all(tag in opened for tag in closed) and len(opened) - len(closed) <= 1, (
            f"{cast.name}: blocks opened {opened} but closed {closed}"
        )
    else:
        assert opened == closed, f"{cast.name}: blocks opened {opened} but closed {closed}"
    assert "<untrusted-content " not in text and "</untrusted-content>" not in text, (
        f"{cast.name} shows the old fixed tag; rebuild it with tools/build_casts.py"
    )


def test_casts_that_print_kaggle_text_show_a_block():
    for name in (
        "vesuvius-top-writeups",
        "competition-brief",
        "install-and-demo",
    ):
        text = _cast_text(REPO_ROOT / "docs" / "demo" / f"{name}.cast")
        # The demos show the tag and its random suffix; the attributes are left out.
        assert re.search(r"<untrusted-content-[0-9a-f]{8} …>", text), name


def test_codex_cast_shows_the_documented_recording_version():
    codex = _cast_text(REPO_ROOT / "docs" / "demo" / "codex-install.cast")
    script = (REPO_ROOT / "docs" / "demo" / "demo-script.md").read_text()
    version = re.search(r"version (\d+\.\d+\.\d+)", script)
    assert version and f'"version": "{version[1]}"' in codex


@pytest.mark.parametrize("cast", sorted((REPO_ROOT / "docs" / "demo").glob("*.cast")))
def test_committed_asciinema_cast_has_gif_preview(cast: Path):
    gif = REPO_ROOT / "docs" / "demo" / "media" / f"{cast.stem}.gif"
    demo_readme = (REPO_ROOT / "docs" / "demo" / "README.md").read_text(encoding="utf-8")

    assert gif.exists() and gif.stat().st_size > 0, f"missing GIF preview for {cast.name}"
    assert f"media/{cast.stem}.gif" in demo_readme, f"demo README does not embed {gif.name}"


@pytest.mark.parametrize(
    "doc", list(_iter_text_files([REPO_ROOT / "README.md", REPO_ROOT / "docs"]))
)
def test_relative_markdown_links_resolve(doc: Path):
    text = doc.read_text(encoding="utf-8")
    missing: list[str] = []

    for raw_target in MARKDOWN_LINK_RE.findall(text):
        target = raw_target.strip().split()[0].strip("<>")
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        path_part = target.split("#", 1)[0]
        if not path_part:
            continue
        if not (doc.parent / path_part).resolve().exists():
            missing.append(target)

    assert not missing, f"{doc.relative_to(REPO_ROOT)} has broken relative links: {missing}"
