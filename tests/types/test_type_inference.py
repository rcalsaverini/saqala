"""Run mypy, ty and pyright over type-inference fixtures and compare expectations.

Fixture convention (tests/types/fixtures/*.py):

- ``# E: substring``      every checker must report an error on that line whose
                          message contains ``substring`` (case-insensitive).
- ``# E[checker]: text``  only the named checker (mypy, ty, pyright) must report
                          it. Several semicolon-separated segments may appear.
- Any line without a matching expectation must be free of errors for every
  checker.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"
REPO_ROOT = Path(__file__).parents[2]
CHECKER_NAMES = ("mypy", "ty", "pyright")

ARGUMENTS: dict[str, list[str]] = {
    "mypy": ["--no-error-summary"],
    "ty": [
        "check",
        "--output-format",
        "concise",
        "--config-file",
        str(Path(__file__).parent / "ty.toml"),
    ],
    "pyright": ["--project", str(Path(__file__).parent)],
}

SEGMENT = re.compile(
    r"(?P<tag>E)\[(?P<checkers>[^\]]+)\]\s*:\s*(?P<text>[^;]+)|(?P<bare>E)\s*:\s*(?P<bare_text>[^;]+)",
    re.IGNORECASE,
)
DIAGNOSTIC = re.compile(
    r"^(?P<path>.+?):(?P<line>\d+)(?::\d+)?\s*(?::|-)\s*error(?:\[[^\]]*\])?:?\s*(?P<message>.*)$"
)


@dataclass(frozen=True)
class Diagnostic:
    line: int
    message: str


def _command(checker: str) -> list[str] | None:
    executable = shutil.which(checker)
    if executable is not None:
        return [executable, *ARGUMENTS[checker]]
    return [sys.executable, "-m", checker, *ARGUMENTS[checker]]


def _run_checker(checker: str, fixture: Path) -> list[Diagnostic]:
    command = _command(checker)
    if command is None:
        pytest.skip(f"{checker} is not installed")
    completed = subprocess.run(
        [*command, str(fixture)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    output = completed.stdout + completed.stderr
    diagnostics: list[Diagnostic] = []
    for raw in output.splitlines():
        match = DIAGNOSTIC.match(raw.strip())
        if match is None:
            continue
        reported = Path(match["path"]).resolve()
        if reported != fixture.resolve():
            continue
        diagnostics.append(Diagnostic(line=int(match["line"]), message=match["message"].lower()))
    return diagnostics


def _expectations(fixture: Path) -> dict[int, dict[str, list[str]]]:
    expected: dict[int, dict[str, list[str]]] = {}
    for lineno, raw in enumerate(fixture.read_text().splitlines(), start=1):
        _, comment = (raw.split("#", 1) + [""])[:2]
        segments = SEGMENT.finditer(comment)
        for segment in segments:
            if segment["bare"]:
                checkers: tuple[str, ...] | list[str] = CHECKER_NAMES
                text = segment["bare_text"]
            else:
                checkers = [name.strip() for name in segment["checkers"].split(",")]
                text = segment["text"]
            line_rules = expected.setdefault(lineno, {})
            for checker in checkers:
                line_rules.setdefault(checker.strip().lower(), []).append(text.strip().lower())
    return expected


@pytest.mark.parametrize("fixture", sorted(FIXTURES_DIR.glob("*.py")), ids=lambda p: p.name)
@pytest.mark.parametrize("checker", CHECKER_NAMES)
def test_type_inference_fixture(checker: str, fixture: Path) -> None:
    diagnostics = _run_checker(checker, fixture)
    expected = _expectations(fixture)
    by_line: dict[int, list[Diagnostic]] = {}
    for diagnostic in diagnostics:
        by_line.setdefault(diagnostic.line, []).append(diagnostic)

    unexpected = [
        d for line, group in by_line.items() for d in group if line not in expected
    ]
    missing: list[str] = []
    for line, rules in expected.items():
        texts = rules.get(checker)
        if texts is None:
            if by_line.get(line):
                unexpected.extend(by_line[line])
            continue
        messages = [d.message for d in by_line.get(line, [])]
        for text in texts:
            if not any(text in message for message in messages):
                missing.append(f"line {line}: expected error containing {text!r}, got {messages}")

    problems = [f"unexpected error on line {d.line}: {d.message!r}" for d in unexpected]
    problems.extend(missing)
    assert not problems, f"{checker}: {fixture.name}\n" + "\n".join(problems)
