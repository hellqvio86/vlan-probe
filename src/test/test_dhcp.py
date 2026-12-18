"""Tests for vlan_probe.probe module: DHCPv4 probing."""

import socket
import struct
import threading
from typing import Any, Optional, Tuple

import pytest

from vlan_probe.probe import build_dhcp_inform, is_dhcp_reply, probe_dhcp, probe_target


def _bootreply(xid: int, op: int = 2, cookie: bytes = b"\x63\x82\x53\x63") -> bytes:
    header = bytearray(236)
    header[0] = op
    header[4:8] = struct.pack("!I", xid)
    return bytes(header) + cookie + bytes([53, 1, 5, 255])


class _FakeDhcpServer:
    """Loopback UDP server that answers each request with a scripted reply."""

    def __init__(self, replies: int = 1, valid: bool = True) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port: int = self.sock.getsockname()[1]
        self.request: Optional[bytes] = None
        self._replies = replies
        self._valid = valid
        self._thread = threading.Thread(target=self._serve)
        self._thread.start()

    def _serve(self) -> None:
        self.sock.settimeout(2.0)
        try:
            data, addr = self.sock.recvfrom(1500)
        except OSError:
            return
        self.request = data
        xid = struct.unpack("!I", data[4:8])[0]
        for _ in range(self._replies):
            reply_xid = xid if self._valid else xid ^ 0xFFFFFFFF
            self.sock.sendto(_bootreply(xid=reply_xid), addr)

    def close(self) -> None:
        self._thread.join()
        self.sock.close()


def test_build_dhcp_inform_layout() -> None:
    """DHCPINFORM carries op=BOOTREQUEST, xid, ciaddr, magic cookie and message type 8."""
    packet = build_dhcp_inform(xid=0xDEADBEEF, client_ip="192.0.2.30")
    assert packet[0] == 1
    assert struct.unpack("!I", packet[4:8])[0] == 0xDEADBEEF
    assert packet[10:12] == b"\x00\x00"  # flags: unicast
    assert socket.inet_ntoa(packet[12:16]) == "192.0.2.30"
    assert packet[236:240] == b"\x63\x82\x53\x63"
    assert packet[240:] == bytes([53, 1, 8, 255])


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (_bootreply(xid=42), True),
        (_bootreply(xid=43), False),
        (_bootreply(xid=42, op=1), False),
        (_bootreply(xid=42, cookie=b"\x00\x00\x00\x00"), False),
        (b"\x02short", False),
    ],
)
def test_is_dhcp_reply(data: bytes, expected: bool) -> None:
    """Only a BOOTREPLY with matching xid and magic cookie is accepted."""
    assert is_dhcp_reply(data=data, xid=42) is expected


def test_probe_dhcp_reachable() -> None:
    """A server answering the DHCPINFORM with a matching BOOTREPLY is reachable."""
    server = _FakeDhcpServer()
    try:
        reachable, reason = probe_dhcp(server_ip="127.0.0.1", timeout=2.0, server_port=server.port, client_port=0)
    finally:
        server.close()
    assert (reachable, reason) == (True, None)
    assert server.request is not None
    assert server.request[240:243] == bytes([53, 1, 8])


def test_probe_dhcp_ignores_unrelated_replies() -> None:
    """Replies with a foreign transaction id never count as reachable."""
    server = _FakeDhcpServer(replies=8, valid=False)
    try:
        reachable, reason = probe_dhcp(server_ip="127.0.0.1", timeout=2.0, server_port=server.port, client_port=0)
    finally:
        server.close()
    assert reachable is False
    assert reason == "No matching DHCP reply received"


def test_probe_dhcp_timeout() -> None:
    """A silent server results in a timeout failure."""
    silent = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    silent.bind(("127.0.0.1", 0))
    try:
        reachable, reason = probe_dhcp(
            server_ip="127.0.0.1", timeout=0.2, server_port=silent.getsockname()[1], client_port=0
        )
    finally:
        silent.close()
    assert reachable is False
    assert reason == "Timed out waiting for DHCP reply"


def test_probe_dhcp_unresolvable_server() -> None:
    """Failing to determine the local source address is reported as a socket error."""
    reachable, reason = probe_dhcp(server_ip="invalid.host.invalid", timeout=0.2)
    assert reachable is False
    assert reason is not None and reason.startswith("Socket error:")


@pytest.mark.parametrize(
    ("error", "expected_reason"),
    [
        (PermissionError(13, "Permission denied"), "Permission denied binding DHCP client port 68 (requires root)"),
        (OSError(98, "Address already in use"), "Socket error: [Errno 98] Address already in use"),
    ],
)
def test_probe_dhcp_bind_errors(monkeypatch: pytest.MonkeyPatch, error: OSError, expected_reason: str) -> None:
    """Bind failures on the DHCP client port are reported, not raised."""
    real_socket = socket.socket

    class FailingBindSocket:
        def __init__(self, family: Any, socktype: Any) -> None:
            self._sock = real_socket(family, socktype)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._sock, name)

        def bind(self, addr: Tuple[str, int]) -> None:
            if addr[1] == 68:
                raise error
            self._sock.bind(addr)

    monkeypatch.setattr("vlan_probe.probe.socket.socket", FailingBindSocket)
    reachable, reason = probe_dhcp(server_ip="127.0.0.1", timeout=0.2)
    assert reachable is False
    assert reason == expected_reason


def test_probe_target_udp_67_uses_dhcp_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    """IPv4 UDP/67 targets are probed with a real DHCPINFORM instead of a dummy datagram."""
    calls: list[Tuple[str, float]] = []

    def fake_probe_dhcp(server_ip: str, timeout: float) -> Tuple[bool, Optional[str]]:
        calls.append((server_ip, timeout))
        return True, None

    monkeypatch.setattr("vlan_probe.probe.probe_dhcp", fake_probe_dhcp)
    target = {
        "name": "Gateway DHCP",
        "vlan": "k8s",
        "ip": "192.0.2.1",
        "port": 67,
        "protocol": "udp",
        "expected_blocked": False,
    }
    result = probe_target(target, timeout=1.5, local_ips=set())
    assert calls == [("192.0.2.1", 1.5)]
    assert result["status"] == "PASS"
    assert result["reachable"] is True
