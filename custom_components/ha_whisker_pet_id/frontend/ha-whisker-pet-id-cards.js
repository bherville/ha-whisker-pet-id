/* Built-in Lovelace cards for HA Whisker Pet ID */

const CARD_VERSION = "0.9.2";

const DEFAULT_HEALTH_ENTITY = "sensor.ha_whisker_pet_id_health_summary";
const DEFAULT_HISTORY_ENTITY = "sensor.ha_whisker_pet_id_alert_history";
const DEFAULT_AI_ENTITY = "sensor.ha_whisker_pet_id_ai_pet_id_status";
const DEFAULT_AI_LOG_ENTITY = "sensor.ha_whisker_pet_id_ai_activity_log";
const DEFAULT_FIX_BUTTON_ENTITY = "button.ha_whisker_pet_id_fix_pet_id_mismatches";

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function titleCaseWords(raw) {
  return String(raw || "")
    .replace(/[_-]+/g, " ")
    .trim()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function slugifyPet(name) {
  return String(name || "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

function formatTimestamp(isoOrText) {
  if (!isoOrText) return "—";
  const raw = String(isoOrText);
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) {
    return raw.length > 22 ? raw.slice(0, 22) : raw;
  }
  return parsed.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function resolvePetAvatarUrl(hass, petName) {
  const slug = slugifyPet(petName);
  if (!slug) return "";
  if (hass && hass.states) {
    const candidates = [
      `sensor.ha_whisker_pet_id_${slug}_health_summary`,
      `sensor.ha_whisker_pet_id_${slug}`,
    ];
    for (const eid of candidates) {
      const pic = hass.states[eid]?.attributes?.entity_picture;
      if (pic) return String(pic);
    }
  }
  return `/local/ha_whisker_pet_id/pets/${slug}.jpg`;
}

function formatRelativeAge(isoOrText) {
  if (!isoOrText) return "No visits";
  const parsed = new Date(String(isoOrText));
  if (Number.isNaN(parsed.getTime())) return String(isoOrText);
  const diffMs = Date.now() - parsed.getTime();
  if (diffMs < 60_000) return "Just now";
  const mins = Math.floor(diffMs / 60_000);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  const remHrs = hrs % 24;
  return remHrs > 0 ? `${days}d ${remHrs}h ago` : `${days}d ago`;
}

function isSafeMediaUrl(url) {
  return /^(?:\/|https?:\/\/)/i.test(String(url || "").trim());
}

function normalizeSnapshotItems(snapshots, fallbackUrl) {
  const list = Array.isArray(snapshots)
    ? snapshots.filter((s) => s && typeof s.url === "string" && s.url.trim())
    : [];
  if (!list.length && typeof fallbackUrl === "string" && fallbackUrl.trim()) {
    list.push({ label: "Freeze-Frame", url: fallbackUrl.trim() });
  }
  return list
    .map((item) => ({
      url: String(item.url).trim(),
      label: String(item.label || "Camera"),
    }))
    .filter((item) => isSafeMediaUrl(item.url));
}

function isEntityReady(stateObj) {
  return Boolean(
    stateObj &&
      stateObj.state !== undefined &&
      stateObj.state !== "unavailable"
  );
}

function renderPagerHtml(totalItems, page, pageSize) {
  if (totalItems <= pageSize) return "";
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const safePage = Math.min(Math.max(0, page), totalPages - 1);
  const start = safePage * pageSize;
  const end = Math.min(start + pageSize, totalItems);
  return `
    <div class="pager">
      <span class="pager-info">Showing ${start + 1}–${end} of ${totalItems}</span>
      <div class="pager-controls">
        <button class="pager-btn" data-page="prev" type="button" ${safePage <= 0 ? "disabled" : ""}>
          Prev
        </button>
        <span class="pager-page">Page ${safePage + 1} / ${totalPages}</span>
        <button class="pager-btn" data-page="next" type="button" ${safePage >= totalPages - 1 ? "disabled" : ""}>
          Next
        </button>
      </div>
    </div>
  `;
}

function renderSnapshotsHtml(snapshots, fallbackUrl) {
  const safeList = normalizeSnapshotItems(snapshots, fallbackUrl);
  if (!safeList.length) return "";
  const cards = safeList
    .map((item, idx) => {
      return `
        <a
          class="snapshot-card"
          href="${escapeHtml(item.url)}"
          target="_blank"
          rel="noopener noreferrer"
          data-snap-idx="${idx}"
          data-snap-url="${escapeHtml(item.url)}"
          data-snap-label="${escapeHtml(item.label)}"
        >
          <img class="snapshot-img" src="${escapeHtml(item.url)}" alt="${escapeHtml(item.label)}" loading="lazy" onerror="this.closest('.snapshot-card').style.display='none'" />
          <div class="snapshot-caption">
            <span>${escapeHtml(item.label)}</span>
            <span>Zoom ↗</span>
          </div>
        </a>
      `;
    })
    .join("");
  return `
    <div class="snapshot-section">
      <div class="detail-label">Camera Freeze-Frames (click to zoom)</div>
      <div class="snapshot-grid">${cards}</div>
    </div>
  `;
}

function renderLightboxHtml(lightbox) {
  if (!lightbox || !Array.isArray(lightbox.items) || !lightbox.items.length) {
    return "";
  }
  const idx = Math.min(Math.max(0, Number(lightbox.index || 0)), lightbox.items.length - 1);
  const current = lightbox.items[idx];
  const hasMultiple = lightbox.items.length > 1;
  return `
    <div class="lightbox-backdrop" role="dialog" aria-modal="true" aria-label="Camera Freeze-Frame Viewer">
      <div class="lightbox-dialog">
        <div class="lightbox-header">
          <div class="lightbox-title">
            <span>${escapeHtml(current.label || "Camera")}</span>
            ${hasMultiple ? `<span class="lightbox-counter">${idx + 1} / ${lightbox.items.length}</span>` : ""}
          </div>
          <div class="lightbox-tools">
            <a class="lightbox-open-link" href="${escapeHtml(current.url)}" target="_blank" rel="noopener noreferrer">Open Raw ↗</a>
            <button class="lightbox-close" type="button" aria-label="Close">×</button>
          </div>
        </div>
        <div class="lightbox-stage">
          ${hasMultiple ? `<button class="lightbox-nav prev" data-nav="prev" type="button" aria-label="Previous frame">‹</button>` : ""}
          <img class="lightbox-img" src="${escapeHtml(current.url)}" alt="${escapeHtml(current.label || "Camera")}" />
          ${hasMultiple ? `<button class="lightbox-nav next" data-nav="next" type="button" aria-label="Next frame">›</button>` : ""}
        </div>
      </div>
    </div>
  `;
}

function bindLightboxInteractions(cardInstance) {
  const root = cardInstance?.shadowRoot;
  if (!root) return;
  root.querySelectorAll("a.snapshot-card").forEach((anchor) => {
    anchor.addEventListener("click", (ev) => {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button !== 0) return;
      ev.preventDefault();
      ev.stopPropagation();
      const grid = anchor.closest(".snapshot-grid");
      const anchors = grid ? Array.from(grid.querySelectorAll("a.snapshot-card")) : [anchor];
      const items = anchors
        .map((el) => ({
          url: el.getAttribute("data-snap-url") || el.getAttribute("href") || "",
          label: el.getAttribute("data-snap-label") || "Camera",
        }))
        .filter((item) => isSafeMediaUrl(item.url));
      const clickedIdx = Math.max(0, anchors.indexOf(anchor));
      if (items.length) {
        cardInstance._lightbox = { items, index: clickedIdx };
        cardInstance._render();
      }
    });
  });

  const backdrop = root.querySelector(".lightbox-backdrop");
  if (!backdrop) return;
  backdrop.addEventListener("click", (ev) => {
    if (ev.target === backdrop) {
      cardInstance._lightbox = null;
      cardInstance._render();
    }
  });
  const closeBtn = root.querySelector(".lightbox-close");
  if (closeBtn) {
    closeBtn.addEventListener("click", () => {
      cardInstance._lightbox = null;
      cardInstance._render();
    });
  }
  root.querySelectorAll(".lightbox-nav").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (!cardInstance._lightbox?.items?.length) return;
      const total = cardInstance._lightbox.items.length;
      const dir = btn.getAttribute("data-nav") === "prev" ? -1 : 1;
      cardInstance._lightbox = {
        ...cardInstance._lightbox,
        index: (cardInstance._lightbox.index + dir + total) % total,
      };
      cardInstance._render();
    });
  });
}

function discoverKnownCatNames(hass, healthAttrs, extraPetNames = []) {
  const set = new Set();
  for (const pet of extraPetNames) {
    if (pet && String(pet).toLowerCase() !== "unassigned") set.add(String(pet));
  }
  if (healthAttrs?.pet_statuses && typeof healthAttrs.pet_statuses === "object") {
    for (const pet of Object.keys(healthAttrs.pet_statuses)) {
      if (pet) set.add(String(pet));
    }
  }
  const aiAttrs = hass?.states?.[DEFAULT_AI_ENTITY]?.attributes;
  if (aiAttrs?.clean_baselines && typeof aiAttrs.clean_baselines === "object") {
    for (const pet of Object.keys(aiAttrs.clean_baselines)) {
      if (pet) set.add(String(pet));
    }
  }
  if (hass?.states) {
    for (const [entityId, stateObj] of Object.entries(hass.states)) {
      if (
        entityId.startsWith("sensor.ha_whisker_pet_id_") &&
        entityId.endsWith("_health_summary") &&
        entityId !== DEFAULT_HEALTH_ENTITY
      ) {
        const name = stateObj?.attributes?.pet_name;
        if (name) set.add(String(name));
      }
    }
  }
  return Array.from(set).sort((a, b) => a.localeCompare(b));
}

function discoverOverviewPets(hass) {
  if (!hass?.states) return [];
  const pets = [];
  for (const [entityId, stateObj] of Object.entries(hass.states)) {
    if (
      !entityId.startsWith("sensor.ha_whisker_pet_id_") ||
      !entityId.endsWith("_health_summary") ||
      entityId === DEFAULT_HEALTH_ENTITY ||
      !isEntityReady(stateObj)
    ) {
      continue;
    }
    const attrs = stateObj.attributes || {};
    const petName =
      String(attrs.pet_name || "").trim() ||
      titleCaseWords(
        entityId
          .replace(/^sensor\.ha_whisker_pet_id_/, "")
          .replace(/_health_summary$/, "")
      );
    const avatar =
      (attrs.avatar_url && String(attrs.avatar_url)) ||
      (attrs.entity_picture && String(attrs.entity_picture)) ||
      resolvePetAvatarUrl(hass, petName);
    pets.push({
      entityId,
      petName,
      status: String(stateObj.state || "unknown").toLowerCase(),
      avatarUrl: avatar,
      weightLbs:
        attrs.avg_weight_lbs ?? attrs.baseline_weight_lbs ?? null,
      baselineLbs: attrs.baseline_weight_lbs ?? null,
      weightDeltaLbs: attrs.weight_delta_lbs ?? null,
      weightDriftPct: attrs.weight_drift_pct ?? null,
      weightDriftAlert: Boolean(attrs.weight_drift_alert),
      visitCount24h: Number(attrs.visits_24h ?? attrs.visits_window ?? 0),
      urineVisits24h: Number(attrs.urine_24h ?? attrs.urine_count ?? 0),
      fecesVisits24h: Number(attrs.feces_24h ?? attrs.feces_count ?? 0),
      zeroWaste24h: Number(attrs.zero_waste_24h ?? attrs.zero_waste_count ?? 0),
      lastVisitAt: attrs.last_visit_at || "",
      hoursSinceLastVisit: attrs.hours_since_last_visit ?? null,
      absenceAlert: Boolean(attrs.absence_alert),
      healthFlags: Array.isArray(attrs.health_flags) ? attrs.health_flags : [],
      summaryText: String(attrs.summary || "").trim(),
    });
  }
  return pets.sort((a, b) => a.petName.localeCompare(b.petName));
}

const SHARED_STYLES = `
  :host {
    display: block;
    font-family: var(--paper-font-body1_-_font-family, inherit);
    color: var(--primary-text-color);
  }
  ha-card {
    padding: 16px;
    border-radius: var(--ha-card-border-radius, 12px);
    background: var(--ha-card-background, var(--card-background-color, #fff));
    box-sizing: border-box;
    container-type: inline-size;
  }
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 12px;
    flex-wrap: wrap;
  }
  .title {
    font-size: 1.08rem;
    font-weight: 600;
    letter-spacing: -0.01em;
    color: var(--primary-text-color);
    margin: 0;
  }
  .subtitle {
    font-size: 0.8rem;
    color: var(--secondary-text-color);
    margin-top: 2px;
  }
  .header-actions {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .action-btn {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid rgba(3, 169, 244, 0.35);
    background: rgba(3, 169, 244, 0.14);
    color: var(--primary-color, #03a9f4);
    font-size: 0.75rem;
    font-weight: 600;
    font-family: inherit;
    cursor: pointer;
    white-space: nowrap;
    transition: background 0.15s ease, border-color 0.15s ease;
  }
  .action-btn:hover:not(:disabled) {
    background: rgba(3, 169, 244, 0.24);
    border-color: var(--primary-color, #03a9f4);
  }
  .action-btn:disabled {
    opacity: 0.6;
    cursor: default;
  }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    border: 1px solid transparent;
    white-space: nowrap;
  }
  .badge.ok {
    background: rgba(67, 160, 71, 0.14);
    color: var(--success-color, #43a047);
    border-color: rgba(67, 160, 71, 0.3);
  }
  .badge.warn {
    background: rgba(251, 140, 0, 0.14);
    color: var(--warning-color, #fb8c00);
    border-color: rgba(251, 140, 0, 0.35);
  }
  .badge.err {
    background: rgba(229, 57, 53, 0.14);
    color: var(--error-color, #e53935);
    border-color: rgba(229, 57, 53, 0.35);
  }
  .badge.info {
    background: rgba(3, 169, 244, 0.14);
    color: var(--primary-color, #03a9f4);
    border-color: rgba(3, 169, 244, 0.3);
  }
  .badge.muted {
    background: rgba(128, 128, 128, 0.14);
    color: var(--secondary-text-color);
    border-color: rgba(128, 128, 128, 0.25);
  }
  .callout {
    padding: 10px 12px;
    border-radius: 10px;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
    border-left: 3px solid var(--primary-color, #03a9f4);
    margin-bottom: 12px;
    font-size: 0.88rem;
    line-height: 1.4;
  }
  .callout.warn {
    border-left-color: var(--warning-color, #fb8c00);
  }
  .callout.err {
    border-left-color: var(--error-color, #e53935);
  }
  .callout.ok {
    border-left-color: var(--success-color, #43a047);
  }
  .metrics {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 12px;
  }
  .metric-pill {
    display: inline-flex;
    align-items: baseline;
    gap: 5px;
    padding: 4px 10px;
    border-radius: 8px;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
    font-size: 0.78rem;
    color: var(--secondary-text-color);
  }
  .metric-pill strong {
    color: var(--primary-text-color);
    font-weight: 600;
  }
  .filters {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 12px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.28));
    background: transparent;
    color: var(--secondary-text-color);
    font-size: 0.78rem;
    font-family: inherit;
    cursor: pointer;
    transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
  }
  .chip:hover {
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.12));
    color: var(--primary-text-color);
  }
  .chip.active {
    background: rgba(3, 169, 244, 0.16);
    border-color: var(--primary-color, #03a9f4);
    color: var(--primary-color, #03a9f4);
    font-weight: 600;
  }
  .chip-avatar {
    width: 18px;
    height: 18px;
    border-radius: 50%;
    object-fit: cover;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.2));
  }
  .baselines {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 12px;
  }
  .cat-pill {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 5px 10px 5px 6px;
    border-radius: 999px;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.18));
    font-size: 0.8rem;
  }
  .cat-avatar {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    object-fit: cover;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.2));
  }
  .cat-weight {
    color: var(--secondary-text-color);
    font-variant-numeric: tabular-nums;
  }
  .table-wrap {
    overflow-x: auto;
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.2));
    border-radius: 10px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
  }
  th {
    text-align: left;
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--secondary-text-color);
    padding: 8px 8px;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
    border-bottom: 1px solid var(--divider-color, rgba(127, 127, 127, 0.2));
    white-space: nowrap;
  }
  td {
    padding: 8px 8px;
    border-bottom: 1px solid var(--divider-color, rgba(127, 127, 127, 0.14));
    vertical-align: top;
    line-height: 1.35;
  }
  tr:last-child td {
    border-bottom: none;
  }
  .alert-row,
  .decision-row {
    cursor: pointer;
    transition: background 0.12s ease;
  }
  .alert-row:hover td,
  .decision-row:hover td {
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
  }
  .alert-row:focus-visible,
  .decision-row:focus-visible {
    outline: 2px solid var(--primary-color, #03a9f4);
    outline-offset: -2px;
  }
  .status-cell,
  .time-cell {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    white-space: nowrap;
  }
  .expand-icon {
    display: inline-block;
    width: 14px;
    font-size: 0.75rem;
    color: var(--secondary-text-color);
    transition: transform 0.15s ease;
    text-align: center;
  }
  .alert-row.expanded .expand-icon,
  .decision-row.expanded .expand-icon {
    transform: rotate(90deg);
  }
  .detail-row td {
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.06));
    padding: 10px 12px;
  }
  .detail-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 8px 14px;
    font-size: 0.78rem;
  }
  .detail-item {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .detail-label {
    font-size: 0.68rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--secondary-text-color);
  }
  .detail-value {
    color: var(--primary-text-color);
    word-break: break-word;
  }
  .detail-note {
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.16));
    font-size: 0.78rem;
    color: var(--primary-text-color);
    line-height: 1.4;
    word-break: break-word;
  }
  .detail-actions {
    margin-top: 10px;
    padding-top: 8px;
    border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.16));
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }
  .detail-action-btn {
    border: 1px solid rgba(3, 169, 244, 0.45);
    background: rgba(3, 169, 244, 0.12);
    color: var(--primary-color, #03a9f4);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 0.74rem;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    transition: background 0.15s ease, border-color 0.15s ease;
  }
  .detail-action-btn:hover:not(:disabled) {
    background: rgba(3, 169, 244, 0.24);
    border-color: var(--primary-color, #03a9f4);
  }
  .detail-action-btn:disabled {
    opacity: 0.6;
    cursor: default;
  }
  .detail-action-status {
    font-size: 0.74rem;
    color: var(--secondary-text-color);
    word-break: break-word;
  }
  .inline-weight {
    display: none;
    font-size: 0.75rem;
    color: var(--secondary-text-color);
    font-variant-numeric: tabular-nums;
  }
  .status-pill {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: capitalize;
    white-space: nowrap;
  }
  .status-pill.active,
  .status-pill.alert {
    background: rgba(229, 57, 53, 0.15);
    color: var(--error-color, #e53935);
  }
  .status-pill.watch,
  .status-pill.suggest,
  .status-pill.uncertain {
    background: rgba(251, 140, 0, 0.15);
    color: var(--warning-color, #fb8c00);
  }
  .status-pill.resolved,
  .status-pill.reassigned {
    background: rgba(67, 160, 71, 0.15);
    color: var(--success-color, #43a047);
  }
  .status-pill.confirmed,
  .status-pill.unassigned {
    background: rgba(3, 169, 244, 0.14);
    color: var(--primary-color, #03a9f4);
  }
  .status-pill.muted {
    background: rgba(128, 128, 128, 0.15);
    color: var(--secondary-text-color);
  }
  .pager {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-top: 10px;
    font-size: 0.78rem;
    color: var(--secondary-text-color);
    flex-wrap: wrap;
  }
  .pager-info {
    font-variant-numeric: tabular-nums;
  }
  .pager-controls {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
  .pager-page {
    font-variant-numeric: tabular-nums;
  }
  .pager-btn {
    padding: 4px 10px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.28));
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
    color: var(--primary-text-color);
    font-size: 0.76rem;
    font-weight: 500;
    font-family: inherit;
    cursor: pointer;
    transition: background 0.15s ease, border-color 0.15s ease;
  }
  .pager-btn:hover:not(:disabled) {
    background: rgba(3, 169, 244, 0.14);
    border-color: var(--primary-color, #03a9f4);
  }
  .pager-btn:disabled {
    opacity: 0.45;
    cursor: default;
  }
  .empty {
    padding: 18px 12px;
    text-align: center;
    color: var(--secondary-text-color);
    font-size: 0.85rem;
  }
  .mono {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .pet-cell {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
  }
  .row-avatar {
    width: 22px;
    height: 22px;
    border-radius: 50%;
    object-fit: cover;
    flex-shrink: 0;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.2));
  }
  .alert-main {
    font-weight: 500;
    color: var(--primary-text-color);
    line-height: 1.35;
  }
  .alert-meta {
    font-size: 0.72rem;
    color: var(--secondary-text-color);
    margin-top: 2px;
  }
  .inline-when {
    display: none;
  }
  .snap-badge {
    font-size: 0.72rem;
    opacity: 0.85;
    margin-left: 4px;
  }
  .snapshot-section {
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.16));
  }
  .snapshot-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 10px;
    margin-top: 6px;
  }
  .snapshot-card {
    display: block;
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.24));
    border-radius: 8px;
    overflow: hidden;
    text-decoration: none;
    background: var(--card-background-color, rgba(0, 0, 0, 0.2));
    transition: border-color 0.15s ease;
  }
  .snapshot-card:hover {
    border-color: var(--primary-color, #03a9f4);
  }
  .snapshot-img {
    display: block;
    width: 100%;
    max-height: 220px;
    object-fit: cover;
    background: #000;
  }
  .snapshot-caption {
    padding: 5px 8px;
    font-size: 0.72rem;
    color: var(--secondary-text-color);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
  }
  .detail-action-btn.danger {
    border-color: rgba(229, 57, 53, 0.45);
    background: rgba(229, 57, 53, 0.14);
    color: var(--error-color, #e53935);
  }
  .detail-action-btn.danger:hover:not(:disabled) {
    background: rgba(229, 57, 53, 0.24);
    border-color: var(--error-color, #e53935);
  }
  .detail-action-btn.secondary {
    border-color: var(--divider-color, rgba(127, 127, 127, 0.35));
    background: rgba(127, 127, 127, 0.12);
    color: var(--primary-text-color);
  }
  .triage-bar {
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .triage-select {
    font-size: 0.74rem;
    padding: 4px 8px;
    border-radius: 999px;
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.35));
    background: var(--card-background-color, rgba(255, 255, 255, 0.06));
    color: var(--primary-text-color);
    font-family: inherit;
  }
  .clip-wrap {
    margin-top: 10px;
  }
  .clip-player {
    width: 100%;
    max-height: 340px;
    border-radius: 10px;
    background: #000;
    display: block;
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.24));
  }
  .lightbox-backdrop {
    position: fixed;
    inset: 0;
    z-index: 9999;
    background: rgba(0, 0, 0, 0.84);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
    box-sizing: border-box;
  }
  .lightbox-dialog {
    width: min(980px, 100%);
    max-height: 92vh;
    background: var(--card-background-color, #1c1c1c);
    color: var(--primary-text-color, #fff);
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid var(--divider-color, rgba(255, 255, 255, 0.16));
    display: flex;
    flex-direction: column;
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.55);
  }
  .lightbox-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 14px;
    border-bottom: 1px solid var(--divider-color, rgba(255, 255, 255, 0.12));
  }
  .lightbox-title {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 600;
    font-size: 0.92rem;
  }
  .lightbox-counter {
    font-size: 0.76rem;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(127, 127, 127, 0.2);
    color: var(--secondary-text-color);
  }
  .lightbox-tools {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .lightbox-open-link {
    font-size: 0.78rem;
    color: var(--primary-color, #03a9f4);
    text-decoration: none;
    font-weight: 600;
  }
  .lightbox-close {
    border: 1px solid var(--divider-color, rgba(255, 255, 255, 0.24));
    background: transparent;
    color: var(--primary-text-color, #fff);
    width: 30px;
    height: 30px;
    border-radius: 999px;
    cursor: pointer;
    font-size: 1.15rem;
    line-height: 1;
  }
  .lightbox-stage {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #000;
    min-height: 220px;
    max-height: calc(92vh - 54px);
    overflow: hidden;
  }
  .lightbox-img {
    max-width: 100%;
    max-height: calc(92vh - 58px);
    object-fit: contain;
    display: block;
  }
  .lightbox-nav {
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    width: 38px;
    height: 38px;
    border-radius: 999px;
    border: 1px solid rgba(255, 255, 255, 0.3);
    background: rgba(0, 0, 0, 0.55);
    color: #fff;
    font-size: 1.5rem;
    line-height: 1;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .lightbox-nav.prev {
    left: 12px;
  }
  .lightbox-nav.next {
    right: 12px;
  }
  .pet-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
    gap: 12px;
  }
  .pet-card {
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.22));
    border-radius: 12px;
    padding: 12px;
    background: var(--secondary-background-color, rgba(127, 127, 127, 0.06));
    display: flex;
    flex-direction: column;
    gap: 8px;
    cursor: pointer;
    transition: border-color 0.15s ease, transform 0.15s ease;
  }
  .pet-card:hover {
    border-color: var(--primary-color, #03a9f4);
    transform: translateY(-1px);
  }
  .pet-card:focus-visible {
    outline: 2px solid var(--primary-color, #03a9f4);
    outline-offset: 2px;
  }
  .pet-card-top {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .pet-avatar-ring {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    padding: 2px;
    flex-shrink: 0;
    background: rgba(127, 127, 127, 0.3);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .pet-avatar-ring.ok {
    background: var(--success-color, #43a047);
  }
  .pet-avatar-ring.warn {
    background: var(--warning-color, #fb8c00);
  }
  .pet-avatar-ring.err {
    background: var(--error-color, #e53935);
  }
  .pet-card-avatar {
    width: 100%;
    height: 100%;
    border-radius: 50%;
    object-fit: cover;
    display: block;
    background: var(--card-background-color, #222);
  }
  .pet-card-title {
    min-width: 0;
    flex: 1;
  }
  .pet-card-name {
    font-size: 0.96rem;
    font-weight: 700;
    line-height: 1.2;
  }
  .pet-weight-line {
    display: flex;
    align-items: baseline;
    gap: 8px;
    flex-wrap: wrap;
    font-variant-numeric: tabular-nums;
  }
  .pet-weight-val {
    font-size: 1.08rem;
    font-weight: 700;
  }
  .pet-delta {
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--secondary-text-color);
  }
  .pet-delta.drift {
    color: var(--warning-color, #fb8c00);
  }
  .pet-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .pet-chip {
    font-size: 0.72rem;
    padding: 2px 7px;
    border-radius: 999px;
    background: var(--card-background-color, rgba(255, 255, 255, 0.08));
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.2));
    color: var(--primary-text-color);
  }
  .pet-chip.warn {
    border-color: rgba(251, 140, 0, 0.5);
    color: var(--warning-color, #fb8c00);
  }
  .pet-footer-note {
    font-size: 0.74rem;
    color: var(--secondary-text-color);
    line-height: 1.35;
  }
  .pet-footer-note.absent {
    color: var(--warning-color, #fb8c00);
    font-weight: 600;
  }
  @container (max-width: 470px) {
    .col-weight,
    .col-when {
      display: none;
    }
    .inline-weight {
      display: block;
      margin-top: 2px;
    }
    .inline-when {
      display: inline;
    }
    th,
    td {
      padding: 6px 6px;
      font-size: 0.78rem;
    }
    .status-pill {
      padding: 2px 6px;
      font-size: 0.7rem;
    }
    .pet-grid {
      grid-template-columns: 1fr;
    }
  }
`;

class WhiskerHealthArchiveCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {
      title: "Pet Health & Alert Archive",
      health_entity: DEFAULT_HEALTH_ENTITY,
      alert_history_entity: DEFAULT_HISTORY_ENTITY,
      default_filter: "active",
      page_size: 8,
      max_rows: 25,
    };
    this._filter = "active";
    this._page = 0;
    this._expandedIds = new Set();
    this._researchingKey = null;
    this._researchFeedback = new Map();
    this._triageBusyKey = null;
    this._clipState = new Map();
    this._refreshingSummary = false;
    this._lightbox = null;
    this._lastSig = "";
    this._onKeyDown = (ev) => {
      if (!this._lightbox) return;
      if (ev.key === "Escape") {
        this._lightbox = null;
        this._render();
      } else if (ev.key === "ArrowLeft" && this._lightbox.items?.length > 1) {
        const total = this._lightbox.items.length;
        this._lightbox = {
          ...this._lightbox,
          index: (this._lightbox.index - 1 + total) % total,
        };
        this._render();
      } else if (ev.key === "ArrowRight" && this._lightbox.items?.length > 1) {
        const total = this._lightbox.items.length;
        this._lightbox = {
          ...this._lightbox,
          index: (this._lightbox.index + 1) % total,
        };
        this._render();
      }
    };
  }

  connectedCallback() {
    window.addEventListener("keydown", this._onKeyDown);
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._onKeyDown);
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "health_entity", selector: { entity: { domain: "sensor" } } },
        { name: "alert_history_entity", selector: { entity: { domain: "sensor" } } },
        {
          name: "default_filter",
          selector: {
            select: {
              mode: "dropdown",
              options: [
                { value: "active", label: "Active Alerts" },
                { value: "all", label: "All Alerts" },
              ],
            },
          },
        },
        { name: "page_size", selector: { number: { min: 1, max: 50, mode: "box" } } },
        { name: "max_rows", selector: { number: { min: 1, max: 100, mode: "box" } } },
      ],
    };
  }

  static getStubConfig() {
    return {
      title: "Pet Health & Alert Archive",
      health_entity: DEFAULT_HEALTH_ENTITY,
      alert_history_entity: DEFAULT_HISTORY_ENTITY,
      default_filter: "active",
      page_size: 8,
      max_rows: 25,
    };
  }

  getGridOptions() {
    return {
      columns: "full",
      min_columns: 12,
    };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error("Invalid card configuration");
    }
    const maxRows = Math.max(1, Number(config.max_rows || 25));
    const pageSize = Math.max(1, Number(config.page_size || 8));
    const defaultFilter =
      String(config.default_filter || "active").toLowerCase() === "all"
        ? "all"
        : "active";
    this._config = {
      title: config.title || "Pet Health & Alert Archive",
      health_entity: config.health_entity || DEFAULT_HEALTH_ENTITY,
      alert_history_entity: config.alert_history_entity || DEFAULT_HISTORY_ENTITY,
      default_filter: defaultFilter,
      page_size: pageSize,
      max_rows: maxRows,
    };
    this._filter = defaultFilter;
    this._page = 0;
    this._lastSig = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const hState = hass?.states?.[this._config.health_entity];
    const aState = hass?.states?.[this._config.alert_history_entity];
    const sig = `${hState?.last_updated || ""}|${hState?.state || ""}|${aState?.last_updated || ""}|${aState?.state || ""}`;
    if (sig !== this._lastSig) {
      this._lastSig = sig;
      this._render();
    }
  }

  getCardSize() {
    return 5;
  }

  _badgeClass(status) {
    const val = String(status || "unknown").toLowerCase();
    if (val === "normal") return "ok";
    if (val === "watch") return "warn";
    if (val === "alert") return "err";
    return "muted";
  }

  _formatSource(source) {
    const val = String(source || "").toLowerCase();
    if (val === "health_cluster") return "Repeat-Visit Cluster";
    if (val === "health_summary") return "AI Health Summary";
    if (val === "pet_id_review") return "Smart Cat ID Review";
    if (val === "health_absence") return "Visit Absence Check";
    if (val === "health_weight_drift") return "Weight Trend Check";
    return titleCaseWords(source || "alert");
  }

  _formatAlertCategory(source) {
    const val = String(source || "").toLowerCase();
    if (val === "health_cluster") return "Repeat Visits";
    if (val === "health_summary") return "Health Check";
    if (val === "pet_id_review") return "Cat ID Review";
    if (val === "health_absence") return "No Recent Visits";
    if (val === "health_weight_drift") return "Weight Trend";
    return titleCaseWords(source || "alert");
  }

  _formatAlertHeadline(item) {
    let text = String(item?.headline || "—").trim();
    const pets = Array.isArray(item?.pets) ? item.pets.map(String) : [];
    if (pets.length === 1) {
      const prefix = `${pets[0]}:`;
      if (text.toLowerCase().startsWith(prefix.toLowerCase())) {
        text = text.slice(prefix.length).trim();
      }
    }
    text = text
      .replace(/\b(\d+(?:\.\d+)?)\s*m\b/g, (_, num) => `${Math.round(Number(num))} min`)
      .replace(/\bzero-waste\b/gi, "with no waste")
      .replace(/\((\d+)\s+with no waste\)/gi, "($1 with no waste)");
    return text || "—";
  }

  _formatRowStatusLabel(item) {
    const status = String(item?.status || "active").toLowerCase();
    if (status === "resolved") {
      return item?.details?.dismissed ? "Dismissed" : "Resolved";
    }
    const sev = String(item?.severity || status).toLowerCase();
    return sev === "watch" ? "Watch" : "Alert";
  }

  _rowStatusClass(item) {
    const status = String(item?.status || "active").toLowerCase();
    if (status === "resolved") {
      return item?.details?.dismissed ? "muted" : "resolved";
    }
    const sev = String(item?.severity || status).toLowerCase();
    return sev === "watch" ? "watch" : "active";
  }

  _renderAlertDetailsHtml(item, alertKey = "", healthAttrs = {}, extraCats = []) {
    const fields = [];
    const addField = (label, value) => {
      if (value === null || value === undefined || value === "") return;
      fields.push(`
        <div class="detail-item">
          <span class="detail-label">${escapeHtml(label)}</span>
          <span class="detail-value">${escapeHtml(value)}</span>
        </div>
      `);
    };

    const sourceRaw = String(item?.source || "").toLowerCase();
    addField("Source", this._formatSource(item?.source));
    addField("Severity", titleCaseWords(item?.severity || item?.status || "info"));
    addField("Opened", formatTimestamp(item?.opened_at));
    addField("Last Seen", formatTimestamp(item?.last_seen_at));
    if (item?.resolved_at) {
      addField("Resolved", formatTimestamp(item.resolved_at));
    }
    if (Array.isArray(item?.notified_services) && item.notified_services.length) {
      addField("Notified", item.notified_services.join(", "));
    }

    const details =
      item?.details && typeof item.details === "object" && !Array.isArray(item.details)
        ? item.details
        : {};
    const consumedKeys = new Set();
    let noteText = "";

    if (sourceRaw === "health_cluster") {
      if (details.count !== undefined) {
        addField("Visits", String(details.count));
        consumedKeys.add("count");
      }
      if (details.duration_minutes !== undefined) {
        addField("Duration", `${details.duration_minutes} min`);
        consumedKeys.add("duration_minutes");
      }
      if (details.zero_waste_count !== undefined) {
        addField("Zero-Waste", String(details.zero_waste_count));
        consumedKeys.add("zero_waste_count");
      }
      if (details.start || details.end) {
        addField(
          "Window",
          `${formatTimestamp(details.start)} → ${formatTimestamp(details.end)}`
        );
        consumedKeys.add("start");
        consumedKeys.add("end");
      }
      consumedKeys.add("pet_name");
    } else if (sourceRaw === "health_summary") {
      if (details.generation_mode) {
        addField("Mode", titleCaseWords(details.generation_mode));
        consumedKeys.add("generation_mode");
      }
      if (details.clusters_detected !== undefined) {
        addField("Clusters", String(details.clusters_detected));
        consumedKeys.add("clusters_detected");
      }
      if (details.flagged_visits_count !== undefined) {
        addField("Flagged Visits", String(details.flagged_visits_count));
        consumedKeys.add("flagged_visits_count");
      }
      if (
        details.pet_statuses &&
        typeof details.pet_statuses === "object" &&
        !Array.isArray(details.pet_statuses)
      ) {
        const statusSummary = Object.entries(details.pet_statuses)
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([pet, st]) => `${pet}: ${titleCaseWords(st || "unknown")}`)
          .join(", ");
        addField("Pet Statuses", statusSummary);
        consumedKeys.add("pet_statuses");
      }
      if (details.alert_message) {
        noteText = String(details.alert_message);
        consumedKeys.add("alert_message");
      }
      consumedKeys.add("household_headline");
    } else if (sourceRaw === "pet_id_review") {
      if (details.weight_lbs !== undefined && details.weight_lbs !== null) {
        addField("Weight", `${Number(details.weight_lbs).toFixed(2)} lb`);
        consumedKeys.add("weight_lbs");
      }
      if (details.local_time) {
        addField("Visit Time", formatTimestamp(details.local_time));
        consumedKeys.add("local_time");
      }
      if (details.stage) {
        addField("Method", titleCaseWords(details.stage));
        consumedKeys.add("stage");
      }
      if (details.confidence) {
        addField("Confidence", titleCaseWords(details.confidence));
        consumedKeys.add("confidence");
      }
      if (details.reasoning) {
        noteText = String(details.reasoning);
        consumedKeys.add("reasoning");
      }
    } else if (sourceRaw === "health_absence") {
      if (details.hours_since_last_visit !== undefined) {
        addField("Hours Silent", `${Number(details.hours_since_last_visit).toFixed(1)} h`);
        consumedKeys.add("hours_since_last_visit");
      }
      if (details.threshold_hours !== undefined) {
        addField("Threshold", `${details.threshold_hours} h`);
        consumedKeys.add("threshold_hours");
      }
      if (details.last_visit_at) {
        addField("Last Visit", formatTimestamp(details.last_visit_at));
        consumedKeys.add("last_visit_at");
      }
      if (details.alert_message) {
        noteText = String(details.alert_message);
        consumedKeys.add("alert_message");
      }
    } else if (sourceRaw === "health_weight_drift") {
      if (details.avg_weight_lbs !== undefined) {
        addField("Current Weight", `${Number(details.avg_weight_lbs).toFixed(2)} lb`);
        consumedKeys.add("avg_weight_lbs");
      }
      if (details.baseline_weight_lbs !== undefined) {
        addField("Baseline Weight", `${Number(details.baseline_weight_lbs).toFixed(2)} lb`);
        consumedKeys.add("baseline_weight_lbs");
      }
      if (details.weight_delta_lbs !== undefined) {
        const sign = Number(details.weight_delta_lbs) > 0 ? "+" : "";
        addField("Delta", `${sign}${Number(details.weight_delta_lbs).toFixed(2)} lb`);
        consumedKeys.add("weight_delta_lbs");
      }
      if (details.weight_drift_pct !== undefined) {
        const sign = Number(details.weight_drift_pct) > 0 ? "+" : "";
        addField("Drift", `${sign}${Number(details.weight_drift_pct).toFixed(1)}%`);
        consumedKeys.add("weight_drift_pct");
      }
      if (details.alert_message) {
        noteText = String(details.alert_message);
        consumedKeys.add("alert_message");
      }
    }

    for (const [key, val] of Object.entries(details)) {
      if (
        consumedKeys.has(key) ||
        key === "snapshots" ||
        key === "snapshot_url" ||
        key === "clip_url" ||
        val === null ||
        val === undefined ||
        val === ""
      ) {
        continue;
      }
      if (typeof val === "object") continue;
      addField(titleCaseWords(key), String(val));
    }

    if (item?.alert_id) {
      addField("Alert ID", String(item.alert_id));
    }

    const noteHtml = noteText
      ? `<div class="detail-note">${escapeHtml(noteText)}</div>`
      : "";
    const snapsHtml = renderSnapshotsHtml(details.snapshots, details.snapshot_url);

    const clipEntry = this._clipState.get(alertKey) || {};
    const activeClipUrl =
      clipEntry.visible && (clipEntry.url || details.clip_url)
        ? String(clipEntry.url || details.clip_url)
        : "";
    const clipHtml = isSafeMediaUrl(activeClipUrl)
      ? `<div class="clip-wrap"><video class="clip-player" controls autoplay muted playsinline preload="metadata" src="${escapeHtml(activeClipUrl)}"></video></div>`
      : "";

    const actions = [];
    const statusLower = String(item?.status || "").toLowerCase();
    const resolutionLower = String(item?.resolution || "").toLowerCase();
    const isActive = statusLower === "active";
    const eventId = String(details.event_id || details.latest_event_id || "");
    const visitTs = String(details.timestamp || details.local_time || details.end || "");
    const petName =
      Array.isArray(item?.pets) && item.pets.length === 1 ? String(item.pets[0]) : "";
    const isBusy = this._researchingKey !== null || this._triageBusyKey !== null;
    const isThisResearch = this._researchingKey === alertKey;
    const isThisTriage = this._triageBusyKey === alertKey;
    const feedback = clipEntry.error || this._researchFeedback.get(alertKey) || "";

    if (isActive && sourceRaw === "pet_id_review" && eventId) {
      const candidates = discoverKnownCatNames(this._hass, healthAttrs, extraCats);
      const currentFrom = String(details.from_pet || petName || "");
      const optionsHtml = candidates
        .map(
          (cat) =>
            `<option value="${escapeHtml(cat)}" ${cat === currentFrom ? "selected" : ""}>${escapeHtml(cat)}</option>`
        )
        .join("");
      if (candidates.length) {
        actions.push(`
          <div class="triage-bar">
            <select class="triage-select" data-assign-select="${escapeHtml(alertKey)}" aria-label="Assign cat">
              ${optionsHtml}
            </select>
            <button
              class="detail-action-btn"
              type="button"
              data-action="assign-cat"
              data-alert-key="${escapeHtml(alertKey)}"
              data-alert-id="${escapeHtml(item?.alert_id || "")}"
              data-event-id="${escapeHtml(eventId)}"
              data-from-pet="${escapeHtml(currentFrom)}"
              ${isBusy ? "disabled" : ""}
            >
              ${isThisTriage ? "Saving…" : "Assign Cat"}
            </button>
            ${
              currentFrom && currentFrom.toLowerCase() !== "unassigned"
                ? `<button
                    class="detail-action-btn secondary"
                    type="button"
                    data-action="unassign-cat"
                    data-alert-key="${escapeHtml(alertKey)}"
                    data-alert-id="${escapeHtml(item?.alert_id || "")}"
                    data-event-id="${escapeHtml(eventId)}"
                    data-from-pet="${escapeHtml(currentFrom)}"
                    ${isBusy ? "disabled" : ""}
                  >Unassign</button>`
                : ""
            }
          </div>
        `);
      }
    }

    if (eventId) {
      actions.push(`
        <button
          class="detail-action-btn secondary"
          type="button"
          data-action="play-clip"
          data-alert-key="${escapeHtml(alertKey)}"
          data-event-id="${escapeHtml(eventId)}"
          data-cached-url="${escapeHtml(String(details.clip_url || ""))}"
          ${clipEntry.loading ? "disabled" : ""}
        >
          ${clipEntry.loading ? "Loading Clip…" : activeClipUrl ? "Hide Clip" : "Play Clip"}
        </button>
      `);
    }

    if (isActive) {
      actions.push(`
        <button
          class="detail-action-btn"
          type="button"
          data-action="research-alert"
          data-research-key="${escapeHtml(alertKey)}"
          data-alert-id="${escapeHtml(item?.alert_id || "")}"
          data-event-id="${escapeHtml(eventId)}"
          data-pet="${escapeHtml(petName)}"
          ${isBusy ? "disabled" : ""}
        >
          ${isThisResearch ? "Researching with AI..." : "Research & Fix with AI"}
        </button>
      `);
      actions.push(`
        <button
          class="detail-action-btn danger"
          type="button"
          data-action="dismiss-alert"
          data-alert-key="${escapeHtml(alertKey)}"
          data-alert-id="${escapeHtml(item?.alert_id || "")}"
          ${isBusy ? "disabled" : ""}
        >
          Dismiss
        </button>
      `);
    }

    const actionsHtml =
      actions.length || feedback
        ? `
        <div class="detail-actions">
          ${actions.join("")}
          ${feedback ? `<span class="detail-action-status">${escapeHtml(feedback)}</span>` : ""}
        </div>
      `
        : "";

    return `
      <div class="detail-grid">${fields.join("")}</div>
      ${noteHtml}
      ${snapsHtml}
      ${clipHtml}
      ${actionsHtml}
    `;
  }

  async _triggerAlertResearch(dataset) {
    if (!this._hass || this._researchingKey !== null) return;
    const researchKey = String(dataset?.researchKey || "");
    if (!researchKey) return;
    const payload = { refresh_summary: true };
    if (dataset?.alertId) payload.alert_id = dataset.alertId;
    if (dataset?.eventId) payload.event_id = dataset.eventId;
    if (dataset?.pet) payload.pet = dataset.pet;

    this._researchingKey = researchKey;
    this._researchFeedback.set(researchKey, "Running deep AI video & telemetry check...");
    this._render();
    try {
      await this._hass.callService("ha_whisker_pet_id", "research_alert", payload);
      this._researchFeedback.set(researchKey, "AI research completed; archive refreshed.");
    } catch (err) {
      const msg = err?.message ? String(err.message) : "Unable to run AI research.";
      this._researchFeedback.set(researchKey, `Error: ${msg}`);
    } finally {
      this._researchingKey = null;
      this._render();
    }
  }

  async _triggerRefreshSummary() {
    if (!this._hass || this._refreshingSummary) return;
    this._refreshingSummary = true;
    this._render();
    try {
      await this._hass.callService("ha_whisker_pet_id", "generate_health_summary", {
        notify: false,
      });
    } catch (err) {
      console.error("Failed to refresh Whisker health summary:", err);
    } finally {
      this._refreshingSummary = false;
      this._render();
    }
  }

  async _triggerDismissAlert(dataset) {
    if (!this._hass || this._triageBusyKey !== null) return;
    const alertKey = String(dataset?.alertKey || "");
    const alertId = String(dataset?.alertId || "");
    if (!alertId) return;
    this._triageBusyKey = alertKey || alertId;
    this._researchFeedback.set(alertKey, "Dismissing alert...");
    this._render();
    try {
      await this._hass.callService("ha_whisker_pet_id", "resolve_alert", {
        alert_id: alertId,
        reason: "Dismissed from dashboard",
      });
      this._researchFeedback.set(alertKey, "Alert dismissed.");
    } catch (err) {
      const msg = err?.message ? String(err.message) : "Unable to dismiss alert.";
      this._researchFeedback.set(alertKey, `Error: ${msg}`);
    } finally {
      this._triageBusyKey = null;
      this._render();
    }
  }

  async _triggerQuickAssign(dataset, toPetOverride = null) {
    if (!this._hass || this._triageBusyKey !== null) return;
    const alertKey = String(dataset?.alertKey || "");
    const eventId = String(dataset?.eventId || "");
    if (!eventId) return;
    let toPet = toPetOverride;
    if (toPet === null) {
      const selectEl = this.shadowRoot?.querySelector(
        `select[data-assign-select="${CSS.escape(alertKey)}"]`
      );
      toPet = selectEl ? selectEl.value : "";
    }
    const fromPet = String(dataset?.fromPet || "");
    const payload = { event_id: eventId, refresh: true };
    if (toPet && toPet.toLowerCase() !== "unassigned") {
      payload.to_pet = toPet;
      if (fromPet && fromPet.toLowerCase() !== "unassigned" && fromPet !== toPet) {
        payload.from_pet = fromPet;
      }
    } else if (fromPet && fromPet.toLowerCase() !== "unassigned") {
      payload.from_pet = fromPet;
    } else {
      return;
    }

    this._triageBusyKey = alertKey;
    this._researchFeedback.set(
      alertKey,
      payload.to_pet ? `Assigning visit to ${payload.to_pet}...` : "Unassigning visit..."
    );
    this._render();
    try {
      await this._hass.callWS({
        type: "call_service",
        domain: "ha_whisker_pet_id",
        service: "reassign_visit",
        service_data: payload,
        return_response: true,
      });
      if (dataset?.alertId) {
        await this._hass.callService("ha_whisker_pet_id", "resolve_alert", {
          alert_id: dataset.alertId,
          reason: payload.to_pet ? `Assigned to ${payload.to_pet}` : "Unassigned manually",
        });
      }
      await this._hass.callService("ha_whisker_pet_id", "generate_health_summary", {
        notify: false,
      });
      this._researchFeedback.set(alertKey, "Visit assignment saved.");
    } catch (err) {
      const msg = err?.message ? String(err.message) : "Unable to reassign visit.";
      this._researchFeedback.set(alertKey, `Error: ${msg}`);
    } finally {
      this._triageBusyKey = null;
      this._render();
    }
  }

  async _toggleClipPlayer(dataset) {
    const alertKey = String(dataset?.alertKey || "");
    if (!alertKey) return;
    const prev = this._clipState.get(alertKey) || {};
    const existingUrl = prev.url || dataset?.cachedUrl || "";
    if (prev.visible && existingUrl) {
      this._clipState.set(alertKey, { ...prev, visible: false, error: "" });
      this._render();
      return;
    }
    if (isSafeMediaUrl(existingUrl)) {
      this._clipState.set(alertKey, { url: existingUrl, visible: true, loading: false, error: "" });
      this._render();
      return;
    }
    if (!this._hass || prev.loading || !dataset?.eventId) return;
    this._clipState.set(alertKey, { loading: true, visible: false, error: "" });
    this._render();
    try {
      const resp = await this._hass.callWS({
        type: "call_service",
        domain: "ha_whisker_pet_id",
        service: "prepare_visit_clip",
        service_data: { event_id: dataset.eventId },
        return_response: true,
      });
      const clipUrl = resp?.response?.clip_url || "";
      if (isSafeMediaUrl(clipUrl)) {
        this._clipState.set(alertKey, { url: clipUrl, visible: true, loading: false, error: "" });
      } else {
        this._clipState.set(alertKey, {
          loading: false,
          visible: false,
          error: "No saved camera clip found for this visit.",
        });
      }
    } catch (err) {
      const msg = err?.message ? String(err.message) : "Failed to prepare clip.";
      this._clipState.set(alertKey, { loading: false, visible: false, error: `Clip error: ${msg}` });
    } finally {
      this._render();
    }
  }

  _toggleRow(alertKey) {
    if (!alertKey) return;
    if (this._expandedIds.has(alertKey)) {
      this._expandedIds.delete(alertKey);
    } else {
      this._expandedIds.add(alertKey);
    }
    this._render();
  }

  _render() {
    if (!this.shadowRoot) return;
    const hEntity = this._hass?.states?.[this._config.health_entity];
    const aEntity = this._hass?.states?.[this._config.alert_history_entity];

    const hReady = isEntityReady(hEntity);
    const aReady = isEntityReady(aEntity);

    if (!this._hass || (!hReady && !aReady)) {
      this.shadowRoot.innerHTML = `
        <style>${SHARED_STYLES}</style>
        <ha-card>
          <div class="header">
            <h2 class="title">${escapeHtml(this._config.title)}</h2>
            <span class="badge muted">Unavailable</span>
          </div>
          <div class="empty">
            Waiting for <code>${escapeHtml(this._config.health_entity)}</code> and
            <code>${escapeHtml(this._config.alert_history_entity)}</code>.
          </div>
        </ha-card>
      `;
      return;
    }

    const overall = hReady ? String(hEntity.state || "unknown") : "unknown";
    const hAttrs = hEntity?.attributes || {};
    const aAttrs = aEntity?.attributes || {};
    const badgeCls = this._badgeClass(overall);

    const activeCount = aReady ? Number(aEntity.state || 0) : 0;
    const totalLogged = Number(aAttrs.total_logged || 0);
    const resolvedCount = Number(aAttrs.resolved_count || 0);
    const headline = hAttrs.headline || "No health summary generated yet.";
    const lastGenerated = formatTimestamp(hAttrs.last_generated_at);

    const recentAlerts = Array.isArray(aAttrs.recent_alerts)
      ? aAttrs.recent_alerts
      : Array.isArray(aAttrs.active_alerts)
        ? aAttrs.active_alerts
        : [];

    const countsByPet =
      aAttrs.counts_by_pet && typeof aAttrs.counts_by_pet === "object"
        ? Object.keys(aAttrs.counts_by_pet).sort()
        : [];

    const alertPetSet = new Set(countsByPet);
    for (const item of recentAlerts) {
      if (Array.isArray(item?.pets)) {
        for (const pet of item.pets) {
          if (pet) alertPetSet.add(String(pet));
        }
      }
    }
    const petNames = Array.from(alertPetSet).sort();

    if (
      this._filter !== "all" &&
      this._filter !== "active" &&
      !petNames.includes(this._filter)
    ) {
      this._filter = "all";
      this._page = 0;
    }

    const allFiltered = recentAlerts
      .filter((item) => {
        if (this._filter === "all") return true;
        if (this._filter === "active") {
          return String(item?.status || "").toLowerCase() === "active";
        }
        const pets = Array.isArray(item?.pets) ? item.pets.map(String) : [];
        return pets.includes(this._filter);
      })
      .slice(0, this._config.max_rows);

    const pageSize = this._config.page_size;
    const totalPages = Math.max(1, Math.ceil(allFiltered.length / pageSize));
    this._page = Math.min(Math.max(0, this._page), totalPages - 1);
    const start = this._page * pageSize;
    const pageRows = allFiltered.slice(start, start + pageSize);

    const petChipsHtml = petNames
      .map((pet) => {
        const avatar = resolvePetAvatarUrl(this._hass, pet);
        const activeCls = this._filter === pet ? "active" : "";
        return `
          <button class="chip ${activeCls}" data-filter="${escapeHtml(pet)}" type="button">
            <img class="chip-avatar" src="${escapeHtml(avatar)}" alt="${escapeHtml(pet)}" onerror="this.style.display='none'" />
            <span>${escapeHtml(pet)}</span>
          </button>
        `;
      })
      .join("");

    const rowsHtml = pageRows.length
      ? pageRows
          .map((item, idx) => {
            const pillLabel = this._formatRowStatusLabel(item);
            const pillClass = this._rowStatusClass(item);
            const petList = Array.isArray(item?.pets) ? item.pets.map(String).filter(Boolean) : [];
            const petLabel = petList.length ? petList.join(", ") : "Household";
            const primaryPet = petList.length === 1 ? petList[0] : "";
            const avatarUrl = primaryPet ? resolvePetAvatarUrl(this._hass, primaryPet) : "";
            const avatarHtml = avatarUrl
              ? `<img class="row-avatar" src="${escapeHtml(avatarUrl)}" alt="${escapeHtml(primaryPet)}" onerror="this.style.display='none'" />`
              : "";
            const cleanHeadline = this._formatAlertHeadline(item);
            const category = this._formatAlertCategory(item?.source);
            const opened = formatTimestamp(item?.opened_at || item?.last_seen_at);
            const hasSnaps = Boolean(
              (Array.isArray(item?.details?.snapshots) && item.details.snapshots.length) ||
                item?.details?.snapshot_url
            );
            const snapIconHtml = hasSnaps
              ? `<span class="snap-badge" title="Freeze-frame available">📷</span>`
              : "";
            const alertKey = String(
              item?.alert_id || `${item?.source || "alert"}:${item?.opened_at || ""}:${start + idx}`
            );
            const isExpanded = this._expandedIds.has(alertKey);
            const mainRow = `
              <tr class="alert-row ${isExpanded ? "expanded" : ""}" data-alert-key="${escapeHtml(alertKey)}" tabindex="0" role="button" aria-expanded="${isExpanded ? "true" : "false"}">
                <td>
                  <span class="pet-cell">
                    <span class="expand-icon">▸</span>
                    ${avatarHtml}
                    <strong>${escapeHtml(petLabel)}</strong>
                  </span>
                </td>
                <td>
                  <div class="alert-main">${escapeHtml(cleanHeadline)}</div>
                  <div class="alert-meta">${escapeHtml(category)}<span class="inline-when"> · ${escapeHtml(opened)}</span>${snapIconHtml}</div>
                </td>
                <td><span class="status-pill ${escapeHtml(pillClass)}">${escapeHtml(pillLabel)}</span></td>
                <td class="col-when mono">${escapeHtml(opened)}</td>
              </tr>
            `;
            const detailRow = isExpanded
              ? `<tr class="detail-row"><td colspan="4">${this._renderAlertDetailsHtml(
                  item,
                  alertKey,
                  hAttrs,
                  petNames
                )}</td></tr>`
              : "";
            return mainRow + detailRow;
          })
          .join("")
      : `<tr><td colspan="4" class="empty">${
          this._filter === "active"
            ? "All clear — no active alerts right now."
            : "No alerts matching this filter."
        }</td></tr>`;

    const pagerHtml = renderPagerHtml(allFiltered.length, this._page, pageSize);

    this.shadowRoot.innerHTML = `
      <style>${SHARED_STYLES}</style>
      <ha-card>
        <div class="header">
          <div>
            <h2 class="title">${escapeHtml(this._config.title)}</h2>
            <div class="subtitle">Last summary: ${escapeHtml(lastGenerated)}</div>
          </div>
          <div class="header-actions">
            <button
              class="action-btn"
              data-action="refresh-summary"
              type="button"
              ${this._refreshingSummary ? "disabled" : ""}
            >
              ${this._refreshingSummary ? "Refreshing…" : "Refresh"}
            </button>
            <span class="badge ${escapeHtml(badgeCls)}">${escapeHtml(overall)}</span>
          </div>
        </div>

        <div class="callout ${escapeHtml(badgeCls)}">
          ${escapeHtml(headline)}
        </div>

        <div class="metrics">
          <span class="metric-pill"><strong>${activeCount}</strong> Active Alerts</span>
          <span class="metric-pill"><strong>${resolvedCount}</strong> Resolved</span>
          <span class="metric-pill"><strong>${totalLogged}</strong> Total Logged</span>
          <span class="metric-pill"><strong>${Number(hAttrs.total_visits || 0)}</strong> Visits (Window)</span>
        </div>

        <div class="filters">
          <button class="chip ${this._filter === "active" ? "active" : ""}" data-filter="active" type="button">
            Active (${activeCount})
          </button>
          <button class="chip ${this._filter === "all" ? "active" : ""}" data-filter="all" type="button">
            All (${recentAlerts.length})
          </button>
          ${petChipsHtml}
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Cat</th>
                <th>What Happened</th>
                <th>Status</th>
                <th class="col-when">When</th>
              </tr>
            </thead>
            <tbody>
              ${rowsHtml}
            </tbody>
          </table>
        </div>
        ${pagerHtml}
        ${renderLightboxHtml(this._lightbox)}
      </ha-card>
    `;

    const refreshBtn = this.shadowRoot.querySelector('button[data-action="refresh-summary"]');
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => {
        this._triggerRefreshSummary();
      });
    }

    this.shadowRoot.querySelectorAll("button.chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._filter = btn.getAttribute("data-filter") || "all";
        this._page = 0;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll("tr.alert-row").forEach((row) => {
      const key = row.getAttribute("data-alert-key") || "";
      row.addEventListener("click", () => {
        this._toggleRow(key);
      });
      row.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          this._toggleRow(key);
        }
      });
    });

    this.shadowRoot.querySelectorAll("button.pager-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const dir = btn.getAttribute("data-page");
        if (dir === "prev" && this._page > 0) {
          this._page -= 1;
          this._render();
        } else if (dir === "next" && this._page < totalPages - 1) {
          this._page += 1;
          this._render();
        }
      });
    });

    this.shadowRoot.querySelectorAll("button.detail-action-btn").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const action = btn.getAttribute("data-action") || "research-alert";
        if (action === "assign-cat") {
          this._triggerQuickAssign(btn.dataset, null);
        } else if (action === "unassign-cat") {
          this._triggerQuickAssign(btn.dataset, "Unassigned");
        } else if (action === "play-clip") {
          this._toggleClipPlayer(btn.dataset);
        } else if (action === "dismiss-alert") {
          this._triggerDismissAlert(btn.dataset);
        } else {
          this._triggerAlertResearch(btn.dataset);
        }
      });
    });

    bindLightboxInteractions(this);
  }
}

class WhiskerAutoPetIdCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {
      title: "Smart Cat ID",
      entity: DEFAULT_AI_ENTITY,
      fix_button_entity: DEFAULT_FIX_BUTTON_ENTITY,
      page_size: 5,
      max_rows: 25,
    };
    this._page = 0;
    this._expandedIds = new Set();
    this._runningFix = false;
    this._fixFeedback = "";
    this._lightbox = null;
    this._lastSig = "";
    this._onKeyDown = (ev) => {
      if (!this._lightbox) return;
      if (ev.key === "Escape") {
        this._lightbox = null;
        this._render();
      } else if (ev.key === "ArrowLeft" && this._lightbox.items?.length > 1) {
        const total = this._lightbox.items.length;
        this._lightbox = {
          ...this._lightbox,
          index: (this._lightbox.index - 1 + total) % total,
        };
        this._render();
      } else if (ev.key === "ArrowRight" && this._lightbox.items?.length > 1) {
        const total = this._lightbox.items.length;
        this._lightbox = {
          ...this._lightbox,
          index: (this._lightbox.index + 1) % total,
        };
        this._render();
      }
    };
  }

  connectedCallback() {
    window.addEventListener("keydown", this._onKeyDown);
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._onKeyDown);
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "entity", selector: { entity: { domain: "sensor" } } },
        { name: "fix_button_entity", selector: { entity: { domain: "button" } } },
        { name: "page_size", selector: { number: { min: 1, max: 50, mode: "box" } } },
        { name: "max_rows", selector: { number: { min: 1, max: 100, mode: "box" } } },
      ],
    };
  }

  static getStubConfig() {
    return {
      title: "Smart Cat ID",
      entity: DEFAULT_AI_ENTITY,
      fix_button_entity: DEFAULT_FIX_BUTTON_ENTITY,
      page_size: 5,
      max_rows: 25,
    };
  }

  getGridOptions() {
    return {
      columns: "full",
      min_columns: 12,
    };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error("Invalid card configuration");
    }
    const maxRows = Math.max(1, Number(config.max_rows || 25));
    const pageSize = Math.max(1, Number(config.page_size || 5));
    const fixButtonEntity =
      config.fix_button_entity === false || config.fix_button_entity === ""
        ? ""
        : config.fix_button_entity || DEFAULT_FIX_BUTTON_ENTITY;
    this._config = {
      title: config.title || "Smart Cat ID",
      entity: config.entity || DEFAULT_AI_ENTITY,
      fix_button_entity: fixButtonEntity,
      page_size: pageSize,
      max_rows: maxRows,
    };
    this._page = 0;
    this._lastSig = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const stateObj = hass?.states?.[this._config.entity];
    const btnObj = this._config.fix_button_entity
      ? hass?.states?.[this._config.fix_button_entity]
      : null;
    const sig = `${stateObj?.last_updated || ""}|${stateObj?.state || ""}|${btnObj?.last_updated || ""}|${btnObj?.state || ""}`;
    if (sig !== this._lastSig) {
      this._lastSig = sig;
      this._render();
    }
  }

  getCardSize() {
    return 5;
  }

  async _triggerFixMismatches() {
    if (!this._hass || !this._config.fix_button_entity || this._runningFix) return;
    const prevLogAt =
      this._hass.states?.[DEFAULT_AI_LOG_ENTITY]?.attributes?.last_entry_at || "";
    this._runningFix = true;
    this._fixFeedback = "";
    this._render();
    try {
      await this._hass.callService("button", "press", {
        entity_id: this._config.fix_button_entity,
      });
      const logAttrs = this._hass.states?.[DEFAULT_AI_LOG_ENTITY]?.attributes || {};
      if (logAttrs.last_entry_at && logAttrs.last_entry_at !== prevLogAt && logAttrs.last_title) {
        this._fixFeedback = logAttrs.last_summary
          ? `${logAttrs.last_title} — ${logAttrs.last_summary}`
          : String(logAttrs.last_title);
      } else {
        this._fixFeedback = "Mismatch check completed — see AI & Pet Health Activity Log for details.";
      }
    } catch (err) {
      this._fixFeedback = `Mismatch check failed: ${err?.message || err}`;
    } finally {
      this._runningFix = false;
      this._render();
    }
  }

  _modeBadgeClass(mode) {
    const val = String(mode || "off").toLowerCase();
    if (val === "auto_reassign") return "ok";
    if (val === "dry_run") return "info";
    if (val === "backoff") return "warn";
    return "muted";
  }

  _formatMode(mode) {
    const val = String(mode || "off").toLowerCase();
    if (val === "auto_reassign") return "Auto-Fix On";
    if (val === "dry_run") return "Preview Mode";
    if (val === "backoff") return "Paused (Limit)";
    if (val === "off") return "Paused";
    return titleCaseWords(mode);
  }

  _formatStage(stage) {
    const val = String(stage || "").toLowerCase();
    if (val === "hybrid_fast_path") return "Weight Match";
    if (val === "gemini_thumbnail") return "AI Photo";
    if (val === "gemini_video") return "AI Video";
    if (val === "scale_glitch") return "Scale Glitch";
    if (val === "gemini_error") return "AI Retry";
    return stage ? titleCaseWords(stage) : "—";
  }

  _formatAction(action) {
    const val = String(action || "").toLowerCase();
    if (val === "reassigned") return "Reassigned";
    if (val === "confirmed") return "Confirmed";
    if (val === "unassigned_scale_glitch" || val === "unassigned") return "Cleared";
    if (val === "needs_review" || val === "uncertain") return "Needs Review";
    if (val.startsWith("dry_run_")) {
      return `Suggested (${titleCaseWords(val.slice("dry_run_".length))})`;
    }
    if (val === "suggested") return "Suggested";
    if (val === "kept") return "Kept";
    return action ? titleCaseWords(action) : "—";
  }

  _actionClass(action) {
    const val = String(action || "").toLowerCase();
    if (val.includes("reassign")) return "reassigned";
    if (val.includes("confirm")) return "confirmed";
    if (val.includes("unassign")) return "unassigned";
    if (
      val.includes("suggest") ||
      val.includes("uncertain") ||
      val.includes("review") ||
      val.startsWith("dry_run_")
    ) {
      return "uncertain";
    }
    return "muted";
  }

  _formatConfidence(d) {
    const label = d?.confidence ? titleCaseWords(d.confidence) : "";
    const rawScore = d?.confidence_score;
    const score = Number(rawScore);
    if (
      rawScore !== null &&
      rawScore !== undefined &&
      rawScore !== "" &&
      Number.isFinite(score)
    ) {
      const pct = score >= 0 && score <= 1 ? `${Math.round(score * 100)}%` : `${Math.round(score)}%`;
      return label ? `${label} (${pct})` : pct;
    }
    return label || "—";
  }

  _toggleRow(decisionKey) {
    if (!decisionKey) return;
    if (this._expandedIds.has(decisionKey)) {
      this._expandedIds.delete(decisionKey);
    } else {
      this._expandedIds.add(decisionKey);
    }
    this._render();
  }

  _renderDecisionDetailsHtml(d, baselinesObj) {
    const fields = [];
    const addField = (label, value) => {
      if (value === null || value === undefined || value === "") return;
      fields.push(`
        <div class="detail-item">
          <span class="detail-label">${escapeHtml(label)}</span>
          <span class="detail-value">${escapeHtml(value)}</span>
        </div>
      `);
    };

    const fromPet = d?.from_pet || "Unassigned";
    const toPet = d?.to_pet || "Unassigned";
    const hasWeight =
      d?.weight_lbs !== null &&
      d?.weight_lbs !== undefined &&
      d?.weight_lbs !== "" &&
      Number.isFinite(Number(d.weight_lbs));
    const measuredNum = hasWeight ? Number(d.weight_lbs) : null;

    addField("Original Cat", fromPet);
    addField("Verified Cat", toPet);
    addField("Measured Weight", measuredNum !== null ? `${measuredNum.toFixed(2)} lb` : "—");

    const baselineRaw = baselinesObj && toPet ? baselinesObj[toPet] : undefined;
    if (
      baselineRaw !== null &&
      baselineRaw !== undefined &&
      Number.isFinite(Number(baselineRaw))
    ) {
      const baseNum = Number(baselineRaw);
      let baseText = `${toPet} ${baseNum.toFixed(2)} lb`;
      if (measuredNum !== null) {
        const diff = measuredNum - baseNum;
        const sign = diff >= 0 ? "+" : "";
        baseText += ` (Δ ${sign}${diff.toFixed(2)} lb)`;
      }
      addField("Baseline Diff", baseText);
    }

    addField("Method", this._formatStage(d?.stage));
    addField("Confidence", this._formatConfidence(d));

    if (
      d?.visual_match !== null &&
      d?.visual_match !== undefined &&
      d?.visual_match !== ""
    ) {
      const vm =
        typeof d.visual_match === "boolean"
          ? d.visual_match
            ? "Yes"
            : "No"
          : String(d.visual_match);
      addField("Visual Match", vm);
    }

    addField("Result", this._formatAction(d?.action));
    addField("Visit Time", formatTimestamp(d?.local_time || d?.timestamp));
    if (d?.processed_at) {
      addField("Processed", formatTimestamp(d.processed_at));
    }
    if (d?.event_id) {
      addField("Event ID", String(d.event_id));
    }

    const noteHtml = d?.reasoning
      ? `<div class="detail-note">${escapeHtml(d.reasoning)}</div>`
      : "";
    const snapsHtml = renderSnapshotsHtml(d?.snapshots, d?.snapshot_url);

    return `
      <div class="detail-grid">${fields.join("")}</div>
      ${noteHtml}
      ${snapsHtml}
    `;
  }

  _render() {
    if (!this.shadowRoot) return;
    const entity = this._hass?.states?.[this._config.entity];

    if (!this._hass || !isEntityReady(entity)) {
      this.shadowRoot.innerHTML = `
        <style>${SHARED_STYLES}</style>
        <ha-card>
          <div class="header">
            <h2 class="title">${escapeHtml(this._config.title)}</h2>
            <span class="badge muted">Unavailable</span>
          </div>
          <div class="empty">
            Waiting for <code>${escapeHtml(this._config.entity)}</code>.
          </div>
        </ha-card>
      `;
      return;
    }

    const modeState = String(entity.state || "off");
    const attrs = entity.attributes || {};
    const badgeCls = this._modeBadgeClass(modeState);
    const badgeLabel = this._formatMode(modeState);
    const baselines =
      attrs.clean_baselines && typeof attrs.clean_baselines === "object"
        ? Object.entries(attrs.clean_baselines).sort(([a], [b]) => a.localeCompare(b))
        : [];
    const decisions = Array.isArray(attrs.recent_decisions)
      ? attrs.recent_decisions.slice(0, this._config.max_rows)
      : [];

    const pageSize = this._config.page_size;
    const totalPages = Math.max(1, Math.ceil(decisions.length / pageSize));
    this._page = Math.min(Math.max(0, this._page), totalPages - 1);
    const start = this._page * pageSize;
    const pageRows = decisions.slice(start, start + pageSize);

    const baselinesHtml = baselines.length
      ? baselines
          .map(([pet, lbs]) => {
            const avatar = resolvePetAvatarUrl(this._hass, pet);
            const wt = Number.isFinite(Number(lbs)) ? `${Number(lbs).toFixed(2)} lb` : "—";
            return `
              <span class="cat-pill">
                <img class="cat-avatar" src="${escapeHtml(avatar)}" alt="${escapeHtml(pet)}" onerror="this.style.display='none'" />
                <strong>${escapeHtml(pet)}</strong>
                <span class="cat-weight">${escapeHtml(wt)}</span>
              </span>
            `;
          })
          .join("")
      : `<span class="metric-pill">Learning clean weights…</span>`;

    const rowsHtml = pageRows.length
      ? pageRows
          .map((d, idx) => {
            const time = formatTimestamp(d?.local_time || d?.timestamp);
            const wt = Number.isFinite(Number(d?.weight_lbs))
              ? `${Number(d.weight_lbs).toFixed(2)} lb`
              : "—";
            const fromPet = d?.from_pet || "Unassigned";
            const toPet = d?.to_pet || "—";
            const route = fromPet === toPet ? `${toPet}` : `${fromPet} → ${toPet}`;
            const method = this._formatStage(d?.stage);
            const resultLabel = this._formatAction(d?.action);
            const conf = d?.confidence ? ` (${titleCaseWords(d.confidence)})` : "";
            const hasSnaps = Boolean(
              (Array.isArray(d?.snapshots) && d.snapshots.length) || d?.snapshot_url
            );
            const snapIconHtml = hasSnaps
              ? `<span class="snap-badge" title="Freeze-frame available">📷</span>`
              : "";
            const actionCls = this._actionClass(d?.action);
            const decisionKey = String(
              d?.event_id ||
                `${d?.local_time || d?.timestamp || ""}:${d?.weight_lbs || ""}:${start + idx}`
            );
            const isExpanded = this._expandedIds.has(decisionKey);
            const mainRow = `
              <tr class="decision-row ${isExpanded ? "expanded" : ""}" data-decision-key="${escapeHtml(decisionKey)}" tabindex="0" role="button" aria-expanded="${isExpanded ? "true" : "false"}">
                <td class="mono">
                  <span class="time-cell">
                    <span class="expand-icon">▸</span>
                    <span>${escapeHtml(time)}</span>
                  </span>
                </td>
                <td class="col-weight mono">${escapeHtml(wt)}</td>
                <td>
                  <strong>${escapeHtml(route)}</strong>
                  <div class="inline-weight">${escapeHtml(wt)}</div>
                </td>
                <td>${escapeHtml(method)}${escapeHtml(conf)}${snapIconHtml}</td>
                <td><span class="status-pill ${escapeHtml(actionCls)}">${escapeHtml(resultLabel)}</span></td>
              </tr>
            `;
            const detailRow = isExpanded
              ? `<tr class="detail-row"><td colspan="5">${this._renderDecisionDetailsHtml(
                  d,
                  attrs.clean_baselines || {}
                )}</td></tr>`
              : "";
            return mainRow + detailRow;
          })
          .join("")
      : `<tr><td colspan="5" class="empty">No recent Smart Cat ID activity recorded yet.</td></tr>`;

    const errorBanner = attrs.last_error
      ? `<div class="callout warn">Last notice: ${escapeHtml(attrs.last_error)}</div>`
      : "";
    const fixFeedbackBanner = this._fixFeedback
      ? `<div class="callout ${this._fixFeedback.startsWith("Mismatch check failed") ? "err" : "ok"}">${escapeHtml(this._fixFeedback)}</div>`
      : "";

    const pagerHtml = renderPagerHtml(decisions.length, this._page, pageSize);
    const hasFixBtn = Boolean(
      this._config.fix_button_entity &&
        this._hass?.states?.[this._config.fix_button_entity]
    );
    const fixBtnHtml = hasFixBtn
      ? `<button class="action-btn" data-action="fix-pet-ids" type="button" ${
          this._runningFix ? "disabled" : ""
        }>${this._runningFix ? "Checking…" : "Fix Mismatches"}</button>`
      : "";

    this.shadowRoot.innerHTML = `
      <style>${SHARED_STYLES}</style>
      <ha-card>
        <div class="header">
          <div>
            <h2 class="title">${escapeHtml(this._config.title)}</h2>
            <div class="subtitle">Last check: ${escapeHtml(formatTimestamp(attrs.last_run_at))}</div>
          </div>
          <div class="header-actions">
            ${fixBtnHtml}
            <span class="badge ${escapeHtml(badgeCls)}">${escapeHtml(badgeLabel)}</span>
          </div>
        </div>

        ${errorBanner}
        ${fixFeedbackBanner}

        <div class="metrics">
          <span class="metric-pill"><strong>${Number(attrs.auto_reassigned_count || 0)}</strong> Reassigned</span>
          <span class="metric-pill"><strong>${Number(attrs.fast_path_count || 0)}</strong> Weight Match</span>
          <span class="metric-pill"><strong>${Number(attrs.gemini_calls_count || 0)}</strong> AI Vision</span>
          <span class="metric-pill"><strong>${Number(attrs.scale_unassigned_count || 0)}</strong> Scale Glitches</span>
          <span class="metric-pill"><strong>${Number(attrs.uncertain_count || 0)}</strong> Needs Review</span>
        </div>

        <div class="baselines">
          ${baselinesHtml}
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th class="col-weight">Weight</th>
                <th>Cat</th>
                <th>Method</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              ${rowsHtml}
            </tbody>
          </table>
        </div>
        ${pagerHtml}
        ${renderLightboxHtml(this._lightbox)}
      </ha-card>
    `;

    const fixBtn = this.shadowRoot.querySelector('button[data-action="fix-pet-ids"]');
    if (fixBtn) {
      fixBtn.addEventListener("click", () => {
        this._triggerFixMismatches();
      });
    }

    this.shadowRoot.querySelectorAll("tr.decision-row").forEach((row) => {
      const key = row.getAttribute("data-decision-key") || "";
      row.addEventListener("click", () => {
        this._toggleRow(key);
      });
      row.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          this._toggleRow(key);
        }
      });
    });

    this.shadowRoot.querySelectorAll("button.pager-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const dir = btn.getAttribute("data-page");
        if (dir === "prev" && this._page > 0) {
          this._page -= 1;
          this._render();
        } else if (dir === "next" && this._page < totalPages - 1) {
          this._page += 1;
          this._render();
        }
      });
    });

    bindLightboxInteractions(this);
  }
}

class WhiskerPetOverviewCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {
      title: "Cat Health Overview",
      columns: 0,
      show_summary: true,
    };
    this._lastSig = "";
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "columns", selector: { number: { min: 0, max: 6, mode: "box" } } },
        { name: "show_summary", selector: { boolean: {} } },
      ],
    };
  }

  static getStubConfig() {
    return {
      title: "Cat Health Overview",
      columns: 0,
      show_summary: true,
    };
  }

  getGridOptions() {
    return {
      columns: "full",
      min_columns: 6,
    };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error("Invalid card configuration");
    }
    this._config = {
      title: config.title || "Cat Health Overview",
      columns: Math.max(0, Math.min(6, Number(config.columns || 0))),
      show_summary: config.show_summary !== false,
    };
    this._lastSig = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const states = hass?.states || {};
    const sig = Object.keys(states)
      .filter(
        (eid) =>
          eid.startsWith("sensor.ha_whisker_pet_id_") &&
          eid.endsWith("_health_summary") &&
          eid !== DEFAULT_HEALTH_ENTITY
      )
      .sort()
      .map((eid) => `${eid}=${states[eid]?.last_updated || ""}|${states[eid]?.state || ""}`)
      .join(";");
    if (sig !== this._lastSig) {
      this._lastSig = sig;
      this._render();
    }
  }

  getCardSize() {
    const count = discoverOverviewPets(this._hass).length || 2;
    return Math.max(2, Math.ceil(count / 2));
  }

  _badgeClass(status) {
    const val = String(status || "unknown").toLowerCase();
    if (val === "normal") return "ok";
    if (val === "watch") return "warn";
    if (val === "alert") return "err";
    return "muted";
  }

  _openMoreInfo(entityId) {
    if (!entityId) return;
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        detail: { entityId },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    if (!this.shadowRoot) return;
    const pets = discoverOverviewPets(this._hass);
    if (!this._hass || !pets.length) {
      this.shadowRoot.innerHTML = `
        <style>${SHARED_STYLES}</style>
        <ha-card>
          <div class="header">
            <h2 class="title">${escapeHtml(this._config.title)}</h2>
            <span class="badge muted">Waiting</span>
          </div>
          <div class="empty">
            No per-cat health sensors discovered yet (<code>sensor.ha_whisker_pet_id_*_health_summary</code>).
          </div>
        </ha-card>
      `;
      return;
    }

    const anyAlert = pets.some((p) => p.status === "alert");
    const anyWatch = pets.some((p) => p.status === "watch");
    const overallStatus = anyAlert ? "alert" : anyWatch ? "watch" : "normal";
    const overallCls = this._badgeClass(overallStatus);
    const gridStyle =
      this._config.columns > 0
        ? `style="grid-template-columns: repeat(${this._config.columns}, minmax(0, 1fr));"`
        : "";

    const tilesHtml = pets
      .map((pet) => {
        const ringCls = this._badgeClass(pet.status);
        const weightStr =
          pet.weightLbs !== null && Number.isFinite(Number(pet.weightLbs))
            ? `${Number(pet.weightLbs).toFixed(2)} lb`
            : "—";
        let deltaHtml = "";
        if (pet.weightDeltaLbs !== null && Number.isFinite(Number(pet.weightDeltaLbs))) {
          const sign = Number(pet.weightDeltaLbs) > 0 ? "+" : "";
          const pctStr =
            pet.weightDriftPct !== null && Number.isFinite(Number(pet.weightDriftPct))
              ? ` (${Number(pet.weightDriftPct) > 0 ? "+" : ""}${Number(pet.weightDriftPct).toFixed(1)}%)`
              : "";
          deltaHtml = `<span class="pet-delta ${pet.weightDriftAlert ? "drift" : ""}">${escapeHtml(`${sign}${Number(pet.weightDeltaLbs).toFixed(2)} lb${pctStr}`)}</span>`;
        }
        const emptyChipHtml =
          pet.zeroWaste24h > 0
            ? `<span class="pet-chip warn" title="Visits in the last 24h with ≤ 1g waste recorded">⚠ ${pet.zeroWaste24h} no waste</span>`
            : "";
        const recency = formatRelativeAge(pet.lastVisitAt);
        const summaryNote =
          this._config.show_summary && pet.summaryText
            ? `<div class="pet-footer-note">${escapeHtml(pet.summaryText)}</div>`
            : "";

        return `
          <div
            class="pet-card"
            data-entity-id="${escapeHtml(pet.entityId)}"
            tabindex="0"
            role="button"
            aria-label="Inspect ${escapeHtml(pet.petName)}"
          >
            <div class="pet-card-top">
              <div class="pet-avatar-ring ${escapeHtml(ringCls)}">
                <img class="pet-card-avatar" src="${escapeHtml(pet.avatarUrl)}" alt="${escapeHtml(pet.petName)}" onerror="this.style.visibility='hidden'" />
              </div>
              <div class="pet-card-title">
                <div class="pet-card-name">${escapeHtml(pet.petName)}</div>
                <span class="status-pill ${escapeHtml(ringCls === "ok" ? "resolved" : ringCls === "warn" ? "watch" : ringCls === "err" ? "active" : "muted")}">${escapeHtml(titleCaseWords(pet.status))}</span>
              </div>
            </div>
            <div class="pet-weight-line">
              <span class="pet-weight-val">${escapeHtml(weightStr)}</span>
              ${deltaHtml}
            </div>
            <div class="pet-chips">
              <span class="pet-chip" title="Visits in the last 24h">${pet.visitCount24h} visit${pet.visitCount24h === 1 ? "" : "s"} (24h)</span>
              <span class="pet-chip" title="Urine visits (24h)">💧 ${pet.urineVisits24h}</span>
              <span class="pet-chip" title="Feces visits (24h)">💩 ${pet.fecesVisits24h}</span>
              ${emptyChipHtml}
            </div>
            <div class="pet-footer-note ${pet.absenceAlert ? "absent" : ""}">
              Last visit: ${escapeHtml(recency)}
            </div>
            ${summaryNote}
          </div>
        `;
      })
      .join("");

    this.shadowRoot.innerHTML = `
      <style>${SHARED_STYLES}</style>
      <ha-card>
        <div class="header">
          <div>
            <h2 class="title">${escapeHtml(this._config.title)}</h2>
            <div class="subtitle">${pets.length} monitored cat${pets.length === 1 ? "" : "s"} · tap a cat for history</div>
          </div>
          <span class="badge ${escapeHtml(overallCls)}">${escapeHtml(overallStatus)}</span>
        </div>
        <div class="pet-grid" ${gridStyle}>
          ${tilesHtml}
        </div>
      </ha-card>
    `;

    this.shadowRoot.querySelectorAll(".pet-card").forEach((cardEl) => {
      const entityId = cardEl.getAttribute("data-entity-id") || "";
      cardEl.addEventListener("click", () => this._openMoreInfo(entityId));
      cardEl.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          this._openMoreInfo(entityId);
        }
      });
    });
  }
}

class WhiskerAiLogCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {
      title: "AI & Pet Health Activity Log",
      entity: DEFAULT_AI_LOG_ENTITY,
      page_size: 10,
      max_rows: 100,
    };
    this._hass = null;
    this._filter = "all";
    this._search = "";
    this._page = 0;
    this._expandedIds = new Set();
    this._entries = [];
    this._countsByCategory = {};
    this._countsByLevel = {};
    this._totalLogged = 0;
    this._loading = false;
    this._loadError = "";
    this._confirmClear = false;
    this._clearing = false;
    this._lastSig = "";
    this._fetchedOnce = false;
    this._lightbox = null;
    this._onKeyDown = (ev) => {
      if (!this._lightbox) return;
      if (ev.key === "Escape") {
        this._lightbox = null;
        this._render();
      } else if (ev.key === "ArrowLeft" && this._lightbox.items?.length > 1) {
        const total = this._lightbox.items.length;
        this._lightbox = {
          ...this._lightbox,
          index: (this._lightbox.index - 1 + total) % total,
        };
        this._render();
      } else if (ev.key === "ArrowRight" && this._lightbox.items?.length > 1) {
        const total = this._lightbox.items.length;
        this._lightbox = {
          ...this._lightbox,
          index: (this._lightbox.index + 1) % total,
        };
        this._render();
      }
    };
  }

  connectedCallback() {
    window.addEventListener("keydown", this._onKeyDown);
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._onKeyDown);
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "entity", selector: { entity: { domain: "sensor" } } },
        { name: "page_size", selector: { number: { min: 1, max: 50, mode: "box" } } },
        { name: "max_rows", selector: { number: { min: 10, max: 250, mode: "box" } } },
      ],
    };
  }

  static getStubConfig() {
    return {
      title: "AI & Pet Health Activity Log",
      entity: DEFAULT_AI_LOG_ENTITY,
      page_size: 10,
      max_rows: 100,
    };
  }

  getGridOptions() {
    return {
      columns: "full",
      min_columns: 12,
    };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error("Invalid card configuration");
    }
    this._config = {
      title: config.title || "AI & Pet Health Activity Log",
      entity: config.entity || DEFAULT_AI_LOG_ENTITY,
      page_size: Math.max(1, Number(config.page_size || 10)),
      max_rows: Math.max(10, Math.min(250, Number(config.max_rows || 100))),
    };
    this._page = 0;
    this._lastSig = "";
    this._fetchedOnce = false;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const stateObj = hass?.states?.[this._config.entity];
    const sig = `${stateObj?.state || ""}|${stateObj?.attributes?.last_entry_at || ""}|${stateObj?.last_updated || ""}`;
    if (sig !== this._lastSig || !this._fetchedOnce) {
      this._lastSig = sig;
      this._fetchedOnce = true;
      this._fetchLogs();
    }
  }

  getCardSize() {
    return 6;
  }

  async _fetchLogs() {
    if (!this._hass || typeof this._hass.callWS !== "function") return;
    this._loading = true;
    this._render();
    try {
      const res = await this._hass.callWS({
        type: "call_service",
        domain: "ha_whisker_pet_id",
        service: "get_ai_logs",
        service_data: { limit: this._config.max_rows },
        return_response: true,
      });
      const payload = res?.response ?? res ?? {};
      this._entries = Array.isArray(payload.entries) ? payload.entries : [];
      this._countsByCategory =
        payload.counts_by_category && typeof payload.counts_by_category === "object"
          ? payload.counts_by_category
          : {};
      this._countsByLevel =
        payload.counts_by_level && typeof payload.counts_by_level === "object"
          ? payload.counts_by_level
          : {};
      this._totalLogged = Number(payload.total_logged ?? this._entries.length);
      this._loadError = "";
    } catch (err) {
      this._loadError = `Unable to load AI logs: ${err?.message || err}`;
    } finally {
      this._loading = false;
      this._render();
    }
  }

  async _clearLogs() {
    if (!this._hass || this._clearing) return;
    if (!this._confirmClear) {
      this._confirmClear = true;
      this._render();
      return;
    }
    this._clearing = true;
    this._render();
    try {
      await this._hass.callService("ha_whisker_pet_id", "clear_ai_logs", {});
      this._confirmClear = false;
      this._expandedIds.clear();
      this._page = 0;
      await this._fetchLogs();
    } catch (err) {
      this._loadError = `Clear failed: ${err?.message || err}`;
    } finally {
      this._clearing = false;
      this._render();
    }
  }

  _toggleRow(id) {
    if (this._expandedIds.has(id)) {
      this._expandedIds.delete(id);
    } else {
      this._expandedIds.add(id);
    }
    this._render();
  }

  _formatCategory(category) {
    const map = {
      fix_mismatches: "Fix Mismatches",
      auto_pet_id: "Auto Pet ID",
      verify_visits: "Verify Visits",
      research_alert: "Research & Fix",
      ai_vision: "AI Vision",
      health_summary: "Health AI",
      reassign: "Reassign",
      alert_action: "Alert Action",
    };
    return map[category] || titleCaseWords(category);
  }

  _levelPillClass(level) {
    const val = String(level || "info").toLowerCase();
    if (val === "success") return "resolved";
    if (val === "warning") return "watch";
    if (val === "error") return "active";
    return "confirmed";
  }

  _formatDuration(ms) {
    if (ms === null || ms === undefined || !Number.isFinite(Number(ms))) return "—";
    const num = Number(ms);
    if (num < 1000) return `${Math.round(num)} ms`;
    return `${(num / 1000).toFixed(1)} s`;
  }

  _filteredEntries() {
    const searchCf = this._search.trim().toLowerCase();
    return this._entries.filter((item) => {
      if (this._filter === "_level_error") {
        if (String(item?.level || "").toLowerCase() !== "error") return false;
      } else if (this._filter !== "all") {
        if (String(item?.category || "") !== this._filter) return false;
      }
      if (searchCf) {
        const hay = [
          item?.title,
          item?.summary,
          item?.outcome,
          item?.pet,
          item?.event_id,
          item?.alert_id,
          item?.category,
          JSON.stringify(item?.details || {}),
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!hay.includes(searchCf)) return false;
      }
      return true;
    });
  }

  _renderLogDetailsHtml(entry) {
    const d = entry?.details && typeof entry.details === "object" ? entry.details : {};
    const fields = [];
    const addField = (label, val) => {
      if (val === null || val === undefined || val === "") return;
      fields.push(
        `<div class="detail-item"><span class="detail-label">${escapeHtml(label)}</span><span class="detail-value">${escapeHtml(val)}</span></div>`
      );
    };
    addField("Category", this._formatCategory(entry?.category));
    addField("Trigger", entry?.trigger ? titleCaseWords(entry.trigger) : "—");
    addField("Outcome", entry?.outcome || "—");
    addField("Duration", this._formatDuration(entry?.duration_ms));
    addField("AI Task Entity", entry?.ai_task_entity || "—");
    addField("Cat", entry?.pet || "—");
    addField("Event ID", entry?.event_id || "");
    addField("Alert ID", entry?.alert_id || "");

    const extraPairs = [];
    for (const [k, v] of Object.entries(d)) {
      if (
        k === "prompt_preview" ||
        k === "response_preview" ||
        k === "decisions" ||
        k === "attachments" ||
        v === null ||
        v === undefined ||
        v === ""
      ) {
        continue;
      }
      const formatted = typeof v === "object" ? JSON.stringify(v) : String(v);
      extraPairs.push(
        `<div class="detail-item"><span class="detail-label">${escapeHtml(titleCaseWords(k))}</span><span class="detail-value mono">${escapeHtml(formatted)}</span></div>`
      );
    }

    const summaryHtml = entry?.summary
      ? `<div class="detail-note">${escapeHtml(entry.summary)}</div>`
      : "";

    const listBlocks = [];
    if (Array.isArray(d.decisions) && d.decisions.length) {
      listBlocks.push(
        `<details class="log-collapse"><summary>Checked Visits (${d.decisions.length})</summary><pre class="log-pre">${escapeHtml(d.decisions.join("\n"))}</pre></details>`
      );
    }
    if (Array.isArray(d.attachments) && d.attachments.length) {
      listBlocks.push(
        `<details class="log-collapse"><summary>Media Attachments (${d.attachments.length})</summary><pre class="log-pre">${escapeHtml(d.attachments.join("\n"))}</pre></details>`
      );
    }
    if (d.prompt_preview) {
      listBlocks.push(
        `<details class="log-collapse"><summary>Prompt Sent to AI</summary><pre class="log-pre">${escapeHtml(d.prompt_preview)}</pre></details>`
      );
    }
    if (d.response_preview) {
      listBlocks.push(
        `<details class="log-collapse"><summary>AI Response</summary><pre class="log-pre">${escapeHtml(d.response_preview)}</pre></details>`
      );
    }

    const snapsHtml = renderSnapshotsHtml(entry?.snapshots, "");
    return `
      <div class="detail-grid">${fields.join("")}${extraPairs.join("")}</div>
      ${summaryHtml}
      ${listBlocks.join("")}
      ${snapsHtml}
    `;
  }

  _render() {
    if (!this.shadowRoot) return;
    const prevActive = this.shadowRoot.activeElement;
    const wasSearch = Boolean(prevActive?.classList?.contains("log-search-input"));
    const selStart = wasSearch ? prevActive.selectionStart : null;
    const selEnd = wasSearch ? prevActive.selectionEnd : null;

    const stateObj = this._hass?.states?.[this._config.entity];
    const attrs = stateObj?.attributes || {};
    const errCount = Number(
      this._countsByLevel.error ?? attrs.error_count ?? 0
    );
    const warnCount = Number(
      this._countsByLevel.warning ?? attrs.warning_count ?? 0
    );
    const badgeCls = errCount > 0 ? "err" : warnCount > 0 ? "warn" : "ok";
    const badgeLabel =
      errCount > 0
        ? `${errCount} Error${errCount === 1 ? "" : "s"}`
        : warnCount > 0
        ? `${warnCount} Warning${warnCount === 1 ? "" : "s"}`
        : "OK";

    const filtered = this._filteredEntries();
    const pageSize = this._config.page_size;
    const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
    this._page = Math.min(Math.max(0, this._page), totalPages - 1);
    const start = this._page * pageSize;
    const pageRows = filtered.slice(start, start + pageSize);

    const catCount = (c) =>
      Number(
        this._countsByCategory[c] ??
          attrs.counts_by_category?.[c] ??
          0
      );

    const filters = [
      { id: "all", label: `All (${this._entries.length})` },
      { id: "fix_mismatches", label: `Fix Mismatches (${catCount("fix_mismatches")})` },
      { id: "ai_vision", label: `AI Vision (${catCount("ai_vision")})` },
      { id: "research_alert", label: `Research & Fix (${catCount("research_alert")})` },
      { id: "health_summary", label: `Health AI (${catCount("health_summary")})` },
      { id: "auto_pet_id", label: `Auto Pet ID (${catCount("auto_pet_id")})` },
      { id: "reassign", label: `Reassign (${catCount("reassign")})` },
      { id: "_level_error", label: `Errors (${errCount})` },
    ];

    const rowsHtml = pageRows.length
      ? pageRows
          .map((item, idx) => {
            const key = String(item?.id || `${item?.timestamp || ""}:${start + idx}`);
            const isExpanded = this._expandedIds.has(key);
            const lvl = String(item?.level || "info").toLowerCase();
            const lvlCls = this._levelPillClass(lvl);
            const hasSnaps = Array.isArray(item?.snapshots) && item.snapshots.length > 0;
            const snapIcon = hasSnaps ? `<span class="snap-badge" title="Snapshots attached">📷</span>` : "";
            const petTag = item?.pet ? ` · ${escapeHtml(item.pet)}` : "";
            return `
              <tr class="decision-row ${isExpanded ? "expanded" : ""}" data-log-id="${escapeHtml(key)}" tabindex="0" role="button" aria-expanded="${isExpanded ? "true" : "false"}">
                <td class="mono">
                  <span class="time-cell">
                    <span class="expand-icon">▸</span>
                    <span>${escapeHtml(formatTimestamp(item?.timestamp))}</span>
                  </span>
                </td>
                <td>${escapeHtml(this._formatCategory(item?.category))}</td>
                <td>
                  <strong>${escapeHtml(item?.title || "Activity")}</strong>${snapIcon}
                  <div class="subline">${escapeHtml(item?.summary || "")}${petTag}</div>
                </td>
                <td class="mono">${escapeHtml(this._formatDuration(item?.duration_ms))}</td>
                <td><span class="status-pill ${escapeHtml(lvlCls)}">${escapeHtml(lvl)}</span></td>
              </tr>
              ${
                isExpanded
                  ? `<tr class="detail-row"><td colspan="5">${this._renderLogDetailsHtml(item)}</td></tr>`
                  : ""
              }
            `;
          })
          .join("")
      : `<tr><td colspan="5" class="empty">${
          this._loading
            ? "Loading AI & Pet Health activity logs…"
            : "No matching AI & Pet Health activity log entries yet."
        }</td></tr>`;

    const lastAt = attrs.last_entry_at || this._entries[0]?.timestamp || null;
    this.shadowRoot.innerHTML = `
      <style>
        ${SHARED_STYLES}
        .log-toolbar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          flex-wrap: wrap;
          margin-bottom: 10px;
        }
        .log-search-input {
          min-width: 200px;
          flex: 0 1 260px;
          padding: 6px 10px;
          border-radius: 999px;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.28));
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
          color: var(--primary-text-color);
          font-size: 0.78rem;
          font-family: inherit;
          outline: none;
        }
        .log-search-input:focus {
          border-color: var(--primary-color, #03a9f4);
        }
        .action-btn.danger {
          border-color: rgba(229, 57, 53, 0.45);
          background: rgba(229, 57, 53, 0.14);
          color: var(--error-color, #e53935);
        }
        .subline {
          font-size: 0.74rem;
          color: var(--secondary-text-color);
          margin-top: 2px;
          word-break: break-word;
        }
        .log-collapse {
          margin-top: 8px;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.22));
          border-radius: 8px;
          padding: 6px 10px;
          background: var(--card-background-color, rgba(0, 0, 0, 0.15));
        }
        .log-collapse summary {
          cursor: pointer;
          font-size: 0.74rem;
          font-weight: 600;
          color: var(--primary-color, #03a9f4);
          user-select: none;
        }
        .log-pre {
          margin: 8px 0 2px 0;
          white-space: pre-wrap;
          word-break: break-word;
          font-size: 0.73rem;
          line-height: 1.4;
          font-family: var(--code-font-family, monospace);
          color: var(--primary-text-color);
          max-height: 260px;
          overflow: auto;
        }
        .mono {
          font-variant-numeric: tabular-nums;
          font-family: var(--code-font-family, monospace);
          font-size: 0.76rem;
        }
      </style>
      <ha-card>
        <div class="header">
          <div>
            <h2 class="title">${escapeHtml(this._config.title)}</h2>
            <div class="subtitle">Last event: ${escapeHtml(formatTimestamp(lastAt))}</div>
          </div>
          <div class="header-actions">
            <button class="action-btn" data-action="refresh-logs" type="button" ${
              this._loading ? "disabled" : ""
            }>${this._loading ? "Refreshing…" : "Refresh"}</button>
            <button class="action-btn ${this._confirmClear ? "danger" : ""}" data-action="clear-logs" type="button" ${
              this._clearing || !this._entries.length ? "disabled" : ""
            }>${
              this._clearing
                ? "Clearing…"
                : this._confirmClear
                ? "Confirm Clear?"
                : "Clear"
            }</button>
            <span class="badge ${escapeHtml(badgeCls)}">${escapeHtml(badgeLabel)}</span>
          </div>
        </div>

        ${this._loadError ? `<div class="callout err">${escapeHtml(this._loadError)}</div>` : ""}

        <div class="metrics">
          <span class="metric-pill"><strong>${this._totalLogged}</strong> Total</span>
          <span class="metric-pill"><strong>${catCount("fix_mismatches")}</strong> Fix Runs</span>
          <span class="metric-pill"><strong>${catCount("ai_vision")}</strong> AI Vision</span>
          <span class="metric-pill"><strong>${catCount("health_summary")}</strong> Health AI</span>
          <span class="metric-pill"><strong>${catCount("reassign")}</strong> Reassigns</span>
          <span class="metric-pill"><strong>${errCount}</strong> Errors</span>
        </div>

        <div class="log-toolbar">
          <div class="filters" style="margin-bottom:0;">
            ${filters
              .map(
                (f) => `<button class="chip ${this._filter === f.id ? "active" : ""}" data-filter="${escapeHtml(f.id)}" type="button">${escapeHtml(f.label)}</button>`
              )
              .join("")}
          </div>
          <input
            class="log-search-input"
            type="search"
            placeholder="Search cat, event ID, reasoning…"
            value="${escapeHtml(this._search)}"
            aria-label="Search AI activity logs"
          />
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Category</th>
                <th>Event</th>
                <th>Duration</th>
                <th>Level</th>
              </tr>
            </thead>
            <tbody>
              ${rowsHtml}
            </tbody>
          </table>
        </div>
        ${renderPagerHtml(filtered.length, this._page, pageSize)}
        ${renderLightboxHtml(this._lightbox)}
      </ha-card>
    `;

    const refreshBtn = this.shadowRoot.querySelector('button[data-action="refresh-logs"]');
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => {
        this._confirmClear = false;
        this._fetchLogs();
      });
    }

    const clearBtn = this.shadowRoot.querySelector('button[data-action="clear-logs"]');
    if (clearBtn) {
      clearBtn.addEventListener("click", () => {
        this._clearLogs();
      });
    }

    this.shadowRoot.querySelectorAll("button.chip[data-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._filter = btn.getAttribute("data-filter") || "all";
        this._confirmClear = false;
        this._page = 0;
        this._render();
      });
    });

    const searchInput = this.shadowRoot.querySelector(".log-search-input");
    if (searchInput) {
      searchInput.addEventListener("input", (ev) => {
        this._search = ev.target?.value || "";
        this._page = 0;
        this._render();
      });
      if (wasSearch) {
        searchInput.focus();
        if (selStart !== null && selEnd !== null) {
          searchInput.setSelectionRange(selStart, selEnd);
        }
      }
    }

    this.shadowRoot.querySelectorAll("tr.decision-row[data-log-id]").forEach((row) => {
      const key = row.getAttribute("data-log-id") || "";
      row.addEventListener("click", () => this._toggleRow(key));
      row.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          this._toggleRow(key);
        }
      });
    });

    this.shadowRoot.querySelectorAll("button.pager-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const dir = btn.getAttribute("data-page");
        if (dir === "prev" && this._page > 0) {
          this._page -= 1;
          this._render();
        } else if (dir === "next" && this._page < totalPages - 1) {
          this._page += 1;
          this._render();
        }
      });
    });

    bindLightboxInteractions(this);
  }
}

if (!customElements.get("whisker-health-archive-card")) {
  customElements.define("whisker-health-archive-card", WhiskerHealthArchiveCard);
}
if (!customElements.get("whisker-auto-pet-id-card")) {
  customElements.define("whisker-auto-pet-id-card", WhiskerAutoPetIdCard);
}
if (!customElements.get("whisker-pet-overview-card")) {
  customElements.define("whisker-pet-overview-card", WhiskerPetOverviewCard);
}
if (!customElements.get("whisker-ai-log-card")) {
  customElements.define("whisker-ai-log-card", WhiskerAiLogCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "whisker-pet-overview-card")) {
  window.customCards.push({
    type: "whisker-pet-overview-card",
    name: "Whisker Cat Health Overview",
    description:
      "Auto-discovers every monitored cat and shows live weights, baseline drift, 24h visit breakdown, and health status.",
    preview: true,
    documentationURL:
      "https://gitlab.com/bherville/home-assistant/ha-whisker-pet-id",
  });
}
if (!window.customCards.some((card) => card.type === "whisker-health-archive-card")) {
  window.customCards.push({
    type: "whisker-health-archive-card",
    name: "Whisker Health & Alert Archive",
    description:
      "Displays household health summary, interactive cat filter chips, inline alert triage, and lightbox camera snapshots.",
    preview: true,
    documentationURL:
      "https://gitlab.com/bherville/home-assistant/ha-whisker-pet-id",
  });
}
if (!window.customCards.some((card) => card.type === "whisker-auto-pet-id-card")) {
  window.customCards.push({
    type: "whisker-auto-pet-id-card",
    name: "Whisker Smart Cat ID",
    description:
      "Displays Smart Cat ID status, clean weight baselines with cat avatars, and paginated visit corrections with clickable lightbox details.",
    preview: true,
    documentationURL:
      "https://gitlab.com/bherville/home-assistant/ha-whisker-pet-id",
  });
}
if (!window.customCards.some((card) => card.type === "whisker-ai-log-card")) {
  window.customCards.push({
    type: "whisker-ai-log-card",
    name: "Whisker AI & Pet Health Activity Log",
    description:
      "Searchable, filterable log viewer for Fix Mismatches runs, AI Vision decisions, Research & Fix runs, Health AI summaries, and reassignments.",
    preview: true,
    documentationURL:
      "https://gitlab.com/bherville/home-assistant/ha-whisker-pet-id",
  });
}

console.info(
  `%c HA-WHISKER-PET-ID %c v${CARD_VERSION} `,
  "color:#fff;background:#03a9f4;font-weight:700;padding:2px 6px;border-radius:4px 0 0 4px;",
  "color:#03a9f4;background:#e1f5fe;font-weight:700;padding:2px 6px;border-radius:0 4px 4px 0;"
);
