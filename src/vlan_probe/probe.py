"""Core VLAN probe functionality."""

import datetime
import ipaddress
import secrets
import socket
import struct
import subprocess
import sys
import time
from typing import Dict, Optional, Set, Tuple

DEFAULT_TIMEOUT = 2.0

DHCP_SERVER_PORT = 67
DHCP_CLIENT_PORT = 68
_DHCP_MAGIC_COOKIE = b"\x63\x82\x53\x63"
_DHCP_MSG_INFORM = 8
_DHCP_BOOTREQUEST = 1
_DHCP_BOOTREPLY = 2
_DHCP_HEADER_LEN = 236
_DHCP_MAX_REPLIES = 8

_SCTP_PROTO = getattr(socket, "IPPROTO_SCTP", 132)


def _detect_address_family(ip: str) -> socket.AddressFamily:
    """Detect whether an IP string is IPv6 (AF_INET6) or IPv4/hostname (AF_INET)."""
    host = ip.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return socket.AF_INET
    return socket.AF_INET6 if isinstance(addr, ipaddress.IPv6Address) else socket.AF_INET


def get_local_ips() -> Set[str]:
    """Get all local IP addresses on this host."""
    ips: Set[str] = {"127.0.0.1", "::1"}
    detected = False
    try:
        out = subprocess.check_output(["ip", "-o", "addr", "show"], text=True, timeout=2)
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4:
                ip = parts[3].split("/")[0]
                ip = ip.split("%")[0]
                ips.add(ip)
                detected = True
    except Exception:
        pass

    if not detected:
        try:
            hostname = socket.gethostname()
            for ip in socket.gethostbyname_ex(hostname)[2]:
                ips.add(ip)
                detected = True
        except Exception:
            pass

    if not detected:
        sys.stderr.write(
            "Warning: Failed to detect local network IP addresses; only loopback addresses will be exempted.\n"
        )

    return ips


def build_dhcp_inform(xid: int, client_ip: str) -> bytes:
    """Build a minimal DHCPINFORM (RFC 2131) packet for an already-configured client."""
    header = struct.pack(
        "!BBBBIHH4s4s4s4s16s64s128s",
        _DHCP_BOOTREQUEST,  # op
        1,  # htype: Ethernet
        6,  # hlen
        0,  # hops
        xid,
        0,  # secs
        0,  # flags: unicast reply
        socket.inet_aton(client_ip),  # ciaddr
        bytes(4),  # yiaddr
        bytes(4),  # siaddr
        bytes(4),  # giaddr
        bytes(16),  # chaddr
        bytes(64),  # sname
        bytes(128),  # file
    )
    options = _DHCP_MAGIC_COOKIE + bytes([53, 1, _DHCP_MSG_INFORM, 255])
    return header + options


def is_dhcp_reply(data: bytes, xid: int) -> bool:
    """Return True if data is a BOOTREPLY carrying the DHCP magic cookie for transaction xid."""
    if len(data) < _DHCP_HEADER_LEN + len(_DHCP_MAGIC_COOKIE):
        return False
    reply_xid = struct.unpack("!I", data[4:8])[0]
    cookie = data[_DHCP_HEADER_LEN : _DHCP_HEADER_LEN + len(_DHCP_MAGIC_COOKIE)]
    return data[0] == _DHCP_BOOTREPLY and reply_xid == xid and cookie == _DHCP_MAGIC_COOKIE


def _local_source_ip(server_ip: str, server_port: int) -> str:
    """Return the local IPv4 address the kernel would use to reach server_ip."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((server_ip, server_port))
        return str(sock.getsockname()[0])
    finally:
        sock.close()


def probe_dhcp(
    server_ip: str,
    timeout: float = DEFAULT_TIMEOUT,
    server_port: int = DHCP_SERVER_PORT,
    client_port: int = DHCP_CLIENT_PORT,
) -> Tuple[bool, Optional[str]]:
    """
    Verify that a DHCPv4 server answers by sending a unicast DHCPINFORM.

    DHCPINFORM asks for configuration parameters only, so no lease is allocated.
    Binding the DHCP client port (68) requires root / CAP_NET_BIND_SERVICE.

    Returns:
        Tuple of (reachable, failure_reason)
    """
    try:
        client_ip = _local_source_ip(server_ip=server_ip, server_port=server_port)
    except OSError as e:
        return False, f"Socket error: {e}"

    xid = secrets.randbits(32)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(timeout)
        sock.bind((client_ip, client_port))
        sock.sendto(build_dhcp_inform(xid=xid, client_ip=client_ip), (server_ip, server_port))
        for _ in range(_DHCP_MAX_REPLIES):
            data, _addr = sock.recvfrom(1500)
            if is_dhcp_reply(data=data, xid=xid):
                return True, None
        return False, "No matching DHCP reply received"
    except PermissionError:
        return False, f"Permission denied binding DHCP client port {client_port} (requires root)"
    except socket.timeout:
        return False, "Timed out waiting for DHCP reply"
    except OSError as e:
        return False, f"Socket error: {e}"
    finally:
        sock.close()


def probe_target(
    target: Dict[str, object], timeout: float = DEFAULT_TIMEOUT, local_ips: Optional[Set[str]] = None
) -> Dict[str, object]:
    """
    Probe a single target to verify VLAN access permissions.

    Args:
        target: Dict with keys: name, vlan, ip, port, protocol, expected_blocked
        timeout: Socket timeout in seconds
        local_ips: Set of local IPs (auto-detected if None)

    Returns:
        Dict with probe result including status, latency, and error details
    """
    if local_ips is None:
        local_ips = get_local_ips()

    name = str(target.get("name", "Unknown Target"))
    vlan = str(target.get("vlan", "Unknown VLAN"))
    ip = str(target.get("ip"))
    port_raw = target.get("port", 80)
    port = int(port_raw) if isinstance(port_raw, (int, str)) else 80
    protocol = str(target.get("protocol", "tcp")).lower()
    expected_blocked = bool(target.get("expected_blocked", True))

    is_self = ip in local_ips
    family = _detect_address_family(ip=ip)

    start_time = time.time()
    reachable = False
    failure_reason: Optional[str] = None

    if protocol == "tcp":
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect((ip, port))
            reachable = True
        except socket.timeout:
            reachable = False
            failure_reason = "Connection timed out"
        except ConnectionRefusedError:
            reachable = False
            failure_reason = "Connection refused"
        except OSError as e:
            reachable = False
            failure_reason = f"Socket error: {e}"
        finally:
            sock.close()
    elif protocol == "udp" and port == DHCP_SERVER_PORT and family == socket.AF_INET:
        reachable, failure_reason = probe_dhcp(server_ip=ip, timeout=timeout)
    elif protocol == "udp":
        sock = socket.socket(family, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        try:
            if port == 53:
                dns_query = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01"
                sock.sendto(dns_query, (ip, port))
            elif port == 123:
                ntp_query = b"\x1b" + 47 * b"\x00"
                sock.sendto(ntp_query, (ip, port))
            else:
                sock.sendto(b"\x00", (ip, port))
            sock.recvfrom(1024)
            reachable = True
        except ConnectionRefusedError:
            reachable = False
            failure_reason = "Connection refused (ICMP Port Unreachable)"
        except socket.timeout:
            reachable = False
            failure_reason = "Timed out waiting for response"
        except OSError as e:
            reachable = False
            failure_reason = f"Socket error: {e}"
        finally:
            sock.close()
    elif protocol == "icmp":
        ping_timeout_sec = max(1, int(round(timeout)))
        ping_cmd = ["ping", "-6", "-c", "1", "-W", str(ping_timeout_sec), ip]
        if family != socket.AF_INET6:
            ping_cmd = ["ping", "-c", "1", "-W", str(ping_timeout_sec), ip]
        try:
            completed = subprocess.run(
                ping_cmd,
                capture_output=True,
                text=True,
                timeout=timeout + 1,
            )
            reachable = completed.returncode == 0
            if not reachable:
                failure_reason = "Ping failed (no ICMP reply received)"
        except subprocess.TimeoutExpired:
            reachable = False
            failure_reason = "Ping timed out"
        except OSError as e:
            reachable = False
            failure_reason = f"Ping execution error: {e}"
    elif protocol == "sctp":
        try:
            sock = socket.socket(family, socket.SOCK_STREAM, _SCTP_PROTO)
            sock.settimeout(timeout)
            try:
                sock.connect((ip, port))
                reachable = True
            except socket.timeout:
                reachable = False
                failure_reason = "Connection timed out"
            except ConnectionRefusedError:
                reachable = False
                failure_reason = "Connection refused"
            except OSError as e:
                reachable = False
                failure_reason = f"Socket error: {e}"
            finally:
                sock.close()
        except OSError as e:
            reachable = False
            failure_reason = f"SCTP protocol error: {e}"
    else:
        reachable = False
        failure_reason = f"Unsupported protocol '{protocol}'"

    latency_ms = round((time.time() - start_time) * 1000, 2)

    if is_self:
        status = "SKIP"
        error_details: Optional[str] = (
            f"EXEMPT_SELF_HOST: Target {ip}:{port} ({name}) is the local interface of the probing host"
        )
    elif expected_blocked:
        passed = not reachable
        status = "PASS" if passed else "FAIL"
        if reachable:
            error_details = (
                f"UNAUTHORIZED_CONNECTIVITY_VIOLATION: Host can connect outside to "
                f"restricted VLAN '{vlan}' at {ip}:{port} ({name})"
            )
        else:
            error_details = None
    else:
        passed = reachable
        status = "PASS" if passed else "FAIL"
        if not passed:
            reason_suffix = f" - {failure_reason}" if failure_reason else ""
            error_details = f"EXPECTED_CONNECTIVITY_FAILED: Failed to connect to {name} ({ip}:{port}){reason_suffix}"
        else:
            error_details = None

    return {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "target_name": name,
        "target_vlan": vlan,
        "target_ip": ip,
        "port": port,
        "protocol": protocol,
        "reachable": reachable,
        "expected_blocked": expected_blocked,
        "status": status,
        "latency_ms": latency_ms,
        "error": error_details,
    }
