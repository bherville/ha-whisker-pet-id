# HA Whisker Pet ID

Home Assistant custom integration (HACS) that exposes **Litter-Robot 5 / 5 Pro** individual `PET_VISIT` events, Pet ID camera clip metadata & presigned download URLs, programmatic visit reassignment (`reassign`, `assign`, `unassign`), and **Gemini / AI Task pet health summaries** with repeat-visit cluster alerts.

It piggybacks directly on Home Assistant's already-authenticated **Whisker (`litterrobot`)** integration and uses any Home Assistant **AI Task** entity (e.g. Google Generative AI, OpenAI, Ollama, etc.)—no duplicate credentials or separate API keys required.

## Installation (HACS)

1. In Home Assistant, open **HACS** -> **⋮** (top-right) -> **Custom repositories**.
2. Add `https://github.com/bherville/ha-whisker-pet-id` with category **Integration**.
3. Search for **HA Whisker Pet ID**, download the latest release, and **Restart Home Assistant**.
4. Go to **Settings -> Devices & Services -> Add Integration**, search **HA Whisker Pet ID**, pick your Litter-Robot 5 unit (if you have multiple), optional AI Task entity, notification target, and optional room snapshot camera, and click **Submit**.
5. Click **Configure** on the **HA Whisker Pet ID** integration entry at any time to adjust your **Litter-Robot**, **AI Task entity**, **Notify service** (e.g. `notify.mobile_app_phone`), **Snapshot camera & retention**, **cat scale weight bounds** (`min_valid_weight_lbs`, `max_valid_weight_lbs`, `weight_mismatch_lbs`), daily summary schedule, Auto Pet ID guardrails, and visit cluster thresholds.

## Exposed Actions

- `ha_whisker_pet_id.get_pets` — Lists all Whisker pet profiles with `pet_id`, `name`, `estimated_weight_lbs`, `last_weight_reading_lbs`, `pet_tag_id`, `image_url`, and recent `weight_history`.
- `ha_whisker_pet_id.list_visits` — Lists recent `PET_VISIT` events (weight, waste type, duration, assigned `pet_ids`, `camera_event_ids`), joins matching camera clips using your Home Assistant timezone & pagination, and flags `unassigned`, `weight_mismatch`, and `scale_anomaly` events.
- `ha_whisker_pet_id.get_clip_urls` — Exchanges a `clip_id` for short-lived presigned S3 MP4 chunk download URLs and signed CloudFront HLS cookies.
- `ha_whisker_pet_id.reassign_visit` — Reassigns (`from_pet` + `to_pet`), assigns (`to_pet`), or unassigns (`from_pet` only) a `PET_VISIT` `event_id` via Whisker's LR5 `PATCH /robots/{serial}/activities` endpoint and refreshes the `litterrobot` coordinator.
- `ha_whisker_pet_id.generate_health_summary` — Computes multi-cat health metrics & cluster checks, calls Home Assistant `ai_task.generate_data` with automatic deterministic fallback, updates all summary sensors, and optionally dispatches push notifications.
- `ha_whisker_pet_id.verify_visits_with_ai` — Evaluates flagged LR5 visits using 0-token Hybrid Fast-Path weight separation + multimodal Gemini Vision (`ref_roster_sheet.jpg` + thumbnail / MP4 video escalation via internal `media_source`), honoring safety guardrails.
- `ha_whisker_pet_id.get_alert_history` — Queries persistent multi-month alert history (`health_cluster`, `health_summary`, `pet_id_review`, `health_absence`, `health_weight_drift`) filtered by `pet`, `days`, `severity`, `source`, or `active_only`.
- `ha_whisker_pet_id.resolve_alert` — Manually dismisses (`dismissed`) or reopens (`active`) any alert in persistent alert history.
- `ha_whisker_pet_id.prepare_visit_clip` — Trims and caches a bounded local MP4 clip from the camera buffer (`/local/ha_whisker_pet_id/clips/...`) for inline playback in the dashboard alert drawer.
- `ha_whisker_pet_id.research_alert` — Runs deep AI research on an active alert (`pet_id_review`, `health_cluster`, `health_summary`, `health_absence`, or `health_weight_drift`) and optionally refreshes the health summary.
- `ha_whisker_pet_id.configure_health` — Programmatically updates integration options (notify targets, `dashboard_path`, `absence_alert_hours`, `weight_drift_pct`, cameras, scale thresholds, and cluster/Auto-Pet-ID settings).

## Entities

- `sensor.ha_whisker_pet_id_flagged_visits` — Tracks the count and summary attributes of recent visits with Pet ID anomalies.
- `sensor.ha_whisker_pet_id_ai_pet_id_status` — Shows Auto-Pet-ID mode (`off` / `dry_run` / `auto_reassign` / `backoff`), clean median baselines, action counters, and the last 25 decisions.
- `sensor.ha_whisker_pet_id_alert_history` — Tracks active alert count (`active_alerts`, `recent_alerts` up to 25, and per-cat/source totals across up to 200 persisted events).
- `sensor.ha_whisker_pet_id_health_summary` — Household health status (`normal` / `watch` / `alert`) with `headline`, `summary_markdown`, `alert_pets`, `absence_alerts`, `weight_drift_alerts`, `generation_mode`, and cluster attributes.
- `sensor.ha_whisker_pet_id_<pet>_health_summary` — Per-cat health status, rolling counts, duration/weight metrics, baseline `weight_delta_lbs` / `weight_drift_pct`, `last_visit_at`, `hours_since_last_visit`, `absence_alert`, and narrative summary.
- `binary_sensor.ha_whisker_pet_id_health_alert` — Turns `on` (`problem`) when overall health status is `watch`/`alert` or a repeat-visit cluster is detected.
- `button.ha_whisker_pet_id_fix_pet_id_mismatches` — Pressing triggers Hybrid + Gemini verification & auto-reassignment on recent flagged visits (usable in dashboards, automations, scripts, or voice assistants).

## Built-in Lovelace Custom Cards & Rich Notifications

When loaded, `ha_whisker_pet_id` automatically serves `/ha_whisker_pet_id/cards.js` via Home Assistant static HTTP paths and `add_extra_js_url` (no manual Lovelace resource entry required). Three cards appear in the visual dashboard card picker (all with native `getConfigForm()` UI editors) and work in YAML dashboards:

- **`custom:whisker-pet-overview-card`** — Auto-discovers every `sensor.ha_whisker_pet_id_*_health_summary` entity and renders a responsive multi-cat grid with avatar health-status rings, current weights & baseline deltas, 24h visit/urine/feces/empty chips, and last-visit recency (tapping any cat opens Home Assistant's native history dialog).
- **`custom:whisker-health-archive-card`** — Displays household health status badge, card-header **Refresh** button, Gemini headline callout, interactive `Active` / `All` / per-cat filter chips, and an expandable alert archive (`health_cluster`, `health_summary`, `pet_id_review`, `health_absence`, `health_weight_drift`) with inline triage controls (**Quick Assign / Unassign**, **Play Clip** inline MP4 player, **Research & Fix with AI**, **Dismiss / Reopen**) and clickable camera freeze-frames opening a multi-camera lightbox modal.
- **`custom:whisker-auto-pet-id-card`** — Displays **Smart Cat ID** status, clean baseline weights per cat with avatars, and a paginated activity log (`page_size`, wide `getGridOptions()` support) with clickable rows to inspect full visit reasoning, weight vs. baseline diff, confidence, visual match, and lightbox camera freeze-frames.

Mobile push notifications attach a capture freeze-frame (`image` / `attachment.url`), deep-link to your configured `dashboard_path` (`url` / `clickAction`), and include actionable Companion App buttons (`Research with AI` -> `WHISKER_RESEARCH:<alert_id>` and `Dismiss` -> `WHISKER_DISMISS:<alert_id>`). Ready-to-paste dashboard stacks pairing these custom cards with native Home Assistant views are included under [`dashboards/`](dashboards/).
