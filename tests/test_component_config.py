"""Test the Olas component schema through the real ESPHome config pipeline."""

from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = (
    (ROOT / "tests/fixtures/olas-component.yaml")
    .read_text()
    .replace("../../components", str(ROOT / "components"))
)
REMOTE_COMPONENT = "github://dirrgang/esphome-philips-olas@<ref>"
REMOTE_PACKAGES = """packages:
  olas:
    url: https://github.com/dirrgang/esphome-philips-olas
    ref: <ref>
    files:
      - esphome/packages/olas-cc1101.yaml
      - esphome/packages/olas-recommended.yaml
"""
# The example's !secret references, replaced by inline synthetic values. Secret
# resolution itself is covered by test_profiles.py.
INLINE_VALUES = {
    "!secret wifi_ssid": "synthetic-network",
    "!secret wifi_password": "synthetic-network-pass",
    "!secret olas_gateway_api_key": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=",
}


def device_builder_example():
    """The published example with its GitHub sources replaced by this checkout."""
    text = (ROOT / "esphome/examples/device-builder.yaml").read_text()
    assert text.count(REMOTE_COMPONENT) == 1 and text.count(REMOTE_PACKAGES) == 1
    for reference, value in INLINE_VALUES.items():
        assert text.count(reference) == 1, reference
        text = text.replace(reference, value)
    assert "!secret" not in text.split("devices: []")[0]
    packages = ROOT / "esphome/packages"
    return text.replace(REMOTE_COMPONENT, str(ROOT / "components")).replace(
        REMOTE_PACKAGES,
        "packages:\n"
        f"  radio: !include {packages / 'olas-cc1101.yaml'}\n"
        f"  recommended: !include {packages / 'olas-recommended.yaml'}\n",
    )


class SourceConsistencyTests(unittest.TestCase):
    def test_event_types_match_codec(self):
        # A mismatch would only surface at runtime, as an error log instead of an event.
        codec = (ROOT / "components/olas/olas_protocol.h").read_text()
        component = (ROOT / "components/olas/__init__.py").read_text()
        block = component[component.index("EVENT_TYPES = [") :]
        declared = re.findall(r'"(\w+)"', block[: block.index("]")])
        used = re.findall(r'"(\w+_(?:requested|received))"', codec)
        self.assertEqual(len(declared), 10)
        self.assertEqual(sorted(declared), sorted(used))


class EsphomeConfigCase(unittest.TestCase):
    def validate(self, content, expected_error=None):
        with tempfile.TemporaryDirectory(prefix="olas-config-") as tmp:
            path = Path(tmp) / "test.yaml"
            path.write_text(content)
            result = subprocess.run(
                ["esphome", "config", str(path)],
                capture_output=True,
                check=False,  # The tests assert the return code themselves.
                text=True,
                timeout=120,
            )
        output = result.stdout + result.stderr  # The fixture has no credentials.
        if expected_error is None:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn(expected_error, output)
        return output


class ComponentConfigTests(EsphomeConfigCase):
    def test_two_devices(self):
        self.validate(FIXTURE)

    def test_boundaries(self):
        self.validate(
            FIXTURE.replace("0x123456", "0")
            .replace("0x654321", "0xFFFFFF")
            .replace("0xA7", "0")
            .replace("0x39", "255")
        )

    def test_duplicate_addresses(self):
        self.validate(FIXTURE.replace("0x654321", "0x123456"), "Duplicate Olas address")

    def test_duplicate_ids(self):
        self.validate(FIXTURE.replace("id: olas_b", "id: olas_a"), "redefined")

    def test_bad_addresses(self):
        for value in ["-1", "0x1000000", "1.5", "1.0", "not_an_address", "true"]:
            with self.subTest(value=value):
                self.validate(FIXTURE.replace("0x123456", value), "address")

    def test_bad_checks(self):
        for value in ["-1", "256", "1.5", "1.0", "not_a_check", "true"]:
            with self.subTest(value=value):
                self.validate(FIXTURE.replace("0xA7", value), "check_xor")

    def test_required_fields(self):
        for line, field in [
            ("      address: 0x123456\n", "address"),
            ("      check_xor: 0xA7\n", "check_xor"),
            ("      name: Fan A\n", "name"),
            ("  receiver_id: olas_rx\n", "receiver_id"),
            ("  transmitter_id: olas_tx\n", "transmitter_id"),
        ]:
            with self.subTest(field=field):
                self.validate(FIXTURE.replace(line, ""), field)
        self.validate(FIXTURE[: FIXTURE.index("  devices:")], "devices")

    def test_learning_only_without_devices(self):
        head = FIXTURE[: FIXTURE.index("  devices:")]
        self.validate(head + "  devices: []\n")

    def test_entity_names_can_be_overridden(self):
        self.validate(
            FIXTURE.replace(
                "      name: Fan A\n",
                "      name: Fan A\n      light:\n        name: Lamp A\n",
            )
        )

    def test_english_default_names(self):
        output = self.validate(FIXTURE)
        for name in ["Fan A Light", "Fan B Toggle direction", "Learn RF (60 s)"]:
            self.assertIn(name, output)
        self.assertNotIn("Licht", output)

    def test_german_names(self):
        # Keeps the entity names, and so the identity, of the original installation.
        output = self.validate(
            FIXTURE.replace("  devices:\n", "  language: de\n  devices:\n")
        )
        for name in ["Fan A Licht", "Fan B Drehrichtung wechseln", "RF lernen (60 s)"]:
            self.assertIn(name, output)

    def test_unknown_language(self):
        self.validate(
            FIXTURE.replace("  devices:\n", "  language: fr\n  devices:\n"), "language"
        )

    def test_duplicate_device_names_are_rejected(self):
        self.validate(FIXTURE.replace("name: Fan B", "name: Fan A"), "Duplicate")

    def test_invalid_transport_references(self):
        for field, original in [
            ("receiver_id", "olas_rx"),
            ("transmitter_id", "olas_tx"),
        ]:
            with self.subTest(field=field, kind="missing"):
                self.validate(
                    FIXTURE.replace(f"{field}: {original}", f"{field}: missing_one"),
                    "missing_one",
                )
            with self.subTest(field=field, kind="wrong_type"):
                self.validate(
                    FIXTURE.replace(f"{field}: {original}", f"{field}: olas_a"),
                    "olas_a",
                )



class DeviceBuilderExampleTests(EsphomeConfigCase):
    """The published Device Builder example, built from this checkout's files."""

    def test_example_as_published(self):
        output = self.validate(device_builder_example())
        for expected in ["id: rf_rx", "id: olas_tx", "reboot_timeout: 0s", "Learn RF (60 s)"]:
            self.assertIn(expected, output)
        # Copied by users: OTA must stay encrypted with the API key.
        self.assertRegex(output, r"ota:\n  - platform: esphome\n    encryption:")

    def test_other_board_and_wiring(self):
        # Configuration only: another ESP32 with different pins validates. Physically
        # untested; the CI build covers the reference board.
        example = device_builder_example().replace("variant: esp32s2", "variant: esp32")
        pins = {
            "olas_spi_clk_pin": "GPIO18",
            "olas_spi_mosi_pin": "GPIO23",
            "olas_spi_miso_pin": "GPIO19",
            "olas_cc1101_cs_pin": "GPIO5",
            "olas_tx_pin": "GPIO4",
            "olas_rx_pin": "GPIO16",
        }
        override = "substitutions:\n" + "".join(f"  {k}: {v}\n" for k, v in pins.items())
        output = self.validate(example + override)
        self.assertIn("variant: ESP32\n", output)
        for pin in ["number: 18", "number: 23", "number: 4", "number: 16"]:
            self.assertIn(pin, output)

    def test_fan_from_example_comment(self):
        example = device_builder_example().replace(
            "  devices: []\n",
            "  devices:\n    - id: test_fan\n      name: Fan\n"
            "      address: 0x123456\n      check_xor: 0xA7\n",
        )
        self.assertIn("Fan Light", self.validate(example))


if __name__ == "__main__":
    unittest.main()
