"""Probe behavior for ``gateway.platforms.tcp_site.has_live_listener``."""

import socket

from gateway.platforms.tcp_site import has_live_listener


def test_connect_timeout_is_not_a_live_listener(monkeypatch):
    """An address whose probe times out has nobody accepting connections there.

    On macOS, connecting to a closed port on the machine's own Tailscale address times out
    instead of being refused. Treating that as a live listener skips the TIME_WAIT rebind in
    ``start_tcp_site`` and leaves api_server parked as ``api_server_port_in_use``.
    """

    def _timeout(*_args, **_kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(socket, "create_connection", _timeout)
    assert has_live_listener("100.64.0.1", 8642) is False


def test_connection_refused_is_not_a_live_listener(monkeypatch):
    def _refused(*_args, **_kwargs):
        raise ConnectionRefusedError()

    monkeypatch.setattr(socket, "create_connection", _refused)
    assert has_live_listener("127.0.0.1", 8642) is False
