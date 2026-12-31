# Zwave integration for Unfolded Circle Remotes Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## v1.2.2

### Added

- Updated Setup Flow

## v1.2.1

### Added
- Read-only temperature, humidity, battery, electrical power/energy, and supported
  door/window and motion sensors with distinct Z-Wave value identities.
- Opt-in numeric Configuration parameters with exact writes, live metadata checks,
  and validation of bounds and steps; brightness and cover position are excluded.
- Tests for discovery, event routing, sensor availability, numeric validation,
  command failures, and endpoint/property-key separation.

### Changes
- Use the shared integration build workflow v1.0.1, Python 3.14, and uv dependencies.
- Configure Ruff, pytest, and ty in pyproject.toml.
- Install Docker dependencies at build time and start with `/opt/venv/bin/python`.
  Existing deployments should remove persisted command overrides or use this
  interpreter, preserving the `/config` volume when recreating containers.

## v1.1.2 - 2026-03-09

### Changes
Under the hood changes that simplify future development

---

## v0.1.0 - 2025-09-01
### Added
- First version.
