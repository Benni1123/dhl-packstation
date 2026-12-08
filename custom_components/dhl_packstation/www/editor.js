import { COLUMNS, NAVIGATION, columnLabel, columnSetting, columnVisible, escapeHTML as esc, navigationApps, stationName, stations, text } from "./data.js";

const arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V4m-5 5 5-5 5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const pencil = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 5 4 4M4 20l5-1L20 8l-4-4L5 15z" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';

class PackstationCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("change", (event) => this._change(event));
    this.shadowRoot.addEventListener("input", (event) => this._changeName(event.target));
    this.shadowRoot.addEventListener("click", (event) => this._click(event));
  }

  setConfig(config) { this._config = { ...config }; this._render(); }
  set hass(hass) { this._hass = hass; this._render(); }

  _changeName(input) {
    if (input.name !== "station_name") return;
    const id = input.dataset.station;
    const name = input.value.trim();
    const station_names = { ...this._config.station_names, [id]: name };
    if (!name) delete station_names[id];
    const config = { ...this._config, station_names };
    if (!Object.keys(station_names).length) delete config.station_names;
    this._save(config);
  }

  _change(event) {
    const input = event.target;
    if (input.name === "station_name") {
      input.value = input.value.trim();
      return;
    }
    const config = { ...this._config };
    if (input.name === "title") config.title = input.value;
    if (input.name === "station") config.station = input.value;
    if (input.name === "navigation") {
      config.navigation = [...this.shadowRoot.querySelectorAll('input[name="navigation"]:checked')].map(app => app.value);
    }
    if (input.name === "update_display") {
      config.show_last_updated = input.value === "absolute";
      config.relative_last_updated = input.value === "relative";
    }
    if (input.matches('input[role="switch"]')) config[input.name] = input.checked;
    if (input.name === "favorites") {
      const favorites = new Set(config.favorite_stations ?? config.favorites);
      if (input.checked) favorites.add(input.value);
      else favorites.delete(input.value);
      config.favorite_stations = [...favorites];
      delete config.favorites;
    }
    if (input.name === "stations") {
      const selected = new Set(config.stations);
      if (input.checked) selected.add(input.value);
      else selected.delete(input.value);
      config.stations = [...selected];
      if (selected.size && !selected.has(this._editingName)) this._editingName = null;
    }
    this._save(config);
  }

  _click(event) {
    const button = event.target.closest("button");
    if (!button || button.getAttribute("aria-disabled") === "true") return;
    if (button.dataset.column) {
      const order = [...(this._config.column_order ?? COLUMNS)];
      const from = order.indexOf(button.dataset.column), to = from + Number(button.dataset.step);
      [order[from], order[to]] = [order[to], order[from]];
      this._save({ ...this._config, column_order: order });
      return;
    }
    if (button.classList.contains("edit-name")) {
      const { station } = button.dataset;
      this._editingName = this._editingName === station ? null : station;
      this._render();
      this.shadowRoot.querySelector('input[name="station_name"]')?.focus({ preventScroll: true });
      return;
    }
    if (!button.hasAttribute("data-step")) return;
    const selected = [...new Set(this._config.stations)];
    const from = selected.indexOf(button.dataset.station), to = from + Number(button.dataset.step);
    if (from < 0 || to < 0 || to >= selected.length) return;
    [selected[from], selected[to]] = [selected[to], selected[from]];
    this._save({ ...this._config, stations: selected });
  }

  _save(config) {
    const reordered = config.stations !== this._config.stations || config.column_order !== this._config.column_order;
    this._config = config;
    if (reordered) this._render();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }

  _render() {
    if (!this._config || !this._hass) return;
    const overview = this._config.type === "custom:dhl-packstation-overview-card";
    const labels = text(this._hass), items = stations(this._hass, overview ? this._config.station_names : undefined);
    const order = this._config.column_order ?? COLUMNS;
    const columns = overview ? order.map((column, index) => {
      const name = columnLabel(column, labels);
      return `<div class="column-option">
        <label class="switch">${esc(name)}<input type="checkbox" role="switch" name="${columnSetting(column)}" aria-label="${esc(labels.showColumn(name))}" ${columnVisible(column, this._config) ? "checked" : ""}></label>
        <button type="button" data-column="${column}" data-step="-1" aria-label="${esc(`${labels.moveUp}: ${name}`)}" aria-disabled="${index === 0}">${arrow}</button>
        <button type="button" data-column="${column}" data-step="1" aria-label="${esc(`${labels.moveDown}: ${name}`)}" aria-disabled="${index === order.length - 1}">${arrow}</button>
      </div>`;
    }).join("") : "";
    const selected = new Set(overview ? this._config.stations : []);
    const favorites = new Set(this._config.favorite_stations ?? this._config.favorites);
    const navigationLabels = { google: "Google Maps", apple: labels.navigationApple, osm: "OpenStreetMap" };
    const apps = navigationApps(this._config.navigation);
    const updateDisplay = this._config.relative_last_updated ? "relative" : this._config.show_last_updated ? "absolute" : "off";
    const byId = new Map(items.map((item) => [item.id, item]));
    const choices = overview
      ? [...Array.from(selected, (id) => byId.get(id) ?? { id }), ...items.filter((item) => !selected.has(item.id))]
      : items;
    const options = choices.map((item, index) => {
      const name = item.meta
        ? `${stationName(item)} · ${[item.meta.postal_code, item.meta.city].filter(Boolean).join(" ")}`
        : `${labels.stationUnavailable} · ${item.id}`;
      const canRename = overview && item.meta && (!selected.size || selected.has(item.id));
      const editing = canRename && this._editingName === item.id;
      const favorite = canRename ? `<label class="favorite-option" title="${esc(labels.favorite)}"><input type="checkbox" name="favorites" value="${esc(item.id)}" aria-label="${esc(`${labels.favorite}: ${name}`)}" ${favorites.has(item.id) ? "checked" : ""}><span aria-hidden="true">★</span></label>` : "";
      const renameButton = canRename ? `<button type="button" class="edit-name" data-station="${esc(item.id)}" aria-label="${esc(`${labels.editName}: ${name}`)}" title="${esc(labels.editName)}" aria-expanded="${editing}" aria-controls="station-alias-${index}">${pencil}</button>` : "";
      const nameField = canRename ? `<div class="station-alias" id="station-alias-${index}" ${editing ? "" : "hidden"}>${editing ? `<label>${esc(labels.displayName)}<input type="text" name="station_name" data-station="${esc(item.id)}" aria-label="${esc(`${labels.displayName}: ${name}`)}" placeholder="${esc(item.meta.location_name || item.meta.city || labels.station)}" aria-describedby="station-alias-hint"></label><small id="station-alias-hint">${esc(labels.nameHint)}</small>` : ""}</div>` : "";
      return overview
        ? `<div class="station-option"><label class="check"><input type="checkbox" name="stations" value="${esc(item.id)}" ${selected.has(item.id) ? "checked" : ""}>${esc(name)}</label>${favorite}${renameButton}${selected.has(item.id) && selected.size > 1 ? `
          <button type="button" data-station="${esc(item.id)}" data-step="-1" aria-label="${esc(`${labels.moveUp}: ${name}`)}" aria-disabled="${index === 0}">${arrow}</button>
          <button type="button" data-station="${esc(item.id)}" data-step="1" aria-label="${esc(`${labels.moveDown}: ${name}`)}" aria-disabled="${index === selected.size - 1}">${arrow}</button>` : ""}${nameField}</div>`
        : `<option value="${esc(item.id)}" ${this._config.station === item.id ? "selected" : ""}>${esc(name)}</option>`;
    }).join("");
    const html = `<style>
      :host { display:block; color:var(--primary-text-color); font-family:inherit; }
      label,legend { font-size:14px; line-height:1.5; } .field { display:grid; gap:8px; margin:16px 0; }
      input[type="text"],select { box-sizing:border-box; width:100%; min-height:44px; border:1px solid var(--divider-color,#888); border-radius:6px; padding:10px; color:var(--primary-text-color); background:var(--card-background-color); font:inherit; }
      fieldset { min-width:0; border:1px solid var(--divider-color,#888); border-radius:8px; margin:16px 0; padding:6px 12px 10px; }
      legend { font-weight:600; padding:0 6px; }
      .check { display:flex; align-items:center; gap:10px; min-height:44px; overflow-wrap:anywhere; } input[type="checkbox"] { flex:none; width:20px; height:20px; }
      .station-option { display:grid; grid-template-columns:minmax(0,1fr) repeat(4,auto); align-items:center; gap:4px; }
      .favorite-option { position:relative; display:grid; place-items:center; min-width:36px; min-height:44px; cursor:pointer; font-size:22px; color:var(--secondary-text-color,#777); }
      .favorite-option input { position:absolute; inset:0; width:100%; height:100%; margin:0; opacity:0; cursor:pointer; }
      .favorite-option input:checked + span { background:#fbd443; color:#171717; border-radius:6px; padding:0 6px; }
      .favorite-option:focus-within { outline:2px solid var(--primary-color,#03a9f4); outline-offset:2px; }
      .station-option + .station-option { margin-top:4px; }
      .station-alias { display:grid; grid-column:1/-1; min-width:0; gap:4px; margin:4px 0 8px 32px; }
      .station-alias[hidden] { display:none; }
      .column-option { display:grid; grid-template-columns:minmax(0,1fr) repeat(2,44px); align-items:center; gap:4px; padding:2px 0; }
      .column-option .switch { padding-inline-end:8px; }
      :is(.station-option,.column-option) button { display:grid; place-items:center; min-width:44px; min-height:44px; padding:0; border:1px solid var(--divider-color,#888); border-radius:6px; background:var(--card-background-color); color:inherit; cursor:pointer; font:inherit; }
      :is(.station-option,.column-option) button svg { width:20px; height:20px; }
      button[data-step="1"] svg { transform:rotate(180deg); }
      button[aria-disabled="true"] { opacity:.45; cursor:default; }
      fieldset .field { margin:8px 0 4px; }
      .switch { display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:44px; cursor:pointer; }
      .switch input { appearance:none; box-sizing:border-box; flex:none; width:40px; height:24px; margin:0; border:1px solid var(--secondary-text-color,#888); border-radius:16px; background:var(--secondary-background-color,#ddd); display:grid; align-items:center; padding:3px; cursor:pointer; }
      .switch input::before { content:""; width:16px; height:16px; border-radius:50%; background:var(--secondary-text-color,#777); }
      .switch input:checked { background:#fbd443; border-color:#fbd443; }
      .switch input:checked::before { transform:translateX(16px); background:#171717; }
      .navigation-options { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }
      .navigation-options label { display:flex; align-items:center; gap:6px; min-height:36px; border:1px solid var(--divider-color,#888); border-radius:6px; padding:0 8px; cursor:pointer; }
      .navigation-options input { margin:0; accent-color:#fbd443; }
      .navigation-hint { margin:6px 0 0; color:var(--secondary-text-color,#777); }
      p { color:var(--secondary-text-color); font-size:13px; } :focus-visible { outline:2px solid var(--primary-color,#03a9f4); outline-offset:2px; }
    </style>
    <fieldset><legend>${esc(labels.cardHeader)}</legend>
      <label class="switch">${esc(labels.showTitle)}<input type="checkbox" role="switch" name="show_title" ${this._config.show_title !== false ? "checked" : ""}></label>
      ${this._config.show_title === false ? "" : `<label class="field">${esc(labels.title)}<input type="text" name="title" value="${esc(this._config.title ?? "")}" placeholder="${esc(overview ? labels.overview : labels.free)}"></label>`}
      <label class="switch">${esc(labels.allowCollapse)}<input type="checkbox" role="switch" name="collapsible" ${this._config.collapsible !== false ? "checked" : ""}></label>
    </fieldset>
    ${overview ? `<fieldset><legend>${esc(labels.selection)}</legend><p>${esc(labels.all)} ${esc(labels.orderHint)}</p>${options}</fieldset>` : `<label class="field">${esc(labels.station)}<select name="station">${options || `<option value="">${esc(labels.empty)}</option>`}</select></label>`}
    ${overview ? `<fieldset><legend>${esc(labels.columns)}</legend><p>${esc(labels.columnHint)}</p>${columns}</fieldset>` : ""}
    ${overview ? `<fieldset><legend>${esc(labels.overviewDetails)}</legend>
      <label class="switch">${esc(labels.showQuickStatus)}<input type="checkbox" role="switch" name="show_quick_status" ${this._config.show_quick_status ? "checked" : ""} aria-describedby="quick-status-hint"></label>
      <p id="quick-status-hint">${esc(labels.quickStatusHint)}</p>
      <label class="switch">${esc(labels.showAccess)}<input type="checkbox" role="switch" name="show_access_hours" ${this._config.show_access_hours ? "checked" : ""}></label>
      <label class="switch">${esc(labels.showCollection)}<input type="checkbox" role="switch" name="show_collection_times" ${this._config.show_collection_times ? "checked" : ""}></label>
      <label class="field">${esc(labels.updateDisplay)}<select name="update_display">${Object.entries({off: labels.updateOff, absolute: labels.updateAbsolute, relative: labels.updateRelative}).map(([mode, label]) => `<option value="${mode}" ${updateDisplay === mode ? "selected" : ""}>${esc(label)}</option>`).join("")}</select></label>
    </fieldset>` : ""}
    <fieldset><legend>${esc(labels.cardOptions)}</legend>
      <label class="switch">${esc(labels.exact)}<input type="checkbox" role="switch" name="show_exact" ${this._config.show_exact ? "checked" : ""}></label>
      <label class="switch">${esc(labels.showDisclaimer)}<input type="checkbox" role="switch" name="show_disclaimer" ${this._config.show_disclaimer !== false ? "checked" : ""}></label>
    </fieldset>
    <fieldset><legend>${esc(labels.features)}</legend>
      ${overview ? `<label class="switch">${esc(labels.showAlarm)}<input type="checkbox" role="switch" name="show_package_alarm" ${this._config.show_package_alarm !== false ? "checked" : ""}></label>
      <label class="switch">${esc(labels.showMap)}<input type="checkbox" role="switch" name="show_station_map" ${this._config.show_station_map !== false ? "checked" : ""}></label>` : ""}
      <div role="group" aria-labelledby="navigation-label" aria-describedby="navigation-hint">
        <strong id="navigation-label">${esc(labels.navigation)}</strong>
        <div class="navigation-options">${NAVIGATION.map(app => `<label><input type="checkbox" name="navigation" value="${app}" ${apps.includes(app) ? "checked" : ""}>${esc(navigationLabels[app])}</label>`).join("")}</div>
        <p id="navigation-hint" class="navigation-hint">${esc(labels.navigationHint)}</p>
      </div>
    </fieldset>`;
    const focused = this.shadowRoot.activeElement;
    const rerendered = html !== this._html;
    if (rerendered) {
      this._html = html;
      this.shadowRoot.innerHTML = html;
    }
    const nameFields = [...this.shadowRoot.querySelectorAll('input[name="station_name"]')];
    for (const input of nameFields) {
      if (input !== focused) input.value = byId.get(input.dataset.station).customName;
    }
    if (!rerendered) return;
    if (focused?.matches("button[data-column]")) {
      const { column, step } = focused.dataset;
      this.shadowRoot.querySelector(`button[data-column="${column}"][data-step="${step}"]`)?.focus({ preventScroll: true });
    } else if (focused?.matches("button[data-station]")) {
      const replacement = [...this.shadowRoot.querySelectorAll("button[data-station]")].find(
        (button) => button.dataset.station === focused.dataset.station && button.dataset.step === focused.dataset.step);
      replacement?.focus({ preventScroll: true });
    } else if (["stations", "favorites", "navigation"].includes(focused?.name)) {
      const inputs = [...this.shadowRoot.querySelectorAll(`input[name="${focused.name}"]`)];
      const replacement = inputs.find((input) => input.value === focused.value) ?? inputs[0];
      replacement?.focus({ preventScroll: true });
    } else if (focused?.name === "station_name") {
      const replacement = nameFields.find((input) => input.dataset.station === focused.dataset.station);
      if (replacement) {
        replacement.value = focused.value;
        replacement.focus({ preventScroll: true });
        replacement.setSelectionRange(focused.selectionStart, focused.selectionEnd);
      }
    } else if (focused?.matches('input[role="switch"], select')) {
      this.shadowRoot.querySelector(`[name="${focused.name}"]`)?.focus({ preventScroll: true });
    }
  }
}

if (!customElements.get("dhl-packstation-card-editor")) customElements.define("dhl-packstation-card-editor", PackstationCardEditor);
