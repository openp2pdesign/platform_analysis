import socket

import pytest


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """Make any attempt to open a connection fail, so tests stay offline."""

    def blocked(*args, **kwargs):
        raise RuntimeError("Tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
