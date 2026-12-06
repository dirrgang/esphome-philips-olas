# ESPHome Philips Olas

[![Protocol unit tests](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/test.yml)
[![ESPHome firmware validation](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/esphome.yml/badge.svg?branch=main)](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/esphome.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Tested with ESPHome 2026.10.1](https://img.shields.io/badge/tested%20with%20ESPHome-2026.10.1-informational)](#hardware)

ESPHome external component for Philips Olas ceiling fans with an RF remote. One
ESP32 with a CC1101 433 MHz module controls one or more fans from Home Assistant
and follows the original remotes. Not an official Philips/Signify product.

Each fan gets a six-speed fan entity, light ON/OFF, a select for the three white
presets (warm, neutral, daylight), buttons for direction, sleep and 1 h / 3 h / 6 h
timers, and an event entity that reports `*_requested` (sent from Home Assistant)
and `*_received` (decoded from a remote). Passive RF learning finds the address of
your remote. Entity names are English by default; `language: de` gives German names.

## Hardware

| | Tested | Should work, untested |
|---|---|---|
| Board | ESP32-S2 Mini (LOLIN S2 Mini), ESP-IDF | other ESP32 boards with free SPI and two GPIOs |
| Radio | CC1101 433 MHz module, 3.3 V, with antenna | — |
| ESPHome | 2026.10.1 | newer releases, until an API change breaks the build |
| Fans | two Philips Olas units with their original remotes | other Olas units; learn each remote |

Wiring and safety notes: [docs/hardware.md](docs/hardware.md). Power the CC1101 from
**3.3 V only** and fit the antenna before transmitting. Transmission on 433 MHz is
subject to your local radio regulations.

## Install with the ESPHome Device Builder

1. Create or adopt your ESP32 in the ESPHome Device Builder of Home Assistant.
2. Add the three blocks marked `OLAS` from
   [esphome/examples/device-builder.yaml](esphome/examples/device-builder.yaml) to its
   configuration: the external component, the radio package and an `olas:` block with
   an empty `devices: []` list. Replace `<ref>` with a
   [release tag](https://github.com/dirrgang/esphome-philips-olas/releases).
3. If your wiring differs from [docs/hardware.md](docs/hardware.md), set the pin
   substitutions shown in the example.
4. Install. The gateway now only learns; it creates no fan entities yet.

```yaml
external_components:
  - source: github://dirrgang/esphome-philips-olas@<ref>
    components: [olas]

packages:
  olas:
    url: https://github.com/dirrgang/esphome-philips-olas
    ref: <ref>
    files:
      - esphome/packages/olas-cc1101.yaml      # CC1101 radio, pins as substitutions
      - esphome/packages/olas-recommended.yaml # optional behavior defaults

olas:
  receiver_id: rf_rx
  transmitter_id: olas_tx
  devices: []
```

To update, change both `<ref>` values to a newer tag and install again. The optional
package `esphome/packages/olas-rf-proxy.yaml` adds a generic RF proxy; use one
coordinated transmit owner
([transport limits](docs/architecture.md#shared-transmitter-limits-esphome-2026101)).

## Learn a remote

Press **Learn RF (60 s)** in Home Assistant, then speed 1, speed 2 and OFF on the
original remote of **one** fan. The device log (`olas.learn`) shows candidates with
an `id` and an `xor_candidate`. Use them when the same `id` and `xor_candidate`
appear across different commands and sequence values. Learning is passive, ends
automatically (or with **Stop RF learning**) and saves nothing.

Store the values in your `secrets.yaml` and add the fan:

```yaml
olas:
  receiver_id: rf_rx
  transmitter_id: olas_tx
  devices:
    - id: living_room
      name: Living Room Fan
      address: !secret olas_living_room_address
      check_xor: !secret olas_living_room_check_xor
```

Repeat for each further fan; all fans must be within the gateway's radio range,
otherwise use a [second gateway](docs/decisions/0001-esphome-owned-multi-device-olas.md).
The check value of two tested units matched the XOR of their three address bytes.
That is **not** a proven rule for every unit, so always learn it
([details](docs/protocol.md#check-byte-and-per-device-xor-constant)). Entity names
derive from the fan name; an entity block such as `light: {name: …}` overrides one.

Please report whether your fan works, without posting its address, in
[GitHub Issues](https://github.com/dirrgang/esphome-philips-olas/issues).

## Known limits

Olas fans send no feedback. Fan, light and preset states are what was last sent or
heard from a remote, **not measurements**; remote use out of the gateway's range, a
timer expiring or a power loss can leave them stale. Brightness and continuous
color-temperature controls are not implemented. Direction, sleep and timers have no
state, only events. Details: [architecture](docs/architecture.md#state-estimates-and-home-assistant-actions),
[protocol](docs/protocol.md) and open work in
[GitHub Issues](https://github.com/dirrgang/esphome-philips-olas/issues).

## Development

Use [mise](https://mise.jdx.dev/) to install the pinned toolchain:

```sh
mise install
mise run hooks   # install the pre-commit hook (prek)
mise run version
mise run test
```

The environment includes Python 3.13, uv 0.12.10, prek and ESPHome 2026.10.1.
`mise run lint` runs the same hooks as CI: a guard against committing secrets,
private profiles or firmware images, file checks and a [zizmor](https://docs.zizmor.sh/)
audit of the GitHub workflows.
Host tests need Bash/C++17 (Git Bash and pinned Zig on Windows).
[ESPHome firmware CI](.github/workflows/esphome.yml) checks a synthetic
configuration of the reference gateway, rejects a broken include and compiles for
ESP32-S2; it does **not** flash hardware or prove RF behavior.
`mise run test-component` also validates the Device Builder example against this
checkout, including another ESP32 with different pins (configuration only). See
[verification](docs/verification.md) for reproducible tests and evidence limits.

## Generic RF proxy diagnostic (experimental)

The separate receive-only CLI subscribes to the ESPHome native API without
changing firmware. Use verified private target parameters and an interactive
terminal:

```sh
mise run rf-diagnose -- <gateway-ip> --fan-id <id-hex> --check-xor <xor-hex>
```

Only after an authorized physical test, `--tx-light-on --post-rx` permits
a guarded LIGHT ON experiment requiring fresh remote LIGHT OFF and explicit
terminal `SEND`. Never transmit from CI or unattended agent runs.
See the [diagnostic procedure](docs/verification.md#generic-esphome-rf-proxy-diagnostic--23).

**Use one coordinated RF-proxy transmit owner.** Independent API clients
can displace each other's completion responses; a negative reply does not
prove no RF emission and must not be blindly retried. The proxy is not a
stock HA generic RF receiver. See
[transport limits](docs/architecture.md#shared-transmitter-limits-esphome-2026101).

## Private hardware workspace (development)

For working on this repository with real hardware, create one private profile per
gateway from the generic template. It builds the reference gateway
`esphome/olas-multi-gateway.yaml` (ESP32-S2 Mini + CC1101) from this checkout:

```sh
mise run init-local -- --profile site-a
mise run init-local -- --profile site-b
# Edit each profile's gateway.yaml, secrets.yaml and targets.toml.
mise run config-local -- --profile site-a
mise run compile-local -- --profile site-a
```

`init-local` preserves existing files. The entire **`esphome/local/`** directory
is gitignored: keep profiles, secrets, captures, logs, firmware and supplied
device exports there. Only generic templates belong in the public repository.
Each `esphome/local/<profile>/` contains its own:

- `gateway.yaml`: includes the shared gateway; supplies node/friendly names,
  the `olas:` block with its fans and optional hardware/network/debug overrides.
- `secrets.yaml`: Wi-Fi, API/AP credentials and each fan's address/check.
- `targets.toml`: named upload/log destinations (IP/host or serial port).
- `.esphome/`: separate build/cache output for this profile.

All profiles include the same `esphome/olas-multi-gateway.yaml` and the
`components/olas` external component; neither holds location-specific data or
`!secret` lookups. Secrets are resolved explicitly in the private profile. Do not
create `esphome/secrets.yaml`. Existing files there should be moved into the
appropriate private profile. A new profile has an empty `devices: []` list: it
only learns and creates no fan entities.

Before updating an existing device, compare the profile with its actual live
configuration and preserve its Wi-Fi, API and encrypted OTA access. Compilation
does not install firmware. Configure destinations in that profile's `targets.toml`:

```toml
[targets.ota]
device = "192.0.2.10" # Actual IP/host, or "OTA" to resolve the profile's node name.

[targets.usb]
device = "COM7" # Or /dev/ttyACM0; use the currently enumerated serial port.
```

Build and install the selected profile over the chosen transport:

```sh
mise run install-local -- --profile site-a --target ota
mise run install-local -- --profile site-b --target usb
mise run logs-local -- --profile site-a --target ota
```

Network installation uses ESPHome OTA with that profile's encryption credentials;
logs use the encrypted native API. USB installation uses ESPHome's serial uploader;
some boards require entering the bootloader manually. `install-local` only uploads
after a successful build. `upload-local` is available for an already compiled
profile; `config-local` and `compile-local` never upload.

CLI selections override defaults in the ignored `mise.local.toml`:

```toml
[env]
OLAS_PROFILE = "site-a"
OLAS_TARGET = "ota"
```

Without a selection the default profile is `default`, target `ota`.
Machine-specific tool-cache overrides also belong in `mise.local.toml`.
`mise run config` and `mise run compile` validate/build `esphome/validation.yaml`,
a synthetic two-fan fixture using the same shared gateway. **Never install that
fixture.** `mise run test-profiles` verifies credential isolation and target
selection without hardware. The fallback AP has no web configuration interface.

A Device Builder configuration can use the reference gateway from GitHub instead
of a checkout: include `github://dirrgang/esphome-philips-olas/esphome/olas-multi-gateway.yaml@<ref>`
as a package and set `olas_components_source: github://dirrgang/esphome-philips-olas@<ref>`.

## Documentation

- [Protocol](docs/protocol.md): RF frame, opcode and physical-device knowledge.
- [Architecture](docs/architecture.md): components, HA state/events and shared
  CC1101/RF-proxy constraints.
- [Verification](docs/verification.md): reproducible tests and evidence rules.
- [Decisions](docs/decisions/0001-esphome-owned-multi-device-olas.md): accepted
  multi-device architecture.
- [Hardware](docs/hardware.md), [upstream attribution](docs/upstream.md) and
  [agent/contribution rules](AGENTS.md).
- [Contributing](CONTRIBUTING.md) and [security policy](SECURITY.md). From the first
  release on, `CHANGELOG.md` lists the changes of each version.
- [GitHub Issues](https://github.com/dirrgang/esphome-philips-olas/issues):
  remaining work and dated evidence.

## License and attribution

The repository uses the [MIT license](LICENSE). It builds on publicly
documented protocol research from
[kercle/philips-olas-remote](https://github.com/kercle/philips-olas-remote)
without depending on that firmware. See [upstream attribution and licensing](docs/upstream.md).
