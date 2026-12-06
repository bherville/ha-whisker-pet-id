"""Unit tests for persistent AI & Pet Health activity logging."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib
import json
from pathlib import Path
import sys
import tempfile
import types
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock


def _ensure_stubs() -> None:
    """Install minimal Home Assistant & storage stubs for offline unit testing."""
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
        ha_core.HomeAssistant = type("HomeAssistant", (), {})
        ha_core.CALLBACK_TYPE = object
        ha_core.callback = lambda fn: fn
        ha_core.Context = type("Context", (), {"__init__": lambda self: setattr(self, "id", "ctx")})
        sys.modules["homeassistant.core"] = ha_core
    else:
        ha_core = sys.modules["homeassistant.core"]
        if not hasattr(ha_core, "CALLBACK_TYPE"):
            ha_core.CALLBACK_TYPE = object
        if not hasattr(ha_core, "callback"):
            ha_core.callback = lambda fn: fn
        if not hasattr(ha_core, "Context"):
            ha_core.Context = type("Context", (), {"__init__": lambda self: setattr(self, "id", "ctx")})
    if "homeassistant.exceptions" not in sys.modules:
        ha_exc = types.ModuleType("homeassistant.exceptions")
        ha_exc.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
        sys.modules["homeassistant.exceptions"] = ha_exc
    if "homeassistant.helpers" not in sys.modules:
        sys.modules["homeassistant.helpers"] = types.ModuleType("homeassistant.helpers")
    if "homeassistant.helpers.storage" not in sys.modules:
        ha_storage = types.ModuleType("homeassistant.helpers.storage")

        class Store:
            def __init__(self, hass, version: int, key: str) -> None:
                self.hass = hass
                self.version = version
                self.key = key
                self.data = None

            async def async_load(self):
                return self.data

            async def async_save(self, data):
                self.data = data

        ha_storage.Store = Store
        sys.modules["homeassistant.helpers.storage"] = ha_storage

    HomeAssistantError = sys.modules["homeassistant.exceptions"].HomeAssistantError
    if "homeassistant.components" not in sys.modules:
        sys.modules["homeassistant.components"] = types.ModuleType("homeassistant.components")
    if "homeassistant.components.media_player" not in sys.modules:
        mp = types.ModuleType("homeassistant.components.media_player")
        mp.MediaClass = SimpleNamespace(DIRECTORY="directory")
        mp.MediaType = SimpleNamespace(IMAGE="image")
        sys.modules["homeassistant.components.media_player"] = mp
    if "homeassistant.components.media_source" not in sys.modules:
        ms = types.ModuleType("homeassistant.components.media_source")
        ms_err = types.ModuleType("homeassistant.components.media_source.error")
        ms_models = types.ModuleType("homeassistant.components.media_source.models")

        class Unresolvable(HomeAssistantError):
            pass

        ms_err.Unresolvable = Unresolvable
        ms_models.MediaSource = object
        ms_models.PlayMedia = object
        ms_models.BrowseMediaSource = object
        ms_models.MediaSourceItem = object
        sys.modules["homeassistant.components.media_source"] = ms
        sys.modules["homeassistant.components.media_source.error"] = ms_err
        sys.modules["homeassistant.components.media_source.models"] = ms_models

    repo_root = Path(__file__).resolve().parents[1]
    comp_parent = repo_root / "custom_components"
    if "custom_components" not in sys.modules:
        cc = types.ModuleType("custom_components")
        cc.__path__ = [str(comp_parent)]
        sys.modules["custom_components"] = cc
    if "custom_components.ha_whisker_pet_id" not in sys.modules:
        pkg = types.ModuleType("custom_components.ha_whisker_pet_id")
        pkg.__path__ = [str(comp_parent / "ha_whisker_pet_id")]
        sys.modules["custom_components.ha_whisker_pet_id"] = pkg


_ensure_stubs()
ai_log_mod = importlib.import_module("custom_components.ha_whisker_pet_id.ai_log")
health_mod = importlib.import_module("custom_components.ha_whisker_pet_id.health")
vision_mod = importlib.import_module("custom_components.ha_whisker_pet_id.vision_id")


def _make_hass(*, ai_response: dict | None = None, ai_error: Exception | None = None):
    events = []

    async def async_call(domain, service, data, blocking=True, return_response=False):
        if ai_error is not None:
            raise ai_error
        return ai_response

    async def async_add_executor_job(fn, *args):
        return fn(*args)

    return SimpleNamespace(
        bus=SimpleNamespace(
            async_fire=lambda ev_type, data, context=None: events.append((ev_type, data))
        ),
        services=SimpleNamespace(
            has_service=lambda d, s: True,
            async_call=AsyncMock(side_effect=async_call),
        ),
        async_add_executor_job=async_add_executor_job,
        events=events,
    )


class TestAiActivityLogManager(unittest.IsolatedAsyncioTestCase):
    """Tests for AiActivityLogManager storage, bounding, filtering, and compact sensor payload."""

    async def test_log_ordering_bounding_truncation_and_persistence(self) -> None:
        hass = _make_hass()
        mgr = ai_log_mod.AiActivityLogManager(hass, max_entries=20)
        base = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)

        long_prompt = "P" * 2000
        long_note = "N" * 900
        for i in range(25):
            await mgr.async_log(
                category="fix_mismatches" if i % 2 == 0 else "ai_vision",
                level="error" if i == 24 else "success",
                title=f"Entry {i}",
                summary=f"Summary for entry {i}",
                trigger="fix_mismatches",
                duration_ms=100 + i,
                pet="Ember" if i % 3 == 0 else "Lexi",
                event_id=f"evt-{i}",
                details={"prompt_preview": long_prompt, "note": long_note},
                now=base + timedelta(minutes=i),
            )

        res = mgr.query(limit=50)
        self.assertEqual(res["total_logged"], 20)
        self.assertEqual(res["entries"][0]["title"], "Entry 24")
        self.assertEqual(len(res["entries"][0]["details"]["prompt_preview"]), 1200)
        self.assertEqual(len(res["entries"][0]["details"]["note"]), 600)
        self.assertEqual(len(hass.events), 25)

        # Compact sensor payload must remain well below 2 KB regardless of log volume
        payload = mgr.get_sensor_payload()
        self.assertNotIn("entries", payload)
        self.assertLess(len(json.dumps(payload)), 2048)
        self.assertEqual(payload["error_count"], 1)

        # Round-trip reload via Store
        mgr2 = ai_log_mod.AiActivityLogManager(hass, max_entries=20)
        mgr2._store = mgr._store
        await mgr2.async_load()
        self.assertEqual(mgr2.query(limit=50)["total_logged"], 20)

    async def test_query_filters_and_clear(self) -> None:
        hass = _make_hass()
        mgr = ai_log_mod.AiActivityLogManager(hass)
        now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

        await mgr.async_log(
            category="fix_mismatches",
            level="info",
            title="Fix Mismatches: no flagged visits",
            summary="Scanned 40 visits",
            pet="Ember",
            now=now - timedelta(days=5),
        )
        await mgr.async_log(
            category="ai_vision",
            level="error",
            title="AI Vision failed",
            summary="Quota exceeded",
            pet="Lexi",
            event_id="evt-999",
            now=now,
        )

        self.assertEqual(mgr.query(category="ai_vision")["returned"], 1)
        self.assertEqual(mgr.query(level="error")["returned"], 1)
        self.assertEqual(mgr.query(pet="ember")["returned"], 1)
        self.assertEqual(mgr.query(search="evt-999")["returned"], 1)
        self.assertEqual(mgr.query(days=2, now=now)["returned"], 1)

        cleared = await mgr.async_clear(category="ai_vision")
        self.assertEqual(cleared, {"cleared": 1, "remaining": 1})
        cleared_all = await mgr.async_clear()
        self.assertEqual(cleared_all, {"cleared": 1, "remaining": 0})


class TestAiInstrumentation(unittest.IsolatedAsyncioTestCase):
    """Tests verifying health.py and vision_id.py emit structured AI activity logs."""

    async def test_health_summary_logs_success_and_fallback(self) -> None:
        context = health_mod.build_health_context(
            [],
            [{"name": "Ember", "weight": 9.9}],
            tz_name="America/Chicago",
            window_hours=48,
        )

        hass_ok = _make_hass(
            ai_response={
                "data": {
                    "overall_status": "normal",
                    "headline": "All cats healthy.",
                    "summary_markdown": "Stable usage.",
                    "alert_pets": "none",
                    "alert_message": "none",
                    "pet_summaries_json": json.dumps({"Ember": {"status": "normal", "summary": "Good."}}),
                }
            }
        )
        log_ok = ai_log_mod.AiActivityLogManager(hass_ok)
        await health_mod.async_generate_ai_health_summary(
            hass_ok,
            context,
            ai_task_entity="ai_task.gemini",
            use_ai=True,
            ai_log=log_ok,
            trigger="service",
        )
        entries_ok = log_ok.query()["entries"]
        self.assertEqual(len(entries_ok), 1)
        self.assertEqual(entries_ok[0]["category"], "health_summary")
        self.assertEqual(entries_ok[0]["level"], "success")
        self.assertIn("prompt_preview", entries_ok[0]["details"])
        self.assertIn("response_preview", entries_ok[0]["details"])

        hass_err = _make_hass(ai_error=RuntimeError("Gemini timeout"))
        log_err = ai_log_mod.AiActivityLogManager(hass_err)
        res = await health_mod.async_generate_ai_health_summary(
            hass_err,
            context,
            ai_task_entity="ai_task.gemini",
            use_ai=True,
            ai_log=log_err,
            trigger="daily_schedule",
        )
        self.assertEqual(res["generation_mode"], "fallback")
        entries_err = log_err.query()["entries"]
        self.assertEqual(len(entries_err), 1)
        self.assertEqual(entries_err[0]["level"], "warning")
        self.assertIn("Gemini timeout", entries_err[0]["summary"])

    async def test_vision_verification_logs_ai_vision_entry(self) -> None:
        hass = _make_hass(
            ai_response={
                "data": {
                    "recommended_pet": "Ember",
                    "confidence": "high",
                    "confidence_score": 0.96,
                    "visual_match": "clear",
                    "needs_video": "false",
                    "reasoning": "Calico markings match Ember.",
                }
            }
        )
        log_mgr = ai_log_mod.AiActivityLogManager(hass)

        with tempfile.TemporaryDirectory() as tmpdir:
            media_root = Path(tmpdir)
            visit = {
                "event_id": "evt-vis-1",
                "weight_lbs": 9.9,
                "assigned_pets": ["Jane"],
                "local_time": "2026-12-05T06:00:00-06:00",
                "matched_clips": [{"clip_id": "c1", "thumbnail_url": "https://example.com/t.jpg"}],
            }
            pets = [{"name": "Ember", "weight": 9.9}, {"name": "Jane", "weight": 8.7}]

            orig_dl = vision_mod.async_download_media_file

            async def fake_dl(h, ws, url, dest, max_bytes=0):
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"fake-jpg")
                return dest

            vision_mod.async_download_media_file = fake_dl
            try:
                res = await vision_mod.async_verify_visit_with_gemini(
                    hass,
                    None,
                    visit,
                    pets,
                    {"Ember": 9.9, "Jane": 8.7},
                    [{"media_content_id": "media-source://ha_whisker_pet_id/refs/roster.jpg", "media_content_type": "image/jpeg"}],
                    uses_roster_sheet=True,
                    ref_pet_order=["Ember", "Jane"],
                    media_root=media_root,
                    ai_task_entity="ai_task.gemini",
                    video_escalation="thumbnail_only",
                    ai_log=log_mgr,
                    trigger="fix_mismatches",
                )
            finally:
                vision_mod.async_download_media_file = orig_dl

        self.assertEqual(res["recommended_pet"], "Ember")
        entries = log_mgr.query()["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["category"], "ai_vision")
        self.assertEqual(entries[0]["level"], "success")
        self.assertEqual(entries[0]["pet"], "Ember")
        self.assertEqual(entries[0]["event_id"], "evt-vis-1")
        self.assertIn("Calico markings", entries[0]["summary"])
        self.assertIn("prompt_preview", entries[0]["details"])
        self.assertIn("response_preview", entries[0]["details"])


if __name__ == "__main__":
    unittest.main()
