"""Run mypy, pyright and ty over annotated fixtures and compare every diagnostic.

Fixture convention:

- ``# E: text``           every checker must report an error on that line whose
                          message contains ``text`` (case-insensitive). The
                          text is optional: ``# E`` accepts any error.
- ``# E[mypy,ty]: text``  only the named checkers must report it. A line may
                          carry several such comments.
- A line with no expectation for a checker must be free of errors for it.

Suites:

- ``tests/probes``  hypotheses about what the type system does on its own.
- ``tests/static``  the public saqala API.

A ``plugin`` subdirectory holds fixtures that mypy checks with that directory's
``mypy.ini`` (which loads a plugin); pyright and ty check them unassisted.
The ``annotations`` suite checks Saqala's annotation language with mypy.
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
REPO_ROOT = TESTS.parent
CHECKERS = ("mypy", "pyright", "ty")

EXPECTATION = re.compile(r"#\s*E(?:\[(?P<checkers>[a-z, ]+)\])?(?::\s*(?P<text>[^#]*))?(?=\s*(?:#|$))")
MYPY_LINE = re.compile(r"^(?P<path>[^:]+):(?P<line>\d+)(?::\d+)?: error: (?P<message>.*)$")
TY_LINE = re.compile(r"^(?P<path>[^:]+):(?P<line>\d+):\d+: error\[[^\]]*\] (?P<message>.*)$")


@dataclass(frozen=True)
class Suite:
    """A directory of fixtures and the configuration each checker uses for it."""

    directory: Path
    config: Path
    checkers: tuple[str, ...] = CHECKERS

    @property
    def mypy_config(self) -> Path | None:
        candidate = self.directory / "mypy.ini"
        return candidate if candidate.exists() else None

    @property
    def fixtures(self) -> list[Path]:
        return sorted(p for p in self.directory.glob("*.py") if p.name.startswith(("probe_", "api_")))


SUITES = (
    Suite(TESTS / "probes", TESTS / "probes"),
    Suite(TESTS / "probes" / "plugin", TESTS / "probes"),
    Suite(TESTS / "static", TESTS / "static"),
    Suite(TESTS / "static" / "plugin", TESTS / "static"),
    Suite(TESTS / "static" / "annotations", TESTS / "static", ("mypy",)),
)


def _executable(checker: str) -> list[str]:
    found = shutil.which(checker)
    return [found] if found is not None else [sys.executable, "-m", checker]


def _command(checker: str, suite: Suite) -> list[str]:
    files = [str(path) for path in suite.fixtures]
    if checker == "mypy":
        config = ["--config-file", str(suite.mypy_config)] if suite.mypy_config else []
        return [*_executable("mypy"), "--no-error-summary", "--no-pretty", *config, *files]
    if checker == "pyright":
        return [*_executable("pyright"), "--outputjson", "--project", str(suite.config), *files]
    config_file = str(suite.config / "ty.toml")
    return [*_executable("ty"), "check", "--output-format", "concise", "--config-file", config_file, *files]


def _parse(checker: str, output: str) -> dict[Path, dict[int, list[str]]]:
    found: dict[Path, dict[int, list[str]]] = {}

    def record(path: str, line: int, message: str) -> None:
        resolved = (REPO_ROOT / path).resolve()
        found.setdefault(resolved, {}).setdefault(line, []).append(message.lower())

    if checker == "pyright":
        for item in json.loads(output)["generalDiagnostics"]:
            if item["severity"] == "error":
                record(item["file"], item["range"]["start"]["line"] + 1, item["message"])
        return found
    pattern = MYPY_LINE if checker == "mypy" else TY_LINE
    for raw in output.splitlines():
        match = pattern.match(raw.strip())
        if match is not None:
            record(match["path"], int(match["line"]), match["message"])
    return found


@functools.cache
def _diagnostics(checker: str, suite: Suite) -> dict[Path, dict[int, list[str]]]:
    """Errors reported by one checker for one suite: file -> line -> messages."""
    # pyright localizes its messages; pin English so expectations are stable.
    environment = {k: v for k, v in os.environ.items() if k != "VSCODE_NLS_CONFIG"}
    completed = subprocess.run(
        _command(checker, suite),
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
        env={**environment, "LC_ALL": "en_US.UTF-8"},
    )
    if completed.returncode not in (0, 1):
        pytest.fail(f"{checker} did not run cleanly:\n{completed.stdout}\n{completed.stderr}")
    return _parse(checker, completed.stdout)


def _expectations(fixture: Path, checker: str) -> dict[int, list[str]]:
    """Lines on which ``checker`` must report an error, with required substrings."""
    expected: dict[int, list[str]] = {}
    for number, raw in enumerate(fixture.read_text().splitlines(), start=1):
        for match in EXPECTATION.finditer(raw):
            named = match["checkers"]
            if named is not None and checker not in {name.strip() for name in named.split(",")}:
                continue
            expected.setdefault(number, []).append((match["text"] or "").strip().lower())
    return expected


CASES = [
    pytest.param(checker, suite, fixture, id=f"{checker}-{fixture.relative_to(TESTS).with_suffix('')}")
    for checker in CHECKERS
    for suite in SUITES
    if checker in suite.checkers
    for fixture in suite.fixtures
]


@pytest.mark.parametrize(("checker", "suite", "fixture"), CASES)
def test_fixture(checker: str, suite: Suite, fixture: Path) -> None:
    reported = _diagnostics(checker, suite).get(fixture.resolve(), {})
    expected = _expectations(fixture, checker)
    problems: list[str] = []
    for line, messages in sorted(reported.items()):
        if line not in expected:
            problems.extend(f"line {line}: unexpected error: {message}" for message in messages)
    for line, texts in sorted(expected.items()):
        messages = reported.get(line, [])
        if not messages:
            problems.append(f"line {line}: expected an error, got none")
        for text in texts:
            if text and not any(text in message for message in messages):
                problems.append(f"line {line}: expected an error containing {text!r}, got {messages}")
    assert not problems, f"{checker}: {fixture.name}\n" + "\n".join(problems)
