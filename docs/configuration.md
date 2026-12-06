# Configuration

How to configure the `olas` component and its packages in an ESPHome configuration.
For the first installation see the [README quick start](../README.md#quick-start);
for wiring see [hardware](hardware.md). What the entities mean, and why their states are
estimates, is described in [architecture](architecture.md#state-estimates-and-home-assistant-actions).

## Building blocks

A configuration combines the component with packages from this repository. Pin `<ref>`
to a [release tag](https://github.com/dirrgang/esphome-philips-olas/releases) and use
the same tag everywhere.

| Part | Source | Required |
|---|---|---|
| Component `olas` | `external_components: - source: github://dirrgang/esphome-philips-olas@<ref>` | yes |
| `esphome/packages/olas-cc1101.yaml` | SPI, CC1101, receiver `rf_rx` and transmitter `olas_tx` | yes, for a CC1101 |
| `esphome/packages/olas-recommended.yaml` | `api.reboot_timeout: 0s`, 10 s flash write interval | recommended |
| `esphome/packages/olas-rf-proxy.yaml` | generic RF proxy entities for Home Assistant | optional |

[esphome/examples/device-builder.yaml](../esphome/examples/device-builder.yaml) is a
complete configuration with all parts. The component needs ESPHome 2026.10.1 or newer.

**Updating:** change every `<ref>` to the newer tag and install again. Read the
[changelog](https://github.com/dirrgang/esphome-philips-olas/releases) first: a breaking
change may rename entities or require configuration edits.

**Development channel:** use `main` as `<ref>` to build every merged change before it
is released. Add `refresh: 0s` to the external component source and to the package,
otherwise ESPHome reuses its copy for up to a day. Changes on `main` have passed CI but
may not have run on a fan yet, and a breaking change arrives without a configuration
edit; a release follows once they have run on a gateway without problems. To go back,
set `<ref>` to the last release tag and install again.

### Pins

The radio package defines its pins as substitutions. The defaults are the tested wiring
of [hardware](hardware.md); override only those that differ:

```yaml
substitutions:
  olas_spi_clk_pin: GPIO7
  olas_spi_mosi_pin: GPIO11
  olas_spi_miso_pin: GPIO9
  olas_cc1101_cs_pin: GPIO12
  olas_tx_pin: GPIO5   # CC1101 GDO0
  olas_rx_pin: GPIO3   # CC1101 GDO2
```

### RF proxy

The optional proxy exposes raw 434 MHz receive and transmit to Home Assistant, next to the
fan entities. Use **one coordinated transmit owner**: independent API clients can displace
each other's completion replies, and a negative reply does not prove that nothing was sent
([transport limits](architecture.md#shared-transmitter-limits-esphome-2026101)).

The [ha-philips-olas](https://github.com/dirrgang/ha-philips-olas) Home Assistant
integration (Home Assistant 2026.12 or newer) uses these proxy entities to control fans
without the `olas:` component; its README shows a stand-alone gateway configuration with
the same radio settings. Both can share one gateway: their sends go through the same
transmitter one after the other, with that Home Assistant instance as the single proxy
client. A fan must be configured in only one of them, because each keeps its own sequence
counter and state estimate.

## The `olas:` block

```yaml
olas:
  receiver_id: rf_rx
  transmitter_id: olas_tx
  language: en
  devices:
    - id: living_room
      name: Living Room Fan
      address: !secret olas_living_room_address
      check_xor: !secret olas_living_room_check_xor
```

| Option | Description |
|---|---|
| `receiver_id` | **Required.** The `remote_receiver`; `rf_rx` with the radio package. |
| `transmitter_id` | **Required.** The `remote_transmitter`; `olas_tx` with the radio package. |
| `language` | `en` (default) or `de`: default entity names and white-preset labels. Changing it on an installed gateway creates new Home Assistant entities. |
| `devices` | **Required.** List of fans; may be empty (learning only). |
| `learn_start`, `learn_stop` | Optional button blocks to rename or customize the learning buttons. |

Per device:

| Option | Description |
|---|---|
| `id` | **Required.** ESPHome id; must not be a component name such as `fan`. |
| `name` | **Required.** Fan name; all entity names of this fan derive from it. |
| `address` | **Required.** 24-bit address of the fan's remote, from learning. |
| `check_xor` | **Required.** 8-bit check constant, from learning. |
| `fan`, `light`, `white_preset`, `action_event`, `direction`, `sleep`, `timer_1h`, `timer_3h`, `timer_6h` | Optional entity blocks that override single entities, for example `light: {name: Ceiling Light}`. |

Each address may appear only once per gateway. Keep addresses and check values in
`secrets.yaml`; they are enough to control the fan.

## Entities per fan

| Entity | English default name | German (`language: de`) |
|---|---|---|
| Fan, six speeds | `<name>` | `<name>` |
| Light on/off | `<name> Light` | `<name> Licht` |
| White preset select | `<name> White preset` | `<name> Weißton` |
| Direction button | `<name> Toggle direction` | `<name> Drehrichtung wechseln` |
| Sleep button | `<name> Start sleep mode` | `<name> Schlafmodus auslösen` |
| Timer buttons | `<name> Timer 1 h` / `3 h` / `6 h` | same |
| Action event | `<name> Action` | `<name> Aktion` |

Once per gateway: **Learn RF (60 s)** and **Stop RF learning** (`RF lernen (60 s)`,
`RF Lernen stoppen`). The action event reports `direction_`, `sleep_`, `timer_1h_`,
`timer_3h_` and `timer_6h_` each with `requested` (sent from Home Assistant) or
`received` (decoded from a remote).

## Learning a remote

1. Install with `devices: []` or with the fans you already know.
2. Press **Learn RF (60 s)** and open the device log.
3. Press speed 1, speed 2 and OFF on the original remote of **one** fan.
4. The log (`olas.learn`) shows `RF candidate id=0x… function=0x… seq=… check=0x…
   xor_candidate=0x…`. Take `id` as `address` and `xor_candidate` as `check_xor` when
   both stay the same across the different commands and sequence values.
5. Add the device, install, and check that speeds and the light work from Home Assistant
   and that the remote updates Home Assistant.

Learning is passive, ends after 60 s (or with **Stop RF learning**) and saves nothing.
Noise or other devices can match the frame structure, so trust only a candidate that
repeats. The check value of the two tested units matched the XOR of their three address
bytes; that is **not** a proven rule for every unit, so always learn it
([details](protocol.md#check-byte-and-per-device-xor-constant)).

## Several fans

One gateway controls any number of fans within its radio range; add one device per fan.
If a fan is out of range, use a second gateway with its own configuration
([ADR 0001](decisions/0001-esphome-owned-multi-device-olas.md)). Two fans on one gateway
are physically tested; more are not.
