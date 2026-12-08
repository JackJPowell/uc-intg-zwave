[![Discord](https://badgen.net/discord/online-members/zGVYf58)](https://discord.gg/zGVYf58)
![GitHub Release](https://img.shields.io/github/v/release/jackjpowell/uc-intg-zwave)
![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/jackjpowell/uc-intg-zwave/total)
<a href="#"><img src="https://img.shields.io/maintenance/yes/2026.svg"></a>
[![Buy Me A Coffee](https://img.shields.io/badge/Buy_Me_A_Coffee&nbsp;☕-FFDD00?logo=buy-me-a-coffee&logoColor=white&labelColor=grey)](https://buymeacoffee.com/jackpowell)


# Z-Wave Integration for Unfolded Circle Remotes

Control your Z-Wave devices directly from your Unfolded Circle Remote via **Z-Wave JS Server**. This integration features dynamic entity registration, automatic reconnection, and comprehensive device support. Powered by [uc-integration-api](https://github.com/aitatoi/integration-python-library).

---

## Table of Contents
- [Supported Devices](#supported-devices)
- [Installation](#installation)
  - [Unfolded Circle Remote](#unfolded-circle-remote)
  - [Docker](#docker)
  - [Docker Compose](#docker-compose)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)
- [Support](#support)

---

## Supported Devices

### Lights & Switches 💡
- ✅ On/Off control
- ✅ Brightness/dimming (0-100%)
- ✅ Real-time state updates
- ✅ Multi-level switches

### Covers 🪟
- ✅ Open/Close/Stop commands
- ✅ Position control (0-100%)
- ✅ State tracking (opening/closing/stopped)
- ✅ Supports: blinds, shades, garage doors, etc.

### Sensors
- Temperature (°C/°F), humidity, battery percentage, electrical power, and energy
- Door/window and motion reports from supported Binary Sensor and stateful Notification values
- Independent measurements for each node, endpoint, command class, property, and property key

Sensors are read-only and are discovered alongside existing lights and covers.
The integration preserves reported units; temperature uses the Remote's automatic
unit conversion. Unknown or invalid measurements show an unknown state, dead nodes
show unavailable, and sleeping battery devices retain their last report. Stateless
notifications and unrelated alarm types are not interpreted as door or motion reports.

### Optional numeric settings

Writable numbers are disabled by default. In integration setup, the optional
**numeric Configuration parameters** field accepts a JSON array of exact values to
expose. For example:

```json
[
  {"node_id": 7, "endpoint": 0, "command_class": 112, "property": 12}
]
```

This example selects parameter 12 on node 7; **parameter meanings differ by device**.
Use the node's Z-Wave JS value metadata and manufacturer documentation to identify a
useful timeout or sensitivity parameter. `property` is its raw parameter number,
not its label. For partial/bitmask parameters, include the exact raw `property_key`.
Endpoint defaults to 0 and command class defaults to Configuration (112).
Configure this through setup or reconfiguration; existing controller configurations
remain compatible and expose no numbers until selected.

Only readable, writable numeric Configuration values with finite bounds and a
continuous valid step are exposed. Integer parameters use step 1 unless metadata
supplies a step or a single allowed range. Enumerations, secret values, parameters
requiring re-inclusion, disjoint ranges, and values without usable metadata are
excluded, even if selected. Brightness and cover position remain on their existing
entities and are never exposed as numbers.

Numbers support set, increment, and decrement. Commands validate current bounds,
step, availability, and writability before sending to the exact selected value.
The displayed value changes only after a Z-Wave report; sleeping devices may apply
changes when they wake. If range or step metadata changes, reconnect/restart to
refresh the entity definition. Firmware must support the Remote's number entity.
Newly discovered supported values are added while connected; reconnect also
refreshes discovery.

---

## Installation

### Unfolded Circle Remote

1. **Download** the latest `.tar.gz` release from the [Releases](https://github.com/JackJPowell/uc-intg-zwave/releases) page.
2. **Upload** the file via the Integrations tab in your remote’s web configurator (requires firmware >= 2.0.0).

### Docker

```sh
docker run -d \
  --name=uc-intg-zwave \
  --network host \
  -v $(pwd)/<local_directory>:/config \
  --restart unless-stopped \
  ghcr.io/jackjpowell/uc-intg-zwave:latest
```

### Docker Compose

```yaml
services:
  uc-intg-zwave:
    image: ghcr.io/jackjpowell/uc-intg-zwave:latest
    container_name: uc-intg-zwave
    network_mode: host
    volumes:
      - ./<local_directory>:/config
    environment:
      - UC_INTEGRATION_HTTP_PORT=9090   # Optional: set custom HTTP port
    restart: unless-stopped
```

Existing deployments with a persisted custom command should remove that override
or use `/opt/venv/bin/python -u intg-zwave/driver.py`. Preserve the `/config`
volume when recreating the container. The explicit interpreter also works when
an older deployment retains a PATH without the virtual environment.

---

## Development and releases

Install Python 3.14 and uv, then run:

```sh
uv sync
uv run python intg-zwave/driver.py
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest
```

All dependency declarations and Python tool settings live in `pyproject.toml`;
commit `uv.lock` alongside dependency changes. See
[code guidelines](docs/code_guidelines.md) for tool commands.
The existing `dev/docker-compose.yml` builds the production Dockerfile and mounts
source at `/app`; dependencies stay in `/opt/venv`. Rebuild after dependency
changes. Restart the integration after source changes.

Run `bash setup.sh` once per clone to enable the local pre-push version check
(requires Python 3.11+ and jq). Before releasing, set the same version in
`driver.json` and `pyproject.toml`, update the matching `CHANGELOG.md` entry,
and commit the lockfile. Push the corresponding `vVERSION` tag to build and
publish with `uc-intg-build@v1.0.1`. A manual Actions run builds without publishing
by default; to publish, select the tagged commit and supply its existing tag in
`release-tag`. The shared workflow validates versions, packages the ARM64 archive,
creates its checksum, and handles release notes and the existing GHCR image.
Archive filenames now use `uc-intg-zwave-VERSION-aarch64.tar.gz`.

The shared workflow controls the native runner and GLIBC symbol checks (ceiling
2.38). Validate the resulting ARM64 driver on the target device before deploying.

---

## Troubleshooting

- **Hub not detected?**  
  Ensure your hub and remote are on the same network / vlan.

- **Need more help?**  
  Reach out on [Discord](https://discord.gg/zGVYf58) or open a [GitHub Issue](https://github.com/JackJPowell/uc-intg-zwave/issues).

---

## Contributing

Contributions are welcome! Please open an issue or pull request.  
See [CONTRIBUTING.md](CONTRIBUTING.md) if available.

---

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for details.

---

## Support

- **Discord:** [Join the community](https://discord.gg/zGVYf58)
- **Buy Me a Coffee:** [Support the project](https://buymeacoffee.com/jackpowell)
- **GitHub Issues:** [Report bugs or request features](https://github.com/JackJPowell/uc-intg-zwave/issues)

---
