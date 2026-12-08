import { COPY, stationSummary } from "./station-view.js";
import { COLUMNS, SIZES, availableCount, columnLabel, columnVisible, count, countLabel, escapeHTML as esc, language, stationName, status, text, timestamp } from "./data.js";

const icon = (body, cls = "") => `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
export const locker = icon('<path fill="currentColor" d="M2 3h20v2H2zm1 4h5v4H3zm7 0h5v10h-5zm7 0h4v4h-4zM3 13h5v4H3zm14 0h4v4h-4zM3 19h5v3H3zm7 0h5v3h-5zm7 0h4v3h-4z"/>', "locker");
export const chevron = icon('<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2"/>', "chevron");
const info = icon('<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/><path d="M11 10h2v8h-2zm0-4h2v2h-2z" fill="currentColor"/>');
const clock = icon('<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></g>', "update-clock");

function stateIcon(value) {
  if (value > 0) return icon('<circle cx="12" cy="12" r="11" fill="currentColor"/><path d="m6 12 4 4 8-9" fill="none" stroke="#1b2411" stroke-width="2.5"/>', "state-icon yes");
  return icon(`<circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2"/>${value === null ? '<path d="M9 8a3 3 0 0 1 6 0c0 3-3 2-3 5m0 3v1" fill="none" stroke="currentColor" stroke-width="2"/>' : '<path d="M7 12h10" stroke="currentColor" stroke-width="2"/>'}`, "state-icon neutral");
}

function compartment(station, size, config, labels) {
  const value = availableCount(station, size);
  const entity = station.entities[`free_${size}`]?.entityId;
  const label = countLabel(value, config.show_exact, labels);
  const stateClass = value === null ? "unknown" : value === 0 ? "empty" : "available";
  return `<button class="tile ${stateClass}" data-action="more-info" data-entity="${esc(entity)}" ${entity ? "" : "disabled"} aria-label="${esc(`${size.toUpperCase()} ${label}, ${stationName(station)}`)}">${stateIcon(value)}<span class="shape-space"><span class="shape ${size}">${size.toUpperCase()}</span></span> <span class="count">${esc(label)}</span></button>`;
}

function updateLabel(station, hass) {
  const labels = text(hass), date = timestamp(station, hass);
  return date ? `${labels.updated}: ${date}` : labels.noTimestamp;
}

function updated(station, hass) {
  return `<div class="timestamp">${esc(updateLabel(station, hass))}</div>`;
}

export function singleView(station, config, hass) {
  const labels = text(hass), state = status(station);
  return `<div class="body">
    ${state === "fresh" ? "" : `<p class="warning" role="status">${esc(labels[state])}</p>`}
    <div class="sizes-header"><h2>${esc(labels.sizes)}</h2><button class="info" data-action="info" aria-label="${esc(labels.info)}">${info}</button></div>
    <div class="grid">${SIZES.map((size) => compartment(station, size, config, labels)).join("")}</div>
    ${updated(station, hass)}${stationSummary(station, hass, true, config.navigation)}
    ${config.show_disclaimer !== false ? `<p class="note">${esc(labels.disclaimer)}</p>` : ""}
  </div>`;
}

export function overviewView(items, config, hass) {
  const labels = text(hass), copy = COPY[language(hass)];
  const columns = (config.column_order ?? COLUMNS).filter(column => columnVisible(column, config));
  const showTotal = columns.includes("total");
  const favorites = new Set(config.favorite_stations ?? config.favorites);
  const favoriteFilter = items.some(station => favorites.has(station.id))
    ? `<button type="button" class="favorite-filter" data-action="favorites" aria-pressed="false" aria-label="${esc(labels.favoritesOnly)}" title="${esc(labels.favoritesOnly)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.3.9-4.6 4.5 1.1 6.3-5.6-3-5.6 3 1.1-6.3-4.6-4.5 6.3-.9z"/></svg></button>`
    : "";
  const tracks = [
    "minmax(0,1fr)",
    ...columns.map(column => `minmax(${column === "total" ? 44 : 30}px,9cqw)`),
  ].join(" ");
  return `<div class="overview">
    <div class="compare" style="--station-columns:${tracks}" role="region" aria-label="${esc(copy.comparison)}">
      <p class="compare-result" role="status" hidden></p>
      <p class="access-plan-note" hidden>${esc(copy.scheduleBasis)}</p>
      <button type="button" class="alternatives-button" data-action="alternatives" aria-expanded="false" hidden>${esc(copy.showAlternatives)}</button>
      <div class="compare-row compare-head"><div class="station-column-head"><span>${esc(copy.stationCol)}</span>${favoriteFilter}</div>${columns.map(column => `<span>${esc(columnLabel(column, labels))}</span>`).join("")}</div>
      ${items.map((station, index) => {
        const state = status(station), meta = station.meta;
        const name = stationName(station);
        const isPoststation = meta.location_type === "POSTSTATION";
        const location = station.customName || meta.location_name || meta.city || (isPoststation ? "" : labels.station);
        const accessibleName = station.customName ? `${name} · ${station.customName}` : name;
        const totalSensor = station.entities.free_total;
        const total = state === "fresh" ? count(totalSensor) : null;
        const label = config.relative_last_updated && ["stale", "offline"].includes(state) ? "" :
          total === null ? labels[state] : showTotal || config.show_last_updated || config.relative_last_updated ? "" : `${total} ${labels.unit}`;
        const lastUpdate = config.relative_last_updated
          ? `<span class="overview-schedule overview-relative" title="${esc(updateLabel(station, hass))}" hidden>${clock}<span></span></span>`
          : config.show_last_updated ? `<span class="overview-schedule">${clock}${esc(updateLabel(station, hass))}</span>` : "";
        const quickStatus = config.show_quick_status && !lastUpdate && !config.show_access_hours
          && !(config.show_collection_times && isPoststation);
        const counts = columns.map(column => {
          const isTotal = column === "total";
          const value = isTotal ? total : availableCount(station, column);
          const entity = (isTotal ? totalSensor : station.entities[`free_${column}`])?.entityId;
          const displayed = value === null ? "–" : !isTotal && value > 5 && !config.show_exact ? "6+" : value;
          return `<button type="button" class="metric ${isTotal ? "total-metric " : ""}${value > 0 ? "available" : value === null ? "unknown" : "empty"}" data-action="more-info" data-entity="${esc(entity)}" aria-label="${esc(`${displayed} · ${columnLabel(column, labels)}, ${accessibleName}, ${countLabel(value, true, labels)}`)}" ${entity ? "" : "disabled"}>${displayed}</button>`;
        }).join("");
        return `<section class="station" ${favorites.has(station.id) ? "data-favorite" : ""} aria-label="${esc(accessibleName)}">
          <div class="compare-row"><button type="button" class="station-toggle" data-action="station-details" data-entity="${esc(station.id)}" aria-expanded="false" aria-controls="station-${index}">
            <span class="station-name">${favorites.has(station.id) ? `<span class="favorite-star" title="${esc(labels.favorite)}" aria-label="${esc(labels.favorite)}">★</span> ` : ""}${esc([meta.station_number, location].filter(Boolean).join(" · "))}</span>
            <span class="compare-label ${state}" data-default="${esc(label)}" data-state="${state}">${esc(label)}</span>${chevron}
            ${lastUpdate}
            ${quickStatus ? `<span class="overview-schedule station-quick" hidden></span>` : ""}
            ${config.show_access_hours ? `<span class="overview-schedule overview-access" title="${esc(copy.scheduleBasis)}" hidden></span>` : ""}
            ${config.show_collection_times && isPoststation ? `<span class="overview-schedule overview-collection" title="${esc(copy.collectionBasis)}" hidden></span>` : ""}
          </button>${counts}</div>
          <div class="station-detail" id="station-${index}" hidden>
            <p class="trip-assignment" hidden></p>
            <p class="address">${esc([name, meta.address, [meta.postal_code, meta.city].filter(Boolean).join(" ")].filter(Boolean).join(" · "))}</p>
            ${updated(station, hass)}${stationSummary(station, hass, false, config.navigation)}
          </div>
        </section>`;
      }).join("")}
    </div>${config.show_disclaimer !== false ? `<p class="note">${esc(labels.disclaimer)}</p>` : ""}
  </div>`;
}

export function helpDialog(hass) {
  const labels = text(hass);
  return `<dialog aria-labelledby="help-title"><h2 id="help-title">${esc(labels.info)}</h2><p>${esc(labels.infoBody)}</p><p>${esc(labels.infoFreshness)}</p><button class="close" data-action="close">${esc(labels.close)}</button></dialog>`;
}
