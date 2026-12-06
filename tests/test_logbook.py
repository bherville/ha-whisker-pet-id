"""Unit tests for Home Assistant Logbook descriptions and Context propagation."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
import sys
import types
from types import SimpleNamespace
import unittest
import uuid


def _ensure_stubs() -> None:
    """Install minimal Home Assistant stubs (including components.logbook & helpers)."""
    if "aiohttp" not in sys.modules:
        aiohttp = types.ModuleType("aiohttp")

        class ClientError(Exception):
            pass

        class ClientResponseError(ClientError):
            def __init__(self, status: int = 400, message: str = "Bad Request") -> None:
                super().__init__(message)
                self.status = status
                self.message = message

        aiohttp.ClientError = ClientError
        aiohttp.ClientResponseError = ClientResponseError
        sys.modules["aiohttp"] = aiohttp

    if "homeassistant" not in sys.modules:
        sys.modules["homeassistant"] = types.ModuleType("homeassistant")
    if "homeassistant.config_entries" not in sys.modules:
        ha_ce = types.ModuleType("homeassistant.config_entries")
        ha_ce.ConfigEntry = type("ConfigEntry", (), {})
        ha_ce.ConfigEntryState = SimpleNamespace(LOADED="loaded")
        sys.modules["homeassistant.config_entries"] = ha_ce

    if "homeassistant.core" not in sys.modules:
        ha_core = types.ModuleType("homeassistant.core")
        sys.modules["homeassistant.core"] = ha_core
    else:
        ha_core = sys.modules["homeassistant.core"]
    if not hasattr(ha_core, "HomeAssistant"):
        ha_core.HomeAssistant = type("HomeAssistant", (), {})
    if not hasattr(ha_core, "Event"):
        ha_core.Event = type("Event", (), {})
    if not hasattr(ha_core, "CALLBACK_TYPE"):
        ha_core.CALLBACK_TYPE = object
    if not hasattr(ha_core, "callback"):
        ha_core.callback = lambda fn: fn

    class Context:
        def __init__(self, user_id: str | None = None, parent_id: str | None = None) -> None:
            self.id = uuid.uuid4().hex
            self.user_id = user_id
            self.parent_id = parent_id

    ha_core.Context = Context

    if "homeassistant.exceptions" not in sys.modules:
        ha_exc = types.ModuleType("homeassistant.exceptions")
        ha_exc.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
        sys.modules["homeassistant.exceptions"] = ha_exc

    if "homeassistant.components" not in sys.modules:
        sys.modules["homeassistant.components"] = types.ModuleType("homeassistant.components")
    if "homeassistant.components.logbook" not in sys.modules:
        ha_lb = types.ModuleType("homeassistant.components.logbook")
        ha_lb.LOGBOOK_ENTRY_DOMAIN = "domain"
        ha_lb.LOGBOOK_ENTRY_ENTITY_ID = "entity_id"
        ha_lb.LOGBOOK_ENTRY_ICON = "icon"
        ha_lb.LOGBOOK_ENTRY_MESSAGE = "message"
        ha_lb.LOGBOOK_ENTRY_NAME = "name"
        sys.modules["homeassistant.components.logbook"] = ha_lb

    if "homeassistant.helpers" not in sys.modules:
        sys.modules["homeassistant.helpers"] = types.ModuleType("homeassistant.helpers")
    for mod_name, attrs in (
        ("homeassistant.helpers.entity_registry", {}),
        (
            "homeassistant.helpers.event",
            {
                "async_call_later": lambda *args, **kwargs: (lambda: None),
                "async_track_state_change_event": lambda *args, **kwargs: (lambda: None),
                "async_track_time_change": lambda *args, **kwargs: (lambda: None),
            },
        ),
        (
            "homeassistant.helpers.storage",
            {
                "Store": type(
                    "Store",
                    (),
                    {
                        "__init__": lambda self, hass, version, key: None,
                        "async_load": lambda self: None,
                        "async_save": lambda self, data: None,
                    },
                )
            },
        ),
    ):
        if mod_name not in sys.modules:
            mod = types.ModuleType(mod_name)
            for k, v in attrs.items():
                setattr(mod, k, v)
            sys.modules[mod_name] = mod

    if "homeassistant.helpers.update_coordinator" not in sys.modules:
        ha_uc = types.ModuleType("homeassistant.helpers.update_coordinator")

        class _DataUpdateCoordinator:
            def __class_getitem__(cls, item):
                return cls

            def __init__(self, hass, logger, *, config_entry=None, name=None, update_interval=None):
                self.hass = hass
                self.logger = logger
                self.config_entry = config_entry
                self.name = name
                self.update_interval = update_interval
                self.data = None

        ha_uc.DataUpdateCoordinator = _DataUpdateCoordinator
        ha_uc.UpdateFailed = type("UpdateFailed", (Exception,), {})
        sys.modules["homeassistant.helpers.update_coordinator"] = ha_uc

    if "custom_components" not in sys.modules:
        cc = types.ModuleType("custom_components")
        cc.__path__ = [str(Path(__file__).resolve().parent.parent / "custom_components")]
        sys.modules["custom_components"] = cc
    if "custom_components.ha_whisker_pet_id" not in sys.modules:
        pkg_dir = (
            Path(__file__).resolve().parent.parent
            / "custom_components"
            / "ha_whisker_pet_id"
        )
        pkg = types.ModuleType("custom_components.ha_whisker_pet_id")
        pkg.__path__ = [str(pkg_dir)]
        sys.modules["custom_components.ha_whisker_pet_id"] = pkg


_ensure_stubs()
const = importlib.import_module("custom_components.ha_whisker_pet_id.const")
logbook_mod = importlib.import_module("custom_components.ha_whisker_pet_id.logbook")
coord_mod = importlib.import_module("custom_components.ha_whisker_pet_id.coordinator")
alert_mod = importlib.import_module("custom_components.ha_whisker_pet_id.alert_history")
ai_log_mod = importlib.import_module("custom_components.ha_whisker_pet_id.ai_log")


class TestLogbookDescriptions(unittest.TestCase):
    """Tests for logbook.async_describe_events and coordinator cause builders."""

    def test_describe_all_three_event_types(self) -> None:
        registered: dict[str, tuple[str, object]] = {}

        def _describe(domain: str, event_type: str, cb) -> None:
            registered[event_type] = (domain, cb)

        logbook_mod.async_describe_events(SimpleNamespace(), _describe)

        self.assertIn(const.EVENT_HEALTH_ACTIVITY, registered)
        self.assertIn(const.EVENT_ALERT, registered)
        self.assertIn(const.EVENT_AI_LOG, registered)

        _, health_cb = registered[const.EVENT_HEALTH_ACTIVITY]
        h_out = health_cb(
            SimpleNamespace(
                data={
                    "entity_id": "sensor.ha_whisker_pet_id_lexi_health_summary",
                    "pet": "Lexi",
                    "status": "alert",
                    "previous_status": "watch",
                    "name": "3 quick visits in 14 min (2 no waste) (watch → alert)",
                    "message": "Repeat-Visit Cluster: Lexi is watch → alert — 3 quick visits in 14 min",
                }
            )
        )
        self.assertEqual(h_out["domain"], const.DOMAIN)
        self.assertEqual(h_out["entity_id"], "sensor.ha_whisker_pet_id_lexi_health_summary")
        self.assertEqual(h_out["icon"], "mdi:alert-circle-outline")
        self.assertIn("3 quick visits", h_out["name"])
        self.assertIn("Repeat-Visit Cluster", h_out["message"])

        _, alert_cb = registered[const.EVENT_ALERT]
        a_out = alert_cb(
            SimpleNamespace(
                data={
                    "action": "opened",
                    "source": "health_cluster",
                    "severity": "alert",
                    "pets": ["Lexi"],
                    "headline": "3 quick visits in 14 min (2 with no waste)",
                    "entity_id": "sensor.ha_whisker_pet_id_alert_history",
                }
            )
        )
        self.assertEqual(a_out["icon"], "mdi:bell-alert-outline")
        self.assertIn("Repeat Visits opened (Lexi)", a_out["name"])
        self.assertEqual(a_out["entity_id"], "sensor.ha_whisker_pet_id_alert_history")

        _, ai_cb = registered[const.EVENT_AI_LOG]
        ai_out = ai_cb(
            SimpleNamespace(
                data={
                    "category": "fix_mismatches",
                    "title": "Fix Mismatches scanned 12 visits",
                    "summary": "Reassigned 1 visit to Oreo via AI Vision",
                    "pet": "Oreo",
                    "entity_id": "sensor.ha_whisker_pet_id_ai_activity_log",
                }
            )
        )
        self.assertEqual(ai_out["icon"], "mdi:text-box-search-outline")
        self.assertEqual(ai_out["name"], "Fix Mismatches: Fix Mismatches scanned 12 visits (Oreo)")
        self.assertEqual(ai_out["message"], "Reassigned 1 visit to Oreo via AI Vision")
        self.assertEqual(ai_out["entity_id"], "sensor.ha_whisker_pet_id_ai_activity_log")

    def test_cause_builders_cover_cluster_absence_and_drift(self) -> None:
        name, msg = coord_mod._build_pet_activity_cause(
            "Lexi",
            {
                "clusters": [{"count": 4, "duration_minutes": 18, "zero_waste_count": 3}],
                "absence_alert": False,
                "weight_drift_alert": False,
            },
            {"status": "alert", "summary": "Possible straining or urinary frequency"},
            "watch",
            "alert",
            {"trigger": "cluster_alert", "generation_mode": "gemini"},
        )
        self.assertLessEqual(len(name), 140)
        self.assertIn("4 quick visits in 18 min (3 no waste)", name)
        self.assertIn("watch → alert", name)
        self.assertIn("Possible straining", msg)

        abs_name, _ = coord_mod._build_pet_activity_cause(
            "Oreo",
            {"absence_alert": True, "hours_since_last_visit": 34.2},
            {"status": "watch", "summary": "No visits since yesterday"},
            "normal",
            "watch",
            {"trigger": "refresh", "absence_alert_hours": 30, "generation_mode": "fallback"},
        )
        self.assertIn("no visit for 34.2h (limit 30h)", abs_name)

        drift_name, _ = coord_mod._build_pet_activity_cause(
            "Milo",
            {
                "weight_drift_alert": True,
                "weight_drift_pct": -9.5,
                "baseline_weight_lbs": 12.4,
            },
            {"status": "watch", "summary": "Weight trending down"},
            "normal",
            "watch",
            {"trigger": "refresh", "generation_mode": "fallback"},
        )
        self.assertIn("weight drift -9.5% vs 12.4 lb", drift_name)


class TestContextPropagation(unittest.IsolatedAsyncioTestCase):
    """Verify coordinator & managers emit Context cleanly without leaking into JSON."""

    def test_coordinator_context_emission_and_json_safety(self) -> None:
        fired: list[tuple[str, dict, object]] = []

        hass = SimpleNamespace(
            bus=SimpleNamespace(
                async_fire=lambda ev_type, data, context=None: fired.append(
                    (ev_type, data, context)
                )
            )
        )
        entry = SimpleNamespace(entry_id="test_entry", options={})
        hc = coord_mod.WhiskerHealthCoordinator(hass, entry)
        hc.register_household_entity_id("sensor.ha_whisker_pet_id_health_summary")
        hc.register_pet_entity_id("Lexi", "sensor.ha_whisker_pet_id_lexi_health_summary")

        # 1. Startup never fires events
        startup_report = {
            "trigger": "startup",
            "generation_mode": "fallback",
            "overall_status": "normal",
            "pet_summaries": {"Lexi": {"status": "normal", "summary": "Normal"}},
            "pets": {"Lexi": {}},
        }
        hc._emit_health_activity_contexts(None, startup_report)
        self.assertEqual(fired, [])
        self.assertIsNone(hc.get_household_context())
        self.assertIsNone(hc.get_pet_context("Lexi"))

        # 2. Quiet unchanged refresh poll does not spam Logbook
        quiet_refresh = {
            "trigger": "refresh",
            "generation_mode": "fallback",
            "overall_status": "normal",
            "pet_summaries": {"Lexi": {"status": "normal", "summary": "Normal"}},
            "pets": {"Lexi": {}},
        }
        hc._emit_health_activity_contexts(startup_report, quiet_refresh)
        self.assertEqual(fired, [])

        # 3. Elevation to alert emits matching Contexts & leaves report JSON-safe
        alert_report = {
            "trigger": "cluster_alert",
            "generation_mode": "gemini",
            "overall_status": "alert",
            "alert_pets": ["Lexi"],
            "headline": "Lexi had 3 quick visits in 12 minutes",
            "clusters": [{"pet_name": "Lexi", "count": 3, "duration_minutes": 12, "zero_waste_count": 2}],
            "pet_summaries": {
                "Lexi": {"status": "alert", "summary": "3 quick visits with zero waste"}
            },
            "pets": {
                "Lexi": {
                    "clusters": [{"count": 3, "duration_minutes": 12, "zero_waste_count": 2}]
                }
            },
        }
        hc._emit_health_activity_contexts(quiet_refresh, alert_report)
        self.assertEqual(len(fired), 2)
        pet_ev, hh_ev = fired
        self.assertEqual(pet_ev[0], const.EVENT_HEALTH_ACTIVITY)
        self.assertEqual(pet_ev[1]["entity_id"], "sensor.ha_whisker_pet_id_lexi_health_summary")
        self.assertIsNotNone(pet_ev[2])
        self.assertIs(hc.get_pet_context("Lexi"), pet_ev[2])

        self.assertEqual(hh_ev[0], const.EVENT_HEALTH_ACTIVITY)
        self.assertEqual(hh_ev[1]["entity_id"], "sensor.ha_whisker_pet_id_health_summary")
        self.assertIsNotNone(hh_ev[2])
        self.assertIs(hc.get_household_context(), hh_ev[2])

        # ServiceResponse returns report JSON directly: must contain zero Context objects
        serialized = json.dumps(alert_report)
        self.assertIn("Lexi", serialized)

    async def test_alert_and_ai_log_managers_expose_context_only_during_notify(self) -> None:
        fired: list[tuple[str, dict, object]] = []
        hass = SimpleNamespace(
            bus=SimpleNamespace(
                async_fire=lambda ev_type, data, context=None: fired.append(
                    (ev_type, data, context)
                )
            )
        )

        # AiActivityLogManager
        ai_mgr = ai_log_mod.AiActivityLogManager(hass)
        ai_mgr._store = SimpleNamespace(
            async_load=lambda: None,
            async_save=lambda data: __import__("asyncio").sleep(0),
        )
        ai_mgr.set_entity_id("sensor.ha_whisker_pet_id_ai_activity_log")
        observed_ai_ctx = []
        ai_mgr.add_listener(lambda: observed_ai_ctx.append(ai_mgr.last_context))

        await ai_mgr.async_log(
            category="fix_mismatches",
            level="success",
            title="Fix Mismatches scanned 8 visits",
            summary="No mismatches found",
        )
        self.assertEqual(len(fired), 1)
        self.assertIsNotNone(fired[0][2])
        self.assertIs(observed_ai_ctx[0], fired[0][2])
        self.assertEqual(fired[0][1]["entity_id"], "sensor.ha_whisker_pet_id_ai_activity_log")
        self.assertIsNone(ai_mgr.last_context)

        # AlertHistoryManager
        al_mgr = alert_mod.AlertHistoryManager(hass)
        al_mgr._store = SimpleNamespace(
            async_load=lambda: None,
            async_save=lambda data: __import__("asyncio").sleep(0),
        )
        al_mgr.set_entity_id("sensor.ha_whisker_pet_id_alert_history")
        observed_al_ctx = []
        al_mgr.add_listener(lambda: observed_al_ctx.append(al_mgr.last_context))

        await al_mgr.async_record_pet_id_review(
            {
                "event_id": "evt_123",
                "from_pet": "Lexi",
                "to_pet": "Oreo",
                "weight_lbs": 9.8,
                "reasoning": "Uncertain lighting",
            }
        )
        self.assertEqual(len(fired), 2)
        self.assertIsNotNone(fired[1][2])
        self.assertIs(observed_al_ctx[0], fired[1][2])
        self.assertEqual(fired[1][1]["entity_id"], "sensor.ha_whisker_pet_id_alert_history")
        self.assertIsNone(al_mgr.last_context)


if __name__ == "__main__":
    unittest.main()
