"""Persistent AI & Pet Health activity logger for troubleshooting and UI viewing."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Any, Callable
import uuid

from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .api import parse_timestamp
from .const import (
    AI_LOG_CATEGORIES,
    AI_LOG_LEVELS,
    AI_LOG_MAX_ENTRIES,
    AI_LOG_STORE_KEY,
    AI_LOG_STORE_VERSION,
    EVENT_AI_LOG,
)

_LOGGER = logging.getLogger(__name__)

_LONG_TEXT_KEYS = {"prompt_preview", "response_preview"}
_MAX_LONG_TEXT_CHARS = 1200
_MAX_STRING_CHARS = 600
_MAX_LIST_ITEMS = 25


def _truncate_str(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return f"{text[: max_len - 1]}…"


def _sanitize_value(value: Any, *, key: str = "", depth: int = 0) -> Any:
    """Recursively bound strings and collections stored inside details."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        max_len = _MAX_LONG_TEXT_CHARS if key in _LONG_TEXT_KEYS else _MAX_STRING_CHARS
        return _truncate_str(value, max_len)
    if depth >= 4:
        return _truncate_str(str(value), _MAX_STRING_CHARS)
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in list(value.items())[:40]:
            sk = str(k)
            out[sk] = _sanitize_value(v, key=sk, depth=depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [
            _sanitize_value(item, key=key, depth=depth + 1)
            for item in list(value)[:_MAX_LIST_ITEMS]
        ]
    return _truncate_str(str(value), _MAX_STRING_CHARS)


class AiActivityLogManager:
    """Persist structured AI Vision, Fix Mismatches, Health AI, and reassignment logs."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        max_entries: int = AI_LOG_MAX_ENTRIES,
    ) -> None:
        """Initialize the persistent AI activity log store."""
        self.hass = hass
        self._max_entries = max(20, int(max_entries))
        self._store: Store[dict[str, Any]] = Store(
            hass, AI_LOG_STORE_VERSION, AI_LOG_STORE_KEY
        )
        self._entries: list[dict[str, Any]] = []
        self._listeners: list[Callable[[], None]] = []
        self._last_context: Context | None = None
        self._entity_id: str | None = None

    def set_entity_id(self, entity_id: str | None) -> None:
        """Register the AI activity log sensor entity_id for Logbook linking."""
        if isinstance(entity_id, str) and entity_id.strip():
            self._entity_id = entity_id.strip()

    @property
    def last_context(self) -> Context | None:
        """Return the latest Context created for an emitted AI log event."""
        return self._last_context

    def add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Register a listener invoked whenever log entries change."""
        self._listeners.append(listener)

        @callback
        def _unsub() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _unsub

    def _notify_listeners(self) -> None:
        try:
            for listener in list(self._listeners):
                try:
                    listener()
                except Exception as err:
                    _LOGGER.debug("AI activity log listener error: %s", err)
        finally:
            self._last_context = None

    def _fire_log_event(self, entry: dict[str, Any]) -> None:
        """Emit a compact HA event for Logbook and automations."""
        ctx = Context()
        self._last_context = ctx
        bus = getattr(self.hass, "bus", None)
        async_fire = getattr(bus, "async_fire", None)
        if callable(async_fire):
            payload: dict[str, Any] = {
                "id": entry.get("id"),
                "category": entry.get("category"),
                "level": entry.get("level"),
                "title": entry.get("title"),
                "summary": entry.get("summary"),
                "pet": entry.get("pet"),
                "event_id": entry.get("event_id"),
                "alert_id": entry.get("alert_id"),
                "outcome": entry.get("outcome"),
                "duration_ms": entry.get("duration_ms"),
            }
            if self._entity_id:
                payload["entity_id"] = self._entity_id
            try:
                async_fire(EVENT_AI_LOG, payload, context=ctx)
            except TypeError:
                async_fire(EVENT_AI_LOG, payload)

    async def async_load(self) -> None:
        """Load persisted AI activity entries from Home Assistant storage."""
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            raw = stored.get("entries") or []
            if isinstance(raw, list):
                self._entries = [
                    dict(item)
                    for item in raw[: self._max_entries]
                    if isinstance(item, dict)
                ]
                self._entries.sort(
                    key=lambda item: str(item.get("timestamp") or ""), reverse=True
                )

    async def async_save(self) -> None:
        """Persist bounded log entries and notify entity listeners."""
        self._entries.sort(
            key=lambda item: str(item.get("timestamp") or ""), reverse=True
        )
        self._entries = self._entries[: self._max_entries]
        await self._store.async_save({"entries": self._entries})
        self._notify_listeners()

    async def async_log(
        self,
        *,
        category: str,
        level: str = "info",
        title: str,
        summary: str = "",
        trigger: str = "",
        duration_ms: int | None = None,
        ai_task_entity: str = "",
        pet: str | None = None,
        event_id: str | None = None,
        alert_id: str | None = None,
        outcome: str = "",
        details: dict[str, Any] | None = None,
        snapshots: list[dict[str, str]] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Record a new AI/Pet Health activity entry, persist it, and notify listeners."""
        now_dt = parse_timestamp(now) or datetime.now(timezone.utc)
        norm_cat = str(category or "fix_mismatches").strip() or "fix_mismatches"
        if norm_cat not in AI_LOG_CATEGORIES:
            norm_cat = str(category).strip() or "fix_mismatches"
        norm_lvl = str(level or "info").strip().lower()
        if norm_lvl not in AI_LOG_LEVELS:
            norm_lvl = "info"

        clean_details = (
            _sanitize_value(details, depth=0) if isinstance(details, dict) else {}
        )
        clean_snaps: list[dict[str, str]] = []
        if isinstance(snapshots, list):
            for snap in snapshots[:4]:
                if isinstance(snap, dict) and snap.get("url"):
                    clean_snaps.append(
                        {
                            "label": _truncate_str(str(snap.get("label") or "Camera"), 80),
                            "url": _truncate_str(str(snap["url"]), 300),
                        }
                    )

        entry: dict[str, Any] = {
            "id": uuid.uuid4().hex[:12],
            "timestamp": now_dt.isoformat(),
            "category": norm_cat,
            "level": norm_lvl,
            "title": _truncate_str(str(title or norm_cat), 160),
            "summary": _truncate_str(str(summary or ""), 500),
            "trigger": _truncate_str(str(trigger or ""), 64),
            "duration_ms": int(duration_ms) if duration_ms is not None else None,
            "ai_task_entity": _truncate_str(str(ai_task_entity or ""), 120),
            "pet": _truncate_str(str(pet), 64) if pet else None,
            "event_id": _truncate_str(str(event_id), 120) if event_id else None,
            "alert_id": _truncate_str(str(alert_id), 160) if alert_id else None,
            "outcome": _truncate_str(str(outcome or ""), 120),
            "details": clean_details,
            "snapshots": clean_snaps,
        }

        self._entries.insert(0, entry)
        self._fire_log_event(entry)
        await self.async_save()

        log_msg = "[%s/%s] %s — %s"
        if norm_lvl == "error":
            _LOGGER.error(log_msg, norm_cat, norm_lvl, entry["title"], entry["summary"])
        elif norm_lvl == "warning":
            _LOGGER.warning(log_msg, norm_cat, norm_lvl, entry["title"], entry["summary"])
        else:
            _LOGGER.info(log_msg, norm_cat, norm_lvl, entry["title"], entry["summary"])
        return dict(entry)

    def query(
        self,
        *,
        category: str | None = None,
        level: str | None = None,
        pet: str | None = None,
        search: str | None = None,
        days: int | None = None,
        limit: int = 50,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Filter stored AI activity log entries for services and dashboards."""
        now_dt = parse_timestamp(now) or datetime.now(timezone.utc)
        cutoff = (
            now_dt - timedelta(days=days)
            if isinstance(days, int) and days > 0
            else None
        )
        cat_cf = (
            category.strip().casefold()
            if isinstance(category, str) and category.strip()
            else None
        )
        lvl_cf = (
            level.strip().casefold()
            if isinstance(level, str) and level.strip()
            else None
        )
        pet_cf = pet.strip().casefold() if isinstance(pet, str) and pet.strip() else None
        search_cf = (
            search.strip().casefold()
            if isinstance(search, str) and search.strip()
            else None
        )

        counts_by_category: dict[str, int] = {}
        counts_by_level: dict[str, int] = {}
        filtered: list[dict[str, Any]] = []

        for item in self._entries:
            cat = str(item.get("category") or "unknown")
            lvl = str(item.get("level") or "info")
            counts_by_category[cat] = counts_by_category.get(cat, 0) + 1
            counts_by_level[lvl] = counts_by_level.get(lvl, 0) + 1

            if cat_cf and cat.casefold() != cat_cf:
                continue
            if lvl_cf and lvl.casefold() != lvl_cf:
                continue
            if pet_cf:
                item_pet = str(item.get("pet") or "").casefold()
                if pet_cf not in item_pet:
                    continue
            if cutoff is not None:
                ts_dt = parse_timestamp(item.get("timestamp"))
                if ts_dt is not None and ts_dt < cutoff:
                    continue
            if search_cf:
                haystack = " ".join(
                    [
                        str(item.get("title") or ""),
                        str(item.get("summary") or ""),
                        str(item.get("outcome") or ""),
                        str(item.get("pet") or ""),
                        str(item.get("event_id") or ""),
                        str(item.get("alert_id") or ""),
                        json.dumps(item.get("details") or {}, default=str),
                    ]
                ).casefold()
                if search_cf not in haystack:
                    continue
            filtered.append(dict(item))

        bounded_limit = max(1, min(self._max_entries, int(limit or 50)))
        result_entries = filtered[:bounded_limit]
        return {
            "total_logged": len(self._entries),
            "returned": len(result_entries),
            "counts_by_category": counts_by_category,
            "counts_by_level": counts_by_level,
            "last_entry_at": self._entries[0].get("timestamp") if self._entries else None,
            "entries": result_entries,
        }

    async def async_clear(self, *, category: str | None = None) -> dict[str, int]:
        """Clear all stored log entries or only those matching a category."""
        cat_cf = (
            category.strip().casefold()
            if isinstance(category, str) and category.strip()
            else None
        )
        before = len(self._entries)
        if cat_cf is None:
            self._entries = []
        else:
            self._entries = [
                item
                for item in self._entries
                if str(item.get("category") or "").casefold() != cat_cf
            ]
        cleared = before - len(self._entries)
        if cleared > 0:
            self._fire_log_event(
                {
                    "id": uuid.uuid4().hex[:12],
                    "category": "alert_action",
                    "level": "info",
                    "title": "Cleared AI & Pet Health logs",
                    "summary": (
                        f"Cleared {cleared} {cat_cf} log entries"
                        if cat_cf
                        else f"Cleared {cleared} log entries"
                    ),
                }
            )
            await self.async_save()
        return {"cleared": cleared, "remaining": len(self._entries)}

    def get_sensor_payload(self) -> dict[str, Any]:
        """Return compact sensor state/attributes (< 1 KB; never includes full log list)."""
        counts_by_category: dict[str, int] = {}
        error_count = 0
        warning_count = 0
        for item in self._entries:
            cat = str(item.get("category") or "unknown")
            counts_by_category[cat] = counts_by_category.get(cat, 0) + 1
            lvl = str(item.get("level") or "info").lower()
            if lvl == "error":
                error_count += 1
            elif lvl == "warning":
                warning_count += 1

        latest = self._entries[0] if self._entries else None
        return {
            "total_logged": len(self._entries),
            "error_count": error_count,
            "warning_count": warning_count,
            "counts_by_category": counts_by_category,
            "last_entry_at": latest.get("timestamp") if latest else None,
            "last_category": latest.get("category") if latest else None,
            "last_level": latest.get("level") if latest else None,
            "last_title": latest.get("title") if latest else None,
            "last_summary": (
                _truncate_str(str(latest.get("summary") or ""), 240)
                if latest
                else None
            ),
        }
