# Development

Setup, tooling and the private hardware workspace for working on this repository.
Contribution steps and PR titles are in [CONTRIBUTING](../CONTRIBUTING.md); test
procedures and evidence rules in [verification](verification.md).

## Toolchain

Use [mise](https://mise.jdx.dev/) to install the pinned toolchain:

```sh
mise install
mise run hooks   # install the pre-commit hook (prek)
mise run version
mise run test
```

The environment includes Python 3.13, uv 0.12.10, prek and ESPHome 2026.10.1. Host
tests need Bash/C++17 (Git Bash and pinned Zig on Windows).

| Command | Checks | Hardware |
|---|---|---|
| `mise run lint` | secret/private-file guard, file checks, [zizmor](https://docs.zizmor.sh/) on workflows | no |
| `mise run test` | C++17 codec and core tests, RF diagnostic tests | no |
| `mise run test-component` | component schema; Device Builder example against this checkout, also on another ESP32 with other pins (config only) | no |
| `mise run test-profiles` | private profile isolation and target selection | no |
| `mise run config` / `compile` | reference gateway with two synthetic fans (`esphome/validation.yaml`) | no, never install it |
| `mise run smoke-config` | ESPHome rejects a broken include | no |

[CI](../.github/workflows) runs the same commands. It does **not** flash hardware or prove
RF behavior.

## Private hardware workspace

For work with real hardware, create one private profile per gateway. A profile builds
the reference gateway `esphome/olas-multi-gateway.yaml` (ESP32-S2 Mini + CC1101) from
this checkout:

```sh
mise run init-local -- --profile site-a
# Edit the profile's gateway.yaml, secrets.yaml and targets.toml.
mise run config-local -- --profile site-a
mise run compile-local -- --profile site-a
```

`init-local` preserves existing files. The entire **`esphome/local/`** directory is
gitignored: keep profiles, secrets, captures, logs, firmware and device exports there.
Each `esphome/local/<profile>/` contains its own:

- `gateway.yaml`: includes the reference gateway; supplies node/friendly names, the
  `olas:` block with its fans and optional overrides.
- `secrets.yaml`: Wi-Fi, API/AP credentials and each fan's address/check.
- `targets.toml`: named upload/log destinations (IP/host or serial port).
- `.esphome/`: separate build/cache output for this profile.

No shared file holds location-specific data or `!secret` lookups. Do not create
`esphome/secrets.yaml`. A new profile has an empty `devices: []` list: it only learns.

Before updating an installed device, compare the profile with its live configuration and
preserve its Wi-Fi, API and encrypted OTA access. Configure destinations in the profile's
`targets.toml`:

```toml
[targets.ota]
device = "192.0.2.10" # Actual IP/host, or "OTA" to resolve the profile's node name.

[targets.usb]
device = "COM7" # Or /dev/ttyACM0; use the currently enumerated serial port.
```

```sh
mise run install-local -- --profile site-a --target ota
mise run logs-local -- --profile site-a --target ota
```

`install-local` builds first and uploads only after a successful build; `upload-local`
uploads an already compiled profile; `config-local` and `compile-local` never upload.
OTA uses the profile's encryption credentials, logs the encrypted native API; some boards
need the bootloader entered manually for USB. Defaults for `--profile`/`--target` can be
set in the ignored `mise.local.toml`:

```toml
[env]
OLAS_PROFILE = "site-a"
OLAS_TARGET = "ota"
```

Without a selection the profile is `default` and the target `ota`. The fallback AP has
no web configuration interface.

### Reference gateway without a checkout

A Device Builder configuration can use the reference gateway from GitHub: include
`github://dirrgang/esphome-philips-olas/esphome/olas-multi-gateway.yaml@<ref>` as a package
and set `olas_components_source: github://dirrgang/esphome-philips-olas@<ref>`.

## RF proxy diagnostic (experimental)

A separate receive-only CLI subscribes to the ESPHome native API without changing
firmware. Use verified private target parameters and an interactive terminal:

```sh
mise run rf-diagnose -- <gateway-ip> --fan-id <id-hex> --check-xor <xor-hex>
```

Only after an authorized physical test, `--tx-light-on --post-rx` permits a guarded LIGHT
ON experiment requiring a fresh remote LIGHT OFF and an explicit terminal `SEND`. Never
transmit from CI or unattended agent runs. See the
[diagnostic procedure](verification.md#generic-esphome-rf-proxy-diagnostic--23).
