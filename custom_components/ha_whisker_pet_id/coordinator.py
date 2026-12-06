"""DataUpdateCoordinators for HA Whisker Pet ID diagnostics, auto-verification, and health."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .ai_log import AiActivityLogManager
from .alert_history import AlertHistoryManager
from .api import (
    async_get_pets_summary,
    async_list_visits,
    async_reassign_visit,
    get_litterrobot_runtime,
    parse_timestamp,
)
from .const import (
    AUTO_ID_STORE_KEY,
    AUTO_ID_STORE_VERSION,
    AUTO_PET_ID_BACKOFF_MINUTES,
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
    DEFAULT_ABSENCE_ALERT_HOURS,
    DEFAULT_AI_TASK_ENTITY,
    DEFAULT_ALERT_COOLDOWN_HOURS,
    DEFAULT_AUTO_PET_ID_CLIP_DELAY_SECONDS,
    DEFAULT_AUTO_PET_ID_MAX_PER_RUN,
    DEFAULT_AUTO_PET_ID_MIN_CONFIDENCE,
    DEFAULT_AUTO_PET_ID_MODE,
    DEFAULT_AUTO_PET_ID_NOTIFY,
    DEFAULT_AUTO_UNASSIGN_SCALE_GLITCHES,
    DEFAULT_CLUSTER_MIN_VISITS,
    DEFAULT_CLUSTER_WINDOW_MINUTES,
    DEFAULT_DASHBOARD_PATH,
    DEFAULT_ENABLE_DAILY_SUMMARY,
    DEFAULT_ENABLE_HYBRID_FAST_PATH,
    DEFAULT_ENABLE_PUSH_ALERTS,
    DEFAULT_HEALTH_WINDOW_HOURS,
    DEFAULT_MAX_VALID_WEIGHT_LBS,
    DEFAULT_MIN_VALID_WEIGHT_LBS,
    DEFAULT_NOTIFY_SERVICE,
    DEFAULT_ROBOT,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DEFAULT_SNAPSHOT_CAMERA_ENTITY,
    DEFAULT_SUMMARY_HOUR,
    DEFAULT_SUMMARY_MINUTE,
    DEFAULT_VIDEO_ESCALATION,
    DEFAULT_WEIGHT_DRIFT_PCT,
    DEFAULT_WEIGHT_MISMATCH_LBS,
    DOMAIN,
    EVENT_HEALTH_ACTIVITY,
    LITTERROBOT_DOMAIN,
    SNAPSHOT_LIVE_CAMERA_MAX_AGE_SECONDS,
    SNAPSHOT_MAX_FILES,
)
from .health import (
    async_generate_ai_health_summary,
    async_send_health_notifications,
    build_fallback_health_summary,
    build_health_context,
)
from .media_source import cleanup_stale_visit_media, get_media_root
from .vision_id import (
    GeminiRateLimitError,
    async_prepare_reference_attachments,
    async_save_visit_snapshots,
    async_sync_pet_avatars,
    async_verify_visit_with_gemini,
    compute_clean_baselines,
    evaluate_hybrid_fast_path,
    evaluate_reassignment_safety,
)

_LOGGER = logging.getLogger(__name__)

_MAX_PROCESSED_IDS = 500
_MAX_RECENT_DECISIONS = 25
_MAX_ACTIVITY_NAME_CHARS = 140
_MAX_ACTIVITY_MESSAGE_CHARS = 320

_TRIGGER_LABELS: dict[str, str] = {
    "daily_schedule": "Daily AI Summary",
    "service": "Manual Refresh",
    "cluster_alert": "Repeat-Visit Cluster",
    "reactive_cluster": "Reactive Cluster Check",
    "refresh": "Health Poll",
}


def _clip_activity_text(text: Any, max_len: int) -> str:
    raw = " ".join(str(text or "").split())
    if len(raw) <= max_len:
        return raw
    return f"{raw[: max_len - 1]}…"


def _format_cluster_reason(cluster: dict[str, Any]) -> str:
    count = int(cluster.get("count") or 0)
    dur = cluster.get("duration_minutes")
    dur_str = str(round(float(dur))) if isinstance(dur, (int, float)) else str(dur or 0)
    zw = int(cluster.get("zero_waste_count") or 0)
    if zw > 0:
        return f"{count} quick visits in {dur_str} min ({zw} no waste)"
    return f"{count} quick visits in {dur_str} min"


def _build_pet_activity_cause(
    pet_name: str,
    stats: dict[str, Any],
    summary_item: dict[str, Any],
    prev_status: str | None,
    new_status: str,
    report: dict[str, Any],
) -> tuple[str, str]:
    """Return (concise_cause_name, fuller_message) for Logbook/Activity details."""
    reasons: list[str] = []
    clusters = [c for c in (stats.get("clusters") or []) if isinstance(c, dict)]
    if clusters:
        best_cluster = max(clusters, key=lambda c: int(c.get("count") or 0))
        reasons.append(_format_cluster_reason(best_cluster))

    if stats.get("absence_alert"):
        hrs = stats.get("hours_since_last_visit")
        limit = report.get("absence_alert_hours")
        if hrs is not None and limit:
            reasons.append(f"no visit for {float(hrs):.1f}h (limit {int(limit)}h)")
        elif limit:
            reasons.append(f"no recent visits (limit {int(limit)}h)")
        else:
            reasons.append("absence alert")

    if stats.get("weight_drift_alert"):
        pct = stats.get("weight_drift_pct")
        baseline = stats.get("baseline_weight_lbs")
        if isinstance(pct, (int, float)) and isinstance(baseline, (int, float)):
            reasons.append(f"weight drift {float(pct):+.1f}% vs {float(baseline):.1f} lb")
        else:
            reasons.append("weight drift vs baseline")

    transition = (
        f"{prev_status} → {new_status}"
        if prev_status and prev_status != new_status
        else new_status
    )
    summary_text = " ".join(str(summary_item.get("summary") or "").split())
    trigger_raw = str(report.get("trigger") or "refresh")
    trigger_label = _TRIGGER_LABELS.get(trigger_raw, trigger_raw.replace("_", " ").title())
    if report.get("generation_mode") == "gemini" and "AI" not in trigger_label:
        trigger_label = f"{trigger_label} (AI)"

    if reasons:
        name = _clip_activity_text(f"{'; '.join(reasons)} ({transition})", _MAX_ACTIVITY_NAME_CHARS)
    elif summary_text:
        name = _clip_activity_text(f"{summary_text} ({transition})", _MAX_ACTIVITY_NAME_CHARS)
    else:
        name = _clip_activity_text(f"{trigger_label}: {pet_name} {transition}", _MAX_ACTIVITY_NAME_CHARS)

    msg_parts: list[str] = [f"{trigger_label}: {pet_name} is {transition}"]
    if reasons:
        msg_parts.append("; ".join(reasons))
    if summary_text:
        msg_parts.append(summary_text)
    message = _clip_activity_text(" — ".join(msg_parts), _MAX_ACTIVITY_MESSAGE_CHARS)
    return name, message


def _build_household_activity_cause(
    prev_status: str | None,
    new_status: str,
    report: dict[str, Any],
) -> tuple[str, str]:
    """Return (concise_cause_name, fuller_message) for household health updates."""
    reasons: list[str] = []
    clusters = [c for c in (report.get("clusters") or []) if isinstance(c, dict)]
    if clusters:
        first = clusters[0]
        cp = str(first.get("pet_name") or "").strip()
        c_reason = _format_cluster_reason(first)
        reasons.append(f"{cp}: {c_reason}" if cp else c_reason)

    abs_alerts = [a for a in (report.get("absence_alerts") or []) if isinstance(a, dict)]
    if abs_alerts:
        ap = str(abs_alerts[0].get("pet_name") or "").strip()
        hrs = abs_alerts[0].get("hours_since_last_visit")
        if ap and hrs is not None:
            reasons.append(f"{ap} no visit {float(hrs):.1f}h")
        elif ap:
            reasons.append(f"{ap} absence alert")

    drift_alerts = [d for d in (report.get("weight_drift_alerts") or []) if isinstance(d, dict)]
    if drift_alerts:
        dp = str(drift_alerts[0].get("pet_name") or "").strip()
        pct = drift_alerts[0].get("weight_drift_pct")
        if dp and isinstance(pct, (int, float)):
            reasons.append(f"{dp} weight {float(pct):+.1f}%")
        elif dp:
            reasons.append(f"{dp} weight drift")

    transition = (
        f"{prev_status} → {new_status}"
        if prev_status and prev_status != new_status
        else new_status
    )
    headline = " ".join(str(report.get("alert_message") or report.get("headline") or "").split())
    trigger_raw = str(report.get("trigger") or "refresh")
    trigger_label = _TRIGGER_LABELS.get(trigger_raw, trigger_raw.replace("_", " ").title())
    if report.get("generation_mode") == "gemini" and "AI" not in trigger_label:
        trigger_label = f"{trigger_label} (AI)"

    if reasons:
        name = _clip_activity_text(f"{'; '.join(reasons)} ({transition})", _MAX_ACTIVITY_NAME_CHARS)
    elif headline:
        name = _clip_activity_text(f"{headline} ({transition})", _MAX_ACTIVITY_NAME_CHARS)
    else:
        alert_pets = [str(p).strip() for p in (report.get("alert_pets") or []) if str(p or "").strip()]
        pets_note = f" [{', '.join(alert_pets)}]" if alert_pets else ""
        name = _clip_activity_text(f"{trigger_label}: {transition}{pets_note}", _MAX_ACTIVITY_NAME_CHARS)

    msg_parts: list[str] = [f"{trigger_label}: Household {transition}"]
    if reasons:
        msg_parts.append("; ".join(reasons))
    if headline:
        msg_parts.append(headline)
    message = _clip_activity_text(" — ".join(msg_parts), _MAX_ACTIVITY_MESSAGE_CHARS)
    return name, message


class WhiskerHealthCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Generates AI-assisted and fallback pet health summaries + push alerts."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the health summary coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_health",
            update_interval=None,
        )
        self._daily_unsub: CALLBACK_TYPE | None = None
        self._last_alert_by_pet: dict[str, tuple[str, datetime]] = {}
        self._bootstrap_done = False
        self._alert_history: AlertHistoryManager | None = None
        self._ai_log: AiActivityLogManager | None = None
        self._pet_avatars: dict[str, str] = {}
        self._last_household_context: Context | None = None
        self._last_pet_contexts: dict[str, Context] = {}
        self._household_entity_id: str | None = None
        self._pet_entity_ids: dict[str, str] = {}

    def register_household_entity_id(self, entity_id: str | None) -> None:
        """Register household health summary entity_id for Logbook context linking."""
        if isinstance(entity_id, str) and entity_id.strip():
            self._household_entity_id = entity_id.strip()

    def register_pet_entity_id(self, pet_name: str, entity_id: str | None) -> None:
        """Register per-cat health summary entity_id for Logbook context linking."""
        if pet_name and isinstance(entity_id, str) and entity_id.strip():
            self._pet_entity_ids[pet_name] = entity_id.strip()

    def get_household_context(self) -> Context | None:
        """Return latest Context associated with household health activity event."""
        return self._last_household_context

    def get_pet_context(self, pet_name: str) -> Context | None:
        """Return latest Context associated with a cat's health activity event."""
        return self._last_pet_contexts.get(pet_name)

    def _fire_bus_event(
        self, event_type: str, data: dict[str, Any], ctx: Context
    ) -> None:
        """Emit an HA event carrying ctx with graceful fallback for minimal test stubs."""
        bus = getattr(self.hass, "bus", None)
        async_fire = getattr(bus, "async_fire", None)
        if not callable(async_fire):
            return
        try:
            async_fire(event_type, data, context=ctx)
        except TypeError:
            async_fire(event_type, data)

    def _emit_health_activity_contexts(
        self, prev_data: dict[str, Any] | None, report: dict[str, Any]
    ) -> None:
        """Emit originating Logbook events and store Contexts prior to entity state updates."""
        self._last_household_context = None
        self._last_pet_contexts = {}
        trigger = str(report.get("trigger") or "refresh")
        if trigger == "startup":
            return

        gen_mode = str(report.get("generation_mode") or "fallback")
        is_ai_or_manual = gen_mode == "gemini" or trigger in (
            "service",
            "daily_schedule",
            "reactive_cluster",
            "cluster_alert",
        )

        prev_summaries = (
            prev_data.get("pet_summaries", {})
            if isinstance(prev_data, dict) and isinstance(prev_data.get("pet_summaries"), dict)
            else {}
        )
        pets_stats = report.get("pets") if isinstance(report.get("pets"), dict) else {}
        pet_summaries = (
            report.get("pet_summaries")
            if isinstance(report.get("pet_summaries"), dict)
            else {}
        )

        for pet_name, summary_item in pet_summaries.items():
            if not isinstance(summary_item, dict):
                continue
            new_status = str(summary_item.get("status") or "normal")
            prev_item = prev_summaries.get(pet_name)
            prev_status = (
                str(prev_item.get("status"))
                if isinstance(prev_item, dict) and prev_item.get("status")
                else None
            )
            changed = prev_status is not None and prev_status != new_status
            initial_elevated = prev_status is None and new_status in ("watch", "alert")
            should_emit = (
                changed
                or initial_elevated
                or (
                    is_ai_or_manual
                    and (new_status in ("watch", "alert") or trigger == "service")
                )
            )
            if not should_emit:
                continue

            stats = (
                pets_stats.get(pet_name)
                if isinstance(pets_stats.get(pet_name), dict)
                else {}
            )
            name, message = _build_pet_activity_cause(
                pet_name, stats, summary_item, prev_status, new_status, report
            )
            pet_ctx = Context()
            self._last_pet_contexts[pet_name] = pet_ctx
            self._fire_bus_event(
                EVENT_HEALTH_ACTIVITY,
                {
                    "entity_id": self._pet_entity_ids.get(pet_name),
                    "pet": pet_name,
                    "status": new_status,
                    "previous_status": prev_status,
                    "trigger": trigger,
                    "generation_mode": gen_mode,
                    "name": name,
                    "message": message,
                },
                pet_ctx,
            )

        new_overall = str(report.get("overall_status") or "normal")
        prev_overall = (
            str(prev_data.get("overall_status"))
            if isinstance(prev_data, dict) and prev_data.get("overall_status")
            else None
        )
        hh_changed = prev_overall is not None and prev_overall != new_overall
        hh_initial_elevated = prev_overall is None and new_overall in ("watch", "alert")
        if hh_changed or hh_initial_elevated or is_ai_or_manual:
            hh_name, hh_message = _build_household_activity_cause(
                prev_overall, new_overall, report
            )
            hh_ctx = Context()
            self._last_household_context = hh_ctx
            self._fire_bus_event(
                EVENT_HEALTH_ACTIVITY,
                {
                    "entity_id": self._household_entity_id,
                    "pet": None,
                    "status": new_overall,
                    "previous_status": prev_overall,
                    "alert_pets": list(report.get("alert_pets") or []),
                    "trigger": trigger,
                    "generation_mode": gen_mode,
                    "name": hh_name,
                    "message": hh_message,
                },
                hh_ctx,
            )

    def attach_alert_history(self, alert_history: AlertHistoryManager) -> None:
        """Attach persistent alert history manager."""
        self._alert_history = alert_history

    def attach_ai_log(self, ai_log: AiActivityLogManager) -> None:
        """Attach persistent AI activity logger."""
        self._ai_log = ai_log

    def get_pet_avatar(self, pet_name: str) -> str | None:
        """Return cached /local pet avatar URL if available."""
        return self._pet_avatars.get(pet_name)

    def option(self, key: str, default: Any) -> Any:
        """Read a configured option from the entry with fallback default."""
        return self.config_entry.options.get(key, default)

    def start_schedule(self) -> None:
        """Start daily summary schedule listener if enabled in options."""
        self.stop_schedule()
        if not bool(self.option(CONF_ENABLE_DAILY_SUMMARY, DEFAULT_ENABLE_DAILY_SUMMARY)):
            return
        hour = int(self.option(CONF_SUMMARY_HOUR, DEFAULT_SUMMARY_HOUR))
        minute = int(self.option(CONF_SUMMARY_MINUTE, DEFAULT_SUMMARY_MINUTE))
        self._daily_unsub = async_track_time_change(
            self.hass,
            self._async_scheduled_daily,
            hour=hour,
            minute=minute,
            second=0,
        )

    def stop_schedule(self) -> None:
        """Unsubscribe from any active daily schedule listener."""
        if self._daily_unsub is not None:
            self._daily_unsub()
            self._daily_unsub = None

    async def _async_scheduled_daily(self, _now: datetime) -> None:
        """Run the scheduled daily Gemini health summary."""
        try:
            await self.async_run_health_summary(
                trigger="daily_schedule",
                use_ai=True,
                notify=bool(self.option(CONF_ENABLE_PUSH_ALERTS, DEFAULT_ENABLE_PUSH_ALERTS)),
            )
        except Exception as err:
            _LOGGER.warning("Scheduled daily health summary failed: %s", err)

    async def _async_update_data(self) -> dict[str, Any]:
        """Bootstrap deterministic health snapshot on initial setup without spending LLM tokens."""
        prev_data = self.data if isinstance(self.data, dict) else None
        report = await self.async_build_report(
            trigger="startup" if not self._bootstrap_done else "refresh",
            use_ai=False,
        )
        if self._alert_history is not None:
            await self._alert_history.async_record_health_report(report)
        self._emit_health_activity_contexts(prev_data, report)
        return report

    async def async_build_report(
        self,
        *,
        trigger: str,
        use_ai: bool,
        window_hours: int | None = None,
        ai_task_entity: str | None = None,
        robot_id: str | None = None,
    ) -> dict[str, Any]:
        """Fetch cleaned Whisker telemetry and generate summary payload."""
        hours = int(
            window_hours
            if window_hours is not None
            else self.option(CONF_HEALTH_WINDOW_HOURS, DEFAULT_HEALTH_WINDOW_HOURS)
        )
        cluster_window = int(
            self.option(CONF_CLUSTER_WINDOW_MINUTES, DEFAULT_CLUSTER_WINDOW_MINUTES)
        )
        cluster_min = int(
            self.option(CONF_CLUSTER_MIN_VISITS, DEFAULT_CLUSTER_MIN_VISITS)
        )
        task_entity = (
            ai_task_entity
            if ai_task_entity is not None
            else str(self.option(CONF_AI_TASK_ENTITY, DEFAULT_AI_TASK_ENTITY))
        )
        effective_robot = (
            robot_id
            or str(self.option(CONF_ROBOT, DEFAULT_ROBOT)).strip()
            or None
        )
        min_weight = float(
            self.option(CONF_MIN_VALID_WEIGHT_LBS, DEFAULT_MIN_VALID_WEIGHT_LBS)
        )
        max_weight = float(
            self.option(CONF_MAX_VALID_WEIGHT_LBS, DEFAULT_MAX_VALID_WEIGHT_LBS)
        )
        mismatch_lbs = float(
            self.option(CONF_WEIGHT_MISMATCH_LBS, DEFAULT_WEIGHT_MISMATCH_LBS)
        )
        snapshot_max_files = int(
            self.option(CONF_SNAPSHOT_MAX_FILES, SNAPSHOT_MAX_FILES)
        )

        try:
            pets_resp = await async_get_pets_summary(self.hass, refresh=False)
            runtime = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
            diag_coord = (
                runtime.get("diagnostics") if isinstance(runtime, dict) else None
            )
            cached_baselines = getattr(diag_coord, "_clean_baselines", None)
            clean_baselines = compute_clean_baselines(
                pets_resp.get("pets", []),
                cached_baselines if isinstance(cached_baselines, dict) else None,
                min_valid_weight_lbs=min_weight,
                max_valid_weight_lbs=max_weight,
            )
            if diag_coord is not None and clean_baselines:
                diag_coord._clean_baselines = clean_baselines
            visits_resp = await async_list_visits(
                self.hass,
                robot_id=effective_robot,
                limit=200,
                activity_type="PET_VISIT",
                include_clips=False,
                mismatch_threshold_lbs=mismatch_lbs,
                min_valid_weight_lbs=min_weight,
                max_valid_weight_lbs=max_weight,
                baseline_overrides=clean_baselines or None,
            )
        except HomeAssistantError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Unexpected error fetching health telemetry: {err}") from err

        context = build_health_context(
            visits_resp.get("visits", []),
            pets_resp.get("pets", []),
            tz_name=str(visits_resp.get("timezone") or self.hass.config.time_zone or "UTC"),
            window_hours=hours,
            cluster_window_minutes=cluster_window,
            cluster_min_visits=cluster_min,
            absence_alert_hours=int(
                self.option(CONF_ABSENCE_ALERT_HOURS, DEFAULT_ABSENCE_ALERT_HOURS)
            ),
            weight_drift_pct=float(
                self.option(CONF_WEIGHT_DRIFT_PCT, DEFAULT_WEIGHT_DRIFT_PCT)
            ),
            baseline_overrides=clean_baselines or None,
        )

        try:
            _, _, account = get_litterrobot_runtime(self.hass)
            websession = getattr(getattr(account, "session", None), "websession", None)
            self._pet_avatars = await async_sync_pet_avatars(
                self.hass, websession, pets_resp.get("pets", [])
            )
            for pname, pstats in context.get("pets", {}).items():
                if pname in self._pet_avatars:
                    pstats["avatar_url"] = self._pet_avatars[pname]
        except Exception as err:
            _LOGGER.debug("Skipping pet avatar sync: %s", err)

        missing_review_eids: set[str] = set()
        if self._alert_history is not None:
            for entry_item in self._alert_history.query(active_only=True, limit=50).get(
                "alerts", []
            ):
                entry_details = entry_item.get("details") or {}
                if entry_item.get("source") == "pet_id_review" and not entry_details.get(
                    "snapshots"
                ):
                    rev_eid = str(entry_details.get("event_id") or "").strip()
                    if rev_eid:
                        missing_review_eids.add(rev_eid)

        cluster_eids = {
            str(cl.get("latest_event_id") or "").strip()
            for cl in (context.get("clusters") or [])
            if isinstance(cl, dict) and cl.get("latest_event_id")
        }
        target_snapshot_eids = cluster_eids | missing_review_eids
        if target_snapshot_eids:
            try:
                _, _, account = get_litterrobot_runtime(self.hass)
                websession = getattr(getattr(account, "session", None), "websession", None)
                clips_resp = await async_list_visits(
                    self.hass,
                    robot_id=effective_robot,
                    limit=80,
                    activity_type="PET_VISIT",
                    include_clips=True,
                    mismatch_threshold_lbs=mismatch_lbs,
                    min_valid_weight_lbs=min_weight,
                    max_valid_weight_lbs=max_weight,
                    baseline_overrides=clean_baselines or None,
                )
                visit_by_eid = {
                    str(v.get("event_id") or "").strip(): v
                    for v in (clips_resp.get("visits") or [])
                    if v.get("event_id")
                }
                snapshot_camera = str(
                    self.option(
                        CONF_SNAPSHOT_CAMERA_ENTITY, DEFAULT_SNAPSHOT_CAMERA_ENTITY
                    )
                ).strip()
                robot_label = str(
                    visits_resp.get("robot") or clips_resp.get("robot") or "Litter-Robot"
                ).strip() or "Litter-Robot"
                now_utc = datetime.now(timezone.utc)
                event_snapshots: dict[str, list[dict[str, str]]] = {}
                for target_eid in target_snapshot_eids:
                    matched_visit = visit_by_eid.get(target_eid)
                    if not matched_visit:
                        continue
                    vdt = parse_timestamp(matched_visit.get("timestamp"))
                    is_recent = (
                        vdt is None
                        or abs((now_utc - vdt).total_seconds())
                        <= SNAPSHOT_LIVE_CAMERA_MAX_AGE_SECONDS
                    )
                    snaps = await async_save_visit_snapshots(
                        self.hass,
                        websession,
                        matched_visit,
                        camera_entity_id=snapshot_camera,
                        capture_live_camera=is_recent,
                        robot_label=robot_label,
                        max_files=snapshot_max_files,
                    )
                    if snaps:
                        event_snapshots[target_eid] = snaps

                for cl in context.get("clusters") or []:
                    cl_eid = str(cl.get("latest_event_id") or "").strip()
                    if cl_eid and cl_eid in event_snapshots:
                        cl["snapshots"] = event_snapshots[cl_eid]
                        cl["snapshot_url"] = event_snapshots[cl_eid][0]["url"]

                if self._alert_history is not None and event_snapshots:
                    await self._alert_history.async_attach_snapshots_by_event_id(
                        event_snapshots
                    )
            except Exception as err:
                _LOGGER.debug("Skipping health snapshot capture: %s", err)

        if use_ai:
            summary = await async_generate_ai_health_summary(
                self.hass,
                context,
                ai_task_entity=task_entity,
                use_ai=True,
                ai_log=self._ai_log,
                trigger=trigger,
            )
        else:
            summary = build_fallback_health_summary(context)

        self._bootstrap_done = True
        return {
            "robot": visits_resp.get("robot"),
            "serial": visits_resp.get("serial"),
            "trigger": trigger,
            "ai_task_entity": task_entity,
            "notify_service": str(
                self.option(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE)
            ),
            "last_generated_at": context["generated_at"],
            "window_hours": context["window_hours"],
            "total_visits": context["total_visits"],
            "unassigned_count": context["unassigned_count"],
            "flagged_visits_count": context["flagged_visits_count"],
            "clusters_detected": context["clusters_detected"],
            "clusters": context["clusters"],
            "absence_alert_hours": context["absence_alert_hours"],
            "weight_drift_pct": context["weight_drift_pct"],
            "absence_alerts": context["absence_alerts"],
            "weight_drift_alerts": context["weight_drift_alerts"],
            "pets": context["pets"],
            "pet_avatars": dict(self._pet_avatars),
            **summary,
        }

    def should_trigger_cluster_alert(self, cluster: dict[str, Any]) -> bool:
        """Return True if a detected cluster is new or past alert cooldown."""
        pet_name = str(cluster.get("pet_name") or "")
        end_str = str(cluster.get("end") or "")
        if not pet_name or not end_str:
            return False

        now = datetime.now(timezone.utc)
        cooldown = timedelta(
            hours=int(self.option(CONF_ALERT_COOLDOWN_HOURS, DEFAULT_ALERT_COOLDOWN_HOURS))
        )
        previous = self._last_alert_by_pet.get(pet_name)
        if previous is not None:
            prev_end, prev_sent_at = previous
            if prev_end == end_str:
                return False
            end_dt = parse_timestamp(end_str)
            prev_dt = parse_timestamp(prev_end)
            if (
                end_dt is not None
                and prev_dt is not None
                and end_dt <= prev_dt
                and now - prev_sent_at < cooldown
            ):
                return False
            if now - prev_sent_at < cooldown:
                return False
        return True

    def mark_clusters_alerted(self, clusters: list[dict[str, Any]]) -> None:
        """Record latest alerted cluster timestamp per pet for cooldown deduplication."""
        now = datetime.now(timezone.utc)
        for cluster in clusters:
            pet_name = str(cluster.get("pet_name") or "")
            end_str = str(cluster.get("end") or "")
            if pet_name and end_str:
                self._last_alert_by_pet[pet_name] = (end_str, now)

    async def async_run_health_summary(
        self,
        *,
        trigger: str = "service",
        use_ai: bool = True,
        notify: bool = False,
        window_hours: int | None = None,
        ai_task_entity: str | None = None,
        notify_service: str | None = None,
        robot_id: str | None = None,
    ) -> dict[str, Any]:
        """Generate a fresh summary, update coordinator entities, and optionally notify."""
        prev_data = self.data if isinstance(self.data, dict) else None
        report = await self.async_build_report(
            trigger=trigger,
            use_ai=use_ai,
            window_hours=window_hours,
            ai_task_entity=ai_task_entity,
            robot_id=robot_id,
        )
        self._emit_health_activity_contexts(prev_data, report)
        self.async_set_updated_data(report)

        sent_to: list[str] = []
        if notify:
            target = (
                notify_service
                if notify_service is not None
                else str(self.option(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE))
            )
            should_push = (
                trigger == "daily_schedule"
                or trigger == "service"
                or report.get("overall_status") in ("watch", "alert")
                or report.get("clusters_detected", 0) > 0
            )
            if should_push and target.strip():
                title_prefix = {
                    "alert": "Whisker Health Alert",
                    "watch": "Whisker Health Watch",
                }.get(str(report.get("overall_status")), "Whisker Daily Health Summary")
                body = (
                    report.get("alert_message")
                    or report.get("headline")
                    or report.get("summary_markdown")
                    or "Pet health summary updated."
                )
                if trigger == "daily_schedule" and report.get("overall_status") == "normal":
                    body = str(report.get("summary_markdown") or report.get("headline") or body)
                dashboard_path = str(
                    self.option(CONF_DASHBOARD_PATH, DEFAULT_DASHBOARD_PATH)
                ).strip()
                click_url = dashboard_path or None
                first_snap_url: str | None = None
                for cl in report.get("clusters") or []:
                    if isinstance(cl, dict) and cl.get("snapshot_url"):
                        first_snap_url = str(cl["snapshot_url"])
                        break
                first_alert_id: str | None = None
                clusters_list = report.get("clusters") or []
                if clusters_list and isinstance(clusters_list[0], dict):
                    cp = clusters_list[0].get("pet_name")
                    ce = clusters_list[0].get("end")
                    if cp and ce:
                        first_alert_id = f"cluster:{cp}:{ce}"
                elif report.get("alert_pets"):
                    first_alert_id = f"pet_health:{report['alert_pets'][0]}"
                notify_actions = (
                    [
                        {
                            "action": f"WHISKER_RESEARCH:{first_alert_id}",
                            "title": "Research with AI",
                        },
                        {
                            "action": f"WHISKER_DISMISS:{first_alert_id}",
                            "title": "Dismiss",
                        },
                    ]
                    if first_alert_id
                    else None
                )
                sent_to = await async_send_health_notifications(
                    self.hass,
                    notify_target=target,
                    title=title_prefix,
                    message=body[:1800],
                    tag=(
                        "whisker_pet_health_daily"
                        if trigger == "daily_schedule"
                        else "whisker_pet_health_alert"
                    ),
                    image_url=first_snap_url,
                    click_url=click_url,
                    actions=notify_actions,
                )
                if sent_to and report.get("clusters"):
                    self.mark_clusters_alerted(report["clusters"])

        if self._alert_history is not None:
            await self._alert_history.async_record_health_report(
                report, notified_services=sent_to
            )

        return {**report, "notified_services": sent_to}


class WhiskerPetIdCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls LR5 PET_VISIT events, runs Hybrid + Gemini Vision Pet ID, and triggers alerts."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=DEFAULT_SCAN_INTERVAL_MINUTES),
        )
        self._health_coordinator: WhiskerHealthCoordinator | None = None
        self._alert_history: AlertHistoryManager | None = None
        self._ai_log: AiActivityLogManager | None = None
        self._store: Store[dict[str, Any]] = Store(
            hass, AUTO_ID_STORE_VERSION, AUTO_ID_STORE_KEY
        )
        self._verify_lock = asyncio.Lock()
        self._reactive_unsub: CALLBACK_TYPE | None = None
        self._debounce_unsub: CALLBACK_TYPE | None = None
        self._processed_ids: list[str] = []
        self._processed_set: set[str] = set()
        self._clean_baselines: dict[str, float] = {}
        self._recent_decisions: list[dict[str, Any]] = []
        self._backoff_until: datetime | None = None
        self._stats: dict[str, Any] = {
            "auto_reassigned_count": 0,
            "scale_unassigned_count": 0,
            "fast_path_count": 0,
            "gemini_calls_count": 0,
            "suggested_count": 0,
            "uncertain_count": 0,
            "last_run_at": None,
            "last_error": None,
        }

    def option(self, key: str, default: Any) -> Any:
        """Read a configured option from the entry with fallback default."""
        return self.config_entry.options.get(key, default)

    def attach_health_coordinator(
        self, health_coordinator: WhiskerHealthCoordinator
    ) -> None:
        """Attach health coordinator for reactive cluster alerts on poll updates."""
        self._health_coordinator = health_coordinator

    def attach_alert_history(self, alert_history: AlertHistoryManager) -> None:
        """Attach persistent alert history manager."""
        self._alert_history = alert_history

    def attach_ai_log(self, ai_log: AiActivityLogManager) -> None:
        """Attach persistent AI activity logger."""
        self._ai_log = ai_log

    async def async_load_store(self) -> None:
        """Load persisted processed event IDs, baselines, and decision audit log."""
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            raw_ids = stored.get("processed_event_ids") or []
            if isinstance(raw_ids, list):
                self._processed_ids = [str(eid) for eid in raw_ids[-_MAX_PROCESSED_IDS:]]
                self._processed_set = set(self._processed_ids)

            raw_bases = stored.get("clean_baselines") or {}
            if isinstance(raw_bases, dict):
                self._clean_baselines = {
                    str(k): round(float(v), 2)
                    for k, v in raw_bases.items()
                    if isinstance(v, (int, float)) and float(v) > 0
                }

            raw_decisions = stored.get("recent_decisions") or []
            if isinstance(raw_decisions, list):
                self._recent_decisions = [
                    item for item in raw_decisions[:_MAX_RECENT_DECISIONS] if isinstance(item, dict)
                ]

            raw_stats = stored.get("stats") or {}
            if isinstance(raw_stats, dict):
                for key in self._stats:
                    if key in raw_stats:
                        self._stats[key] = raw_stats[key]

        try:
            root = get_media_root(self.hass)
            await self.hass.async_add_executor_job(cleanup_stale_visit_media, root, 3600)
        except Exception as err:
            _LOGGER.debug("Skipping startup media cache sweep: %s", err)

    async def _async_save_store(self) -> None:
        """Persist processed event IDs, clean baselines, and decision history."""
        await self._store.async_save(
            {
                "processed_event_ids": self._processed_ids[-_MAX_PROCESSED_IDS:],
                "clean_baselines": self._clean_baselines,
                "recent_decisions": self._recent_decisions[:_MAX_RECENT_DECISIONS],
                "stats": self._stats,
            }
        )

    def _record_processed(self, event_id: str) -> None:
        if not event_id or event_id in self._processed_set:
            return
        self._processed_ids.append(event_id)
        self._processed_set.add(event_id)
        if len(self._processed_ids) > _MAX_PROCESSED_IDS:
            removed = self._processed_ids[: len(self._processed_ids) - _MAX_PROCESSED_IDS]
            self._processed_ids = self._processed_ids[-_MAX_PROCESSED_IDS:]
            for old_id in removed:
                self._processed_set.discard(old_id)

    def _record_decision(self, entry: dict[str, Any]) -> None:
        self._recent_decisions.insert(0, entry)
        self._recent_decisions = self._recent_decisions[:_MAX_RECENT_DECISIONS]

    def get_ai_status_payload(self) -> dict[str, Any]:
        """Build attributes snapshot for sensor.ha_whisker_pet_id_ai_pet_id_status."""
        mode = str(self.option(CONF_AUTO_PET_ID_MODE, DEFAULT_AUTO_PET_ID_MODE))
        now_utc = datetime.now(timezone.utc)
        in_backoff = self._backoff_until is not None and now_utc < self._backoff_until
        return {
            "state": "backoff" if in_backoff else mode,
            "mode": mode,
            "enable_hybrid_fast_path": bool(
                self.option(CONF_ENABLE_HYBRID_FAST_PATH, DEFAULT_ENABLE_HYBRID_FAST_PATH)
            ),
            "video_escalation": str(
                self.option(CONF_VIDEO_ESCALATION, DEFAULT_VIDEO_ESCALATION)
            ),
            "auto_pet_id_min_confidence": str(
                self.option(
                    CONF_AUTO_PET_ID_MIN_CONFIDENCE, DEFAULT_AUTO_PET_ID_MIN_CONFIDENCE
                )
            ),
            "auto_unassign_scale_glitches": bool(
                self.option(
                    CONF_AUTO_UNASSIGN_SCALE_GLITCHES,
                    DEFAULT_AUTO_UNASSIGN_SCALE_GLITCHES,
                )
            ),
            "auto_pet_id_notify": str(
                self.option(CONF_AUTO_PET_ID_NOTIFY, DEFAULT_AUTO_PET_ID_NOTIFY)
            ),
            "clean_baselines": dict(self._clean_baselines),
            "auto_reassigned_count": int(self._stats.get("auto_reassigned_count", 0)),
            "scale_unassigned_count": int(self._stats.get("scale_unassigned_count", 0)),
            "fast_path_count": int(self._stats.get("fast_path_count", 0)),
            "gemini_calls_count": int(self._stats.get("gemini_calls_count", 0)),
            "suggested_count": int(self._stats.get("suggested_count", 0)),
            "uncertain_count": int(self._stats.get("uncertain_count", 0)),
            "backoff_until": (
                self._backoff_until.isoformat() if in_backoff and self._backoff_until else None
            ),
            "last_run_at": self._stats.get("last_run_at"),
            "last_error": self._stats.get("last_error"),
            "recent_decisions": list(self._recent_decisions),
        }

    def start_reactive_listener(self) -> None:
        """Watch core litterrobot pet sensors for visits and debounce clip verification."""
        self.stop_reactive_listener()
        if str(self.option(CONF_AUTO_PET_ID_MODE, DEFAULT_AUTO_PET_ID_MODE)) == "off":
            return

        try:
            ent_reg = er.async_get(self.hass)
            watched = [
                entry.entity_id
                for entry in ent_reg.entities.values()
                if entry.platform == LITTERROBOT_DOMAIN
                and entry.domain == "sensor"
                and (
                    entry.entity_id.endswith("_weight")
                    or entry.entity_id.endswith("_pet_visits")
                    or entry.entity_id.endswith("_visits_today")
                )
            ]
        except Exception as err:
            _LOGGER.debug("Unable to enumerate litterrobot entities: %s", err)
            watched = []

        if not watched:
            return

        self._reactive_unsub = async_track_state_change_event(
            self.hass, watched, self._async_on_litterrobot_event
        )
        _LOGGER.debug("Watching %s litterrobot entities for Pet ID verification", len(watched))

    def stop_reactive_listener(self) -> None:
        """Cancel reactive state listeners and any pending debounce timer."""
        if self._reactive_unsub is not None:
            self._reactive_unsub()
            self._reactive_unsub = None
        if self._debounce_unsub is not None:
            self._debounce_unsub()
            self._debounce_unsub = None

    @callback
    def _async_on_litterrobot_event(self, event: Event) -> None:
        """Schedule a debounced verification check after a Litter-Robot visit arrives."""
        new_state = event.data.get("new_state")
        old_state = event.data.get("old_state")
        if new_state is None or old_state is None:
            return
        if new_state.state in ("unknown", "unavailable", old_state.state):
            return
        if str(self.option(CONF_AUTO_PET_ID_MODE, DEFAULT_AUTO_PET_ID_MODE)) == "off":
            return

        delay = int(
            self.option(
                CONF_AUTO_PET_ID_CLIP_DELAY_SECONDS,
                DEFAULT_AUTO_PET_ID_CLIP_DELAY_SECONDS,
            )
        )
        if self._debounce_unsub is not None:
            self._debounce_unsub()
        self._debounce_unsub = async_call_later(
            self.hass,
            max(30, delay),
            self._async_reactive_timer_fired,
        )

    @callback
    def _async_reactive_timer_fired(self, _now: datetime) -> None:
        """Launch delayed verification once LR5 camera clip has had time to upload."""
        self._debounce_unsub = None
        self.hass.async_create_task(self._async_run_auto_verify_safe("reactive"))

    async def _async_run_auto_verify_safe(self, trigger: str) -> None:
        try:
            await self.async_verify_visits_with_ai(trigger=trigger)
        except Exception as err:
            _LOGGER.warning("Automatic Pet ID verification (%s) failed: %s", trigger, err)

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch recent PET_VISIT events and run safety-net auto-verification if needed."""
        configured_robot = str(self.option(CONF_ROBOT, DEFAULT_ROBOT)).strip() or None
        min_weight = float(
            self.option(CONF_MIN_VALID_WEIGHT_LBS, DEFAULT_MIN_VALID_WEIGHT_LBS)
        )
        max_weight = float(
            self.option(CONF_MAX_VALID_WEIGHT_LBS, DEFAULT_MAX_VALID_WEIGHT_LBS)
        )
        mismatch_lbs = float(
            self.option(CONF_WEIGHT_MISMATCH_LBS, DEFAULT_WEIGHT_MISMATCH_LBS)
        )
        try:
            data = await async_list_visits(
                self.hass,
                robot_id=configured_robot,
                limit=50,
                activity_type="PET_VISIT",
                include_clips=False,
                mismatch_threshold_lbs=mismatch_lbs,
                min_valid_weight_lbs=min_weight,
                max_valid_weight_lbs=max_weight,
                baseline_overrides=self._clean_baselines or None,
            )
        except HomeAssistantError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Unexpected error fetching LR5 visits: {err}") from err

        visits = data.get("visits", [])
        flagged = [v for v in visits if v.get("flags")]

        if self._health_coordinator is not None:
            await self._maybe_handle_cluster_alerts(
                visits,
                tz_name=str(data.get("timezone") or self.hass.config.time_zone or "UTC"),
            )

        mode = str(self.option(CONF_AUTO_PET_ID_MODE, DEFAULT_AUTO_PET_ID_MODE))
        now_utc = datetime.now(timezone.utc)
        in_backoff = self._backoff_until is not None and now_utc < self._backoff_until
        if mode != "off" and not in_backoff and not self._verify_lock.locked():
            clip_delay = int(
                self.option(
                    CONF_AUTO_PET_ID_CLIP_DELAY_SECONDS,
                    DEFAULT_AUTO_PET_ID_CLIP_DELAY_SECONDS,
                )
            )
            has_pending = any(
                not v.get("is_reassigned")
                and v.get("event_id") not in self._processed_set
                and (
                    (visit_dt := parse_timestamp(v.get("timestamp"))) is None
                    or (now_utc - visit_dt).total_seconds() >= clip_delay
                )
                for v in flagged
            )
            if has_pending:
                self.hass.async_create_task(self._async_run_auto_verify_safe("poll"))

        return {
            "robot": data.get("robot"),
            "serial": data.get("serial"),
            "total_visits_checked": len(visits),
            "flagged_count": len(flagged),
            "unassigned_count": sum(
                1 for v in flagged if "unassigned" in v.get("flags", [])
            ),
            "weight_mismatch_count": sum(
                1 for v in flagged if "weight_mismatch" in v.get("flags", [])
            ),
            "scale_anomaly_count": sum(
                1 for v in flagged if "scale_anomaly" in v.get("flags", [])
            ),
            "flagged_visits": [
                {
                    "event_id": v.get("event_id"),
                    "local_time": v.get("local_time"),
                    "weight_lbs": v.get("weight_lbs"),
                    "assigned_pets": v.get("assigned_pets"),
                    "flags": v.get("flags"),
                    "closest_pets": [
                        c.get("name") for c in v.get("closest_pets_by_weight", [])[:2]
                    ],
                }
                for v in flagged[:15]
            ],
            "auto_pet_id": self.get_ai_status_payload(),
        }

    async def async_verify_visits_with_ai(
        self,
        *,
        trigger: str = "service",
        event_id: str | None = None,
        dry_run: bool | None = None,
        limit: int = 10,
        video_escalation: str | None = None,
        robot_id: str | None = None,
        force: bool = False,
        retry_unreassigned: bool = False,
    ) -> dict[str, Any]:
        """Evaluate flagged visits via Hybrid Fast-Path and Gemini Vision with safety gates."""
        manual_trigger = trigger in ("service", "fix_mismatches", "research_alert")
        run_category = {
            "fix_mismatches": "fix_mismatches",
            "research_alert": "research_alert",
            "service": "verify_visits",
        }.get(trigger, "auto_pet_id")

        async with self._verify_lock:
            run_t0 = time.monotonic()
            now_utc = datetime.now(timezone.utc)
            if (
                not manual_trigger
                and self._backoff_until is not None
                and now_utc < self._backoff_until
            ):
                return {
                    "skipped": True,
                    "reason": f"Rate-limit backoff active until {self._backoff_until.isoformat()}",
                    "decisions": [],
                }

            configured_mode = str(
                self.option(CONF_AUTO_PET_ID_MODE, DEFAULT_AUTO_PET_ID_MODE)
            )
            if dry_run is True:
                effective_mode = "dry_run"
            elif dry_run is False:
                effective_mode = "auto_reassign"
            elif configured_mode == "off":
                effective_mode = "dry_run" if manual_trigger else "off"
            else:
                effective_mode = configured_mode

            if effective_mode == "off":
                if manual_trigger and self._ai_log is not None:
                    await self._ai_log.async_log(
                        category=run_category,
                        level="warning",
                        title=f"{run_category.replace('_', ' ').title()} skipped (off)",
                        summary="Auto Pet ID mode is off.",
                        trigger=trigger,
                        duration_ms=int((time.monotonic() - run_t0) * 1000),
                        outcome="skipped",
                    )
                return {"skipped": True, "reason": "auto_pet_id_mode is off", "decisions": []}

            use_fast_path = bool(
                self.option(CONF_ENABLE_HYBRID_FAST_PATH, DEFAULT_ENABLE_HYBRID_FAST_PATH)
            )
            esc_mode = (
                video_escalation
                if video_escalation is not None
                else str(self.option(CONF_VIDEO_ESCALATION, DEFAULT_VIDEO_ESCALATION))
            )
            min_conf = str(
                self.option(
                    CONF_AUTO_PET_ID_MIN_CONFIDENCE, DEFAULT_AUTO_PET_ID_MIN_CONFIDENCE
                )
            )
            unassign_glitches = bool(
                self.option(
                    CONF_AUTO_UNASSIGN_SCALE_GLITCHES,
                    DEFAULT_AUTO_UNASSIGN_SCALE_GLITCHES,
                )
            )
            notify_mode = str(
                self.option(CONF_AUTO_PET_ID_NOTIFY, DEFAULT_AUTO_PET_ID_NOTIFY)
            )
            ai_task_entity = str(
                self.option(CONF_AI_TASK_ENTITY, DEFAULT_AI_TASK_ENTITY)
            )
            effective_robot = (
                robot_id
                or str(self.option(CONF_ROBOT, DEFAULT_ROBOT)).strip()
                or None
            )
            min_weight = float(
                self.option(CONF_MIN_VALID_WEIGHT_LBS, DEFAULT_MIN_VALID_WEIGHT_LBS)
            )
            max_weight = float(
                self.option(CONF_MAX_VALID_WEIGHT_LBS, DEFAULT_MAX_VALID_WEIGHT_LBS)
            )
            mismatch_lbs = float(
                self.option(CONF_WEIGHT_MISMATCH_LBS, DEFAULT_WEIGHT_MISMATCH_LBS)
            )
            snapshot_max_files = int(
                self.option(CONF_SNAPSHOT_MAX_FILES, SNAPSHOT_MAX_FILES)
            )
            clip_delay = int(
                self.option(
                    CONF_AUTO_PET_ID_CLIP_DELAY_SECONDS,
                    DEFAULT_AUTO_PET_ID_CLIP_DELAY_SECONDS,
                )
            )
            max_per_run = int(
                self.option(CONF_AUTO_PET_ID_MAX_PER_RUN, DEFAULT_AUTO_PET_ID_MAX_PER_RUN)
            )
            batch_cap = (
                min(max(1, limit), max_per_run)
                if not manual_trigger
                else max(1, limit)
            )

            _, lr_coordinator, account = get_litterrobot_runtime(self.hass)
            websession = getattr(getattr(account, "session", None), "websession", None)

            pets_resp = await async_get_pets_summary(self.hass, refresh=False)
            pets = pets_resp.get("pets", [])
            self._clean_baselines = compute_clean_baselines(
                pets,
                self._clean_baselines,
                min_valid_weight_lbs=min_weight,
                max_valid_weight_lbs=max_weight,
            )

            visits_resp = await async_list_visits(
                self.hass,
                robot_id=effective_robot,
                limit=max(40, batch_cap * 3),
                activity_type="PET_VISIT",
                include_clips=True,
                mismatch_threshold_lbs=mismatch_lbs,
                min_valid_weight_lbs=min_weight,
                max_valid_weight_lbs=max_weight,
                baseline_overrides=self._clean_baselines,
            )
            visits = visits_resp.get("visits", [])

            visits_scanned = len(visits)
            flagged_in_window = 0
            skipped_processed = 0
            skipped_clip_delay = 0
            if event_id:
                target_id = event_id.strip()
                candidates = [v for v in visits if v.get("event_id") == target_id]
                if not candidates:
                    if self._ai_log is not None:
                        await self._ai_log.async_log(
                            category=run_category,
                            level="error",
                            title=f"{run_category.replace('_', ' ').title()} failed",
                            summary=f"PET_VISIT event_id '{target_id}' was not found in recent visits.",
                            trigger=trigger,
                            duration_ms=int((time.monotonic() - run_t0) * 1000),
                            ai_task_entity=ai_task_entity,
                            event_id=target_id,
                            outcome="not_found",
                            details={"visits_scanned": visits_scanned},
                        )
                    raise HomeAssistantError(
                        f"PET_VISIT event_id '{target_id}' was not found in recent visits."
                    )
                flagged_in_window = len(candidates)
            else:
                candidates = []
                for visit in visits:
                    eid = str(visit.get("event_id") or "")
                    if not eid or not visit.get("flags"):
                        continue
                    flagged_in_window += 1
                    if visit.get("is_reassigned") is True and not force:
                        continue
                    if (
                        eid in self._processed_set
                        and not force
                        and not retry_unreassigned
                    ):
                        skipped_processed += 1
                        continue
                    if not manual_trigger:
                        vdt = parse_timestamp(visit.get("timestamp"))
                        if vdt is not None and (now_utc - vdt).total_seconds() < clip_delay:
                            skipped_clip_delay += 1
                            continue
                    candidates.append(visit)
                    if len(candidates) >= batch_cap:
                        break

            ref_attachments: list[dict[str, str]] | None = None
            uses_sheet = False
            ref_pet_order: list[str] = []
            media_root = get_media_root(self.hass)

            decisions: list[dict[str, Any]] = []
            mutated = False
            rate_limited = False
            fast_path_runs = 0
            ai_vision_calls = 0

            for visit in candidates:
                eid = str(visit.get("event_id") or "")
                weight_lbs = visit.get("weight_lbs")
                assigned_pets = [str(p) for p in (visit.get("assigned_pets") or []) if p]

                if (
                    isinstance(weight_lbs, (int, float))
                    and not isinstance(weight_lbs, bool)
                    and float(weight_lbs) < min_weight
                    and unassign_glitches
                    and assigned_pets
                ):
                    raw_decision = {
                        "recommended_pet": "UNASSIGN",
                        "confidence": "high",
                        "confidence_score": 0.99,
                        "visual_match": "fast_path",
                        "needs_video": False,
                        "stage": "scale_glitch",
                        "reasoning": f"Invalid {float(weight_lbs):.2f} lb scale glitch; unassigning from {assigned_pets[0]}.",
                    }
                else:
                    fast_decision = evaluate_hybrid_fast_path(
                        visit,
                        self._clean_baselines,
                        enabled=use_fast_path,
                        min_valid_weight_lbs=min_weight,
                        max_valid_weight_lbs=max_weight,
                    )
                    if fast_decision is not None:
                        raw_decision = fast_decision
                        fast_path_runs += 1
                        self._stats["fast_path_count"] = int(
                            self._stats.get("fast_path_count", 0)
                        ) + 1
                    else:
                        if ref_attachments is None:
                            ref_attachments, uses_sheet, ref_pet_order = (
                                await async_prepare_reference_attachments(
                                    self.hass,
                                    websession,
                                    pets,
                                    self._clean_baselines,
                                    media_root,
                                )
                            )
                        try:
                            ai_vision_calls += 1
                            raw_decision = await async_verify_visit_with_gemini(
                                self.hass,
                                websession,
                                visit,
                                pets,
                                self._clean_baselines,
                                ref_attachments,
                                uses_roster_sheet=uses_sheet,
                                ref_pet_order=ref_pet_order,
                                media_root=media_root,
                                ai_task_entity=ai_task_entity,
                                video_escalation=esc_mode,
                                robot_id=effective_robot,
                                min_valid_weight_lbs=min_weight,
                                max_valid_weight_lbs=max_weight,
                                ai_log=self._ai_log,
                                trigger=trigger,
                            )
                            self._stats["gemini_calls_count"] = int(
                                self._stats.get("gemini_calls_count", 0)
                            ) + 1
                        except GeminiRateLimitError as rate_err:
                            self._backoff_until = now_utc + timedelta(
                                minutes=AUTO_PET_ID_BACKOFF_MINUTES
                            )
                            self._stats["last_error"] = str(rate_err)
                            rate_limited = True
                            _LOGGER.warning(
                                "AI Vision quota/rate-limit hit; pausing auto Pet ID for %sm: %s",
                                AUTO_PET_ID_BACKOFF_MINUTES,
                                rate_err,
                            )
                            break
                        except Exception as err:
                            _LOGGER.warning(
                                "AI Vision Pet ID failed on event %s: %s", eid, err
                            )
                            self._stats["last_error"] = str(err)
                            raw_decision = {
                                "recommended_pet": "UNCERTAIN",
                                "confidence": "low",
                                "confidence_score": 0.0,
                                "visual_match": "unclear",
                                "needs_video": False,
                                "stage": "gemini_error",
                                "reasoning": f"AI Vision verification error: {err}",
                            }

                gated = evaluate_reassignment_safety(
                    raw_decision,
                    visit,
                    self._clean_baselines,
                    mode=effective_mode,
                    min_confidence=min_conf,
                    min_valid_weight_lbs=min_weight,
                )
                action = gated["action"]
                from_pet = gated["from_pet"]
                to_pet = gated["to_pet"]

                if action in ("reassign", "assign", "unassign"):
                    try:
                        await async_reassign_visit(
                            self.hass,
                            event_id=eid,
                            from_pet=from_pet,
                            to_pet=to_pet,
                            robot_id=effective_robot,
                            refresh=False,
                        )
                        mutated = True
                        if action == "unassign":
                            self._stats["scale_unassigned_count"] = int(
                                self._stats.get("scale_unassigned_count", 0)
                            ) + 1
                        else:
                            self._stats["auto_reassigned_count"] = int(
                                self._stats.get("auto_reassigned_count", 0)
                            ) + 1
                        if self._ai_log is not None:
                            await self._ai_log.async_log(
                                category="reassign",
                                level="success",
                                title=f"{action.title()}: {from_pet or 'Unassigned'} → {to_pet or 'Unassigned'}",
                                summary=gated["reason"],
                                trigger=trigger,
                                ai_task_entity=ai_task_entity,
                                pet=to_pet or from_pet,
                                event_id=eid,
                                outcome=action,
                                details={
                                    "weight_lbs": weight_lbs,
                                    "from_pet": from_pet,
                                    "to_pet": to_pet,
                                    "stage": raw_decision.get("stage"),
                                    "confidence": raw_decision.get("confidence"),
                                    "confidence_score": raw_decision.get("confidence_score"),
                                },
                            )
                    except HomeAssistantError as mut_err:
                        action = "needs_review"
                        gated["reason"] = f"Whisker mutation failed: {mut_err}"
                        self._stats["last_error"] = str(mut_err)
                        if self._ai_log is not None:
                            await self._ai_log.async_log(
                                category="reassign",
                                level="error",
                                title=f"Reassign failed: {from_pet or 'Unassigned'} → {to_pet or 'Unassigned'}",
                                summary=str(mut_err),
                                trigger=trigger,
                                ai_task_entity=ai_task_entity,
                                pet=to_pet or from_pet,
                                event_id=eid,
                                outcome="failed",
                                details={
                                    "weight_lbs": weight_lbs,
                                    "from_pet": from_pet,
                                    "to_pet": to_pet,
                                    "error": str(mut_err),
                                },
                            )

                if action.startswith("dry_run_"):
                    self._stats["suggested_count"] = int(
                        self._stats.get("suggested_count", 0)
                    ) + 1
                elif action == "needs_review":
                    self._stats["uncertain_count"] = int(
                        self._stats.get("uncertain_count", 0)
                    ) + 1

                snapshot_camera = str(
                    self.option(
                        CONF_SNAPSHOT_CAMERA_ENTITY, DEFAULT_SNAPSHOT_CAMERA_ENTITY
                    )
                ).strip()
                robot_label = str(
                    visits_resp.get("robot") or "Litter-Robot"
                ).strip() or "Litter-Robot"
                vdt_rec = parse_timestamp(visit.get("timestamp"))
                is_recent_rec = (
                    vdt_rec is None
                    or abs((now_utc - vdt_rec).total_seconds())
                    <= SNAPSHOT_LIVE_CAMERA_MAX_AGE_SECONDS
                )
                snapshots = await async_save_visit_snapshots(
                    self.hass,
                    websession,
                    visit,
                    camera_entity_id=snapshot_camera,
                    capture_live_camera=is_recent_rec,
                    robot_label=robot_label,
                    max_files=snapshot_max_files,
                )

                record = {
                    "processed_at": datetime.now(timezone.utc).isoformat(),
                    "event_id": eid,
                    "local_time": visit.get("local_time"),
                    "weight_lbs": weight_lbs,
                    "from_pet": from_pet,
                    "to_pet": to_pet,
                    "stage": raw_decision.get("stage"),
                    "confidence": raw_decision.get("confidence"),
                    "confidence_score": raw_decision.get("confidence_score"),
                    "visual_match": raw_decision.get("visual_match"),
                    "action": action,
                    "reasoning": gated["reason"],
                    "snapshots": snapshots,
                    "snapshot_url": snapshots[0]["url"] if snapshots else None,
                }
                decisions.append(record)
                self._record_decision(record)
                if raw_decision.get("stage") != "gemini_error":
                    self._record_processed(eid)

            if not rate_limited and decisions:
                self._stats["last_error"] = None
            self._stats["last_run_at"] = datetime.now(timezone.utc).isoformat()
            await self._async_save_store()

            if mutated and lr_coordinator is not None:
                await lr_coordinator.async_request_refresh()

            # Send notifications according to policy
            notified_to: list[str] = []
            notify_target = str(
                self.option(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE)
            ).strip()
            if notify_target and decisions and notify_mode != "none":
                review_items = [d for d in decisions if d["action"] == "needs_review"]
                action_items = [
                    d for d in decisions if d["action"] in ("reassign", "assign", "unassign")
                ]
                notify_lines: list[str] = []
                title = "Whisker Pet ID Review Needed"
                if notify_mode == "all_actions" and (action_items or review_items):
                    title = "Whisker Pet ID Auto-Update"
                    for item in (action_items + review_items)[:5]:
                        notify_lines.append(
                            f"- {item['action']}: {item['from_pet'] or 'Unassigned'} -> {item['to_pet'] or 'Unassigned'} "
                            f"({item['weight_lbs']} lb, {item['stage']}): {item['reasoning']}"
                        )
                elif notify_mode == "uncertain_only" and review_items:
                    for item in review_items[:5]:
                        notify_lines.append(
                            f"- Review needed ({item['local_time']}, {item['weight_lbs']} lb, currently {item['from_pet'] or 'Unassigned'}): "
                            f"{item['reasoning']}"
                        )

                if notify_lines:
                    dashboard_path = str(
                        self.option(CONF_DASHBOARD_PATH, DEFAULT_DASHBOARD_PATH)
                    ).strip()
                    click_url = dashboard_path or None
                    first_snap_url: str | None = None
                    for item in (review_items + action_items):
                        if item.get("snapshot_url"):
                            first_snap_url = str(item["snapshot_url"])
                            break
                    first_rev_aid: str | None = (
                        f"pet_id_review:{review_items[0]['event_id']}"
                        if review_items and review_items[0].get("event_id")
                        else None
                    )
                    notify_actions = (
                        [
                            {
                                "action": f"WHISKER_RESEARCH:{first_rev_aid}",
                                "title": "Research with AI",
                            },
                            {
                                "action": f"WHISKER_DISMISS:{first_rev_aid}",
                                "title": "Dismiss",
                            },
                        ]
                        if first_rev_aid
                        else None
                    )
                    notified_to = await async_send_health_notifications(
                        self.hass,
                        notify_target=notify_target,
                        title=title,
                        message="\n".join(notify_lines)[:1800],
                        tag="whisker_pet_id_verification",
                        image_url=first_snap_url,
                        click_url=click_url,
                        actions=notify_actions,
                    )

            if self._alert_history is not None:
                for item in decisions:
                    if item["action"] == "needs_review":
                        await self._alert_history.async_record_pet_id_review(
                            item,
                            notified_services=notified_to if notify_mode != "none" else [],
                        )
                    elif item["action"] in ("reassign", "assign", "unassign"):
                        await self._alert_history.async_resolve_pet_id_review(
                            str(item["event_id"])
                        )

            if self._ai_log is not None and (manual_trigger or candidates or rate_limited):
                reassigned_cnt = sum(
                    1 for d in decisions if d.get("action") == "reassign"
                )
                assigned_cnt = sum(1 for d in decisions if d.get("action") == "assign")
                unassigned_cnt = sum(
                    1 for d in decisions if d.get("action") == "unassign"
                )
                needs_review_cnt = sum(
                    1 for d in decisions if d.get("action") == "needs_review"
                )
                dry_run_cnt = sum(
                    1
                    for d in decisions
                    if str(d.get("action") or "").startswith("dry_run_")
                )
                run_duration_ms = int((time.monotonic() - run_t0) * 1000)
                run_snaps: list[dict[str, str]] = []
                for d in decisions:
                    for snap in d.get("snapshots") or []:
                        if isinstance(snap, dict) and snap.get("url"):
                            run_snaps.append(snap)
                            if len(run_snaps) >= 2:
                                break
                    if len(run_snaps) >= 2:
                        break
                cat_label = {
                    "fix_mismatches": "Fix Mismatches",
                    "research_alert": "Research & Fix",
                    "verify_visits": "Verify Visits",
                    "auto_pet_id": "Auto Pet ID",
                }.get(run_category, "Pet ID Check")
                if rate_limited:
                    run_level = "error"
                    run_title = f"{cat_label} paused (AI rate limit)"
                elif needs_review_cnt > 0 and (reassigned_cnt + assigned_cnt + unassigned_cnt) == 0:
                    run_level = "warning"
                    run_title = f"{cat_label}: {needs_review_cnt} needs review"
                elif (reassigned_cnt + assigned_cnt + unassigned_cnt) > 0:
                    run_level = "success"
                    run_title = (
                        f"{cat_label}: fixed {reassigned_cnt + assigned_cnt + unassigned_cnt} "
                        f"of {len(decisions)}"
                    )
                elif len(candidates) == 0:
                    run_level = "info"
                    run_title = f"{cat_label}: no flagged visits to check"
                else:
                    run_level = "info"
                    run_title = f"{cat_label}: checked {len(decisions)} visit(s)"
                run_summary = (
                    f"Scanned {visits_scanned} visits ({flagged_in_window} flagged, "
                    f"{len(candidates)} checked, {fast_path_runs} fast-path, "
                    f"{ai_vision_calls} AI vision, "
                    f"{reassigned_cnt + assigned_cnt + unassigned_cnt} updated, "
                    f"{needs_review_cnt} review)."
                )
                await self._ai_log.async_log(
                    category=run_category,
                    level=run_level,
                    title=run_title,
                    summary=run_summary,
                    trigger=trigger,
                    duration_ms=run_duration_ms,
                    ai_task_entity=ai_task_entity,
                    pet=(
                        decisions[0].get("to_pet") or decisions[0].get("from_pet")
                        if len(decisions) == 1
                        else None
                    ),
                    event_id=decisions[0].get("event_id") if len(decisions) == 1 else event_id,
                    outcome=effective_mode,
                    details={
                        "mode": effective_mode,
                        "visits_scanned": visits_scanned,
                        "flagged_in_window": flagged_in_window,
                        "skipped_processed": skipped_processed,
                        "skipped_clip_delay": skipped_clip_delay,
                        "candidates_checked": len(candidates),
                        "fast_path": fast_path_runs,
                        "ai_vision": ai_vision_calls,
                        "reassigned": reassigned_cnt,
                        "assigned": assigned_cnt,
                        "unassigned": unassigned_cnt,
                        "needs_review": needs_review_cnt,
                        "dry_run": dry_run_cnt,
                        "rate_limited": rate_limited,
                        "decisions": [
                            f"{d.get('event_id')}: {d.get('from_pet') or 'Unassigned'} -> {d.get('to_pet') or '—'} [{d.get('stage')}/{d.get('action')}]"
                            for d in decisions
                        ],
                    },
                    snapshots=run_snaps,
                )

            # Update entity snapshots immediately
            if isinstance(self.data, dict):
                if mutated:
                    # Trigger a clean coordinator poll in background without re-entering verify lock
                    self.hass.async_create_task(self.async_request_refresh())
                else:
                    self.async_set_updated_data(
                        {**self.data, "auto_pet_id": self.get_ai_status_payload()}
                    )

            return {
                "mode": effective_mode,
                "trigger": trigger,
                "checked_candidates": len(candidates),
                "mutated": mutated,
                "rate_limited": rate_limited,
                "clean_baselines": dict(self._clean_baselines),
                "notified_services": notified_to,
                "decisions": decisions,
            }

    async def _maybe_handle_cluster_alerts(
        self, visits: list[dict[str, Any]], *, tz_name: str
    ) -> None:
        """Detect newly formed repeat-visit clusters deterministically before invoking Gemini."""
        hc = self._health_coordinator
        if hc is None:
            return
        try:
            pets_resp = await async_get_pets_summary(self.hass, refresh=False)
            ctx = build_health_context(
                visits,
                pets_resp.get("pets", []),
                tz_name=tz_name,
                window_hours=int(
                    hc.option(CONF_HEALTH_WINDOW_HOURS, DEFAULT_HEALTH_WINDOW_HOURS)
                ),
                cluster_window_minutes=int(
                    hc.option(CONF_CLUSTER_WINDOW_MINUTES, DEFAULT_CLUSTER_WINDOW_MINUTES)
                ),
                cluster_min_visits=int(
                    hc.option(CONF_CLUSTER_MIN_VISITS, DEFAULT_CLUSTER_MIN_VISITS)
                ),
                absence_alert_hours=int(
                    hc.option(CONF_ABSENCE_ALERT_HOURS, DEFAULT_ABSENCE_ALERT_HOURS)
                ),
                weight_drift_pct=float(
                    hc.option(CONF_WEIGHT_DRIFT_PCT, DEFAULT_WEIGHT_DRIFT_PCT)
                ),
            )
            fresh_clusters = [
                c
                for c in ctx.get("clusters", [])
                if hc.should_trigger_cluster_alert(c)
            ]
            if fresh_clusters:
                push_enabled = bool(
                    hc.option(CONF_ENABLE_PUSH_ALERTS, DEFAULT_ENABLE_PUSH_ALERTS)
                )
                report = await hc.async_run_health_summary(
                    trigger="cluster_alert",
                    use_ai=True,
                    notify=push_enabled,
                )
                hc.mark_clusters_alerted(fresh_clusters)
                _LOGGER.info(
                    "Cluster alert processed (%s clusters, status=%s, notified=%s)",
                    len(fresh_clusters),
                    report.get("overall_status"),
                    report.get("notified_services"),
                )
        except Exception as err:
            _LOGGER.debug("Skipping reactive cluster check: %s", err)
