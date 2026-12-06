"""Home Assistant Logbook platform descriptions for HA Whisker Pet ID."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.logbook import (
    LOGBOOK_ENTRY_DOMAIN,
    LOGBOOK_ENTRY_ENTITY_ID,
    LOGBOOK_ENTRY_ICON,
    LOGBOOK_ENTRY_MESSAGE,
    LOGBOOK_ENTRY_NAME,
)
from homeassistant.core import Event, HomeAssistant, callback

from .const import DOMAIN, EVENT_AI_LOG, EVENT_ALERT, EVENT_HEALTH_ACTIVITY

_MAX_NAME_CHARS = 140
_MAX_MESSAGE_CHARS = 320

_ALERT_SOURCE_LABELS: dict[str, str] = {
    "health_cluster": "Repeat Visits",
    "health_summary": "Health Summary",
    "health_absence": "Absence",
    "pet_absence": "Absence",
    "health_weight_drift": "Weight Drift",
    "weight_drift": "Weight Drift",
    "pet_id_review": "Pet ID Review",
}

_AI_CATEGORY_LABELS: dict[str, str] = {
    "fix_mismatches": "Fix Mismatches",
    "auto_pet_id": "Smart Cat ID",
    "verify_visits": "Verify Visits",
    "research_alert": "AI Research",
    "ai_vision": "AI Vision",
    "health_summary": "AI Health Summary",
    "reassign": "Reassign Visit",
    "alert_action": "Alert Action",
}


def _clip(text: Any, max_len: int) -> str:
    raw = str(text or "").strip()
    if len(raw) <= max_len:
        return raw
    return f"{raw[: max_len - 1]}…"


def _format_health_activity_event(data: dict[str, Any]) -> dict[str, str]:
    pet = str(data.get("pet") or "").strip()
    status = str(data.get("status") or "").strip()
    prev_status = str(data.get("previous_status") or "").strip()
    name = _clip(data.get("name"), _MAX_NAME_CHARS)
    if not name:
        transition = (
            f"{prev_status} → {status}"
            if prev_status and status and prev_status != status
            else (status or "updated")
        )
        name = _clip(
            f"{pet} health: {transition}" if pet else f"Health summary: {transition}",
            _MAX_NAME_CHARS,
        )

    message = _clip(data.get("message"), _MAX_MESSAGE_CHARS) or name
    status_cf = status.casefold()
    if status_cf == "alert":
        icon = "mdi:alert-circle-outline"
    elif status_cf == "watch":
        icon = "mdi:eye-outline"
    else:
        icon = "mdi:heart-pulse"

    result: dict[str, str] = {
        LOGBOOK_ENTRY_NAME: name,
        LOGBOOK_ENTRY_MESSAGE: message,
        LOGBOOK_ENTRY_DOMAIN: DOMAIN,
        LOGBOOK_ENTRY_ICON: icon,
    }
    entity_id = str(data.get("entity_id") or "").strip()
    if entity_id:
        result[LOGBOOK_ENTRY_ENTITY_ID] = entity_id
    return result


def _format_alert_event(data: dict[str, Any]) -> dict[str, str]:
    action = str(data.get("action") or "updated").strip() or "updated"
    source = str(data.get("source") or "").strip()
    source_label = _ALERT_SOURCE_LABELS.get(source, source.replace("_", " ").title() or "Alert")
    severity = str(data.get("severity") or "").strip()
    raw_pets = data.get("pets") or []
    pets = [str(p).strip() for p in raw_pets if str(p or "").strip()] if isinstance(raw_pets, list) else []
    pets_str = ", ".join(pets) if pets else "Household"
    headline = str(data.get("headline") or "").strip()

    prefix = f"{source_label} {action} ({pets_str})"
    name_raw = f"{prefix}: {headline}" if headline else prefix
    name = _clip(name_raw, _MAX_NAME_CHARS)

    sev_part = f"{severity} " if severity else ""
    msg_raw = (
        f"{action.title()} {sev_part}{source_label.lower()} alert for {pets_str}: {headline}"
        if headline
        else f"{action.title()} {sev_part}{source_label.lower()} alert for {pets_str}"
    )
    message = _clip(msg_raw, _MAX_MESSAGE_CHARS)
    icon = "mdi:bell-alert-outline" if action == "opened" else "mdi:bell-check-outline"

    result: dict[str, str] = {
        LOGBOOK_ENTRY_NAME: name,
        LOGBOOK_ENTRY_MESSAGE: message,
        LOGBOOK_ENTRY_DOMAIN: DOMAIN,
        LOGBOOK_ENTRY_ICON: icon,
    }
    entity_id = str(data.get("entity_id") or "").strip()
    if entity_id:
        result[LOGBOOK_ENTRY_ENTITY_ID] = entity_id
    return result


def _format_ai_log_event(data: dict[str, Any]) -> dict[str, str]:
    category = str(data.get("category") or "").strip()
    cat_label = _AI_CATEGORY_LABELS.get(category, category.replace("_", " ").title() or "AI Activity")
    title = str(data.get("title") or "").strip() or cat_label
    pet = str(data.get("pet") or "").strip()
    pet_suffix = f" ({pet})" if pet and pet.casefold() not in title.casefold() else ""
    name = _clip(f"{cat_label}: {title}{pet_suffix}", _MAX_NAME_CHARS)
    message = _clip(data.get("summary") or title, _MAX_MESSAGE_CHARS)

    result: dict[str, str] = {
        LOGBOOK_ENTRY_NAME: name,
        LOGBOOK_ENTRY_MESSAGE: message,
        LOGBOOK_ENTRY_DOMAIN: DOMAIN,
        LOGBOOK_ENTRY_ICON: "mdi:text-box-search-outline",
    }
    entity_id = str(data.get("entity_id") or "").strip()
    if entity_id:
        result[LOGBOOK_ENTRY_ENTITY_ID] = entity_id
    return result


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, str]]], None],
) -> None:
    """Describe HA Whisker Pet ID Logbook events for Activity details."""

    @callback
    def async_describe_health_activity_event(event: Event) -> dict[str, str]:
        return _format_health_activity_event(
            event.data if isinstance(event.data, dict) else {}
        )

    @callback
    def async_describe_alert_event(event: Event) -> dict[str, str]:
        return _format_alert_event(
            event.data if isinstance(event.data, dict) else {}
        )

    @callback
    def async_describe_ai_log_event(event: Event) -> dict[str, str]:
        return _format_ai_log_event(
            event.data if isinstance(event.data, dict) else {}
        )

    async_describe_event(
        DOMAIN, EVENT_HEALTH_ACTIVITY, async_describe_health_activity_event
    )
    async_describe_event(DOMAIN, EVENT_ALERT, async_describe_alert_event)
    async_describe_event(DOMAIN, EVENT_AI_LOG, async_describe_ai_log_event)
