"""HA Whisker Pet ID custom integration for Home Assistant."""

from __future__ import annotations

import logging
import time
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .ai_log import AiActivityLogManager
from .alert_history import AlertHistoryManager
from .api import (
    async_get_clip_urls,
    async_get_pets_summary,
    async_list_visits,
    async_reassign_visit,
)
from .const import (
    AI_LOG_CATEGORIES,
    AI_LOG_LEVELS,
    AI_LOG_MAX_ENTRIES,
    ALERT_SEVERITIES,
    ALERT_SOURCES,
    AUTO_PET_ID_CONFIDENCE_LEVELS,
    AUTO_PET_ID_MODES,
    AUTO_PET_ID_NOTIFY_MODES,
    CLIP_MAX_FILES,
    CONF_ABSENCE_ALERT_HOURS,
    CONF_AI_TASK_ENTITY,
    CONF_ALERT_COOLDOWN_HOURS,
    CONF_AUTO_PET_ID_CLIP_DELAY_SECONDS,
    CONF_AUTO_PET_ID_MAX_PER_RUN,
    CONF_AUTO_PET_ID_MIN_CONFIDENCE,
    CONF_AUTO_PET_ID_MODE,
    CONF_AUTO_PET_ID_NOTIFY,
    CONF_AUTO_UNASSIGN_SCALE_GLITCHES,
    CONF_CLUSTER_MIN_VISITS,
    CONF_CLUSTER_WINDOW_MINUTES,
    CONF_DASHBOARD_PATH,
    CONF_ENABLE_DAILY_SUMMARY,
    CONF_ENABLE_HYBRID_FAST_PATH,
    CONF_ENABLE_PUSH_ALERTS,
    CONF_HEALTH_WINDOW_HOURS,
    CONF_MAX_VALID_WEIGHT_LBS,
    CONF_MIN_VALID_WEIGHT_LBS,
    CONF_NOTIFY_SERVICE,
    CONF_ROBOT,
    CONF_SNAPSHOT_CAMERA_ENTITY,
    CONF_SNAPSHOT_MAX_FILES,
    CONF_SUMMARY_HOUR,
    CONF_SUMMARY_MINUTE,
    CONF_VIDEO_ESCALATION,
    CONF_WEIGHT_DRIFT_PCT,
    CONF_WEIGHT_MISMATCH_LBS,
    DEFAULT_MAX_CLIP_DELTA_SECONDS,
    DEFAULT_MAX_VALID_WEIGHT_LBS,
    DEFAULT_MIN_VALID_WEIGHT_LBS,
    DEFAULT_ROBOT,
    DEFAULT_WEIGHT_MISMATCH_LBS,
    DOMAIN,
    SERVICE_CLEAR_AI_LOGS,
    SERVICE_CONFIGURE_HEALTH,
    SERVICE_GENERATE_HEALTH_SUMMARY,
    SERVICE_GET_AI_LOGS,
    SERVICE_GET_ALERT_HISTORY,
    SERVICE_GET_CLIP_URLS,
    SERVICE_GET_PETS,
    SERVICE_LIST_VISITS,
    SERVICE_PREPARE_VISIT_CLIP,
    SERVICE_REASSIGN_VISIT,
    SERVICE_RESEARCH_ALERT,
    SERVICE_RESOLVE_ALERT,
    SERVICE_VERIFY_VISITS_WITH_AI,
    VIDEO_ESCALATION_MODES,
)
from .coordinator import WhiskerHealthCoordinator, WhiskerPetIdCoordinator
from .frontend import async_register_frontend_cards
from .vision_id import async_cache_visit_clip

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[str] = ["sensor", "binary_sensor", "button"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

GET_PETS_SCHEMA = vol.Schema(
    {
        vol.Optional("refresh", default=False): cv.boolean,
    }
)

LIST_VISITS_SCHEMA = vol.Schema(
    {
        vol.Optional("robot"): cv.string,
        vol.Optional("limit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=250)),
        vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional("activity_type", default="PET_VISIT"): cv.string,
        vol.Optional("date"): cv.string,
        vol.Optional("include_clips", default=True): cv.boolean,
        vol.Optional("max_clip_delta_seconds", default=DEFAULT_MAX_CLIP_DELTA_SECONDS): vol.All(
            vol.Coerce(int), vol.Range(min=10, max=1800)
        ),
    }
)

GET_CLIP_URLS_SCHEMA = vol.Schema(
    {
        vol.Required("clip_id"): cv.string,
        vol.Optional("robot"): cv.string,
    }
)

REASSIGN_VISIT_SCHEMA = vol.Schema(
    {
        vol.Required("event_id"): cv.string,
        vol.Optional("from_pet"): cv.string,
        vol.Optional("to_pet"): cv.string,
        vol.Optional("robot"): cv.string,
        vol.Optional("refresh", default=True): cv.boolean,
    }
)

GENERATE_HEALTH_SUMMARY_SCHEMA = vol.Schema(
    {
        vol.Optional("hours"): vol.All(vol.Coerce(int), vol.Range(min=12, max=168)),
        vol.Optional("ai_task_entity"): cv.string,
        vol.Optional("use_ai", default=True): cv.boolean,
        vol.Optional("notify", default=False): cv.boolean,
        vol.Optional("notify_service"): cv.string,
        vol.Optional("robot"): cv.string,
    }
)

CONFIGURE_HEALTH_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_ROBOT): cv.string,
        vol.Optional(CONF_AI_TASK_ENTITY): cv.string,
        vol.Optional(CONF_NOTIFY_SERVICE): cv.string,
        vol.Optional(CONF_DASHBOARD_PATH): cv.string,
        vol.Optional(CONF_SNAPSHOT_CAMERA_ENTITY): cv.string,
        vol.Optional(CONF_SNAPSHOT_MAX_FILES): vol.All(
            vol.Coerce(int), vol.Range(min=10, max=500)
        ),
        vol.Optional(CONF_MIN_VALID_WEIGHT_LBS): vol.All(
            vol.Coerce(float), vol.Range(min=1.0, max=10.0)
        ),
        vol.Optional(CONF_MAX_VALID_WEIGHT_LBS): vol.All(
            vol.Coerce(float), vol.Range(min=10.0, max=40.0)
        ),
        vol.Optional(CONF_WEIGHT_MISMATCH_LBS): vol.All(
            vol.Coerce(float), vol.Range(min=0.25, max=5.0)
        ),
        vol.Optional(CONF_ABSENCE_ALERT_HOURS): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=72)
        ),
        vol.Optional(CONF_WEIGHT_DRIFT_PCT): vol.All(
            vol.Coerce(float), vol.Range(min=0.0, max=25.0)
        ),
        vol.Optional(CONF_ENABLE_DAILY_SUMMARY): cv.boolean,
        vol.Optional(CONF_SUMMARY_HOUR): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
        vol.Optional(CONF_SUMMARY_MINUTE): vol.All(vol.Coerce(int), vol.Range(min=0, max=59)),
        vol.Optional(CONF_ENABLE_PUSH_ALERTS): cv.boolean,
        vol.Optional(CONF_HEALTH_WINDOW_HOURS): vol.All(
            vol.Coerce(int), vol.Range(min=12, max=168)
        ),
        vol.Optional(CONF_CLUSTER_WINDOW_MINUTES): vol.All(
            vol.Coerce(int), vol.Range(min=5, max=60)
        ),
        vol.Optional(CONF_CLUSTER_MIN_VISITS): vol.All(
            vol.Coerce(int), vol.Range(min=2, max=10)
        ),
        vol.Optional(CONF_ALERT_COOLDOWN_HOURS): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=48)
        ),
        vol.Optional(CONF_AUTO_PET_ID_MODE): vol.In(AUTO_PET_ID_MODES),
        vol.Optional(CONF_ENABLE_HYBRID_FAST_PATH): cv.boolean,
        vol.Optional(CONF_VIDEO_ESCALATION): vol.In(VIDEO_ESCALATION_MODES),
        vol.Optional(CONF_AUTO_PET_ID_MIN_CONFIDENCE): vol.In(AUTO_PET_ID_CONFIDENCE_LEVELS),
        vol.Optional(CONF_AUTO_UNASSIGN_SCALE_GLITCHES): cv.boolean,
        vol.Optional(CONF_AUTO_PET_ID_NOTIFY): vol.In(AUTO_PET_ID_NOTIFY_MODES),
        vol.Optional(CONF_AUTO_PET_ID_MAX_PER_RUN): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=15)
        ),
        vol.Optional(CONF_AUTO_PET_ID_CLIP_DELAY_SECONDS): vol.All(
            vol.Coerce(int), vol.Range(min=30, max=300)
        ),
    }
)

VERIFY_VISITS_WITH_AI_SCHEMA = vol.Schema(
    {
        vol.Optional("event_id"): cv.string,
        vol.Optional("dry_run"): cv.boolean,
        vol.Optional("limit", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=25)),
        vol.Optional("video_escalation"): vol.In(VIDEO_ESCALATION_MODES),
        vol.Optional("force", default=False): cv.boolean,
        vol.Optional("robot"): cv.string,
    }
)

GET_ALERT_HISTORY_SCHEMA = vol.Schema(
    {
        vol.Optional("pet"): cv.string,
        vol.Optional("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)),
        vol.Optional("severity"): vol.In(ALERT_SEVERITIES),
        vol.Optional("source"): vol.In(ALERT_SOURCES),
        vol.Optional("active_only", default=False): cv.boolean,
        vol.Optional("limit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=200)),
    }
)

RESEARCH_ALERT_SCHEMA = vol.Schema(
    {
        vol.Optional("alert_id"): cv.string,
        vol.Optional("event_id"): cv.string,
        vol.Optional("pet"): cv.string,
        vol.Optional("refresh_summary", default=True): cv.boolean,
        vol.Optional("robot"): cv.string,
    }
)

RESOLVE_ALERT_SCHEMA = vol.Schema(
    {
        vol.Required("alert_id"): cv.string,
        vol.Optional("reason"): cv.string,
    }
)

PREPARE_VISIT_CLIP_SCHEMA = vol.Schema(
    {
        vol.Required("event_id"): cv.string,
        vol.Optional("robot"): cv.string,
    }
)

GET_AI_LOGS_SCHEMA = vol.Schema(
    {
        vol.Optional("category"): vol.In(AI_LOG_CATEGORIES),
        vol.Optional("level"): vol.In(AI_LOG_LEVELS),
        vol.Optional("pet"): cv.string,
        vol.Optional("search"): cv.string,
        vol.Optional("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)),
        vol.Optional("limit", default=50): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=AI_LOG_MAX_ENTRIES)
        ),
    }
)

CLEAR_AI_LOGS_SCHEMA = vol.Schema(
    {
        vol.Optional("category"): vol.In(AI_LOG_CATEGORIES),
    }
)


def _iter_coordinators(
    hass: HomeAssistant,
) -> tuple[list[WhiskerPetIdCoordinator], list[WhiskerHealthCoordinator]]:
    diag_list: list[WhiskerPetIdCoordinator] = []
    health_list: list[WhiskerHealthCoordinator] = []
    for item in hass.data.get(DOMAIN, {}).values():
        if isinstance(item, dict):
            if isinstance(item.get("diagnostics"), WhiskerPetIdCoordinator):
                diag_list.append(item["diagnostics"])
            if isinstance(item.get("health"), WhiskerHealthCoordinator):
                health_list.append(item["health"])
        elif isinstance(item, WhiskerPetIdCoordinator):
            diag_list.append(item)
    return diag_list, health_list


def _iter_alert_histories(hass: HomeAssistant) -> list[AlertHistoryManager]:
    histories: list[AlertHistoryManager] = []
    for item in hass.data.get(DOMAIN, {}).values():
        if isinstance(item, dict) and isinstance(
            item.get("alert_history"), AlertHistoryManager
        ):
            histories.append(item["alert_history"])
    return histories


def _iter_ai_logs(hass: HomeAssistant) -> list[AiActivityLogManager]:
    logs: list[AiActivityLogManager] = []
    for item in hass.data.get(DOMAIN, {}).values():
        if isinstance(item, dict) and isinstance(
            item.get("ai_log"), AiActivityLogManager
        ):
            logs.append(item["ai_log"])
    return logs


def _configured_defaults(
    hass: HomeAssistant,
) -> tuple[str | None, float, float, float]:
    """Return configured (robot_id, mismatch_lbs, min_weight_lbs, max_weight_lbs)."""
    entries = hass.config_entries.async_entries(DOMAIN)
    opts = entries[0].options if entries else {}
    robot = str(opts.get(CONF_ROBOT, DEFAULT_ROBOT) or "").strip() or None
    mismatch_lbs = float(opts.get(CONF_WEIGHT_MISMATCH_LBS, DEFAULT_WEIGHT_MISMATCH_LBS))
    min_weight = float(opts.get(CONF_MIN_VALID_WEIGHT_LBS, DEFAULT_MIN_VALID_WEIGHT_LBS))
    max_weight = float(opts.get(CONF_MAX_VALID_WEIGHT_LBS, DEFAULT_MAX_VALID_WEIGHT_LBS))
    return robot, mismatch_lbs, min_weight, max_weight


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register HA Whisker Pet ID service actions and built-in frontend cards."""
    hass.data.setdefault(DOMAIN, {})
    await async_register_frontend_cards(hass)

    async def handle_get_pets(call: ServiceCall) -> ServiceResponse:
        return await async_get_pets_summary(
            hass,
            refresh=bool(call.data.get("refresh", False)),
        )

    async def handle_list_visits(call: ServiceCall) -> ServiceResponse:
        diag_list, _ = _iter_coordinators(hass)
        baselines = diag_list[0]._clean_baselines if diag_list else None
        cfg_robot, mismatch_lbs, min_weight, max_weight = _configured_defaults(hass)
        return await async_list_visits(
            hass,
            robot_id=call.data.get("robot") or cfg_robot,
            limit=int(call.data.get("limit", 50)),
            offset=int(call.data.get("offset", 0)),
            activity_type=call.data.get("activity_type", "PET_VISIT"),
            date_str=call.data.get("date"),
            include_clips=bool(call.data.get("include_clips", True)),
            max_clip_delta_seconds=int(
                call.data.get("max_clip_delta_seconds", DEFAULT_MAX_CLIP_DELTA_SECONDS)
            ),
            mismatch_threshold_lbs=mismatch_lbs,
            min_valid_weight_lbs=min_weight,
            max_valid_weight_lbs=max_weight,
            baseline_overrides=baselines or None,
        )

    async def handle_get_clip_urls(call: ServiceCall) -> ServiceResponse:
        cfg_robot, _, _, _ = _configured_defaults(hass)
        return await async_get_clip_urls(
            hass,
            clip_id=call.data["clip_id"],
            robot_id=call.data.get("robot") or cfg_robot,
        )

    async def handle_reassign_visit(call: ServiceCall) -> ServiceResponse:
        cfg_robot, _, _, _ = _configured_defaults(hass)
        result = await async_reassign_visit(
            hass,
            event_id=call.data["event_id"],
            from_pet=call.data.get("from_pet"),
            to_pet=call.data.get("to_pet"),
            robot_id=call.data.get("robot") or cfg_robot,
            refresh=bool(call.data.get("refresh", True)),
        )
        for history in _iter_alert_histories(hass):
            await history.async_resolve_pet_id_review(call.data["event_id"])
        for ai_log in _iter_ai_logs(hass):
            from_p = call.data.get("from_pet")
            to_p = call.data.get("to_pet")
            await ai_log.async_log(
                category="reassign",
                level="success",
                title=f"Manual Reassign: {from_p or 'Unassigned'} → {to_p or 'Unassigned'}",
                summary=f"Manual visit reassignment for {call.data['event_id']}.",
                trigger="service",
                pet=str(to_p or from_p) if (to_p or from_p) else None,
                event_id=str(call.data["event_id"]),
                outcome="reassigned" if to_p else "unassigned",
                details={
                    "from_pet": from_p,
                    "to_pet": to_p,
                    "robot": call.data.get("robot") or cfg_robot,
                },
            )
        if call.data.get("refresh", True):
            diag_list, _ = _iter_coordinators(hass)
            for coordinator in diag_list:
                await coordinator.async_request_refresh()
        return result

    async def handle_generate_health_summary(call: ServiceCall) -> ServiceResponse:
        _, health_list = _iter_coordinators(hass)
        if not health_list:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        health_coord = health_list[0]
        return await health_coord.async_run_health_summary(
            trigger="service",
            use_ai=bool(call.data.get("use_ai", True)),
            notify=bool(call.data.get("notify", False)),
            window_hours=call.data.get("hours"),
            ai_task_entity=call.data.get("ai_task_entity"),
            notify_service=call.data.get("notify_service"),
            robot_id=call.data.get("robot"),
        )

    async def handle_configure_health(call: ServiceCall) -> ServiceResponse:
        entries = hass.config_entries.async_entries(DOMAIN)
        if not entries:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        entry = entries[0]
        updated_options = {**entry.options, **dict(call.data)}
        hass.config_entries.async_update_entry(entry, options=updated_options)
        return {
            "success": True,
            "entry_id": entry.entry_id,
            "options": updated_options,
        }

    async def handle_verify_visits_with_ai(call: ServiceCall) -> ServiceResponse:
        diag_list, _ = _iter_coordinators(hass)
        if not diag_list:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        return await diag_list[0].async_verify_visits_with_ai(
            trigger="service",
            event_id=call.data.get("event_id"),
            dry_run=call.data.get("dry_run"),
            limit=int(call.data.get("limit", 5)),
            video_escalation=call.data.get("video_escalation"),
            force=bool(call.data.get("force", False)),
            robot_id=call.data.get("robot"),
        )

    async def handle_get_alert_history(call: ServiceCall) -> ServiceResponse:
        histories = _iter_alert_histories(hass)
        if not histories:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        return histories[0].query(
            pet=call.data.get("pet"),
            days=call.data.get("days"),
            severity=call.data.get("severity"),
            source=call.data.get("source"),
            active_only=bool(call.data.get("active_only", False)),
            limit=int(call.data.get("limit", 50)),
        )

    async def handle_research_alert(call: ServiceCall) -> ServiceResponse:
        diag_list, health_list = _iter_coordinators(hass)
        if not diag_list:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        t0 = time.monotonic()
        diag_coord = diag_list[0]
        alert_id = str(call.data.get("alert_id") or "").strip() or None
        target_event_id = str(call.data.get("event_id") or "").strip() or None
        pet_name = str(call.data.get("pet") or "").strip() or None
        robot_arg = call.data.get("robot")

        if not target_event_id and alert_id:
            for hist in _iter_alert_histories(hass):
                for entry_item in hist.query(limit=200).get("alerts", []):
                    if entry_item.get("alert_id") == alert_id:
                        entry_details = entry_item.get("details") or {}
                        found_eid = (
                            entry_details.get("event_id")
                            or entry_details.get("latest_event_id")
                        )
                        if found_eid:
                            target_event_id = str(found_eid).strip()
                            break
                if target_event_id:
                    break
            if not target_event_id and alert_id.startswith("pet_id_review:"):
                target_event_id = alert_id.split(":", 1)[1].strip() or None

        if target_event_id:
            try:
                verify_result = await diag_coord.async_verify_visits_with_ai(
                    trigger="research_alert",
                    event_id=target_event_id,
                    dry_run=False,
                    force=True,
                    video_escalation="thumbnail_then_video",
                    robot_id=robot_arg,
                )
            except HomeAssistantError:
                verify_result = await diag_coord.async_verify_visits_with_ai(
                    trigger="research_alert",
                    dry_run=False,
                    limit=10,
                    video_escalation="thumbnail_then_video",
                    retry_unreassigned=True,
                    robot_id=robot_arg,
                )
        else:
            verify_result = await diag_coord.async_verify_visits_with_ai(
                trigger="research_alert",
                dry_run=False,
                limit=10,
                video_escalation="thumbnail_then_video",
                retry_unreassigned=True,
                robot_id=robot_arg,
            )

        await diag_coord.async_request_refresh()
        summary_result: dict[str, Any] | None = None
        if bool(call.data.get("refresh_summary", True)) and health_list:
            summary_result = await health_list[0].async_run_health_summary(
                trigger="research_alert",
                use_ai=True,
                notify=False,
                robot_id=robot_arg,
            )

        duration_ms = int((time.monotonic() - t0) * 1000)
        decisions_list = (
            verify_result.get("decisions") if isinstance(verify_result, dict) else []
        ) or []
        overall_status = (
            summary_result.get("overall_status")
            if isinstance(summary_result, dict)
            else None
        )
        for ai_log in _iter_ai_logs(hass):
            await ai_log.async_log(
                category="research_alert",
                level="success" if decisions_list or summary_result else "info",
                title=f"Research & Fix with AI ({pet_name or alert_id or 'alert'})",
                summary=(
                    f"Checked {len(decisions_list)} visit(s)"
                    + (
                        f" and refreshed summary ({overall_status})"
                        if summary_result
                        else ""
                    )
                    + "."
                ),
                trigger="research_alert",
                duration_ms=duration_ms,
                pet=pet_name,
                event_id=target_event_id,
                alert_id=alert_id,
                outcome=overall_status or "completed",
                details={
                    "alert_id": alert_id,
                    "event_id": target_event_id,
                    "checked_candidates": (
                        verify_result.get("checked_candidates")
                        if isinstance(verify_result, dict)
                        else None
                    ),
                    "mutated": (
                        verify_result.get("mutated")
                        if isinstance(verify_result, dict)
                        else None
                    ),
                    "summary_refreshed": bool(summary_result),
                },
            )

        return {
            "alert_id": alert_id,
            "event_id": target_event_id,
            "pet": pet_name,
            "verification": verify_result,
            "summary_refreshed": bool(summary_result),
            "overall_status": overall_status,
        }

    async def handle_resolve_alert(call: ServiceCall) -> ServiceResponse:
        histories = _iter_alert_histories(hass)
        if not histories:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        alert_id = str(call.data["alert_id"]).strip()
        reason = str(call.data.get("reason") or "Dismissed by user").strip()
        resolved = await histories[0].async_resolve_alert(
            alert_id, reason=reason, dismissed=True
        )
        for ai_log in _iter_ai_logs(hass):
            await ai_log.async_log(
                category="alert_action",
                level="info",
                title=f"Dismissed alert: {alert_id}",
                summary=reason,
                trigger="service",
                alert_id=alert_id,
                outcome="resolved" if resolved else "not_found",
            )
        return {"resolved": resolved, "alert_id": alert_id}

    async def handle_get_ai_logs(call: ServiceCall) -> ServiceResponse:
        logs = _iter_ai_logs(hass)
        if not logs:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        return logs[0].query(
            category=call.data.get("category"),
            level=call.data.get("level"),
            pet=call.data.get("pet"),
            search=call.data.get("search"),
            days=call.data.get("days"),
            limit=int(call.data.get("limit", 50)),
        )

    async def handle_clear_ai_logs(call: ServiceCall) -> ServiceResponse:
        logs = _iter_ai_logs(hass)
        if not logs:
            raise HomeAssistantError(
                "HA Whisker Pet ID is not configured yet. Add the integration first."
            )
        return await logs[0].async_clear(category=call.data.get("category"))

    async def handle_prepare_visit_clip(call: ServiceCall) -> ServiceResponse:
        event_id = str(call.data["event_id"]).strip()
        if not event_id:
            raise HomeAssistantError("event_id is required.")
        cfg_robot, mismatch_lbs, min_weight, max_weight = _configured_defaults(hass)
        robot_arg = call.data.get("robot") or cfg_robot
        visits_resp = await async_list_visits(
            hass,
            robot_id=robot_arg,
            limit=80,
            activity_type="PET_VISIT",
            include_clips=True,
            mismatch_threshold_lbs=mismatch_lbs,
            min_valid_weight_lbs=min_weight,
            max_valid_weight_lbs=max_weight,
        )
        matched_visit = next(
            (
                v
                for v in (visits_resp.get("visits") or [])
                if str(v.get("event_id") or "").strip() == event_id
            ),
            None,
        )
        if matched_visit is None:
            raise HomeAssistantError(
                f"Visit '{event_id}' was not found in the recent activity window."
            )
        clip_id = ""
        for clip in matched_visit.get("matched_clips") or []:
            if isinstance(clip, dict) and clip.get("clip_id"):
                clip_id = str(clip["clip_id"]).strip()
                break
        if not clip_id:
            raise HomeAssistantError(
                f"No recorded camera clip found for visit '{event_id}'."
            )

        from .api import get_litterrobot_runtime

        _, _, account = get_litterrobot_runtime(hass)
        websession = getattr(getattr(account, "session", None), "websession", None)
        clip_res = await async_cache_visit_clip(
            hass,
            websession,
            event_id=event_id,
            clip_id=clip_id,
            robot_id=robot_arg,
            max_files=CLIP_MAX_FILES,
        )
        for hist in _iter_alert_histories(hass):
            await hist.async_attach_clip_url_by_event_id(
                event_id, str(clip_res["clip_url"])
            )
        return clip_res

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_PETS,
        handle_get_pets,
        schema=GET_PETS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LIST_VISITS,
        handle_list_visits,
        schema=LIST_VISITS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_CLIP_URLS,
        handle_get_clip_urls,
        schema=GET_CLIP_URLS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REASSIGN_VISIT,
        handle_reassign_visit,
        schema=REASSIGN_VISIT_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GENERATE_HEALTH_SUMMARY,
        handle_generate_health_summary,
        schema=GENERATE_HEALTH_SUMMARY_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CONFIGURE_HEALTH,
        handle_configure_health,
        schema=CONFIGURE_HEALTH_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_VERIFY_VISITS_WITH_AI,
        handle_verify_visits_with_ai,
        schema=VERIFY_VISITS_WITH_AI_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_ALERT_HISTORY,
        handle_get_alert_history,
        schema=GET_ALERT_HISTORY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESEARCH_ALERT,
        handle_research_alert,
        schema=RESEARCH_ALERT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESOLVE_ALERT,
        handle_resolve_alert,
        schema=RESOLVE_ALERT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PREPARE_VISIT_CLIP,
        handle_prepare_visit_clip,
        schema=PREPARE_VISIT_CLIP_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_AI_LOGS,
        handle_get_ai_logs,
        schema=GET_AI_LOGS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CLEAR_AI_LOGS,
        handle_clear_ai_logs,
        schema=CLEAR_AI_LOGS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up HA Whisker Pet ID from a config entry."""
    alert_history = AlertHistoryManager(hass)
    await alert_history.async_load()
    ai_log = AiActivityLogManager(hass)
    await ai_log.async_load()

    health_coordinator = WhiskerHealthCoordinator(hass, entry)
    health_coordinator.attach_alert_history(alert_history)
    health_coordinator.attach_ai_log(ai_log)
    await health_coordinator.async_config_entry_first_refresh()
    health_coordinator.start_schedule()

    diag_coordinator = WhiskerPetIdCoordinator(hass, entry)
    await diag_coordinator.async_load_store()
    diag_coordinator.attach_alert_history(alert_history)
    diag_coordinator.attach_ai_log(ai_log)
    diag_coordinator.attach_health_coordinator(health_coordinator)
    await diag_coordinator.async_config_entry_first_refresh()
    diag_coordinator.start_reactive_listener()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "diagnostics": diag_coordinator,
        "health": health_coordinator,
        "alert_history": alert_history,
        "ai_log": ai_log,
    }

    async def _handle_mobile_notification_action(event: Any) -> None:
        action_raw = str((getattr(event, "data", None) or {}).get("action") or "").strip()
        if action_raw.startswith("WHISKER_DISMISS:"):
            aid = action_raw.split(":", 1)[1].strip()
            if aid:
                resolved = await alert_history.async_resolve_alert(
                    aid, reason="Dismissed from notification", dismissed=True
                )
                await ai_log.async_log(
                    category="alert_action",
                    level="info",
                    title=f"Dismissed alert: {aid}",
                    summary="Dismissed from notification",
                    trigger="mobile_notification",
                    alert_id=aid,
                    outcome="resolved" if resolved else "not_found",
                )
        elif action_raw.startswith("WHISKER_RESEARCH:"):
            aid = action_raw.split(":", 1)[1].strip()
            if aid and hass.services.has_service(DOMAIN, SERVICE_RESEARCH_ALERT):
                await hass.services.async_call(
                    DOMAIN,
                    SERVICE_RESEARCH_ALERT,
                    {"alert_id": aid, "refresh_summary": True},
                    blocking=False,
                )

    entry.async_on_unload(
        hass.bus.async_listen(
            "mobile_app_notification_action", _handle_mobile_notification_action
        )
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if isinstance(runtime, dict):
        if isinstance(runtime.get("health"), WhiskerHealthCoordinator):
            runtime["health"].stop_schedule()
        if isinstance(runtime.get("diagnostics"), WhiskerPetIdCoordinator):
            runtime["diagnostics"].stop_reactive_listener()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok and DOMAIN in hass.data:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
