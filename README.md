# ESPHome Philips Olas

[![Release](https://img.shields.io/github/v/release/dirrgang/esphome-philips-olas?include_prereleases&sort=semver)](https://github.com/dirrgang/esphome-philips-olas/releases)
[![Tests](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/test.yml)
[![ESPHome build](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/esphome.yml/badge.svg?branch=main)](https://github.com/dirrgang/esphome-philips-olas/actions/workflows/esphome.yml)
[![ESPHome](https://img.shields.io/badge/ESPHome-%E2%89%A5%202026.10.1-000000?logo=esphome)](docs/configuration.md#building-blocks)
[![License](https://img.shields.io/github/license/dirrgang/esphome-philips-olas)](LICENSE)

Control Philips Olas ceiling fans from Home Assistant with an ESP32 and a CC1101
433 MHz radio. An ESPHome external component: one gateway controls several fans and
follows their original remotes. Not an official Philips/Signify product.

**Alternative:** with Home Assistant 2026.12 or newer, the
[ha-philips-olas](https://github.com/dirrgang/ha-philips-olas) integration runs the
protocol in Home Assistant instead and needs only this gateway's
[RF proxy](docs/configuration.md#rf-proxy), no `olas:` component. Control each fan from
only one of the two.

## Features

- Six fan speeds and off, light on/off and three white presets per fan
- Buttons for direction, sleep mode and 1 h / 3 h / 6 h timers, with events
- Home Assistant follows presses on the original remotes
- Passive learning of each remote's address; English or German entity names

Olas fans send no feedback: states in Home Assistant are what was last sent or heard,
not measurements. See [known limits](#known-limits).

## Requirements

- ESP32 with ESPHome 2026.10.1 or newer (tested: ESP32-S2 Mini)
- CC1101 433 MHz module at **3.3 V** with antenna ([wiring](docs/hardware.md))
- Philips Olas fan with its original RF remote

Transmitting on 433 MHz is subject to your local radio regulations.

## Quick start

In the ESPHome Device Builder of Home Assistant, add these blocks to your device's
configuration and replace `<ref>` with the latest
[release tag](https://github.com/dirrgang/esphome-philips-olas/releases):

```yaml
external_components:
  - source: github://dirrgang/esphome-philips-olas@<ref>
    components: [olas]

packages:
  olas:
    url: https://github.com/dirrgang/esphome-philips-olas
    ref: <ref>
    files:
      - esphome/packages/olas-cc1101.yaml
      - esphome/packages/olas-recommended.yaml

olas:
  receiver_id: rf_rx
  transmitter_id: olas_tx
  devices: []
```

Install, press **Learn RF (60 s)** and press speed 1, speed 2 and OFF on one remote.
The device log shows its `id` and `xor_candidate`; add the fan:

```yaml
  devices:
    - id: living_room
      name: Living Room Fan
      address: !secret olas_living_room_address
      check_xor: !secret olas_living_room_check_xor
```

Different pins, German names, more fans, the RF proxy and updating:
[configuration](docs/configuration.md). A complete example:
[esphome/examples/device-builder.yaml](esphome/examples/device-builder.yaml).

## Known limits

- No feedback from the fan: a remote press out of range, a timer expiring or a power
  loss can leave Home Assistant's state stale.
- Brightness and continuous color temperature are not implemented.
- Tested physically with one board type and two fans; other hardware only builds.
- The check value has to be learned for each remote; no universal rule is proven.

Details: [state model](docs/architecture.md#state-estimates-and-home-assistant-actions)
and [protocol](docs/protocol.md). Open work is tracked in
[issues](https://github.com/dirrgang/esphome-philips-olas/issues).

## Documentation

| Topic | Document |
|---|---|
| Options, entities, learning, updating | [Configuration](docs/configuration.md) |
| Wiring and safety | [Hardware](docs/hardware.md) |
| RF frames and device behavior | [Protocol](docs/protocol.md) |
| Design, state model, radio limits | [Architecture](docs/architecture.md) and [decisions](docs/decisions/0001-esphome-owned-multi-device-olas.md) |
| Toolchain, private hardware profiles | [Development](docs/development.md) |
| Test procedures and evidence | [Verification](docs/verification.md) |

## Contributing

Reports from other fan owners help most: use the **Fan or hardware report** issue form,
without your fan's address. See [CONTRIBUTING](CONTRIBUTING.md) and the
[security policy](SECURITY.md).

## License

[MIT](LICENSE). Builds on public protocol research from
[kercle/philips-olas-remote](https://github.com/kercle/philips-olas-remote) without
depending on that firmware ([attribution](docs/upstream.md)).
