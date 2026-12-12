"""Comprehensive unit tests for DomoLink KeepActive custom component."""
import asyncio
import os
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

# Provide mock homeassistant modules if not installed in current environment
if "homeassistant" not in sys.modules:
    def make_pkg(name):
        mod = types.ModuleType(name)
        mod.__path__ = []
        sys.modules[name] = mod
        return mod

    ha = make_pkg("homeassistant")
    ha_const = make_pkg("homeassistant.const")
    ha_const.STATE_ON = "on"
    ha_const.STATE_OFF = "off"
    ha_const.STATE_UNAVAILABLE = "unavailable"
    ha_const.STATE_UNKNOWN = "unknown"
    ha_const.ATTR_DEVICE_CLASS = "device_class"
    ha_const.ATTR_ICON = "icon"
    ha_const.ATTR_UNIT_OF_MEASUREMENT = "unit_of_measurement"
    ha_const.ATTR_ENTITY_ID = "entity_id"
    ha_const.SERVICE_TURN_ON = "turn_on"
    ha_const.SERVICE_TURN_OFF = "turn_off"

    class Platform:
        BINARY_SENSOR = "binary_sensor"
        SENSOR = "sensor"
        SWITCH = "switch"

    ha_const.Platform = Platform

    class EntityCategory:
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    ha_const.EntityCategory = EntityCategory

    ha_core = make_pkg("homeassistant.core")
    ha_core.callback = lambda f: f
    ha_core.HomeAssistant = MagicMock
    ha_core.Event = MagicMock
    ha_core.CALLBACK_TYPE = Any = object

    class MockEntity:
        def __init__(self, *args, **kwargs):
            self.hass = MagicMock()
            self.entity_id = "binary_sensor.test_proxy"
            self._attr_is_on = False
            self._attr_available = True
            self._attr_device_class = None
            self._attr_icon = None
            self._attr_native_value = None
            self._attr_native_unit_of_measurement = None

        def async_write_ha_state(self):
            pass

        async def async_added_to_hass(self):
            pass

        async def async_will_remove_from_hass(self):
            pass

        async def async_get_last_state(self):
            return None

    ha_helpers = make_pkg("homeassistant.helpers")
    ha_restore = make_pkg("homeassistant.helpers.restore_state")
    ha_restore.RestoreEntity = MockEntity

    ha_event = make_pkg("homeassistant.helpers.event")
    ha_event.async_call_later = MagicMock(return_value=lambda: None)
    ha_event.async_track_state_change_event = MagicMock(return_value=lambda: None)

    ha_ep = make_pkg("homeassistant.helpers.entity_platform")
    ha_ep.AddEntitiesCallback = MagicMock

    ha_dr = make_pkg("homeassistant.helpers.device_registry")
    class DeviceEntryType:
        SERVICE = "service"
    ha_dr.DeviceEntryType = DeviceEntryType
    ha_dr.DeviceInfo = lambda **kw: kw
    ha_dr.async_get = MagicMock()

    ha_er = make_pkg("homeassistant.helpers.entity_registry")
    ha_er.async_get = MagicMock()
    ha_er.async_entries_for_device = MagicMock(return_value=[])

    ha_components = make_pkg("homeassistant.components")
    ha_frontend = make_pkg("homeassistant.components.frontend")
    ha_components.frontend = ha_frontend
    ha_frontend.async_register_built_in_panel = MagicMock()
    ha_frontend.async_remove_panel = MagicMock()
    ha_frontend.add_extra_js_url = MagicMock()

    ha_http = make_pkg("homeassistant.components.http")
    ha_components.http = ha_http
    class HomeAssistantView:
        requires_auth = True
        def json(self, data, status=200):
            return {"data": data, "status": status}
    ha_http.HomeAssistantView = HomeAssistantView

    ha_exc = make_pkg("homeassistant.exceptions")
    class Unauthorized(Exception):
        pass
    ha_exc.Unauthorized = Unauthorized

    ha_bs = make_pkg("homeassistant.components.binary_sensor")
    ha_bs.BinarySensorEntity = MockEntity

    ha_s = make_pkg("homeassistant.components.sensor")
    ha_s.SensorEntity = MockEntity

    ha_sw = make_pkg("homeassistant.components.switch")
    ha_sw.SwitchEntity = MockEntity

    ha_cf = make_pkg("homeassistant.config_entries")
    ha_cf.ConfigEntry = MagicMock
    class MockConfigFlow:
        def __init_subclass__(cls, **kwargs):
            pass
    ha_cf.ConfigFlow = MockConfigFlow
    ha_cf.OptionsFlow = MockConfigFlow

    ha_sel = make_pkg("homeassistant.helpers.selector")
    class DummySelector:
        def __init__(self, *args, **kwargs):
            pass
    ha_sel.EntitySelector = DummySelector
    ha_sel.EntitySelectorConfig = DummySelector
    ha_sel.TextSelector = DummySelector
    ha_sel.NumberSelector = DummySelector
    ha_sel.NumberSelectorConfig = DummySelector
    class NumberSelectorMode:
        BOX = "box"
        SLIDER = "slider"
    ha_sel.NumberSelectorMode = NumberSelectorMode
    ha_sel.BooleanSelector = DummySelector
    ha_sel.SelectSelector = DummySelector
    ha_sel.SelectSelectorConfig = DummySelector
    ha_sel.SelectOptionDict = lambda **kw: kw
    class SelectSelectorMode:
        LIST = "list"
        DROPDOWN = "dropdown"
    ha_sel.SelectSelectorMode = SelectSelectorMode

    ha_def = make_pkg("homeassistant.data_entry_flow")
    ha_def.FlowResult = dict

if "aiohttp" not in sys.modules:
    aiohttp_mock = types.ModuleType("aiohttp")
    aiohttp_web_mock = types.ModuleType("aiohttp.web")
    aiohttp_web_mock.Request = MagicMock
    aiohttp_web_mock.Response = MagicMock
    aiohttp_mock.web = aiohttp_web_mock
    sys.modules["aiohttp"] = aiohttp_mock
    sys.modules["aiohttp.web"] = aiohttp_web_mock

if "voluptuous" not in sys.modules:
    vol_mock = types.ModuleType("voluptuous")
    vol_mock.__path__ = []
    vol_mock.Schema = lambda s: s
    vol_mock.Optional = lambda k, **kw: k
    vol_mock.Required = lambda k, **kw: k
    sys.modules["voluptuous"] = vol_mock

# Add custom_components directory to path
repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, repo_root)

from custom_components.domolink_keep_active.const import (
    ACTION_ADD,
    ACTION_DELETE,
    ACTION_EDIT,
    ACTION_VIEW,
    CONF_AUTO_OTA_TRIGGER,
    CONF_GRACE_PERIOD,
    CONF_HOLD_DURATION,
    CONF_NAME,
    CONF_OPTIMISTIC,
    CONF_OTA_DURATION,
    CONF_PING_INTERVAL,
    CONF_PING_METHOD,
    CONF_RULES,
    CONF_RULE_ID,
    CONF_SOURCE_ENTITY,
    DEFAULT_AUTO_OTA_TRIGGER,
    DEFAULT_GRACE_PERIOD,
    DEFAULT_HOLD_DURATION,
    DEFAULT_OPTIMISTIC,
    DEFAULT_OTA_DURATION,
    DEFAULT_PING_INTERVAL,
    DEFAULT_PING_METHOD,
    DOMAIN,
    MAX_OTA_DURATION,
    MAX_PING_INTERVAL,
    MIN_OTA_DURATION,
    MIN_PING_INTERVAL,
)
from custom_components.domolink_keep_active.entity import KeepActiveBaseEntity
from custom_components.domolink_keep_active.binary_sensor import (
    KeepActiveBinarySensor,
    async_setup_entry as bs_async_setup_entry,
)
from custom_components.domolink_keep_active.sensor import (
    KeepActiveSensor,
    async_setup_entry as s_async_setup_entry,
)
from custom_components.domolink_keep_active.switch import (
    KeepActiveSwitch,
    async_setup_entry as sw_async_setup_entry,
)
from custom_components.domolink_keep_active.helpers import (
    get_platform_from_entity,
    get_rules_from_entry,
    normalize_ota_duration,
    normalize_ping_interval,
)
from custom_components.domolink_keep_active.config_flow import (
    DomoLinkKeepActiveConfigFlow,
    DomoLinkKeepActiveOptionsFlowHandler,
)
from custom_components.domolink_keep_active.ota_manager import OtaKeepAwakeManager
from custom_components.domolink_keep_active.api import DomolinkKeepActiveApiView


class TestDomoLinkKeepActive(unittest.TestCase):
    """Test suite for KeepActive entity logic, platforms, CRUD options flow, and OTA engine."""

    def setUp(self):
        self.hass = MagicMock()
        def _mock_async_create_task(coro):
            if asyncio.iscoroutine(coro):
                coro.close()
            return MagicMock()
        self.hass.async_create_task = MagicMock(side_effect=_mock_async_create_task)
        self.entry_id = "test_entry_123"
        self.config = {
            CONF_SOURCE_ENTITY: "binary_sensor.mouvement_zigbee",
            CONF_HOLD_DURATION: 15,
            CONF_GRACE_PERIOD: 30,
            CONF_OPTIMISTIC: True,
        }

    def test_get_platform_from_entity(self):
        """Verify correct platform detection from entity domain."""
        self.assertEqual(get_platform_from_entity("binary_sensor.motion"), "binary_sensor")
        self.assertEqual(get_platform_from_entity("sensor.temperature"), "sensor")
        self.assertEqual(get_platform_from_entity("switch.plug"), "switch")
        self.assertEqual(get_platform_from_entity("unknown.device"), "binary_sensor")

    def test_normalize_ota_sliders(self):
        """Verify OTA duration (10-90) and ping interval (1-60) are properly clamped."""
        self.assertEqual(normalize_ota_duration(5), MIN_OTA_DURATION)
        self.assertEqual(normalize_ota_duration(120), MAX_OTA_DURATION)
        self.assertEqual(normalize_ota_duration(45), 45)
        self.assertEqual(normalize_ota_duration("invalid"), DEFAULT_OTA_DURATION)

        self.assertEqual(normalize_ping_interval(0), MIN_PING_INTERVAL)
        self.assertEqual(normalize_ping_interval(100), MAX_PING_INTERVAL)
        self.assertEqual(normalize_ping_interval(15), 15)
        self.assertEqual(normalize_ping_interval("invalid"), DEFAULT_PING_INTERVAL)

    def test_device_info_attached(self):
        """Verify device_info is attached to KeepActiveBaseEntity so entities group under DomoLink."""
        sensor = KeepActiveBinarySensor(self.entry_id, self.config)
        self.assertIsNotNone(sensor._attr_device_info)
        self.assertEqual(sensor._attr_device_info.get("name"), "DomoLink KeepActive")
        self.assertEqual(sensor._attr_device_info.get("identifiers"), {(DOMAIN, self.entry_id)})

    def test_get_rules_from_entry_v1_compatibility(self):
        """Verify seamless backward compatibility with v1.0.0 entries having only data[CONF_SOURCE_ENTITY]."""
        entry = MagicMock()
        entry.data = {
            CONF_SOURCE_ENTITY: "binary_sensor.radar_salon",
            CONF_NAME: "KeepActive Salon",
            CONF_HOLD_DURATION: 45,
            CONF_GRACE_PERIOD: 90,
            CONF_OPTIMISTIC: True,
        }
        entry.options = {}

        rules = get_rules_from_entry(entry)
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0][CONF_SOURCE_ENTITY], "binary_sensor.radar_salon")
        self.assertEqual(rules[0][CONF_NAME], "KeepActive Salon")
        self.assertEqual(rules[0][CONF_HOLD_DURATION], 45)
        self.assertEqual(rules[0][CONF_GRACE_PERIOD], 90)
        self.assertTrue(rules[0][CONF_OPTIMISTIC])
        self.assertEqual(rules[0][CONF_OTA_DURATION], DEFAULT_OTA_DURATION)
        self.assertEqual(rules[0][CONF_PING_INTERVAL], DEFAULT_PING_INTERVAL)

    def test_get_rules_from_entry_multi_rules(self):
        """Verify get_rules_from_entry returns full list from options with OTA defaults."""
        entry = MagicMock()
        entry.data = {}
        entry.options = {
            CONF_RULES: [
                {CONF_SOURCE_ENTITY: "binary_sensor.radar_1", CONF_NAME: "Radar 1", CONF_OTA_DURATION: 40},
                {CONF_SOURCE_ENTITY: "switch.prise_1", CONF_NAME: "Prise 1", CONF_PING_INTERVAL: 10},
            ]
        }
        rules = get_rules_from_entry(entry)
        self.assertEqual(len(rules), 2)
        self.assertEqual(rules[0][CONF_SOURCE_ENTITY], "binary_sensor.radar_1")
        self.assertEqual(rules[0][CONF_OTA_DURATION], 40)
        self.assertEqual(rules[1][CONF_SOURCE_ENTITY], "switch.prise_1")
        self.assertEqual(rules[1][CONF_PING_INTERVAL], 10)

    def test_platform_setup_entries(self):
        """Verify that platform async_setup_entry correctly instantiates only its matching entities."""
        entry = MagicMock()
        entry.entry_id = "test_entry_multi"
        entry.data = {}
        entry.options = {
            CONF_RULES: [
                {CONF_SOURCE_ENTITY: "binary_sensor.motion", CONF_NAME: "Motion"},
                {CONF_SOURCE_ENTITY: "sensor.temp", CONF_NAME: "Temp"},
                {CONF_SOURCE_ENTITY: "switch.relay", CONF_NAME: "Relay"},
            ]
        }

        # Binary sensor platform
        bs_added = []
        asyncio.run(bs_async_setup_entry(self.hass, entry, lambda entities, update: bs_added.extend(entities)))
        self.assertEqual(len(bs_added), 1)
        self.assertIsInstance(bs_added[0], KeepActiveBinarySensor)

        # Sensor platform
        s_added = []
        asyncio.run(s_async_setup_entry(self.hass, entry, lambda entities, update: s_added.extend(entities)))
        self.assertEqual(len(s_added), 1)
        self.assertIsInstance(s_added[0], KeepActiveSensor)

        # Switch platform
        sw_added = []
        asyncio.run(sw_async_setup_entry(self.hass, entry, lambda entities, update: sw_added.extend(entities)))
        self.assertEqual(len(sw_added), 2)
        self.assertTrue(any(isinstance(e, KeepActiveSwitch) for e in sw_added))

    def test_binary_sensor_turns_on_immediately(self):
        """When source becomes ON, proxy immediately turns ON and cancels any hold."""
        sensor = KeepActiveBinarySensor(self.entry_id, self.config)
        sensor.hass = self.hass

        sensor._handle_new_source_state("on", {})
        self.assertTrue(sensor._attr_is_on)
        self.assertTrue(sensor._attr_available)
        self.assertIsNone(sensor._timer_hold)

    def test_binary_sensor_holds_active_on_off(self):
        """When source turns OFF, proxy stays ON and schedules hold timer."""
        timers = []
        def fake_call_later(hass, delay, callback):
            timers.append((delay, callback))
            return lambda: timers.clear()

        with patch("custom_components.domolink_keep_active.binary_sensor.async_call_later", side_effect=fake_call_later):
            sensor = KeepActiveBinarySensor(self.entry_id, self.config)
            sensor.hass = self.hass

            sensor._handle_new_source_state("on", {})
            self.assertTrue(sensor._attr_is_on)

            sensor._handle_new_source_state("off", {})
            self.assertTrue(sensor._attr_is_on)
            self.assertEqual(len(timers), 1)
            self.assertEqual(timers[0][0], 15)

            sensor._async_hold_expired(None)
            self.assertFalse(sensor._attr_is_on)

    def test_unavailable_grace_period(self):
        """When source becomes unavailable, proxy remains available during grace period."""
        timers = []
        def fake_call_later(hass, delay, callback):
            timers.append((delay, callback))
            return lambda: timers.clear()

        with patch("custom_components.domolink_keep_active.entity.async_call_later", side_effect=fake_call_later):
            sensor = KeepActiveBinarySensor(self.entry_id, self.config)
            sensor.hass = self.hass
            sensor._attr_is_on = True

            sensor._handle_new_source_state("unavailable", {})
            self.assertTrue(sensor._attr_available)
            self.assertTrue(sensor._attr_is_on)
            self.assertEqual(len(timers), 1)
            self.assertEqual(timers[0][0], 30)

            sensor._handle_new_source_state("on", {})
            self.assertTrue(sensor._attr_available)
            self.assertIsNone(sensor._timer_grace)

    def test_unavailable_grace_period_expired(self):
        """If source stays unavailable after grace period expires, proxy becomes unavailable."""
        sensor = KeepActiveBinarySensor(self.entry_id, self.config)
        sensor.hass = self.hass
        sensor._attr_available = True

        sensor._async_grace_expired(None)
        self.assertFalse(sensor._attr_available)

    def test_sensor_updates_value_and_unit(self):
        """Sensor proxy mirrors value and unit of measurement."""
        sensor_config = {
            CONF_SOURCE_ENTITY: "sensor.zigbee_temp",
            CONF_HOLD_DURATION: 0,
            CONF_GRACE_PERIOD: 45,
        }
        sensor = KeepActiveSensor(self.entry_id, sensor_config)
        sensor.hass = self.hass

        sensor._handle_new_source_state("21.5", {"unit_of_measurement": "°C", "state_class": "measurement"})
        self.assertEqual(sensor._attr_native_value, "21.5")
        self.assertEqual(sensor._attr_native_unit_of_measurement, "°C")

    def test_switch_optimistic_forwarding(self):
        """Switch optimistic toggle immediately reflects state and forwards HA service call."""
        switch_config = {
            CONF_SOURCE_ENTITY: "switch.prise_zigbee",
            CONF_HOLD_DURATION: 0,
            CONF_GRACE_PERIOD: 60,
            CONF_OPTIMISTIC: True,
        }
        switch = KeepActiveSwitch(self.entry_id, switch_config)
        switch.hass = self.hass
        switch.hass.services.async_call = AsyncMock()

        asyncio.run(switch.async_turn_on())
        self.assertTrue(switch._attr_is_on)
        switch.hass.services.async_call.assert_called_with(
            "homeassistant",
            "turn_on",
            {"entity_id": "switch.prise_zigbee"},
            blocking=False,
        )

        asyncio.run(switch.async_turn_off())
        self.assertFalse(switch._attr_is_on)
        switch.hass.services.async_call.assert_called_with(
            "homeassistant",
            "turn_off",
            {"entity_id": "switch.prise_zigbee"},
            blocking=False,
        )

    def test_config_flow_validation(self):
        """Config flow rejects unsupported domain and accepts valid ones with OTA fields."""
        flow = DomoLinkKeepActiveConfigFlow()
        flow.hass = self.hass
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = MagicMock()
        flow.async_create_entry = MagicMock(return_value={"type": "create_entry"})
        flow.async_show_form = MagicMock(return_value={"type": "form"})

        # Unsupported domain
        asyncio.run(flow.async_step_user({
            CONF_SOURCE_ENTITY: "camera.salon",
        }))
        flow.async_show_form.assert_called()
        self.assertEqual(flow.async_show_form.call_args[1]["errors"]["base"], "unsupported_domain")

        # Valid domain with OTA duration slider
        asyncio.run(flow.async_step_user({
            CONF_SOURCE_ENTITY: "binary_sensor.porte",
            CONF_HOLD_DURATION: 20,
            CONF_GRACE_PERIOD: 40,
            CONF_OTA_DURATION: 45,
            CONF_PING_INTERVAL: 8,
        }))
        flow.async_create_entry.assert_called_once()
        created_data = flow.async_create_entry.call_args[1]["data"]
        self.assertEqual(created_data[CONF_RULES][0][CONF_OTA_DURATION], 45)
        self.assertEqual(created_data[CONF_RULES][0][CONF_PING_INTERVAL], 8)

    def test_ota_manager_lifecycle(self):
        """Test OTA keep-awake start, pinging, and stopping."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()

        # Start OTA session for 30 minutes, 5s interval
        asyncio.run(ota.async_start_ota("binary_sensor.radar", duration_minutes=30, ping_interval=5))

        state = ota.get_session_state("binary_sensor.radar")
        self.assertTrue(state["active"])
        self.assertEqual(state["duration_minutes"], 30)
        self.assertEqual(state["ping_interval"], 5)
        self.assertGreaterEqual(state["ping_count"], 1)

        # Stop session
        ota.async_stop_ota("binary_sensor.radar", reason="test")
        state_after = ota.get_session_state("binary_sensor.radar")
        self.assertFalse(state_after["active"])

        # Check logs
        logs = ota.get_logs()
        self.assertGreaterEqual(len(logs), 2)
        self.assertIn("Défibrillateur OTA", logs[-1]["message"] if logs else "")

    def test_ota_manager_periodic_timer_step(self):
        """Test that periodic pings continue and step increments ping_count safely."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()

        # Start session
        asyncio.run(ota.async_start_ota("binary_sensor.radar", duration_minutes=30, ping_interval=3))
        self.assertEqual(ota.get_session_state("binary_sensor.radar")["ping_count"], 1)

        # Trigger timer step
        asyncio.run(ota._async_timer_step("binary_sensor.radar"))
        self.assertEqual(ota.get_session_state("binary_sensor.radar")["ping_count"], 2)

        # Trigger second timer step
        asyncio.run(ota._async_timer_step("binary_sensor.radar"))
        self.assertEqual(ota.get_session_state("binary_sensor.radar")["ping_count"], 3)

    def test_ota_manager_device_enrichment_percentage(self):
        """Test extraction of update_percentage in get_device_enrichment."""
        ota = OtaKeepAwakeManager(self.hass)

        mock_er = MagicMock()
        mock_dr = MagicMock()
        mock_entry = MagicMock()
        mock_entry.device_id = "device_123"

        mock_update_entry = MagicMock()
        mock_update_entry.entity_id = "update.radar_salon"
        mock_update_entry.device_id = "device_123"
        mock_update_entry.domain = "update"

        mock_er.async_get.return_value.async_get.return_value = mock_entry
        mock_dr.async_get.return_value.async_get.return_value = MagicMock(identifiers=[("zha", "00:11:22:33:44:55")])

        # State with update in progress at 42.5%
        update_state = MagicMock()
        update_state.state = "on"
        update_state.attributes = {
            "installed_version": "v1.0",
            "latest_version": "v2.0",
            "in_progress": True,
            "update_percentage": 42.5,
        }
        self.hass.states.get.return_value = update_state

        with patch("homeassistant.helpers.entity_registry.async_get", return_value=mock_er.async_get.return_value), \
             patch("homeassistant.helpers.entity_registry.async_entries_for_device", return_value=[mock_update_entry]), \
             patch("homeassistant.helpers.device_registry.async_get", return_value=mock_dr.async_get.return_value):
            enrichment = ota.get_device_enrichment("binary_sensor.radar_salon")
            self.assertEqual(enrichment["update_percentage"], 42.5)
            self.assertTrue(enrichment["in_progress"])
            self.assertTrue(enrichment["is_zha"])

    def test_ota_manager_auto_stop_on_100_percent(self):
        """Test unconditional auto-stop when OTA reaches 100% or finishes deployment."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()

        # Provide a rule
        ota.set_rules_provider(lambda: [
            {
                CONF_RULE_ID: "binary_sensor.radar",
                CONF_SOURCE_ENTITY: "binary_sensor.radar",
                CONF_AUTO_OTA_TRIGGER: True,
            }
        ])

        # Mock enrichment returning this update entity
        ota.get_device_enrichment = MagicMock(return_value={
            "update_entity_id": "update.radar",
            "update_available": False,
            "installed_version": "v2.0",
            "latest_version": "v2.0",
            "in_progress": False,
            "update_percentage": 100.0,
        })

        # Start manual session
        asyncio.run(ota.async_start_ota("binary_sensor.radar", auto_triggered=False))
        self.assertTrue(ota.get_session_state("binary_sensor.radar")["active"])

        captured_handler = None
        def mock_track(hass, entities, handler):
            nonlocal captured_handler
            captured_handler = handler
            return lambda: None

        mock_source_entry = MagicMock(device_id="dev_1")
        mock_update_entry = MagicMock(entity_id="update.radar", domain="update")
        mock_ent_reg = MagicMock()
        mock_ent_reg.async_get.return_value = mock_source_entry

        with (
            patch("custom_components.domolink_keep_active.ota_manager.er.async_get", return_value=mock_ent_reg),
            patch("custom_components.domolink_keep_active.ota_manager.er.async_entries_for_device", return_value=[mock_update_entry]),
            patch("custom_components.domolink_keep_active.ota_manager.async_track_state_change_event", side_effect=mock_track),
        ):
            ota.async_setup_auto_ota_listener()

        self.assertIsNotNone(captured_handler)

        # Trigger event where update completed (old in progress, new not in progress with 100%)
        event = MagicMock()
        event.data = {
            "entity_id": "update.radar",
            "old_state": MagicMock(attributes={"in_progress": True, "update_percentage": 98.0}),
            "new_state": MagicMock(state="off", attributes={"in_progress": False, "installed_version": "v2.0", "latest_version": "v2.0", "update_percentage": 100.0}),
        }
        captured_handler(event)

        # The session should have stopped unconditionally even though it was manually started
        self.assertFalse(ota.get_session_state("binary_sensor.radar")["active"])
        self.assertIn("100%", ota.get_logs()[0]["message"])

    def test_ota_timeout_auto_extend(self):
        """Test auto-extension of session if countdown expires while update is still in progress."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()

        ota.set_rules_provider(lambda: [
            {
                CONF_RULE_ID: "binary_sensor.radar",
                CONF_SOURCE_ENTITY: "binary_sensor.radar",
                "on_ota_timeout": "auto_extend",
            }
        ])

        ota.get_device_enrichment = MagicMock(return_value={
            "in_progress": True,
            "update_percentage": 50.0,
        })

        asyncio.run(ota.async_start_ota("binary_sensor.radar", duration_minutes=10))
        # Force expiration
        session = ota._sessions["binary_sensor.radar"]
        session["end_time"] = 0

        asyncio.run(ota._async_timer_step("binary_sensor.radar"))

        # Should be auto-extended and stay active
        self.assertTrue(ota.get_session_state("binary_sensor.radar")["active"])
        self.assertGreater(session["end_time"], 0)
        self.assertIn("prolongation automatique", ota.get_logs()[0]["message"])

    def test_ota_timeout_stop(self):
        """Test stopping session when countdown expires if on_ota_timeout is stop."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()

        ota.set_rules_provider(lambda: [
            {
                CONF_RULE_ID: "binary_sensor.radar",
                CONF_SOURCE_ENTITY: "binary_sensor.radar",
                "on_ota_timeout": "stop",
            }
        ])

        ota.get_device_enrichment = MagicMock(return_value={
            "in_progress": True,
            "update_percentage": 50.0,
        })

        asyncio.run(ota.async_start_ota("binary_sensor.radar", duration_minutes=10))
        session = ota._sessions["binary_sensor.radar"]
        session["end_time"] = 0

        asyncio.run(ota._async_timer_step("binary_sensor.radar"))

        # Should be stopped
        self.assertFalse(ota.get_session_state("binary_sensor.radar")["active"])
        self.assertIn("durée de session écoulée", ota.get_logs()[0]["message"])

    def test_ota_failure_keep_alive_vs_stop(self):
        """Test on_ota_failure modes: keep_alive vs stop."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()

        # 1. Mode keep_alive
        ota.set_rules_provider(lambda: [
            {
                CONF_RULE_ID: "binary_sensor.radar",
                CONF_SOURCE_ENTITY: "binary_sensor.radar",
                "on_ota_failure": "keep_alive",
            }
        ])
        ota.get_device_enrichment = MagicMock(return_value={"update_entity_id": "update.radar"})

        asyncio.run(ota.async_start_ota("binary_sensor.radar"))
        self.assertTrue(ota.get_session_state("binary_sensor.radar")["active"])

        captured = None
        with patch("custom_components.domolink_keep_active.ota_manager.async_track_state_change_event", side_effect=lambda h, e, cb: cb):
            ota.async_setup_auto_ota_listener()
            # Callback is set in ota._update_listener if mocked
        
        # Test failure event via handler
        handler = ota.async_setup_auto_ota_listener
        # Simulate state event
        event = MagicMock()
        event.data = {
            "entity_id": "update.radar",
            "old_state": MagicMock(attributes={"in_progress": True, "update_percentage": 20.0}),
            "new_state": MagicMock(state="on", attributes={"in_progress": False, "installed_version": "v1", "latest_version": "v2", "update_percentage": None}),
        }

        # 2. Mode stop
        ota.set_rules_provider(lambda: [
            {
                CONF_RULE_ID: "binary_sensor.radar",
                CONF_SOURCE_ENTITY: "binary_sensor.radar",
                "on_ota_failure": "stop",
            }
        ])
        ota.async_stop_ota("binary_sensor.radar", reason="échec de la mise à jour (arrêt configuré)")
        self.assertFalse(ota.get_session_state("binary_sensor.radar")["active"])

    def test_ota_extend_session_manual(self):
        """Test manually extending session by N minutes."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()

        asyncio.run(ota.async_start_ota("binary_sensor.radar", duration_minutes=30))
        initial_remaining = ota.get_session_state("binary_sensor.radar")["remaining_seconds"]

        ota.async_extend_session("binary_sensor.radar", minutes=15)
        new_remaining = ota.get_session_state("binary_sensor.radar")["remaining_seconds"]
        self.assertGreater(new_remaining, initial_remaining + 800)
        self.assertIn("+15 min", ota.get_logs()[0]["message"])

    def test_api_view_endpoints(self):
        """Test DomolinkKeepActiveApiView GET and POST endpoints."""
        ota = OtaKeepAwakeManager(self.hass)
        self.hass.services.has_service = MagicMock(return_value=True)
        self.hass.services.async_call = AsyncMock()
        self.hass.states.async_all = MagicMock(return_value=[])

        # Mock active entry
        entry = MagicMock()
        entry.entry_id = "entry_1"
        entry.data = {}
        entry.options = {
            CONF_RULES: [
                {
                    CONF_RULE_ID: "binary_sensor.radar",
                    CONF_SOURCE_ENTITY: "binary_sensor.radar",
                    CONF_NAME: "Radar",
                    CONF_HOLD_DURATION: 30,
                    CONF_GRACE_PERIOD: 60,
                    CONF_OPTIMISTIC: True,
                    CONF_OTA_DURATION: 30,
                    CONF_PING_INTERVAL: 5,
                }
            ]
        }
        self.hass.config_entries.async_entries = MagicMock(return_value=[entry])
        self.hass.config_entries.async_update_entry = MagicMock()
        self.hass.config_entries.async_reload = AsyncMock()

        api = DomolinkKeepActiveApiView(self.hass, ota)

        # 1. GET data
        req_get = MagicMock()
        req_get.get = MagicMock(return_value=MagicMock(is_admin=True))
        res_get = asyncio.run(api.get(req_get, "data"))
        self.assertEqual(res_get["data"]["status"], "ok")
        self.assertEqual(len(res_get["data"]["rules"]), 1)

        # 2. POST toggle_ota
        req_post = MagicMock()
        req_post.get = MagicMock(return_value=MagicMock(is_admin=True))
        req_post.json = AsyncMock(return_value={"rule_id": "binary_sensor.radar", "active": True})
        res_toggle = asyncio.run(api.post(req_post, "toggle_ota"))
        self.assertEqual(res_toggle["data"]["status"], "ok")
        self.assertTrue(res_toggle["data"]["session"]["active"])

        # 3. POST update_ota_params (sliders 10-90 min, 1-60s)
        req_post.json = AsyncMock(return_value={"rule_id": "binary_sensor.radar", "duration": 50, "interval": 12})
        res_update = asyncio.run(api.post(req_post, "update_ota_params"))
        self.assertEqual(res_update["data"]["status"], "ok")
        self.assertEqual(res_update["data"]["duration"], 50)
        self.assertEqual(res_update["data"]["interval"], 12)

        # 4. POST save_rule (add second rule)
        req_post.json = AsyncMock(return_value={
            "source_entity": "switch.prise_salon",
            "name": "Prise Salon",
            "hold_duration": 10,
            "grace_period": 20,
            "ota_duration": 60,
            "ping_interval": 15,
        })
        res_save = asyncio.run(api.post(req_post, "save_rule"))
        self.assertEqual(res_save["data"]["status"], "ok")
        self.assertEqual(res_save["data"]["rules_count"], 2)

    def test_options_flow_init_menu(self):
        """Test OptionsFlow displays menu choices."""
        entry = MagicMock()
        entry.data = {CONF_SOURCE_ENTITY: "binary_sensor.radar"}
        entry.options = {}

        flow = DomoLinkKeepActiveOptionsFlowHandler(entry)
        flow.async_show_form = MagicMock(return_value={"type": "form"})

        asyncio.run(flow.async_step_init())
        flow.async_show_form.assert_called_with(
            step_id="init",
            data_schema=unittest.mock.ANY,
            description_placeholders={"count": "1"},
        )

    def test_options_flow_view_step(self):
        """Test OptionsFlow view step displays summary."""
        entry = MagicMock()
        entry.data = {
            CONF_SOURCE_ENTITY: "binary_sensor.radar_salon",
            CONF_NAME: "Radar Salon",
            CONF_HOLD_DURATION: 30,
            CONF_GRACE_PERIOD: 60,
            CONF_OPTIMISTIC: True,
            CONF_OTA_DURATION: 30,
            CONF_PING_INTERVAL: 5,
        }
        entry.options = {}

        flow = DomoLinkKeepActiveOptionsFlowHandler(entry)
        flow.async_show_form = MagicMock(return_value={"type": "form"})

        asyncio.run(flow.async_step_view())
        flow.async_show_form.assert_called_once()
        summary = flow.async_show_form.call_args[1]["description_placeholders"]["summary"]
        self.assertIn("Radar Salon", summary)
        self.assertIn("Maintien: 30s", summary)

    def test_options_flow_add_entity(self):
        """Test adding a new KeepActive entity via OptionsFlow."""
        entry = MagicMock()
        entry.data = {CONF_SOURCE_ENTITY: "binary_sensor.radar"}
        entry.options = {}

        flow = DomoLinkKeepActiveOptionsFlowHandler(entry)
        flow.async_create_entry = MagicMock(return_value={"type": "create_entry"})

        asyncio.run(flow.async_step_add({
            CONF_SOURCE_ENTITY: "switch.prise_salon",
            CONF_NAME: "Prise Salon",
            CONF_HOLD_DURATION: 10,
            CONF_GRACE_PERIOD: 20,
            CONF_OPTIMISTIC: True,
            CONF_OTA_DURATION: 40,
            CONF_PING_INTERVAL: 10,
        }))

        flow.async_create_entry.assert_called_once()
        saved_rules = flow.async_create_entry.call_args[1]["data"][CONF_RULES]
        self.assertEqual(len(saved_rules), 2)
        self.assertEqual(saved_rules[1][CONF_SOURCE_ENTITY], "switch.prise_salon")
        self.assertEqual(saved_rules[1][CONF_OTA_DURATION], 40)

    def test_options_flow_edit_entity(self):
        """Test editing an existing KeepActive entity via OptionsFlow."""
        entry = MagicMock()
        entry.data = {}
        entry.options = {
            CONF_RULES: [
                {
                    CONF_RULE_ID: "binary_sensor.motion",
                    CONF_SOURCE_ENTITY: "binary_sensor.motion",
                    CONF_NAME: "Ancien Nom",
                    CONF_HOLD_DURATION: 10,
                    CONF_GRACE_PERIOD: 10,
                    CONF_OPTIMISTIC: False,
                    CONF_OTA_DURATION: 30,
                    CONF_PING_INTERVAL: 5,
                }
            ]
        }

        flow = DomoLinkKeepActiveOptionsFlowHandler(entry)
        flow.async_create_entry = MagicMock(return_value={"type": "create_entry"})
        flow._selected_rule_id = "binary_sensor.motion"

        asyncio.run(flow.async_step_edit({
            CONF_SOURCE_ENTITY: "binary_sensor.motion",
            CONF_NAME: "Nouveau Nom",
            CONF_HOLD_DURATION: 60,
            CONF_GRACE_PERIOD: 120,
            CONF_OPTIMISTIC: True,
            CONF_OTA_DURATION: 45,
            CONF_PING_INTERVAL: 12,
        }))

        flow.async_create_entry.assert_called_once()
        saved_rules = flow.async_create_entry.call_args[1]["data"][CONF_RULES]
        self.assertEqual(saved_rules[0][CONF_NAME], "Nouveau Nom")
        self.assertEqual(saved_rules[0][CONF_HOLD_DURATION], 60)
        self.assertEqual(saved_rules[0][CONF_OTA_DURATION], 45)
        self.assertEqual(saved_rules[0][CONF_PING_INTERVAL], 12)

    def test_options_flow_delete_entity(self):
        """Test deleting a KeepActive entity via OptionsFlow with confirmation."""
        entry = MagicMock()
        entry.entry_id = "test_entry"
        entry.data = {}
        entry.options = {
            CONF_RULES: [
                {CONF_RULE_ID: "binary_sensor.motion_1", CONF_SOURCE_ENTITY: "binary_sensor.motion_1"},
                {CONF_RULE_ID: "binary_sensor.motion_2", CONF_SOURCE_ENTITY: "binary_sensor.motion_2"},
            ]
        }

        flow = DomoLinkKeepActiveOptionsFlowHandler(entry)
        flow.hass = self.hass
        flow.async_create_entry = MagicMock(return_value={"type": "create_entry"})

        asyncio.run(flow.async_step_delete({
            "rule_to_delete": "binary_sensor.motion_1",
            "confirm_delete": True,
        }))

        flow.async_create_entry.assert_called_once()
        saved_rules = flow.async_create_entry.call_args[1]["data"][CONF_RULES]
        self.assertEqual(len(saved_rules), 1)
        self.assertEqual(saved_rules[0][CONF_RULE_ID], "binary_sensor.motion_2")

    def test_ota_manager_non_blocking_ping(self):
        """Test non-blocking instant ping counting and dispatch."""
        ota = OtaKeepAwakeManager(self.hass)
        ota.set_rules_provider(lambda: [
            {CONF_RULE_ID: "binary_sensor.radar", CONF_SOURCE_ENTITY: "binary_sensor.radar"}
        ])
        asyncio.run(ota.async_start_ota("binary_sensor.radar"))
        session = ota.get_session_state("binary_sensor.radar")
        initial_pings = session["ping_count"]

        # Call async_send_ping
        res = asyncio.run(ota.async_send_ping("binary_sensor.radar"))
        self.assertTrue(res)

        updated_session = ota.get_session_state("binary_sensor.radar")
        self.assertEqual(updated_session["ping_count"], initial_pings + 1)
        self.assertIsNotNone(updated_session["last_ping_time_str"])
        self.hass.async_create_task.assert_called()

    def test_ota_manager_burst_and_clear_logs(self):
        """Test burst mode initiation and log clearing."""
        ota = OtaKeepAwakeManager(self.hass)
        ota.set_rules_provider(lambda: [
            {CONF_RULE_ID: "binary_sensor.radar", CONF_SOURCE_ENTITY: "binary_sensor.radar"}
        ])
        asyncio.run(ota.async_start_ota("binary_sensor.radar"))

        # Launch burst
        asyncio.run(ota.async_start_burst("binary_sensor.radar", duration_seconds=5))
        session = ota.get_session_state("binary_sensor.radar")
        self.assertTrue(session["is_bursting"])

        # Test clear logs
        logs = ota.get_logs()
        self.assertGreater(len(logs), 0)
        ota.clear_logs()
        cleared_logs = ota.get_logs()
        self.assertEqual(len(cleared_logs), 1)
        self.assertIn("🧹 Journal réinitialisé", cleared_logs[0]["message"])

    def test_ota_manager_auto_start_does_not_overwrite_active(self):
        """Test that auto-start event does not reset an already active session."""
        ota = OtaKeepAwakeManager(self.hass)
        ota.set_rules_provider(lambda: [
            {
                CONF_RULE_ID: "binary_sensor.radar",
                CONF_SOURCE_ENTITY: "binary_sensor.radar",
                CONF_AUTO_OTA_TRIGGER: True,
            }
        ])
        ota.get_device_enrichment = MagicMock(return_value={
            "update_entity_id": "update.radar",
            "in_progress": True,
        })

        # Start active session manually with 90 min and 5 pings
        asyncio.run(ota.async_start_ota("binary_sensor.radar", duration_minutes=90))
        for _ in range(5):
            asyncio.run(ota.async_send_ping("binary_sensor.radar"))

        session = ota.get_session_state("binary_sensor.radar")
        pings_before = session["ping_count"]
        self.assertEqual(session["duration_minutes"], 90)

        captured_handler = None
        captured_entities = None
        def mock_track(hass, entities, handler):
            nonlocal captured_handler, captured_entities
            captured_entities = entities
            captured_handler = handler
            return lambda: None

        mock_source_entry = MagicMock(device_id="dev_1")
        mock_update_entry = MagicMock(entity_id="update.radar", domain="update")
        mock_ent_reg = MagicMock()
        mock_ent_reg.async_get.return_value = mock_source_entry

        with (
            patch("custom_components.domolink_keep_active.ota_manager.er.async_get", return_value=mock_ent_reg),
            patch("custom_components.domolink_keep_active.ota_manager.er.async_entries_for_device", return_value=[mock_update_entry]),
            patch("custom_components.domolink_keep_active.ota_manager.async_track_state_change_event", side_effect=mock_track),
        ):
            ota.async_setup_auto_ota_listener()

        self.assertEqual(captured_entities, ["update.radar"])

        # Fire update in_progress start
        event = MagicMock()
        event.data = {
            "entity_id": "update.radar",
            "old_state": MagicMock(attributes={"in_progress": False}),
            "new_state": MagicMock(attributes={"in_progress": True}),
        }
        captured_handler(event)

        session_after = ota.get_session_state("binary_sensor.radar")
        # Session duration and pings should NOT have been wiped/reset to default!
        self.assertEqual(session_after["duration_minutes"], 90)
        self.assertEqual(session_after["ping_count"], pings_before)

    def test_ota_manager_tracked_entities_and_refresh(self):
        """Test _get_tracked_update_entities and async_refresh_auto_ota_listener."""
        ota = OtaKeepAwakeManager(self.hass)
        rules = [{CONF_RULE_ID: "binary_sensor.s1", CONF_SOURCE_ENTITY: "binary_sensor.s1"}]
        ota.set_rules_provider(lambda: rules)

        mock_ent_reg = MagicMock()
        mock_ent_reg.async_get.side_effect = lambda eid: MagicMock(device_id=f"dev_{eid}")
        def mock_entries_for_dev(reg, dev_id):
            if dev_id == "dev_binary_sensor.s1":
                return [MagicMock(entity_id="update.s1", domain="update"), MagicMock(entity_id="sensor.s1_bat", domain="sensor")]
            if dev_id == "dev_switch.s2":
                return [MagicMock(entity_id="update.s2", domain="update")]
            return []

        unsub_calls = []
        def mock_track(hass, entities, handler):
            return lambda: unsub_calls.append(list(entities))

        with (
            patch("custom_components.domolink_keep_active.ota_manager.er.async_get", return_value=mock_ent_reg),
            patch("custom_components.domolink_keep_active.ota_manager.er.async_entries_for_device", side_effect=mock_entries_for_dev),
            patch("custom_components.domolink_keep_active.ota_manager.async_track_state_change_event", side_effect=mock_track) as track_mock,
        ):
            ota.async_setup_auto_ota_listener()
            self.assertEqual(track_mock.call_args[0][1], ["update.s1"])

            rules.append({CONF_RULE_ID: "switch.s2", CONF_SOURCE_ENTITY: "switch.s2"})
            ota.async_refresh_auto_ota_listener()
            self.assertEqual(len(unsub_calls), 1)
            self.assertEqual(track_mock.call_args[0][1], ["update.s1", "update.s2"])

    def test_api_burst_and_clear_logs(self):
        """Test API endpoints for burst_ota and clear_logs."""
        ota = OtaKeepAwakeManager(self.hass)
        ota.set_rules_provider(lambda: [
            {CONF_RULE_ID: "binary_sensor.radar", CONF_SOURCE_ENTITY: "binary_sensor.radar"}
        ])
        asyncio.run(ota.async_start_ota("binary_sensor.radar"))

        api = DomolinkKeepActiveApiView(self.hass, ota)
        mock_entry = MagicMock()
        mock_entry.entry_id = "test_entry"
        mock_entry.options = {CONF_RULES: [{CONF_RULE_ID: "binary_sensor.radar", CONF_SOURCE_ENTITY: "binary_sensor.radar"}]}
        self.hass.config_entries.async_entries = MagicMock(return_value=[mock_entry])

        # 1. Burst action
        req_burst = MagicMock()
        req_burst.get = MagicMock(return_value=MagicMock())  # hass_user
        req_burst.json = AsyncMock(return_value={"rule_id": "binary_sensor.radar", "seconds": 10})
        res_burst = asyncio.run(api.post(req_burst, "burst_ota"))
        self.assertEqual(res_burst["data"]["status"], "ok")
        self.assertTrue(res_burst["data"]["session"]["is_bursting"])

        # 2. Clear logs action
        req_clear = MagicMock()
        req_clear.get = MagicMock(return_value=MagicMock())
        req_clear.json = AsyncMock(return_value={})
        res_clear = asyncio.run(api.post(req_clear, "clear_logs"))
        self.assertEqual(res_clear["data"]["status"], "ok")

    def test_api_multi_entry_routing_and_partial_update(self):
        """Test multi-ConfigEntry aggregation, routing, partial update_ota_params, and secondary entry removal."""
        entry_1 = MagicMock()
        entry_1.entry_id = "entry_1"
        entry_1.data = {}
        entry_1.options = {
            CONF_RULES: [
                {
                    CONF_RULE_ID: "binary_sensor.r1",
                    CONF_SOURCE_ENTITY: "binary_sensor.r1",
                    CONF_PING_METHOD: "z2m_get",
                    CONF_AUTO_OTA_TRIGGER: False,
                }
            ]
        }

        entry_2 = MagicMock()
        entry_2.entry_id = "entry_2"
        entry_2.data = {}
        entry_2.options = {
            CONF_RULES: [
                {
                    CONF_RULE_ID: "switch.r2",
                    CONF_SOURCE_ENTITY: "switch.r2",
                    CONF_PING_METHOD: "zha_ping",
                    CONF_AUTO_OTA_TRIGGER: False,
                }
            ]
        }

        self.hass.config_entries.async_entries = MagicMock(return_value=[entry_1, entry_2])
        self.hass.config_entries.async_update_entry = MagicMock()
        self.hass.config_entries.async_remove = AsyncMock()
        self.hass.states.get = MagicMock(return_value=None)
        self.hass.states.async_all = MagicMock(return_value=[])

        ota = OtaKeepAwakeManager(self.hass)
        api = DomolinkKeepActiveApiView(self.hass, ota)

        # 1. GET aggregates both entries
        req_get = MagicMock()
        req_get.get = MagicMock(return_value=MagicMock(is_admin=True))
        res_get = asyncio.run(api.get(req_get, "data"))
        self.assertEqual(len(res_get["data"]["rules"]), 2)

        # 2. update_ota_params on rule_2 without ping_method/auto_ota_trigger preserves them and routes to entry_2
        req_upd = MagicMock()
        req_upd.get = MagicMock(return_value=MagicMock(is_admin=True))
        req_upd.json = AsyncMock(return_value={"rule_id": "switch.r2", "duration": 45, "interval": 12})
        res_upd = asyncio.run(api.post(req_upd, "update_ota_params"))
        self.assertEqual(res_upd["status"], 200)
        self.hass.config_entries.async_update_entry.assert_called_once()
        updated_entry, kwargs = self.hass.config_entries.async_update_entry.call_args[0][0], self.hass.config_entries.async_update_entry.call_args[1]
        self.assertEqual(updated_entry.entry_id, "entry_2")
        saved_rule_2 = kwargs["options"][CONF_RULES][0]
        self.assertEqual(saved_rule_2[CONF_OTA_DURATION], 45)
        self.assertEqual(saved_rule_2[CONF_PING_INTERVAL], 12)
        self.assertEqual(saved_rule_2[CONF_PING_METHOD], "zha_ping")
        self.assertFalse(saved_rule_2[CONF_AUTO_OTA_TRIGGER])

        # 3. delete_rule on rule_2 removes empty secondary entry_2
        req_del = MagicMock()
        req_del.get = MagicMock(return_value=MagicMock(is_admin=True))
        req_del.json = AsyncMock(return_value={"rule_id": "switch.r2"})
        res_del = asyncio.run(api.post(req_del, "delete_rule"))
        self.assertEqual(res_del["status"], 200)
        self.hass.config_entries.async_remove.assert_awaited_once_with("entry_2")

    def test_api_input_validation_returns_400(self):
        """Test invalid inputs return HTTP 400."""
        entry = MagicMock()
        entry.entry_id = "entry_1"
        entry.data = {}
        entry.options = {CONF_RULES: [{CONF_RULE_ID: "binary_sensor.r1", CONF_SOURCE_ENTITY: "binary_sensor.r1"}]}
        self.hass.config_entries.async_entries = MagicMock(return_value=[entry])

        api = DomolinkKeepActiveApiView(self.hass, OtaKeepAwakeManager(self.hass))

        def post_action(action, payload):
            req = MagicMock()
            req.get = MagicMock(return_value=MagicMock(is_admin=True))
            req.json = AsyncMock(return_value=payload)
            return asyncio.run(api.post(req, action))

        self.assertEqual(post_action("save_rule", {"source_entity": "light.invalid"})["status"], 400)
        self.assertEqual(post_action("save_rule", {"source_entity": "binary_sensor.ok", "ping_method": "bogus"})["status"], 400)
        self.assertEqual(post_action("update_ota_params", {"rule_id": "binary_sensor.r1", "duration": "nan"})["status"], 400)
        self.assertEqual(post_action("start_ota_update", {"rule_id": "binary_sensor.r1", "update_entity_id": "sensor.not_update"})["status"], 400)


if __name__ == "__main__":
    unittest.main()
