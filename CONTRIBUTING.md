# Contributing

Thank you for helping improve ESPHome Philips Olas. Reports from other fan owners are
especially welcome: use the **Fan or hardware report** issue form and never post your fan's
address or check value.

1. Install [mise](https://mise.jdx.dev/), run `mise install` and `mise run hooks`.
2. Make focused changes. Keep the protocol codec portable and host-testable.
3. Run the checks that match your change (details in [AGENTS.md](AGENTS.md#checks)):
   `mise run lint` always; `mise run test` and `mise run test-component` for component code;
   `mise run config` and `mise run compile` for YAML. None of them flashes hardware.
4. Give the pull request a [Conventional Commits](https://www.conventionalcommits.org/) title:
   `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `style` or `revert`,
   an optional scope, and `!` for a breaking change (`feat(olas)!: rename entities`). Pull
   requests are squash-merged, and the title alone becomes the commit on `main`; the
   `PR title` check enforces the format. A change that renames Home Assistant entities or
   requires users to edit their configuration is breaking.
5. Releases are cut by merging the release-please PR, which bumps `version.txt` and writes
   `CHANGELOG.md`; do not edit either by hand. Merge it once `main` has run on a gateway
   without problems; the release workflow then moves the `stable` branch to the new tag.
   To correct a merged entry, add a `BEGIN_COMMIT_OVERRIDE` … `END_COMMIT_OVERRIDE` block
   with the corrected message to the merged pull request's description before the release.

Evidence rules, where each kind of fact is documented, and hardware safety are in
[AGENTS.md](AGENTS.md). In short: a passing build is not a radio test, and a Home Assistant
state is not a measurement of the fan. Say which you checked.
