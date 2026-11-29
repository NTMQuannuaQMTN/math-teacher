"""The test suite cannot reach the network (tests/conftest.py `_no_live_network`): only loopback is allowed."""

from __future__ import annotations

import socket

import httpx
import pytest

from tests.conftest import LiveNetworkBlocked


def test_outbound_connections_are_refused() -> None:
    with pytest.raises(LiveNetworkBlocked):
        socket.create_connection(("1.1.1.1", 443), timeout=1)
    with pytest.raises(LiveNetworkBlocked):
        socket.getaddrinfo("soclaas-api.comp.nus.edu.sg", 443)


async def test_an_http_client_cannot_reach_soclaas() -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(LiveNetworkBlocked):
            await client.get("https://soclaas-api.comp.nus.edu.sg/v1/models")


def test_loopback_stays_available() -> None:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    try:
        socket.create_connection(server.getsockname(), timeout=1).close()
    finally:
        server.close()
