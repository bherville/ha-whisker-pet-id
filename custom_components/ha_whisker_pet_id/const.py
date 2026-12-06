"""Constants for HA Whisker Pet ID."""

from __future__ import annotations

DOMAIN = "ha_whisker_pet_id"
INTEGRATION_VERSION = "0.9.3"
FRONTEND_SCRIPT_URL = f"/{DOMAIN}/cards.js"
LITTERROBOT_DOMAIN = "litterrobot"

LR5_ENDPOINT = "https://ub.prod.iothings.site"
CAMERA_INVENTORY_API = "https://rrntg65uwf.execute-api.us-east-1.amazonaws.com"

DEFAULT_SCAN_INTERVAL_MINUTES = 15
DEFAULT_WEIGHT_MISMATCH_LBS = 0.65
DEFAULT_MAX_VALID_WEIGHT_LBS = 25.0
DEFAULT_MIN_VALID_WEIGHT_LBS = 3.0
DEFAULT_MAX_CLIP_DELTA_SECONDS = 360

CONF_ROBOT = "robot"
CONF_AI_TASK_ENTITY = "ai_task_entity"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_DASHBOARD_PATH = "dashboard_path"
CONF_SNAPSHOT_CAMERA_ENTITY = "snapshot_camera_entity"
CONF_SNAPSHOT_MAX_FILES = "snapshot_max_files"
CONF_MIN_VALID_WEIGHT_LBS = "min_valid_weight_lbs"
CONF_MAX_VALID_WEIGHT_LBS = "max_valid_weight_lbs"
CONF_WEIGHT_MISMATCH_LBS = "weight_mismatch_lbs"
CONF_ABSENCE_ALERT_HOURS = "absence_alert_hours"
CONF_WEIGHT_DRIFT_PCT = "weight_drift_pct"
CONF_ENABLE_DAILY_SUMMARY = "enable_daily_summary"
CONF_SUMMARY_HOUR = "summary_hour"
CONF_SUMMARY_MINUTE = "summary_minute"
CONF_ENABLE_PUSH_ALERTS = "enable_push_alerts"
CONF_HEALTH_WINDOW_HOURS = "health_window_hours"
CONF_CLUSTER_WINDOW_MINUTES = "cluster_window_minutes"
CONF_CLUSTER_MIN_VISITS = "cluster_min_visits"
CONF_ALERT_COOLDOWN_HOURS = "alert_cooldown_hours"

CONF_AUTO_PET_ID_MODE = "auto_pet_id_mode"
CONF_ENABLE_HYBRID_FAST_PATH = "enable_hybrid_fast_path"
CONF_VIDEO_ESCALATION = "video_escalation"
CONF_AUTO_PET_ID_MIN_CONFIDENCE = "auto_pet_id_min_confidence"
CONF_AUTO_UNASSIGN_SCALE_GLITCHES = "auto_unassign_scale_glitches"
CONF_AUTO_PET_ID_NOTIFY = "auto_pet_id_notify"
CONF_AUTO_PET_ID_MAX_PER_RUN = "auto_pet_id_max_per_run"
CONF_AUTO_PET_ID_CLIP_DELAY_SECONDS = "auto_pet_id_clip_delay_seconds"

DEFAULT_ROBOT = ""
DEFAULT_AI_TASK_ENTITY = ""
DEFAULT_NOTIFY_SERVICE = ""
DEFAULT_DASHBOARD_PATH = ""
DEFAULT_SNAPSHOT_CAMERA_ENTITY = ""
DEFAULT_ABSENCE_ALERT_HOURS = 30
DEFAULT_WEIGHT_DRIFT_PCT = 8.0
DEFAULT_ENABLE_DAILY_SUMMARY = True
DEFAULT_SUMMARY_HOUR = 8
DEFAULT_SUMMARY_MINUTE = 0
DEFAULT_ENABLE_PUSH_ALERTS = True
DEFAULT_HEALTH_WINDOW_HOURS = 48
DEFAULT_CLUSTER_WINDOW_MINUTES = 20
DEFAULT_CLUSTER_MIN_VISITS = 3
DEFAULT_ALERT_COOLDOWN_HOURS = 6
DEFAULT_SHORT_VISIT_SECONDS = 15
DEFAULT_LONG_VISIT_SECONDS = 180

DEFAULT_AUTO_PET_ID_MODE = "off"
DEFAULT_ENABLE_HYBRID_FAST_PATH = True
DEFAULT_VIDEO_ESCALATION = "thumbnail_then_video"
DEFAULT_AUTO_PET_ID_MIN_CONFIDENCE = "high"
DEFAULT_AUTO_UNASSIGN_SCALE_GLITCHES = True
DEFAULT_AUTO_PET_ID_NOTIFY = "uncertain_only"
DEFAULT_AUTO_PET_ID_MAX_PER_RUN = 5
DEFAULT_AUTO_PET_ID_CLIP_DELAY_SECONDS = 90

AUTO_PET_ID_MODES = ("off", "dry_run", "auto_reassign")
VIDEO_ESCALATION_MODES = ("thumbnail_only", "thumbnail_then_video")
AUTO_PET_ID_CONFIDENCE_LEVELS = ("high", "medium")
AUTO_PET_ID_NOTIFY_MODES = ("uncertain_only", "all_actions", "none")

AUTO_PET_ID_BACKOFF_MINUTES = 60
DEFAULT_MAX_TARGET_WEIGHT_DELTA_LBS = 1.25
FAST_PATH_MAX_BEST_DELTA_LBS = 0.75
FAST_PATH_MIN_SECOND_DELTA_LBS = 1.05
FAST_PATH_MIN_MARGIN_LBS = 0.60
FAST_PATH_MIN_ASSIGNED_DELTA_LBS = 1.50

MEDIA_STORAGE_DIRNAME = "ha_whisker_pet_id_media"
AVATAR_WWW_SUBDIR = "ha_whisker_pet_id/pets"
AVATAR_LOCAL_URL_PREFIX = "/local/ha_whisker_pet_id/pets"
SNAPSHOT_WWW_SUBDIR = "ha_whisker_pet_id/snapshots"
SNAPSHOT_LOCAL_URL_PREFIX = "/local/ha_whisker_pet_id/snapshots"
SNAPSHOT_MAX_FILES = 60
SNAPSHOT_LIVE_CAMERA_MAX_AGE_SECONDS = 900
CLIP_WWW_SUBDIR = "ha_whisker_pet_id/clips"
CLIP_LOCAL_URL_PREFIX = "/local/ha_whisker_pet_id/clips"
CLIP_MAX_FILES = 12
AUTO_ID_STORE_KEY = f"{DOMAIN}.auto_id_state"
AUTO_ID_STORE_VERSION = 1

ALERT_HISTORY_STORE_KEY = f"{DOMAIN}.alert_history"
ALERT_HISTORY_STORE_VERSION = 1
ALERT_HISTORY_MAX_ENTRIES = 200
EVENT_ALERT = f"{DOMAIN}_alert"
EVENT_HEALTH_ACTIVITY = f"{DOMAIN}_health_activity"

AI_LOG_STORE_KEY = f"{DOMAIN}.ai_activity_log"
AI_LOG_STORE_VERSION = 1
AI_LOG_MAX_ENTRIES = 250
EVENT_AI_LOG = f"{DOMAIN}_ai_log"
AI_LOG_CATEGORIES = (
    "fix_mismatches",
    "auto_pet_id",
    "verify_visits",
    "research_alert",
    "ai_vision",
    "health_summary",
    "reassign",
    "alert_action",
)
AI_LOG_LEVELS = ("info", "success", "warning", "error")
ALERT_SOURCES = (
    "health_cluster",
    "health_summary",
    "health_absence",
    "health_weight_drift",
    "pet_id_review",
)
ALERT_SEVERITIES = ("watch", "alert")

SERVICE_GET_PETS = "get_pets"
SERVICE_LIST_VISITS = "list_visits"
SERVICE_GET_CLIP_URLS = "get_clip_urls"
SERVICE_REASSIGN_VISIT = "reassign_visit"
SERVICE_GENERATE_HEALTH_SUMMARY = "generate_health_summary"
SERVICE_CONFIGURE_HEALTH = "configure_health"
SERVICE_VERIFY_VISITS_WITH_AI = "verify_visits_with_ai"
SERVICE_GET_ALERT_HISTORY = "get_alert_history"
SERVICE_RESEARCH_ALERT = "research_alert"
SERVICE_RESOLVE_ALERT = "resolve_alert"
SERVICE_PREPARE_VISIT_CLIP = "prepare_visit_clip"
SERVICE_GET_AI_LOGS = "get_ai_logs"
SERVICE_CLEAR_AI_LOGS = "clear_ai_logs"
