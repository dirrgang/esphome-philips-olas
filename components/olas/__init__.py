"""Multi-device Olas component on a shared receiver and transmitter (ADR 0001)."""

import esphome.codegen as cg
from esphome.components import button, event, fan, light, remote_base, select
from esphome.components.remote_base import CONF_RECEIVER_ID, CONF_TRANSMITTER_ID
import esphome.config_validation as cv
from esphome.const import (
    CONF_ADDRESS,
    CONF_DEVICES,
    CONF_ID,
    CONF_LIGHT,
    CONF_NAME,
    CONF_OUTPUT_ID,
)

AUTO_LOAD = ["button", "event", "fan", "light", "select"]
DEPENDENCIES = ["remote_receiver", "remote_transmitter"]
CODEOWNERS = ["@dirrgang"]

CONF_ACTION_EVENT = "action_event"
CONF_CHECK_XOR = "check_xor"
CONF_FAN = "fan"
CONF_LEARN_START = "learn_start"
CONF_LEARN_STOP = "learn_stop"
CONF_WHITE_PRESET = "white_preset"

# Distinct from the portable ::olas codec namespace, because ESPHome's generated
# main.cpp uses `using namespace esphome`.
olas_ns = cg.esphome_ns.namespace("olas_component")
OlasGateway = olas_ns.class_(
    "OlasGateway", cg.Component, remote_base.RemoteReceiverListener
)
OlasDevice = olas_ns.class_("OlasDevice")
OlasFan = olas_ns.class_("OlasFan", fan.Fan, cg.Component)
OlasLightOutput = olas_ns.class_("OlasLightOutput", light.LightOutput)
OlasWhiteSelect = olas_ns.class_("OlasWhiteSelect", select.Select, cg.Component)
OlasActionButton = olas_ns.class_("OlasActionButton", button.Button)
OlasLearnButton = olas_ns.class_("OlasLearnButton", button.Button)
OlasActionEvent = olas_ns.class_("OlasActionEvent", event.Event)

# Config key and codec constant of each stateless action.
ACTIONS = [
    ("direction", "DIRECTION_TOGGLE"),
    ("sleep", "SLEEP"),
    ("timer_1h", "TIMER_1H"),
    ("timer_3h", "TIMER_3H"),
    ("timer_6h", "TIMER_6H"),
]

# Default entity names per language. Entity names determine the Home Assistant entity
# identity, so changing the language of an installed gateway creates new entities.
# German matches the names of the original installation; set `language: de` to keep them.
CONF_LANGUAGE = "language"
NAMES = {
    "de": {
        CONF_LIGHT: "Licht",
        CONF_WHITE_PRESET: "Weißton",
        CONF_ACTION_EVENT: "Aktion",
        "direction": "Drehrichtung wechseln",
        "sleep": "Schlafmodus auslösen",
        "timer_1h": "Timer 1 h",
        "timer_3h": "Timer 3 h",
        "timer_6h": "Timer 6 h",
        CONF_LEARN_START: "RF lernen (60 s)",
        CONF_LEARN_STOP: "RF Lernen stoppen",
        # Option labels only: the preset is selected and stored by index.
        "white_options": ["Warmweiß", "Neutralweiß", "Tageslichtweiß"],
    },
    "en": {
        CONF_LIGHT: "Light",
        CONF_WHITE_PRESET: "White preset",
        CONF_ACTION_EVENT: "Action",
        "direction": "Toggle direction",
        "sleep": "Start sleep mode",
        "timer_1h": "Timer 1 h",
        "timer_3h": "Timer 3 h",
        "timer_6h": "Timer 6 h",
        CONF_LEARN_START: "Learn RF (60 s)",
        CONF_LEARN_STOP: "Stop RF learning",
        "white_options": ["Warm white", "Neutral white", "Daylight white"],
    },
}
DEFAULT_LANGUAGE = "en"
EVENT_TYPES = [
    "direction_requested",
    "direction_received",
    "sleep_requested",
    "sleep_received",
    "timer_1h_requested",
    "timer_1h_received",
    "timer_3h_requested",
    "timer_3h_received",
    "timer_6h_requested",
    "timer_6h_received",
]


def _integer(value):
    # bool is an int subclass, so cv.int_range alone would accept YAML true/false.
    if isinstance(value, (bool, float)):
        raise cv.Invalid("Expected an integer, not a boolean or float")
    return cv.int_(value)


def _unique_addresses(devices):
    seen = set()
    for index, device in enumerate(devices):
        address = device[CONF_ADDRESS]
        if address in seen:
            raise cv.Invalid("Duplicate Olas address", path=[index, CONF_ADDRESS])
        seen.add(address)
    return devices


def _fill(config, key, entity_name, **extra):
    """Set an entity's default name and options; an entity block may override them."""
    entity = dict(config.get(key) or {})
    entity.setdefault(CONF_NAME, entity_name)
    for extra_key, value in extra.items():
        entity.setdefault(extra_key, value)
    config[key] = entity


def _fill_device_names(device, names):
    """Derive entity names from the device name in the configured language."""
    if not isinstance(device, dict) or CONF_NAME not in device:
        return device  # The schema reports the missing or malformed value.
    name = device[CONF_NAME]
    filled = dict(device)
    # Optimistic: the last commanded or overheard state still applies after a restart.
    # This restores the estimate only and sends nothing; an entity block may override it.
    _fill(filled, CONF_FAN, name, restore_mode="RESTORE_DEFAULT_OFF")
    _fill(filled, CONF_LIGHT, f"{name} {names[CONF_LIGHT]}", restore_mode="RESTORE_DEFAULT_OFF")
    for key in [CONF_WHITE_PRESET, CONF_ACTION_EVENT, *(key for key, _ in ACTIONS)]:
        _fill(filled, key, f"{name} {names[key]}")
    return filled


def _fill_entity_names(config):
    """Apply the language's default names before the schema validates the entities."""
    if not isinstance(config, dict):
        return config  # The schema reports the malformed value.
    try:
        language = cv.one_of(*NAMES, lower=True)(config.get(CONF_LANGUAGE, DEFAULT_LANGUAGE))
    except cv.Invalid as error:
        raise cv.Invalid(str(error), path=[CONF_LANGUAGE]) from error
    names = NAMES[language]
    filled = dict(config)
    filled[CONF_LANGUAGE] = language
    devices = config.get(CONF_DEVICES)
    if isinstance(devices, list):
        filled[CONF_DEVICES] = [_fill_device_names(device, names) for device in devices]
    for key in [CONF_LEARN_START, CONF_LEARN_STOP]:
        _fill(filled, key, names[key])
    return filled


DEVICE_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_ID): cv.declare_id(OlasDevice),
        cv.Required(CONF_NAME): cv.string_strict,
        cv.Required(CONF_ADDRESS): cv.All(
            _integer, cv.int_range(min=0, max=0xFFFFFF)
        ),
        # Explicit per device: the ID-byte XOR is a candidate, not a universal rule.
        cv.Required(CONF_CHECK_XOR): cv.All(
            _integer, cv.int_range(min=0, max=0xFF)
        ),
        cv.Required(CONF_FAN): fan.fan_schema(OlasFan).extend(cv.COMPONENT_SCHEMA),
        cv.Required(CONF_LIGHT): light.BINARY_LIGHT_SCHEMA.extend(
            {cv.GenerateID(CONF_OUTPUT_ID): cv.declare_id(OlasLightOutput)}
        ),
        cv.Required(CONF_WHITE_PRESET): select.select_schema(
            OlasWhiteSelect
        ).extend(cv.COMPONENT_SCHEMA),
        cv.Required(CONF_ACTION_EVENT): event.event_schema(OlasActionEvent),
        **{
            cv.Required(key): button.button_schema(OlasActionButton)
            for key, _ in ACTIONS
        },
    }
)

CONFIG_SCHEMA = cv.All(
    # The component uses remote_base and entity APIs of this release.
    cv.require_esphome_version(2026, 10, 1),
    _fill_entity_names,
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(OlasGateway),
            cv.Required(CONF_RECEIVER_ID): cv.use_id(remote_base.RemoteReceiverBase),
            cv.Required(CONF_TRANSMITTER_ID): cv.use_id(
                remote_base.RemoteTransmitterBase
            ),
            # Default entity names; already applied by _fill_entity_names.
            cv.Required(CONF_LANGUAGE): cv.one_of(*NAMES, lower=True),
            # May be empty: a new installation learns its remote before any fan is configured.
            cv.Required(CONF_DEVICES): cv.All(
                cv.ensure_list(DEVICE_SCHEMA), _unique_addresses
            ),
            cv.Required(CONF_LEARN_START): button.button_schema(OlasLearnButton),
            cv.Required(CONF_LEARN_STOP): button.button_schema(OlasLearnButton),
        }
    ).extend(cv.COMPONENT_SCHEMA),
)


async def _device_to_code(gateway, config, white_options):
    device = cg.new_Pvariable(
        config[CONF_ID], config[CONF_NAME], config[CONF_ADDRESS], config[CONF_CHECK_XOR]
    )
    cg.add(gateway.add_device(device))

    fan_var = await fan.new_fan(config[CONF_FAN], device)
    await cg.register_component(fan_var, config[CONF_FAN])
    cg.add(device.set_fan(fan_var))

    light_config = config[CONF_LIGHT]
    output = cg.new_Pvariable(light_config[CONF_OUTPUT_ID], device)
    await light.register_light(output, light_config)
    cg.add(device.set_light(await cg.get_variable(light_config[CONF_ID])))

    white = await select.new_select(
        config[CONF_WHITE_PRESET], device, options=white_options
    )
    await cg.register_component(white, config[CONF_WHITE_PRESET])
    cg.add(device.set_white_select(white))

    action_event = await event.new_event(
        config[CONF_ACTION_EVENT], event_types=EVENT_TYPES
    )
    cg.add(device.set_action_event(action_event))

    for key, constant in ACTIONS:
        await button.new_button(
            config[key], device, cg.RawExpression(f"::olas::{constant}")
        )


async def to_code(config):
    gateway = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(gateway, config)
    await remote_base.register_listener(gateway, config)
    transmitter = await cg.get_variable(config[CONF_TRANSMITTER_ID])
    cg.add(gateway.set_transmitter(transmitter))

    white_options = NAMES[config[CONF_LANGUAGE]]["white_options"]
    for device in config[CONF_DEVICES]:
        await _device_to_code(gateway, device, white_options)

    await button.new_button(config[CONF_LEARN_START], gateway, True)
    await button.new_button(config[CONF_LEARN_STOP], gateway, False)
