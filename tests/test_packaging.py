"""What ships in the source distribution and what the repo's own texts promise."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def sdist_include() -> set[str]:
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    return set(data["tool"]["hatch"]["build"]["targets"]["sdist"]["include"])


def test_sdist_ships_what_the_makefile_and_readme_need() -> None:
    include = sdist_include()
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    for script in re.findall(r"\b(scripts/[\w.-]+)", makefile):
        assert (REPO / script).is_file(), script
        assert script.split("/")[0] in include, script
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    for target in re.findall(r"\]\(([A-Za-z][\w.-]*\.(?:md|cff))\)", readme):
        assert target in include, target
    assert {"CITATION.cff", "SECURITY.md", "LICENSE", "Makefile"} <= include


def test_security_policy_matches_the_agent_command() -> None:
    policy = (REPO / "SECURITY.md").read_text(encoding="utf-8")
    assert "without a shell" in policy
    assert "shell command" not in policy


def test_readme_says_how_to_run_the_tests() -> None:
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert "make test " in readme
    assert "make test-no-node" in readme


def test_versions_agree() -> None:
    from fact_survival import __version__

    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    cff = (REPO / "CITATION.cff").read_text(encoding="utf-8")
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    assert data["project"]["version"] == __version__
    assert f"version: {__version__}\n" in cff
    assert f"## {__version__} " in changelog
