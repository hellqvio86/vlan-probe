# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.10.0] - 2026-12-18

### Added

- DHCPv4 probe: IPv4 `udp` targets on port `67` now send a real unicast `DHCPINFORM` (RFC 2131) from client port `68` and require a matching `BOOTREPLY`, so DHCP servers can be monitored as a core service. No lease is allocated. Requires root (binding port `68`).

### Changed

- Enabled automatic GitHub release notes generation on draft releases in CI.
- `AGENTS.md`: added a privacy rule to never disclose the author's IP ranges or network details; use RFC 5737 / RFC 3849 documentation ranges instead.

## [0.9.0] - 2026-12-17

### Added

- Dual-stack IPv6 support for TCP, UDP, ICMP (`ping -6`), and SCTP probes, including automatic address family detection (`AF_INET` / `AF_INET6`) and scoped IPv6 handling.
- IPv6 DNS target example in `vlan_probe.toml.example`.
- Dynamic `coverage.svg` badge generation in CI and Renovate/TruffleHog/Trivy security tooling.

### Changed

- Ensure TCP probe sockets are always closed in `finally`.
- Updated CI and dev dependencies (Python 3.15, `paho-mqtt` 2.2.0, `pytest` 9.2.0, `mypy` 2.4.1, `ruff` 0.17.6).

## [0.8.0] - 2026-10-24

### Added

- Prometheus `node_exporter` textfile collector reporting (`--prometheus`) and exposition output format (`--format prometheus`).

## [0.7.0] - 2026-10-11

### Added

- Conventional-commit `commit-msg` git hook validation.

## [0.6.0] - 2026-08-23

### Added

- Improved probe failure diagnostics and systemd service/timer unit templates.

## [0.5.0] - 2026-08-23

### Added

- Automatic draft GitHub release creation on version bump in CI.
- Strict type annotations across `src/test/` after relocating tests under `src/`.

### Fixed

- Validation, protocol handling, and concurrency edge cases from code review.

## [0.4.1] - 2026-08-16

### Fixed

- Patch release maintenance and packaging fixes.

## [0.4.0] - 2026-08-15

### Added

- Environment variable configuration overrides (`VLAN_PROBE_*`) and expanded protocol support.

## [0.3.0] - 2026-08-15

### Added

- MQTT reporting support and TOML configuration enhancements.

## [0.2.0] - 2026-08-15

### Added

- Initial packaged release of `vlan-probe`.

[Unreleased]: https://github.com/hellqvio86/vlan-probe/compare/v0.10.0...HEAD
[0.10.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/hellqvio86/vlan-probe/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/hellqvio86/vlan-probe/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/hellqvio86/vlan-probe/releases/tag/v0.2.0
