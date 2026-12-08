import { escapeHTML as esc, stationName, stations, text } from "./data.js";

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
    if (input.matches('input[role="switch"]')) config[input.name] = input.checked;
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
    if (button.classList.contains("edit-name")) {
      const { station } = button.dataset;
      this._editingName = this._editingName === station ? null : station;
      this._render();
      this.shadowRoot.querySelector('input[name="station_name"]')?.focus({ preventScroll: true });
      return;
    }
    if (button.classList.contains("favorite")) {
      const { station } = button.dataset;
      const favorites = new Set(this._config.favorite_stations);
      if (favorites.has(station)) favorites.delete(station);
      else favorites.add(station);
      this._save({ ...this._config, favorite_stations: [...favorites] });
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
    const reordered = config.stations !== this._config.stations || config.favorite_stations !== this._config.favorite_stations;
    this._config = config;
    if (reordered) this._render();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }

  _render() {
    if (!this._config || !this._hass) return;
    const overview = this._config.type === "custom:dhl-packstation-overview-card";
    const labels = text(this._hass), items = stations(this._hass, overview ? this._config.station_names : undefined);
    const selected = new Set(overview ? this._config.stations : []);
    const favorites = new Set(this._config.favorite_stations);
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
      const renameButton = canRename ? `<button type="button" class="edit-name" data-station="${esc(item.id)}" aria-label="${esc(`${labels.editName}: ${name}`)}" title="${esc(labels.editName)}" aria-expanded="${editing}" aria-controls="station-alias-${index}">${pencil}</button>` : "";
      const favorite = canRename ? `<button type="button" class="favorite" data-station="${esc(item.id)}" aria-label="${esc(`${labels.markFavorite}: ${name}`)}" aria-pressed="${favorites.has(item.id)}">${favorites.has(item.id) ? "★" : "☆"}</button>` : "";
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
      fieldset { min-width:0; border:1px solid var(--divider-color,#888); border-radius:6px; margin:16px 0; }
      .check { display:flex; align-items:center; gap:10px; min-height:44px; overflow-wrap:anywhere; } input[type="checkbox"] { flex:none; width:20px; height:20px; }
      .station-option { display:grid; grid-template-columns:minmax(0,1fr) repeat(4,auto); align-items:center; gap:4px; }
      .station-option + .station-option { margin-top:4px; }
      .station-alias { display:grid; grid-column:1/-1; min-width:0; gap:4px; margin:4px 0 8px 32px; }
      .station-alias[hidden] { display:none; }
      .station-option button { display:grid; place-items:center; min-width:44px; min-height:44px; padding:0; border:1px solid var(--divider-color,#888); border-radius:6px; background:var(--card-background-color); color:inherit; cursor:pointer; font:inherit; }
      .station-option button.favorite { font-size:18px; }
      .station-option button.favorite[aria-pressed="true"] { color:#b37c00; }
      .station-option button svg { width:20px; height:20px; }
      .station-option button[data-step="1"] svg { transform:rotate(180deg); }
      .station-option button[aria-disabled="true"] { opacity:.45; cursor:default; }
      .display { border:0; border-top:1px solid var(--divider-color,#888); border-radius:0; margin-inline:0; padding:4px 0 0; }
      .display legend { font-weight:600; padding:0 8px 0 0; }
      .switch { display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:44px; cursor:pointer; }
      .switch input { appearance:none; box-sizing:border-box; flex:none; width:40px; height:24px; margin:0; border:1px solid var(--secondary-text-color,#888); border-radius:16px; background:var(--secondary-background-color,#ddd); display:grid; align-items:center; padding:3px; cursor:pointer; }
      .switch input::before { content:""; width:16px; height:16px; border-radius:50%; background:var(--secondary-text-color,#777); }
      .switch input:checked { background:#fbd443; border-color:#fbd443; }
      .switch input:checked::before { transform:translateX(16px); background:#171717; }
      p { color:var(--secondary-text-color); font-size:13px; } :focus-visible { outline:2px solid var(--primary-color,#03a9f4); outline-offset:2px; }
    </style>
    <label class="field">${esc(labels.title)}<input type="text" name="title" value="${esc(this._config.title ?? "")}" placeholder="${esc(overview ? labels.overview : labels.free)}"></label>
    ${overview ? `<fieldset><legend>${esc(labels.selection)}</legend><p>${esc(labels.all)} ${esc(labels.orderHint)}</p>${options}</fieldset>` : `<label class="field">${esc(labels.station)}<select name="station">${options || `<option value="">${esc(labels.empty)}</option>`}</select></label>`}
    <fieldset class="display"><legend>${esc(labels.cardOptions)}</legend>
      <label class="switch">${esc(labels.exact)}<input type="checkbox" role="switch" name="show_exact" ${this._config.show_exact ? "checked" : ""}></label>
      <label class="switch">${esc(labels.showDisclaimer)}<input type="checkbox" role="switch" name="show_disclaimer" ${this._config.show_disclaimer !== false ? "checked" : ""}></label>
      ${overview ? `<label class="switch">${esc(labels.showQuickStatus)}<input type="checkbox" role="switch" name="show_quick_status" ${this._config.show_quick_status ? "checked" : ""}></label>
      <label class="switch">${esc(labels.showAlarm)}<input type="checkbox" role="switch" name="show_package_alarm" ${this._config.show_package_alarm !== false ? "checked" : ""}></label>
      <label class="switch">${esc(labels.showMap)}<input type="checkbox" role="switch" name="show_station_map" ${this._config.show_station_map !== false ? "checked" : ""}></label>` : ""}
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
    if (focused?.matches("button[data-station]")) {
      const replacement = [...this.shadowRoot.querySelectorAll("button[data-station]")].find(
        (button) => button.dataset.station === focused.dataset.station && button.dataset.step === focused.dataset.step && button.className === focused.className);
      replacement?.focus({ preventScroll: true });
    } else if (focused?.name === "stations") {
      const inputs = [...this.shadowRoot.querySelectorAll('input[name="stations"]')];
      const replacement = inputs.find((input) => input.value === focused.value) ?? inputs[0];
      replacement?.focus({ preventScroll: true });
    } else if (focused?.name === "station_name") {
      const replacement = nameFields.find((input) => input.dataset.station === focused.dataset.station);
      if (replacement) {
        replacement.value = focused.value;
        replacement.focus({ preventScroll: true });
        replacement.setSelectionRange(focused.selectionStart, focused.selectionEnd);
      }
    } else if (focused?.matches('input[role="switch"]')) {
      this.shadowRoot.querySelector(`input[name="${focused.name}"]`)?.focus({ preventScroll: true });
    }
  }
}

if (!customElements.get("dhl-packstation-card-editor")) customElements.define("dhl-packstation-card-editor", PackstationCardEditor);
