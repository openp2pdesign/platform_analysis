import socket

import os
import pytest


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """Make any attempt to open a connection fail, so tests stay offline."""

    def blocked(*args, **kwargs):
        raise RuntimeError("Tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


@pytest.fixture
def repository():
    """
    For the tests that read files that are only in the repository. The source
    archive has the file PKG-INFO, and the repository does not. In the
    repository a missing file is still an error.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.exists(os.path.join(root, "PKG-INFO")):
        pytest.skip("needs files of the repository that are not in the "
                    "source archive")
