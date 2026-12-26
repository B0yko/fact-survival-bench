"""Every test runs with the network blocked: the suite must pass offline."""

from __future__ import annotations

import socket
from collections.abc import Iterator

import pytest

from fact_survival import nodejs


class NetworkBlocked(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def refuse(*args: object, **kwargs: object) -> None:
        raise NetworkBlocked("tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    yield


needs_readability_js = pytest.mark.skipif(
    nodejs.ready_dir() is None,
    reason=f"Readability.js not available: {nodejs.not_ready_reason()}",
)
