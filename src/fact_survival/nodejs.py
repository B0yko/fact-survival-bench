"""Readability.js for the `mcp-fetch` path, pinned and installed once, ahead of any run.

mcp-server-fetch runs readabilipy's `ExtractArticle.js` (Mozilla Readability.js on jsdom)
under Node.js. readabilipy ships that script with a `package.json` of open version ranges
and no lockfile, and the server runs `npm install` on first use, during a request.
fact-survival instead ships a lockfile (`node/package-lock.json`) and installs it with
`npm ci` into a cache directory (`fact-survival setup-node`). Runs then point the
package at that directory, so they are offline and every result names the exact
Readability.js and jsdom it came from.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from importlib import resources
from pathlib import Path

# The lowest Node.js the lockfile admits, for messages; the check itself is every
# `engines.node` range in the lockfile (jsdom 31: `^22.22.2 || ^24.15.0 || >=26.0.0`).
MIN_NODE = (22, 22, 2)
JS_DEPENDENCIES = ("@mozilla/readability", "jsdom", "minimist")
ENV_DIR = "FACT_SURVIVAL_JS_DIR"


def _version(text: str) -> tuple[int, int, int]:
    major, minor, patch = [*(int(p) for p in re.findall(r"\d+", text)[:3]), 0, 0, 0][:3]
    return major, minor, patch


def _satisfies(found: tuple[int, ...], expression: str) -> bool:
    """Whether a Node.js version satisfies an npm `engines` range of the forms the
    lockfile uses: `^x.y.z`, `>=x.y.z`, a bare major (`20`), joined by `||`."""
    v = (*found, 0, 0, 0)[:3]
    for alternative in expression.split("||"):
        term = alternative.strip()
        if term.startswith("^"):
            low = _version(term[1:])
            if v >= low and v[0] == low[0]:
                return True
        elif term.startswith(">="):
            if v >= _version(term[2:]):
                return True
        elif re.fullmatch(r"v?\d+", term):
            if v[0] == _version(term)[0]:
                return True
        elif re.fullmatch(r"v?\d+\.\d+\.\d+", term) and v == _version(term):
            return True
    return False


def engine_ranges() -> dict[str, str]:
    """Every `engines.node` range in the shipped lockfile, by package."""
    data = json.loads(_lockfile_bytes())
    return {
        name or "fact-survival-readability-js": entry["engines"]["node"]
        for name, entry in data.get("packages", {}).items()
        if isinstance(entry.get("engines"), dict) and "node" in entry["engines"]
    }


def unsupported_by(found: tuple[int, ...]) -> list[str]:
    """The locked packages whose `engines.node` range excludes this Node.js version."""
    return [
        f"{name.removeprefix('node_modules/')} ({expr})"
        for name, expr in engine_ranges().items()
        if not _satisfies(found, expr)
    ]


def _lockfile_bytes() -> bytes:
    return (resources.files("fact_survival") / "node" / "package-lock.json").read_bytes()


def install_dir() -> Path:
    """Where `setup-node` installs: $FACT_SURVIVAL_JS_DIR, or a cache dir keyed by the lockfile."""
    override = os.environ.get(ENV_DIR)
    if override:
        return Path(override).expanduser().resolve()
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    digest = hashlib.sha256(_lockfile_bytes()).hexdigest()[:12]
    return cache / "fact-survival" / f"readability-js-{digest}"


def _node() -> str | None:
    return shutil.which("node")


def node_version() -> tuple[int, ...] | None:
    node = _node()
    if node is None:
        return None
    try:
        done = subprocess.run([node, "-v"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    parts = done.stdout.strip().lstrip("v").split(".")
    try:
        return tuple(int(p) for p in parts[:3])
    except ValueError:
        return None


def _deps_installed(directory: Path) -> bool:
    modules = directory / "node_modules"
    return (directory / "ExtractArticle.js").is_file() and all(
        (modules / name / "package.json").is_file() for name in JS_DEPENDENCIES
    )


def not_ready_reason() -> str:
    """Why the mcp-fetch path falls back to pure Python, or "" when it does not."""
    found = node_version()
    if found is None:
        return "Node.js not found on PATH"
    refused = unsupported_by(found)
    if refused:
        return (
            f"Node.js {'.'.join(map(str, found))} is outside the supported range of "
            + ", ".join(refused[:2])
        )
    if not _deps_installed(install_dir()):
        return "Readability.js not set up (run: uv run fact-survival setup-node)"
    return ""


def ready_dir() -> Path | None:
    """The installed Readability.js directory, or None when the mcp-fetch path must fall back."""
    return None if not_ready_reason() else install_dir()


def point_mcp_fetch_at(directory: Path) -> None:
    """Make mcp-server-fetch run ExtractArticle.js from `directory` (never `npm install`)."""
    from .paths import quiet_import

    readability_js = quiet_import("mcp_server_fetch.readability_js")

    current = readability_js.javascript_dir()
    if Path(current) != directory:
        readability_js.javascript_dir = lambda: directory
        # The package probes Node.js once per process; probe again for the new directory.
        readability_js._probed = False
        readability_js._node = None


def setup(stream_output: bool = True) -> Path:
    """Install the pinned Readability.js dependencies with `npm ci` (needs the network once)."""
    reason = not_ready_reason()
    if reason.startswith("Node.js"):
        raise RuntimeError(f"{reason}; install Node.js 24.15 or newer (or 22.22.2+ on Node 22)")
    npm = shutil.which("npm")
    if npm is None:
        raise RuntimeError("npm not found on PATH")
    import readabilipy

    target = install_dir()
    target.mkdir(parents=True, exist_ok=True)
    source = Path(readabilipy.__file__).parent / "javascript" / "ExtractArticle.js"
    shutil.copyfile(source, target / "ExtractArticle.js")
    node_pkg = resources.files("fact_survival") / "node"
    for name in ("package.json", "package-lock.json"):
        (target / name).write_bytes((node_pkg / name).read_bytes())
    subprocess.run(
        [npm, "ci", "--no-audit", "--no-fund", "--ignore-scripts"],
        cwd=target,
        check=True,
        stdout=None if stream_output else subprocess.DEVNULL,
    )
    if not _deps_installed(target):
        raise RuntimeError(f"npm ci finished but {target} lacks {', '.join(JS_DEPENDENCIES)}")
    return target


def versions() -> dict[str, str]:
    found = node_version()
    out = {
        # The major version changes results (see docs/limitations.md), so it is compared;
        # the full version is recorded but may differ between machines.
        "node-major": str(found[0]) if found else "not found",
        "node": ".".join(map(str, found)) if found else "not found",
    }
    directory = install_dir()
    for name in ("@mozilla/readability", "jsdom"):
        manifest = directory / "node_modules" / name / "package.json"
        try:
            out[name] = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        except (OSError, ValueError, KeyError):
            out[name] = "not set up"
    return out
