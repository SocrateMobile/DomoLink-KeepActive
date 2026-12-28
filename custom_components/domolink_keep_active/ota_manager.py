"""OTA Keep-Awake Manager for DomoLink KeepActive.

Keeps battery-powered Zigbee / wireless devices awake during firmware OTA updates
by sending periodic read/get/poll requests so the device does not drop into deep sleep.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Callable

from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .const import (
    AUTO_EXTEND_MINUTES,
    CONF_AUTO_OTA_TRIGGER,
    CONF_ON_OTA_FAILURE,
    CONF_ON_OTA_TIMEOUT,
    CONF_OTA_DURATION,
    CONF_PING_INTERVAL,
    CONF_PING_METHOD,
    CONF_RULE_ID,
    CONF_SOURCE_ENTITY,
    DEFAULT_AUTO_OTA_TRIGGER,
    DEFAULT_ON_OTA_FAILURE,
    DEFAULT_ON_OTA_TIMEOUT,
    DEFAULT_OTA_DURATION,
    DEFAULT_PING_INTERVAL,
    DEFAULT_PING_METHOD,
    DOMAIN,
    MAX_OTA_RETRIES,
    OTA_FAILURE_KEEP_ALIVE,
    OTA_FAILURE_RETRY,
    OTA_FAILURE_STOP,
    OTA_TIMEOUT_EXTEND,
    OTA_TIMEOUT_STOP,
)

_LOGGER = logging.getLogger(__name__)
_MATTER_NODE_HEX_RE = re.compile(r"deviceid_[0-9A-Fa-f]+-([0-9A-Fa-f]{16})")
_TUYA_DOMAINS = {"domolink_tuya_oem", "tuya", "localtuya", "tuya_local"}


class OtaKeepAwakeManager:
    """Manages active Keep-Awake sessions for devices undergoing OTA firmware updates."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the OTA manager."""
        self.hass = hass
        self._sessions: dict[str, dict[str, Any]] = {}
        self._logs: list[dict[str, Any]] = []
        self._update_listener: CALLBACK_TYPE | None = None
        self._rules_provider: Callable[[], list[dict[str, Any]]] | None = None

    def set_rules_provider(self, provider: Callable[[], list[dict[str, Any]]]) -> None:
        """Set callback to query currently configured rules."""
        self._rules_provider = provider

    def _get_all_rules(self) -> list[dict[str, Any]]:
        """Return all active rules across entries."""
        if self._rules_provider:
            return self._rules_provider()
        return []

    def _find_rule(self, rule_id: str) -> dict[str, Any] | None:
        """Find a rule by its rule_id or source_entity."""
        for r in self._get_all_rules():
            if r.get(CONF_RULE_ID) == rule_id or r.get(CONF_SOURCE_ENTITY) == rule_id:
                return r
        return None

    def _add_log(self, rule_id: str, message: str, level: str = "info") -> None:
        """Add an entry to the rolling OTA log (max 100 entries)."""
        log_entry = {
            "timestamp": time.time(),
            "time_str": time.strftime("%H:%M:%S"),
            "rule_id": rule_id,
            "message": message,
            "level": level,
        }
        self._logs.insert(0, log_entry)
        if len(self._logs) > 100:
            self._logs.pop()
        _LOGGER.debug("[OTA Keep-Awake %s] %s", rule_id, message)

    def get_logs(self) -> list[dict[str, Any]]:
        """Return the recent activity log."""
        return list(self._logs)

    def clear_logs(self) -> None:
        """Clear all entries from the activity log."""
        self._logs.clear()
        self._add_log("system", "🧹 Journal réinitialisé.", "info")

    def get_session_state(self, rule_id: str) -> dict[str, Any]:
        """Return the current session state for a rule."""
        session = self._sessions.get(rule_id)
        if not session or not session.get("active", False):
            return {
                "active": False,
                "remaining_seconds": 0,
                "elapsed_seconds": 0,
                "duration_minutes": DEFAULT_OTA_DURATION,
                "ping_interval": DEFAULT_PING_INTERVAL,
                "ping_count": 0,
                "last_ping_at": None,
                "last_ping_time_str": None,
                "last_ping_status": None,
                "method_used": DEFAULT_PING_METHOD,
                "is_bursting": False,
            }

        now = time.time()
        end_time = session.get("end_time", now)
        start_time = session.get("start_time", now)
        remaining = max(0, int(end_time - now))
        elapsed = max(0, int(now - start_time))
        last_ping_time_str = (
            time.strftime("%H:%M:%S", time.localtime(session["last_ping_at"]))
            if session.get("last_ping_at")
            else None
        )

        return {
            "active": True,
            "remaining_seconds": remaining,
            "elapsed_seconds": elapsed,
            "duration_minutes": session.get("duration_minutes", DEFAULT_OTA_DURATION),
            "ping_interval": session.get("ping_interval", DEFAULT_PING_INTERVAL),
            "ping_count": session.get("ping_count", 0),
            "last_ping_at": session.get("last_ping_at"),
            "last_ping_time_str": last_ping_time_str,
            "last_ping_status": session.get("last_ping_status", "success"),
            "method_used": session.get("method_used", DEFAULT_PING_METHOD),
            "auto_triggered": session.get("auto_triggered", False),
            "is_bursting": bool(session.get("is_bursting", False)),
        }

    def get_all_sessions(self) -> dict[str, dict[str, Any]]:
        """Return states of all sessions."""
        return {r_id: self.get_session_state(r_id) for r_id in self._sessions}

    async def async_start_ota(
        self,
        rule_id: str,
        duration_minutes: int | None = None,
        ping_interval: int | None = None,
        ping_method: str | None = None,
        auto_triggered: bool = False,
    ) -> dict[str, Any]:
        """Start an active Keep-Awake session for a device."""
        rule = self._find_rule(rule_id)
        source_entity = rule.get(CONF_SOURCE_ENTITY, rule_id) if rule else rule_id

        # Cancel any running timer for this rule
        self._cancel_session_timer(rule_id)

        # Resolve parameters
        dur = duration_minutes or (rule.get(CONF_OTA_DURATION) if rule else None) or DEFAULT_OTA_DURATION
        interval = ping_interval or (rule.get(CONF_PING_INTERVAL) if rule else None) or DEFAULT_PING_INTERVAL
        method = ping_method or (rule.get(CONF_PING_METHOD) if rule else None) or DEFAULT_PING_METHOD

        now = time.time()
        end_time = now + (dur * 60)

        session = {
            "rule_id": rule_id,
            "source_entity": source_entity,
            "active": True,
            "start_time": now,
            "end_time": end_time,
            "duration_minutes": dur,
            "ping_interval": interval,
            "ping_count": 0,
            "last_ping_at": None,
            "last_ping_status": "pending",
            "method_used": method,
            "auto_triggered": auto_triggered,
            "timer_cancel": None,
        }
        self._sessions[rule_id] = session

        trigger_type = "automatiquement" if auto_triggered else "manuellement"
        self._add_log(
            rule_id,
            f"⚡ Défibrillateur OTA activé {trigger_type} pour {dur} min (Pings toutes les {interval}s via {method})",
            "success",
        )

        # Execute immediate first ping
        await self.async_send_ping(rule_id)

        # Schedule subsequent periodic pings
        self._schedule_next_ping(rule_id)

        return self.get_session_state(rule_id)

    def _schedule_next_ping(self, rule_id: str) -> None:
        """Schedule the next ping callback safely on the HA event loop."""
        session = self._sessions.get(rule_id)
        if not session or not session.get("active"):
            return

        interval = session.get("ping_interval", DEFAULT_PING_INTERVAL)

        @callback
        def _timer_callback(_now: Any) -> None:
            self.hass.async_create_task(self._async_timer_step(rule_id))

        session["timer_cancel"] = async_call_later(
            self.hass,
            interval,
            _timer_callback,
        )

    async def _async_timer_step(self, rule_id: str) -> None:
        """Step execution called by async_call_later."""
        session = self._sessions.get(rule_id)
        if not session or not session.get("active"):
            return

        now = time.time()
        if now >= session.get("end_time", now):
            rule = self._find_rule(rule_id)
            on_timeout = (
                rule.get(CONF_ON_OTA_TIMEOUT, DEFAULT_ON_OTA_TIMEOUT)
                if rule
                else DEFAULT_ON_OTA_TIMEOUT
            )
            source = session.get("source_entity", rule_id)
            enrich = self.get_device_enrichment(source)

            # Check if OTA update is still in progress
            if enrich.get("in_progress") and on_timeout == OTA_TIMEOUT_EXTEND:
                session["end_time"] = now + (AUTO_EXTEND_MINUTES * 60)
                session["duration_minutes"] = (
                    session.get("duration_minutes", DEFAULT_OTA_DURATION) + AUTO_EXTEND_MINUTES
                )
                pct_str = (
                    f" ({enrich.get('update_percentage')}%)"
                    if enrich.get("update_percentage") is not None
                    else ""
                )
                self._add_log(
                    rule_id,
                    f"⏳ Temps initial écoulé mais transfert OTA toujours en cours{pct_str} : prolongation automatique de +{AUTO_EXTEND_MINUTES} min !",
                    "warning",
                )
                self._schedule_next_ping(rule_id)
                return

            self.async_stop_ota(rule_id, reason="durée de session écoulée")
            return

        await self.async_send_ping(rule_id)
        self._schedule_next_ping(rule_id)

    def async_extend_session(self, rule_id: str, minutes: int = AUTO_EXTEND_MINUTES) -> dict[str, Any]:
        """Manually extend an active OTA session by N minutes."""
        session = self._sessions.get(rule_id)
        if not session or not session.get("active"):
            return self.get_session_state(rule_id)

        now = time.time()
        cur_end = session.get("end_time", now)
        base = max(cur_end, now)
        session["end_time"] = base + (minutes * 60)
        session["duration_minutes"] = session.get("duration_minutes", DEFAULT_OTA_DURATION) + minutes
        self._add_log(
            rule_id,
            f"➕ Session prolongée manuellement de +{minutes} min",
            "info",
        )
        return self.get_session_state(rule_id)

    def async_stop_ota(self, rule_id: str, reason: str = "manuel") -> dict[str, Any]:
        """Stop an active Keep-Awake session."""
        session = self._sessions.get(rule_id)
        if session:
            self._cancel_session_timer(rule_id)
            session["active"] = False
            count = session.get("ping_count", 0)
            self._add_log(
                rule_id,
                f"🛑 Défibrillateur OTA désactivé ({reason}). Total pings envoyés: {count}",
                "info",
            )
        return self.get_session_state(rule_id)

    def _cancel_session_timer(self, rule_id: str) -> None:
        """Cancel the active timer for a session."""
        session = self._sessions.get(rule_id)
        if session and session.get("timer_cancel"):
            try:
                session["timer_cancel"]()
            except Exception:
                pass
            session["timer_cancel"] = None

    async def async_send_ping(self, rule_id: str, is_burst: bool = False) -> bool:
        """Send a single Keep-Awake wakeup request to the device in a non-blocking way."""
        session = self._sessions.get(rule_id)
        source_entity = (
            session.get("source_entity")
            if session
            else (self._find_rule(rule_id) or {}).get(CONF_SOURCE_ENTITY, rule_id)
        )
        method = session.get("method_used", DEFAULT_PING_METHOD) if session else DEFAULT_PING_METHOD

        # 1. Update session state and log immediately (instant UI feedback)
        if session:
            session["ping_count"] = session.get("ping_count", 0) + 1
            session["last_ping_at"] = time.time()
            session["last_ping_status"] = "pending"

        ping_num = session.get("ping_count", 1) if session else 1
        prefix = "🔥 Salve" if is_burst else "⚡ Impulsion"
        self._add_log(
            rule_id,
            f"{prefix} #{ping_num} envoyée à {source_entity} ({method})",
            "debug",
        )

        # 2. Dispatch actual radio ping in background task so UI / API call is instantaneous
        self.hass.async_create_task(
            self._async_dispatch_radio_ping(rule_id, source_entity, method)
        )
        return True

    async def _async_dispatch_radio_ping(
        self, rule_id: str, source_entity: str, method: str
    ) -> bool:
        """Dispatch radio packet to keep Zigbee/device awake with a strict timeout."""
        session = self._sessions.get(rule_id)
        success = False

        try:
            # 1. ZHA Zigbee cluster command (Identify Query / Read)
            if method in ("zha_ping", "auto"):
                zha_ieee = self._resolve_zha_ieee(source_entity)
                if zha_ieee and self.hass.services.has_service("zha", "issue_zigbee_cluster_command"):
                    try:
                        # Cluster 3 (Identify) Command 1 is Identify Query (safe query)
                        # We use a short timeout of 3.5s so HA never hangs or warns
                        async with asyncio.timeout(3.5):
                            await self.hass.services.async_call(
                                "zha",
                                "issue_zigbee_cluster_command",
                                {
                                    "ieee": zha_ieee,
                                    "endpoint_id": 1,
                                    "cluster_id": 3,
                                    "cluster_type": "in",
                                    "command": 1,
                                    "command_type": "server",
                                    "params": {},
                                },
                                blocking=True,
                            )
                        success = True
                    except Exception as zha_err:
                        err_str = str(zha_err)
                        # An UNSUP_CLUSTER_COMMAND or status 129 response proves the device is awake!
                        if "UNSUP_CLUSTER_COMMAND" in err_str or "129" in err_str or "unsupported" in err_str.lower():
                            _LOGGER.debug("ZHA ping acquitté par l'appareil: %s", zha_err)
                            success = True
                        else:
                            _LOGGER.debug("ZHA ping: %s", zha_err)

            # 2. Zigbee2MQTT MQTT get ping
            if not success and method in ("z2m_get", "auto") and self.hass.services.has_service("mqtt", "publish"):
                z2m_name = self._resolve_z2m_device_name(source_entity)
                if z2m_name:
                    try:
                        await self.hass.services.async_call(
                            "mqtt",
                            "publish",
                            {
                                "topic": f"zigbee2mqtt/{z2m_name}/get",
                                "payload": '{"state": ""}',
                            },
                            blocking=False,
                        )
                        success = True
                    except Exception as mqtt_err:
                        _LOGGER.debug("MQTT ping error: %s", mqtt_err)

            # 3. Matter / Thread native ping (via DomoLink Matter WS client if installed, else update_entity)
            if not success and method in ("matter_ping", "auto"):
                matter_node_id = self._resolve_matter_node_id(source_entity)
                if matter_node_id is not None:
                    try:
                        dm_data = (self.hass.data or {}).get("domolink_matter") or {}
                        dm_coord = next(
                            (v for v in dm_data.values() if hasattr(v, "client") and hasattr(v.client, "async_ping_node")),
                            None,
                        )
                        if dm_coord is not None:
                            async with asyncio.timeout(5.0):
                                await dm_coord.client.async_ping_node(matter_node_id, attempts=1)
                            success = True
                    except Exception as matter_err:
                        _LOGGER.debug("Matter native ping error on node #%s: %s", matter_node_id, matter_err)
                    if not success and self.hass.services.has_service("homeassistant", "update_entity"):
                        try:
                            await self.hass.services.async_call(
                                "homeassistant",
                                "update_entity",
                                {ATTR_ENTITY_ID: source_entity},
                                blocking=False,
                            )
                            success = True
                        except Exception as ha_err:
                            _LOGGER.debug("Matter update_entity fallback error: %s", ha_err)

            # 4. Tuya / DomoLink Tuya OEM / LocalTuya poll
            if not success and method in ("tuya_poll", "auto"):
                if self._is_tuya_device(source_entity):
                    try:
                        tuya_data = (self.hass.data or {}).get("domolink_tuya_oem") or {}
                        for val in tuya_data.values():
                            if hasattr(val, "async_request_refresh"):
                                await val.async_request_refresh()
                                success = True
                                break
                    except Exception as tuya_err:
                        _LOGGER.debug("Tuya OEM refresh error: %s", tuya_err)
                    if self.hass.services.has_service("homeassistant", "update_entity"):
                        try:
                            await self.hass.services.async_call(
                                "homeassistant",
                                "update_entity",
                                {ATTR_ENTITY_ID: source_entity},
                                blocking=False,
                            )
                            success = True
                        except Exception as ha_err:
                            _LOGGER.debug("Tuya update_entity error: %s", ha_err)

            # 5. Z-Wave JS native ping
            if not success and method in ("zwave_ping", "auto"):
                if self._is_zwave_device(source_entity) and self.hass.services.has_service("zwave_js", "ping"):
                    try:
                        await self.hass.services.async_call(
                            "zwave_js",
                            "ping",
                            {ATTR_ENTITY_ID: source_entity},
                            blocking=False,
                        )
                        success = True
                    except Exception as zw_err:
                        _LOGGER.debug("Z-Wave JS ping error: %s", zw_err)

            # 6. Universal HA update_entity fallback (ESPHome, Shelly, BLE, HomeKit, SwitchBot, generic HA)
            if not success or method == "ha_update":
                if self.hass.services.has_service("homeassistant", "update_entity"):
                    try:
                        await self.hass.services.async_call(
                            "homeassistant",
                            "update_entity",
                            {ATTR_ENTITY_ID: source_entity},
                            blocking=False,
                        )
                        success = True
                    except Exception as ha_err:
                        _LOGGER.debug("HA update_entity error: %s", ha_err)

            if session:
                session["last_ping_status"] = "success" if success else "failed"

            return success

        except Exception as err:
            _LOGGER.debug("Exception pendant le dispatch radio ping sur %s: %s", source_entity, err)
            if session:
                session["last_ping_status"] = "failed"
            return False

    async def async_start_burst(self, rule_id: str, duration_seconds: int = 15) -> dict[str, Any]:
        """Fire a rapid burst of pings (1 ping/sec) for N seconds to wake up sleepy sensors."""
        session = self._sessions.get(rule_id)
        if not session or not session.get("active"):
            session = await self.async_start_ota(rule_id)

        if session.get("is_bursting"):
            return self.get_session_state(rule_id)

        session["is_bursting"] = True
        self._add_log(
            rule_id,
            f"🔥 Lancement d'une salve de réveil rapide ({duration_seconds}s à 1 ping/s)... Appuyez sur le bouton du capteur !",
            "warning",
        )

        async def _run_burst():
            try:
                for _ in range(duration_seconds):
                    if not session.get("active"):
                        break
                    await self.async_send_ping(rule_id, is_burst=True)
                    await asyncio.sleep(1.0)
            except Exception as burst_err:
                _LOGGER.debug("Erreur burst: %s", burst_err)
            finally:
                session["is_bursting"] = False
                if session.get("active"):
                    self._add_log(
                        rule_id,
                        f"✅ Salve terminée. Maintien régulier actif toutes les {session.get('ping_interval')}s.",
                        "info",
                    )

        self.hass.async_create_task(_run_burst())
        return self.get_session_state(rule_id)

    def _resolve_zha_ieee(self, entity_id: str) -> str | None:
        """Resolve ZHA IEEE address from Home Assistant registries."""
        try:
            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)

            entry = ent_reg.async_get(entity_id)
            if entry and entry.device_id:
                device = dev_reg.async_get(entry.device_id)
                if device:
                    for domain, identifier in device.identifiers:
                        if domain == "zha":
                            return identifier
        except Exception:
            pass
        return None

    def _resolve_matter_node_id(self, entity_id: str) -> int | None:
        """Resolve Matter node_id from Home Assistant registries."""
        try:
            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)
            entry = ent_reg.async_get(entity_id)
            if entry and entry.device_id:
                device = dev_reg.async_get(entry.device_id)
                if device:
                    for domain, identifier in device.identifiers or ():
                        if domain == "matter":
                            m = _MATTER_NODE_HEX_RE.search(str(identifier))
                            if m:
                                return int(m.group(1), 16)
        except Exception:
            pass
        return None

    def _is_tuya_device(self, entity_id: str) -> bool:
        """Return True if entity belongs to Tuya / DomoLink Tuya OEM / LocalTuya."""
        try:
            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)
            entry = ent_reg.async_get(entity_id)
            if entry and entry.device_id:
                device = dev_reg.async_get(entry.device_id)
                if device:
                    for domain, _ in device.identifiers or ():
                        if str(domain) in _TUYA_DOMAINS:
                            return True
        except Exception:
            pass
        return False

    def _is_zwave_device(self, entity_id: str) -> bool:
        """Return True if entity belongs to Z-Wave JS."""
        try:
            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)
            entry = ent_reg.async_get(entity_id)
            if entry and entry.device_id:
                device = dev_reg.async_get(entry.device_id)
                if device:
                    for domain, _ in device.identifiers or ():
                        if domain == "zwave_js":
                            return True
        except Exception:
            pass
        return False

    def _detect_protocol(self, device: Any) -> tuple[str, str]:
        """Detect normalized protocol code and human label from device identifiers."""
        if not device:
            return ("ha", "Home Assistant")
        for domain, identifier in getattr(device, "identifiers", None) or ():
            dom = str(domain)
            ident = str(identifier)
            if dom == "zha":
                return ("zha", "Zigbee (ZHA)")
            if dom == "mqtt" or "zigbee2mqtt" in ident:
                return ("z2m", "Zigbee2MQTT")
            if dom == "matter":
                return ("matter", "Matter / Thread")
            if dom in _TUYA_DOMAINS:
                return ("tuya", "Tuya / OEM")
            if dom == "zwave_js":
                return ("zwave", "Z-Wave JS")
            if dom == "esphome":
                return ("esphome", "ESPHome")
            if dom == "shelly":
                return ("shelly", "Shelly")
            if dom in ("bthome", "bluetooth", "switchbot"):
                return ("ble", "Bluetooth / BLE")
            if dom == "homekit_controller":
                return ("homekit", "HomeKit")
        return ("ha", "Home Assistant")

    def _resolve_z2m_device_name(self, entity_id: str) -> str | None:
        """Resolve Zigbee2MQTT friendly name from Home Assistant registries."""
        try:
            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)

            entry = ent_reg.async_get(entity_id)
            if entry and entry.device_id:
                device = dev_reg.async_get(entry.device_id)
                if device:
                    for domain, identifier in device.identifiers:
                        if domain == "mqtt" or "zigbee2mqtt" in identifier:
                            return identifier.replace("zigbee2mqtt_", "")
                    return None
        except Exception:
            pass
        return None

    def get_device_enrichment(self, source_entity_id: str) -> dict[str, Any]:
        """Retrieve battery, signal (LQI), and update.* entity for a device."""
        enrichment: dict[str, Any] = {
            "battery_level": None,
            "linkquality": None,
            "update_entity_id": None,
            "update_available": False,
            "installed_version": None,
            "latest_version": None,
            "in_progress": False,
            "update_percentage": None,
            "is_zha": False,
            "protocol": "ha",
            "protocol_label": "Home Assistant",
        }

        try:
            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)

            entry = ent_reg.async_get(source_entity_id)
            if not entry or not entry.device_id:
                return enrichment

            device_id = entry.device_id
            device = dev_reg.async_get(device_id)
            if device:
                proto_code, proto_label = self._detect_protocol(device)
                enrichment["protocol"] = proto_code
                enrichment["protocol_label"] = proto_label
                enrichment["is_zha"] = proto_code == "zha"

            # Scan entities on the same device
            for e_entry in er.async_entries_for_device(ent_reg, device_id):
                e_id = e_entry.entity_id

                state = self.hass.states.get(e_id)
                if not state:
                    continue

                # Battery
                if (
                    e_entry.domain == "sensor"
                    and (
                        state.attributes.get("device_class") == "battery"
                        or e_id.endswith("_battery")
                    )
                ):
                    try:
                        enrichment["battery_level"] = int(float(state.state))
                    except (ValueError, TypeError):
                        pass

                # Signal strength / Linkquality
                if (
                    e_entry.domain == "sensor"
                    and (
                        state.attributes.get("device_class") == "signal_strength"
                        or "linkquality" in e_id
                        or "lqi" in e_id
                    )
                ):
                    try:
                        enrichment["linkquality"] = int(float(state.state))
                    except (ValueError, TypeError):
                        pass

                # Update entity
                if e_entry.domain == "update":
                    enrichment["update_entity_id"] = e_id
                    enrichment["installed_version"] = state.attributes.get("installed_version")
                    enrichment["latest_version"] = state.attributes.get("latest_version")
                    raw_in_progress = state.attributes.get("in_progress", False)
                    enrichment["in_progress"] = bool(raw_in_progress)
                    enrichment["update_available"] = state.state == "on"

                    raw_pct = state.attributes.get("update_percentage")
                    if (
                        raw_pct is None
                        and isinstance(raw_in_progress, (int, float))
                        and not isinstance(raw_in_progress, bool)
                    ):
                        raw_pct = raw_in_progress
                    try:
                        enrichment["update_percentage"] = (
                            round(float(raw_pct), 1) if raw_pct is not None else None
                        )
                    except (ValueError, TypeError):
                        enrichment["update_percentage"] = None

        except Exception as exc:
            _LOGGER.debug("Erreur enrichment pour %s: %s", source_entity_id, exc)

        return enrichment

    def _get_tracked_update_entities(self) -> list[str]:
        """Return sorted, deduplicated list of update.* entities associated with configured rules."""
        tracked: set[str] = set()
        try:
            ent_reg = er.async_get(self.hass)
            for rule in self._get_all_rules():
                source = rule.get(CONF_SOURCE_ENTITY, "")
                if not source:
                    continue
                entry = ent_reg.async_get(source)
                if not entry or not entry.device_id:
                    continue
                for dev_entry in er.async_entries_for_device(ent_reg, entry.device_id):
                    if dev_entry.domain == "update":
                        tracked.add(dev_entry.entity_id)
        except Exception as exc:
            _LOGGER.debug("Erreur résolution des entités update.*: %s", exc)
        return sorted(tracked)

    def async_refresh_auto_ota_listener(self) -> None:
        """Refresh the auto-OTA listener when rules or entries change."""
        self.async_setup_auto_ota_listener()

    def async_setup_auto_ota_listener(self) -> None:
        """Listen to state change events from update.* entities to auto-trigger Keep-Awake."""
        if self._update_listener:
            try:
                self._update_listener()
            except Exception:
                pass
            self._update_listener = None

        tracked_entities = self._get_tracked_update_entities()
        if not tracked_entities:
            return

        def _safe_float(val: Any) -> float | None:
            if val is None:
                return None
            try:
                return float(val)
            except (ValueError, TypeError):
                return None

        @callback
        def _handle_update_event(event: Event) -> None:
            entity_id = event.data.get("entity_id", "")
            if not entity_id.startswith("update."):
                return

            new_state = event.data.get("new_state")
            if not new_state:
                return

            new_in_progress = bool(new_state.attributes.get("in_progress", False))
            old_state = event.data.get("old_state")
            old_in_progress = bool(old_state.attributes.get("in_progress", False)) if old_state else False

            # Check update percentage and versions
            new_pct = _safe_float(new_state.attributes.get("update_percentage"))
            old_pct = _safe_float(old_state.attributes.get("update_percentage")) if old_state else None
            installed_ver = new_state.attributes.get("installed_version")
            latest_ver = new_state.attributes.get("latest_version")

            is_completed = (
                (
                    not new_in_progress
                    and old_in_progress
                    and (
                        new_state.state == "off"
                        or (installed_ver and installed_ver == latest_ver)
                        or (old_pct is not None and old_pct >= 99.0)
                    )
                )
                or (new_pct is not None and new_pct >= 100.0 and not new_in_progress)
            )

            # Check if this update entity belongs to one of our rules
            for rule in self._get_all_rules():
                source = rule.get(CONF_SOURCE_ENTITY, "")
                enrichment = self.get_device_enrichment(source)
                if enrichment.get("update_entity_id") == entity_id:
                    rule_id = rule.get(CONF_RULE_ID, source)
                    session = self.get_session_state(rule_id)

                    # 1. Stop unconditionally if update is 100% completed / deployed
                    if is_completed and session.get("active"):
                        self._add_log(
                            rule_id,
                            f"🎉 Déploiement firmware terminé avec succès (100%) sur {entity_id} ! Arrêt automatique du défibrillateur.",
                            "success",
                        )
                        self.async_stop_ota(rule_id, reason="mise à jour terminée (100%)")
                        continue

                    # 2. Handle update failure / cancellation (not completed)
                    if not new_in_progress and old_in_progress and not is_completed and session.get("active"):
                        on_failure = rule.get(CONF_ON_OTA_FAILURE, DEFAULT_ON_OTA_FAILURE)
                        raw_session = self._sessions.get(rule_id, {})

                        if on_failure == OTA_FAILURE_STOP:
                            self._add_log(
                                rule_id,
                                f"🛑 Échec ou interruption de la mise à jour sur {entity_id}. Arrêt du défibrillateur (comportement configuré).",
                                "warning",
                            )
                            self.async_stop_ota(rule_id, reason="échec de la mise à jour (arrêt configuré)")
                            continue

                        elif on_failure == OTA_FAILURE_RETRY:
                            retries = raw_session.get("retry_count", 0)
                            if retries < MAX_OTA_RETRIES:
                                raw_session["retry_count"] = retries + 1
                                self._add_log(
                                    rule_id,
                                    f"⚠️ Échec du transfert sur {entity_id}. Relance automatique #{raw_session['retry_count']}/{MAX_OTA_RETRIES} dans 10 secondes...",
                                    "warning",
                                )

                                @callback
                                def _delayed_retry(_now: Any) -> None:
                                    self.hass.async_create_task(
                                        self.hass.services.async_call(
                                            "update",
                                            "install",
                                            {ATTR_ENTITY_ID: entity_id},
                                            blocking=False,
                                        )
                                    )

                                async_call_later(self.hass, 10, _delayed_retry)
                            else:
                                self._add_log(
                                    rule_id,
                                    f"❌ Nombre maximal de relances ({MAX_OTA_RETRIES}) atteint sur {entity_id}. Arrêt du défibrillateur.",
                                    "warning",
                                )
                                self.async_stop_ota(rule_id, reason="échec après tentatives max")
                            continue

                        else:  # OTA_FAILURE_KEEP_ALIVE (default)
                            self._add_log(
                                rule_id,
                                f"⚠️ Échec ou mise en pause de la mise à jour sur {entity_id}. Le Défibrillateur reste ACTIF pour vous permettre de réveiller le capteur et relancer.",
                                "warning",
                            )

                    # 3. Auto-start on update launch if enabled in rule
                    if rule.get(CONF_AUTO_OTA_TRIGGER, DEFAULT_AUTO_OTA_TRIGGER):
                        if new_in_progress and not old_in_progress:
                            if not session.get("active"):
                                self._add_log(
                                    rule_id,
                                    f"🔔 Détection automatique de mise à jour firmware en cours sur {entity_id} !",
                                    "info",
                                )
                                async def _auto_start_and_burst(target_rule_id=rule_id):
                                    await self.async_start_ota(target_rule_id, auto_triggered=True)
                                    await self.async_start_burst(target_rule_id, duration_seconds=15)

                                self.hass.async_create_task(_auto_start_and_burst())
                            else:
                                _LOGGER.debug(
                                    "Mise à jour en cours sur %s mais session OTA déjà active pour %s",
                                    entity_id,
                                    rule_id,
                                )

        self._update_listener = async_track_state_change_event(
            self.hass,
            tracked_entities,
            _handle_update_event,
        )

    def async_stop_all(self) -> None:
        """Cancel all active sessions and listeners on unload."""
        for rule_id in list(self._sessions.keys()):
            self._cancel_session_timer(rule_id)
        self._sessions.clear()

        if self._update_listener:
            self._update_listener()
            self._update_listener = None
