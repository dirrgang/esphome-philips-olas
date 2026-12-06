# Architecture

## Present architecture

```
Original Olas remote  ──433 MHz──▶ CC1101 ──RMT/SPI──▶ ESP32-S2 ──API──▶ Home Assistant
Home Assistant         ──API──────▶ ESP32-S2 ──RMT/SPI──▶ CC1101 ──433 MHz──▶ Fan
```

One gateway serves one or more logical Olas devices on one CC1101
([ADR 0001](decisions/0001-esphome-owned-multi-device-olas.md)). The external
component `components/olas/` implements it. It needs one `remote_receiver` and one
`remote_transmitter` and is otherwise independent of board and radio. The YAML is
split into layers that a configuration combines:

| File | Content | Use |
|---|---|---|
| `esphome/packages/olas-cc1101.yaml` | SPI, CC1101, receiver and transmitter with the ids `rf_rx`/`olas_tx`, TX/RX mode switching; pins as substitutions | any board with a CC1101 |
| `esphome/packages/olas-recommended.yaml` | `api.reboot_timeout: 0s`, 10 s flash write interval | optional |
| `esphome/packages/olas-rf-proxy.yaml` | generic RF proxy entities | optional |
| `esphome/olas-multi-gateway.yaml` | reference gateway: ESP32-S2 Mini, Wi-Fi/API/OTA, the three packages | owner's hardware, CI build |
| `esphome/examples/device-builder.yaml` | Device Builder configuration using the packages from GitHub | other installations |

The radio package keeps the receiver's `idle`/`filter` values because they decide
how frames are batched (see [receive batching](#receive-batching-and-duplicate-suppression)).
The component itself requires ESPHome 2026.10.1 or newer.

- `olas_protocol.h` is the pure codec: framing, ID, check and sequence.
  `olas_core.h` holds the framework-free per-device logic (sequence, duplicate
  filter, guards, estimates) and the address routing. Both are host-tested.
- One non-consuming `remote_receiver` listener scans every raw batch, decodes each
  valid frame and routes it by address. Frames for unknown addresses and wrong
  checks are ignored; the RF proxy and other listeners still receive the batch.
- Each device has its own address, explicit check XOR, 2-bit sequence, duplicate
  filter, guards, estimates and entities: fan, binary light, white-preset select,
  action event and direction/sleep/timer buttons.
- Fan `control()`, the light's remote-values listener, the select and the buttons
  call the device's send path. The portable `send_command` template uses the
  shared transmitter's TransmitCall API, encodes 41 bits, submits four identical
  copies and decrements that device's sequence once.
- A received press is published under the device's publication guard. A send from
  a callback during that publication is refused, so received state never echoes as
  RF. A received fan update never reaches `control()`.
- Sends stay blocked until the gateway component has finished setup (setup
  priority `LATE`). Restored fan, light and preset values send nothing.
- Accepted remote frames update command-derived HA estimates without RF echo.
  Direction, sleep and timer actions use the same sequence and receive guards;
  see the [state model](#state-estimates-and-home-assistant-actions).
- Passive learning scans the same batches during an opt-in 60-second window, for
  any address and with an empty device list. Candidates are never automatic
  pairings or TX triggers.
- Per-installation overlays and artifacts live under ignored `esphome/local/`;
  public code and synthetic host fixtures are independent of those files.
- Each profile resolves its own secrets, passes substitutions to the shared
  packages and defines its devices in the `olas:` block. No package performs a
  `!secret` lookup.
  Profile-local target files select IP/OTA or serial deployment independently
  of the firmware configuration. Builds are isolated inside each profile.

## Why code is separated this way

- The codec and core headers are **pure, transport-independent C++17**: host
  unit-testable without ESPHome.
- The component and gateway YAML stay thin glue to the existing CC1101,
  remote_base and native entity components.
- We deliberately avoid copying upstream's ESP8266 driver or web UI because
  ESPHome already manages Wi-Fi, OTA, API, CC1101 and GPIOs.

Architecture proposals and implementation sequencing are tracked in
[GitHub Issues](https://github.com/dirrgang/esphome-philips-olas/issues).
Accepted decisions are in [`docs/decisions/`](decisions/0001-esphome-owned-multi-device-olas.md).
This document describes the implementation in this checkout.

## State estimates and Home Assistant actions

**No observed Olas RF acknowledgement or independent physical-state telemetry
exists.** HA power, speed and light values are estimates based on commands
sent or decoded, not measurements. A local TX request, API completion, RF
reception and independent physical effect are different evidence levels. See
[protocol](protocol.md) for device commands and
[verification](verification.md) for reproducible tests.

- **Fan power/speed:** deliberate HA OFF retains the last nonzero speed.
  After a restart the last estimate is restored optimistically (see below),
  so it is stale if the remote acted while the gateway was offline.
  Startup/restore RF requests are guarded in software, but an independent
  boot-time RF measurement has not been supplied. Remaining restart and
  recovery checks are in [#14](https://github.com/dirrgang/esphome-philips-olas/issues/14).
- **Light:** binary power and the white preset are restored like the fan
  (see below). A preset does not automatically set power. Missing
  RF frames or reconnects may invalidate both estimates. Absolute brightness
  and continuous Kelvin values are not exposed.
- **Direction:** `0x50` is a stateless toggle, not a measured forward/reverse
  trait; the direction may be unknown after missed frames.
- **Sleep:** `0x30` physically starts a stopped fan in the tested setup. A
  local accepted request or validated remote command publishes an estimated
  **fan ON** while retaining the prior speed (including zero after boot).
  The speed value is not a measurement of the dynamic sleep behavior.
  A scoped guard prevents a second fan-speed/OFF RF send on publication.
  The final merged behavior still needs an HA/hardware regression
  ([#12](https://github.com/dirrgang/esphome-philips-olas/issues/12)).
- **Timers:** 1 h, 3 h and 6 h remain stateless actions; no active timer,
  remaining time, cancel/replacement rule or expiry feedback is established.
  Physical expiry may leave the prior power estimate stale.

Each device's action event entity (default name `<fan> Aktion`) provides ten exact
event types: `direction_requested`, `direction_received`,
`sleep_requested`, `sleep_received`, `timer_1h_requested`,
`timer_1h_received`, `timer_3h_requested`, `timer_3h_received`,
`timer_6h_requested` and `timer_6h_received`. A `requested` event records a local
accepted sender request; `received` records validated, deduplicated RF.
Neither confirms delivery, a mode state or physical effect. Events are
guarded against echo, blocked sends emit no requested event, and events
missed during HA disconnection are not replayed. Buttons carry no persistent
action state. Actual HA event rendering on the multi-device component remains unverified
([#11](https://github.com/dirrgang/esphome-philips-olas/issues/11)–[#13](https://github.com/dirrgang/esphome-philips-olas/issues/13)).

The gateway addressed two physical fans from one radio in owner-observed use; its
scope and the functions not yet exercised are recorded in
[#20](https://github.com/dirrgang/esphome-philips-olas/issues/20). Host-only
A → B → A sequence-isolation tests are not physical multi-device support.
A fan with no saved speed assumes speed 1, so
a first turn-on does not use ESPHome's default of full speed; after sleep from a cold
boot, Home Assistant therefore shows this assumed speed. The gateway sets
`reboot_timeout: 0s`, so it keeps following the remotes without an API client, but it
no longer recovers by itself if the API hangs. Fan, light and white preset restore
their last commanded or overheard values at boot, without any RF. This is a deliberate
optimistic assumption, not a measurement: remote use while the gateway is off, a timer
expiring or a power loss within the 10 s flash write interval leaves the restored value
stale until the next command or received press. The next RF sequence is saved per fan
on the same terms, because a restarted counter may repeat the fan's last sequence; see
[#14](https://github.com/dirrgang/esphome-philips-olas/issues/14).

Entity names derive from each device's name. The component's `language` option
selects English (default) or German suffixes, learning-button names and
white-preset labels. Set `language: de` on an installation created with German names. The preset is stored by index, so a label change keeps the restored preset;
a changed entity name, however, gives Home Assistant a new entity.

## Light representation and transport limits

ESPHome **2026.10.1** offers a `binary` light with `ON_OFF` traits and an
inert `template` binary output. A native select represents the three
discrete white presets. Without feedback, continuous Kelvin/absolute brightness
traits would misrepresent the device. `ALWAYS_OFF` is only the light's startup
UI assumption; the preset starts unknown. See [state model](#state-estimates-and-home-assistant-actions).

Pinned component sources:
[binary light](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/binary/light/binary_light_output.h),
[LightState](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/light/light_state.cpp)
and [template fan](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/template/fan/template_fan.cpp).
The native Olas path and generic RF proxy use the **same** CC1101 sender;
its transport and reply-ownership limitations are documented in the next
section. Generic proxy sends bypass the Olas sequence estimator; observe a
fresh remote frame before resuming native control.

## Shared-transmitter limits (ESPHome 2026.10.1)

The native API dispatches RF requests synchronously through
[`APIConnection::on_infrared_rf_transmit_raw_timings_request`](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/api/api_connection.cpp)
to `RadioFrequencyCall::perform()`, `RfProxy::control()` and
[`IrRfEntity::transmit_raw_()`](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/ir_rf_base/ir_rf_base.cpp).
That path and `olas::send_command()` both use the same `olas_tx` TransmitCall.
On ESP32/IDF >=5.5.1, `RemoteTransmitterBase::send_()` flushes the previous
completion before assigning the new transport sequence and entering
`send_internal()`. The RMT implementation waits for all previous symbols before
clearing/reusing its encoded buffer. Its driver queue depth is one. This
serializes consecutive normal main-loop submissions, including submissions from
different API connections; it provides neither an application FIFO nor a mutex
for arbitrary tasks/ISRs. Separate connections are serviced independently:
host submission timestamps do not establish a global RF send order. Encoding
uses shared mutable storage: never retain a
TransmitCall across asynchronous work or send reentrantly from a TX/completion
hook. A custom Olas-only queue would not arbitrate the generic proxy path.

Failure and completion meanings differ:

- [`fire_complete_(sent)`](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/remote_transmitter/remote_transmitter.h)
  notifies the proxy API before invoking the YAML `on_complete` hook. The hook
  runs on failure too and receives no success argument. It requests CC1101 RX;
  it proves neither successful transmission nor successful RX entry.
- The RMT backend reports `sent=false` for a failed component, failed carrier
  configuration, empty encoded data, failed `rmt_transmit`, or failed wait.
  A wait uses an unbounded driver timeout (`-1`); a hung driver can stall the
  main loop, so the proxy reply deadline is not a radio recovery watchdog.
- [`CC1101Component::begin_tx()` and `begin_rx()`](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/cc1101/cc1101.cpp)
  attempt IDLE followed by calibrated TX/RX. They return `void` and log a failed
  transition. RMT can therefore report success even if the radio never entered
  TX, and the completion hook can leave RX unrecovered after a radio failure.
  A fresh independently received remote command is needed to demonstrate RX.
- The proxy has one pending API reply slot per entity. A request from another
  connection can displace the previous request's reply with failure even though
  its waveform is already being transmitted or its completion is still pending.
  This can happen when each connection individually waits for its own replies:
  aioesphomeapi's transmit pacing is per connection, not shared across clients.
  Client disconnect clears the reply slot; it
  does not cancel an in-flight RMT transmission. Pace each proxy client by its
  completion and coordinate ownership across all clients. Do not interpret a
  negative reply as proof of no RF emission or automatically retry it.

The proxy advertises fixed 434 MHz/OOK. In
[`RfProxy::control()`](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/ir_rf_proxy/ir_rf_proxy.cpp)
the requested RF frequency/modulation do not configure the CC1101, and the
[`RadioFrequencyCall`](https://github.com/esphome/esphome/blob/2026.10.1/esphome/components/radio_frequency/radio_frequency.h)
does not enforce its advertised traits before calling `control()`. With this
gateway's hooks an out-of-band request can therefore radiate at **434 MHz**;
it cannot be used to prove retuning. Restrict clients to the advertised fixed
frequency/OOK. Do not add retuning to `on_control`: that callback runs before
the transmitter flushes the previous send and could retune an active waveform.

Recommendation: retain upstream waveform serialization for bounded normal-loop
tests, with a single coordinated owner for proxy submissions. Overlapping
independent clients to the same proxy entity are blocked by unreliable completion
ownership; execution evidence is in
[#24](https://github.com/dirrgang/esphome-philips-olas/issues/24).
An elapsed delay alone is not a completion guarantee. [ADR 0001](decisions/0001-esphome-owned-multi-device-olas.md#decision)
therefore allows one coordinated proxy client per gateway; concurrent independent
clients are unsupported and an ADR revisit trigger. A fix would have to either preserve the previous reply until its own
completion and serialize new admission, or refuse the new request before it
transmits while retaining the previous reply. Merely queuing native Olas sends
cannot fix the proxy's reply ownership. There is no guarantee of radio recovery
on every hardware/driver failure.

## Receive batching and duplicate suppression

The gateway uses ESPHome 2026.10.1 `remote_receiver` on the ESP32-S2 RMT with
the defaults `idle: 10ms`, `filter: 50us`, `rmt_symbols: 192` and
`receive_symbols: 192`. One RMT symbol is one mark/space pair, so one Olas
frame is 42 symbols (sync plus 41 bits) and 84 timings.

- **A batch ends only after 10 ms without an edge.** Olas copies follow each
  other back to back (the longest gap is the 7.4 ms sync mark), so all copies of
  one press arrive as one batch.
- **The S2 truncates a batch at 192 symbols.** It has no RX ping-pong mode and no
  RMT DMA, so `rmt_symbols` is the hardware limit for one batch: 4 complete frames
  plus 24 symbols of a fifth. Everything after that is discarded until the next
  10 ms idle period (ESP-IDF 5.5 `rmt_rx.c`, "hw buffer too small"). The RX
  channel already uses 3 of the S2's 4 memory blocks; the transmitter's default
  64 symbols use the fourth, so a larger RX limit is not available without DMA.
  A truncated batch has exactly 385 timings, which matches the remote captures
  with 385 timings and four valid copies recorded in
  [#24](https://github.com/dirrgang/esphome-philips-olas/issues/24).
- **The receiver ends a batch with an idle marker.** In an untruncated batch the
  last frame's final space is the idle period itself, and `decode_rmt_()` ends
  the data with that frame's last mark followed by `-10000`. The decoder accepts
  any space of at least 600 µs after the final bit, which is always zero, so the
  last copy and a lone copy decode as well.
- **Memory:** the receive ring holds 4 slots of 192 symbols (about 3.1 KB), and
  the decoded timings of one batch take at most 385 × 4 bytes.

The multi-device component (`components/olas/`) decodes every valid frame at any
offset in a batch, routes it by address and rejects noise, wrong checks,
unknown IDs and partial tails. It suppresses an **exact** repeated frame for
roughly 400 ms per device. That is a heuristic for multiple copies of one physical press,
not a reliable boundary for rapid presses or held buttons.

Consequences that host tests cannot settle:

- A held button produces one continuous burst. The gateway sees its first 4
  frames and nothing more until the remote stops for 10 ms, so held-key activity
  cannot be inferred from received frames
  ([#9](https://github.com/dirrgang/esphome-philips-olas/issues/9)).
- If a second press follows the first press's burst with less than 10 ms of
  silence and the first burst already filled 192 symbols, the second press is
  discarded. Whether the original remote ever leaves such short gaps is not
  measured; this is a candidate for the gateway missing the second of two
  rapid presses in [#7](https://github.com/dirrgang/esphome-philips-olas/issues/7),
  not an explanation of the fan's own behavior there.

When two keys are pressed rapidly on the original remote, the fan itself carries
out only the first
([protocol](protocol.md#device-behavior-and-open-protocol-questions)). Only the
remote and the fan take part, so gateway deduplication cannot cause it. Whether
the gateway decodes both presses in that case is open: in the failing test the
remote was at its usual place and the gateway received neither press. Two
different keys about 1 s apart were both received in another test, whose
physical effect was not recorded. Controller-side receive improvements are tracked in
[#6](https://github.com/dirrgang/esphome-philips-olas/issues/6)
and [#7](https://github.com/dirrgang/esphome-philips-olas/issues/7).
A two-bit sequence counter is not authentication or delivery feedback.
