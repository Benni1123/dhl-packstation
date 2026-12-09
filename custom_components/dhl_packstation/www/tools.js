import { SIZES, escapeHTML as esc, language, navigationApps, stationName } from "./data.js";
import { COPY, coordinates, fitLabel, packageFit, stationAccess } from "./station-view.js";
import { alarmPanel, mapPanel, toolButton, toolsStyles } from "./tools-view.js";

class PackstationTools extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._templates = [];
    this._templateName = "";
    this.shadowRoot.addEventListener("click", (event) => {
      const template = event.target.closest("button[data-template],button[data-template-action]");
      if (template) {
        this._templateClick(template);
        return;
      }
      const button = event.target.closest("button[data-panel]");
      if (!button) return;
      this._activePanel = this._activePanel === button.dataset.panel ? null : button.dataset.panel;
      this._syncPanels();
      if (this._activePanel === "alarm" && this._hasTemplates) void this._loadTemplates();
    });
    this.shadowRoot.addEventListener("submit", (event) => this._submit(event));
    this.shadowRoot.addEventListener("input", (event) => {
      if (SIZES.includes(event.target.name) || ["allow_larger", "require_access"].includes(event.target.name)) {
        this.refreshFit();
        this.dispatchEvent(new Event("packstation-demand"));
      }
    });
    this.shadowRoot.addEventListener("change", (event) => {
      if (event.target.name === "expiry_mode") this._syncDeadline(event.target.form);
      if (event.target.name === "template_name") this._templateName = event.target.value;
      if (event.target.name === "station") {
        this._templateNeedsStationReview = false;
        this._selected = new Set(new FormData(event.target.form).getAll("station"));
        this.dispatchEvent(new Event("packstation-demand"));
      }
    });
  }

  update(hass, stations, all, config) {
    if (this._hass?.user?.id !== hass?.user?.id) {
      this._templates = [];
      this._chosenTemplate = null;
      this._templateName = "";
      this._templateNeedsStationReview = false;
      this._templateCompact = false;
      this._templateEpoch = (this._templateEpoch ?? 0) + 1;
    }
    this._hass = hass;
    this._hasTemplates = typeof hass?.callWS === "function";
    this._stations = stations;
    this._all = all;
    this._showAlarm = config.show_package_alarm !== false
      && hass?.user?.is_admin !== false
      && stations.length > 0
      && all.some(item => item.entities.source_timestamp || item.entities.free_total);
    this._showMap = config.show_station_map !== false;
    this._navigation = config.navigation;
    if (this._map) this._map.hass = hass;
    this._render();
    this.refreshFit();
  }

  get demand() {
    if (!this._showAlarm) return {};
    if (this._alarm?.sizes) return this._alarm.sizes;
    const form = this.shadowRoot.querySelector("form");
    if (!form) return {};
    const data = new FormData(form);
    return Object.fromEntries(SIZES.map((size) => [size, Number(data.get(size))]));
  }

  get allowLarger() {
    if (this._alarm?.sizes) return this._alarm.allow_larger === true;
    return this.shadowRoot.querySelector('input[name="allow_larger"]')?.checked ?? false;
  }

  get requireAccess() {
    if (this._alarm?.sizes) return this._alarm.require_access === true;
    return this.shadowRoot.querySelector('input[name="require_access"]')?.checked ?? false;
  }

  includesStation(id) {
    const active = this._alarm?.stations;
    return active ? active.includes(id) : (!this._selected || this._selected.has(id));
  }

  refreshFit(now = new Date()) {
    const labels = COPY[language(this._hass)], demand = this.demand;
    this.shadowRoot.querySelectorAll(".station-fit").forEach((element, index) => {
      const fit = packageFit(this._stations[index], demand, this.allowLarger);
      element.className = `station-fit ${fit?.state ?? ""}`;
      const access = fit?.state === "fits" && this.requireAccess ? stationAccess(this._stations[index], this._hass, now) : null;
      const blocked = access && !["open", "always"].includes(access.state);
      const fitText = blocked ? labels.fitButAccess : fitLabel(fit, labels);
      element.classList.toggle("fits", fit?.state === "fits" && !blocked);
      const label = access ? `${fitText} · ${access.label}` : fitText;
      if (element.textContent !== label) element.textContent = label;
    });
  }

  _request(form) {
    const data = new FormData(form);
    const mode = data.get("expiry_mode");
    const payload = {
      ...Object.fromEntries(SIZES.map(size => [size, Number(data.get(size))])),
      stations: data.getAll("station"),
      notifier: data.get("notifier"),
    };
    if (data.has("allow_larger")) payload.allow_larger = true;
    if (data.has("require_access")) payload.require_access = true;
    if (mode) payload.expires = mode === "custom" ? data.get("expiry_time") : mode;
    return payload;
  }

  _feedback(message) {
    const feedback = this.shadowRoot.querySelector(".feedback");
    if (feedback) feedback.textContent = message;
  }

  _syncDeadline(form) {
    const custom = form.elements.expiry_mode.value === "custom";
    form.querySelector(".custom-deadline").hidden = !custom;
    form.elements.expiry_time.disabled = !custom;
  }

  _applyTemplate(template, form) {
    for (const size of SIZES) form.elements[size].value = template.sizes[size];
    this._selected = new Set(template.stations);
    for (const input of form.querySelectorAll('input[name="station"]')) input.checked = this._selected.has(input.value);
    const found = form.querySelectorAll('input[name="station"]:checked').length;
    this._templateNeedsStationReview = found < template.stations.length;
    const notifier = form.elements.notifier;
    const missingNotifier = ![...notifier.options].some(option => option.value === template.notifier);
    if (missingNotifier && ![...notifier.options].some(option => option.value === "missing")) {
      notifier.add(new Option("–", "missing"));

    }
    notifier.value = missingNotifier ? "missing" : template.notifier;
    form.elements.allow_larger.checked = template.allow_larger;
    form.elements.require_access.checked = template.require_access;
    const mode = form.elements.expiry_mode;
    const expiry = template.expires || "";
    const custom = ![...mode.options].some(option => option.value === expiry);
    mode.value = custom ? "custom" : expiry;
    if (custom) form.elements.expiry_time.value = expiry;
    this._syncDeadline(form);
    this._chosenTemplate = template.name;
    this._templateCompact = !missingNotifier && !this._templateNeedsStationReview;
    this._editingTemplate = false;
    this._render();
    this.refreshFit();
    this.dispatchEvent(new Event("packstation-demand"));
    this._feedback(missingNotifier || this._templateNeedsStationReview
      ? COPY[language(this._hass)].templateMissing : "");
  }

  _templateClick(button) {
    const form = button.form;
    if (!form) return;
    if (button.hasAttribute("data-template")) {
      this._applyTemplate(this._templates[Number(button.dataset.template)], form);
      return;
    }
    const labels = COPY[language(this._hass)];
    switch (button.dataset.templateAction) {
      case "adjust":
        this._templateCompact = false;
        this._render();
        this.shadowRoot.querySelector('input[name="s"]').focus();
        break;
      case "new":
        this._editingTemplate = !this._editingTemplate;
        this._templateCompact = false;
        this._render();
        if (this._editingTemplate) this.shadowRoot.querySelector('input[name="template_name"]').focus();
        break;
      case "save": {
        const name = form.elements.template_name.value.trim();
        const payload = this._request(form);
        if (!form.reportValidity()) return;
        if (!payload.notifier || payload.notifier === "missing" || this._templateNeedsStationReview) {
          this._feedback(labels.templateMissing);
          return;
        }
        if (!name || !payload.stations.length || !SIZES.some(size => payload[size])) {
          this._feedback(name ? labels.empty : labels.templateName);
          return;
        }
        void this._loadTemplates({ save: { ...payload, name } });
        break;
      }
      case "delete":
        void this._loadTemplates({ delete: this._chosenTemplate });
        break;
    }
  }

  async _loadTemplates(change = {}) {
    if (this._templateBusy) return;
    const labels = COPY[language(this._hass)];
    const epoch = this._templateEpoch;
    this._templateBusy = true;
    try {
      const templates = await this._hass.callWS({ type: "dhl_packstation/alarm_templates", ...change });
      if (epoch !== this._templateEpoch) return;
      this._templates = templates;
      if (change.save) {
        this._chosenTemplate = change.save.name;
        this._templateCompact = true;
        this._templateName = "";
        this._editingTemplate = false;
      }
      if (!templates.some(template => template.name === this._chosenTemplate)) {
        this._chosenTemplate = null;
        this._templateCompact = false;
      }
      this._render();
      this.refreshFit();
      this._feedback("");
    } catch {
      if (epoch === this._templateEpoch) this._feedback(labels.templateError);
    } finally {
      this._templateBusy = false;
    }
  }

  async _submit(event) {
    event.preventDefault();
    const labels = COPY[language(this._hass)];
    const active = ["waiting", "matched"].includes(this._alarm.status);
    const payload = active ? {} : this._request(event.target);
    if (!active && (!payload.stations.length || !SIZES.some(size => payload[size]))) {
      this._feedback(labels.empty);
      return;
    }
    const needsReview = !active && (!payload.notifier || payload.notifier === "missing"
      || this._templateNeedsStationReview
      || (this._templateCompact && this._selected && payload.stations.length < this._selected.size));
    if (needsReview) {
      this._templateNeedsStationReview ||= this._selected && payload.stations.length < this._selected.size;
      this._templateCompact = false;
      this._render();
      this._feedback(labels.templateMissing);
      return;
    }
    const button = event.submitter;
    if (button) button.disabled = true;
    try {
      if (!active) payload.navigation = navigationApps(this._navigation);
      await this._hass.callService("dhl_packstation", active ? "stop_alarm" : "start_alarm", payload);
      this._feedback("");
    } catch {
      this._feedback(labels.error);
    } finally {
      if (button) button.disabled = false;
    }
  }

  _syncPanels() {
    for (const button of this.shadowRoot.querySelectorAll(".tool")) {
      const open = this._activePanel === button.dataset.panel;
      button.setAttribute("aria-expanded", String(open));
      this.shadowRoot.getElementById(button.dataset.panel).hidden = !open;
    }
    if (this._activePanel === "map") void this._openMap();
  }

  async _openMap() {
    const container = this.shadowRoot.querySelector(".map-content");
    if (!container || this._map || container === this._mapTarget) return;
    this._mapTarget = container;
    const feedback = this.shadowRoot.querySelector(".map-feedback");
    const labels = COPY[language(this._hass)];
    const entities = this._mapEntities;
    feedback.hidden = false;
    feedback.textContent = labels.mapLoading;
    try {
      const helpers = await window.loadCardHelpers();
      if (container !== this.shadowRoot.querySelector(".map-content")) return;
      this._map = helpers.createCardElement({ type: "map", entities, auto_fit: true });
      this._map.hass = this._hass;
      container.append(this._map);
      feedback.hidden = true;
    } catch {
      if (this._mapTarget === container) {
        this._mapTarget = null;
        feedback.textContent = labels.mapError;
      }
    }
  }

  _render() {
    const labels = COPY[language(this._hass)];
    const alarm = this._all.map(({ entities }) => entities.source_timestamp?.attributes?.alarm ?? entities.free_total?.attributes?.alarm);
    this._alarm = alarm.find(value => value?.status) ?? {};
    const mapItems = this._showMap ? this._stations.filter(coordinates) : [];
    const notifications = Object.keys(this._hass?.services?.notify || {}).filter((key) => key.startsWith("mobile_app_")).sort();
    const stations = this._stations.map((item) => [item.id, stationName(item), item.customName || item.meta.city || item.meta.postal_code]);
    const locations = JSON.stringify(mapItems.map(item => [
      item.entities.free_total.entityId, stationName(item), item.customName, item.meta.location_name, item.meta.city, item.meta.postal_code, coordinates(item),
    ]));
    const match = this._all.find((item) => item.id === this._alarm.match);
    const matchName = match ? match.customName || stationName(match) : "";
    const signature = JSON.stringify([labels.alarm, this._alarm, matchName, stations, notifications, locations,
      this._showAlarm, this._showMap, this._navigation, this._hasTemplates, this._templates, this._chosenTemplate, this._editingTemplate, this._templateCompact]);
    if (signature === this._signature) return;
    this._signature = signature;
    if ((this._activePanel === "alarm" && !this._showAlarm) || (this._activePanel === "map" && !this._showMap)) this._activePanel = null;
    const previous = this.shadowRoot.querySelector("form");
    const draft = previous?.elements.s ? new FormData(previous) : null;
    if (!draft) this._templateCompact = false;
    const state = ["waiting", "matched"].includes(this._alarm.status) ? this._alarm.status : null;
    const badge = state && (state === "waiting" ? labels.searchRunning : labels.searchMatched);
    const requested = SIZES.filter(size => this._alarm.sizes?.[size]).map(size => `${this._alarm.sizes[size]}× ${size.toUpperCase()}`).join(" · ");
    const focused = this.shadowRoot.activeElement;
    const deadline = this._alarm.expires_at ? new Intl.DateTimeFormat(language(this._hass), {
      timeZone: "Europe/Berlin", dateStyle: "short", timeStyle: "short",
    }).format(new Date(this._alarm.expires_at)) : "";
    this._mapTarget = null;
    this.hidden = !this._showAlarm && !this._showMap;
    this.shadowRoot.innerHTML = this.hidden ? toolsStyles : `${toolsStyles}
      <div class="toolbar" role="group" aria-label="${esc(labels.tools)}">
        ${this._showAlarm ? toolButton("alarm", labels.alarm, "mdi:bell-outline", badge) : ""}
        ${this._showMap ? toolButton("map", labels.map, "mdi:map-outline") : ""}
      </div>
      ${this._showAlarm ? alarmPanel(labels, { state, requested, matchName, compartments: this._alarm.compartments, stations, selected: this._selected, draft, notifications,
          templates: this._hasTemplates ? this._templates : null, chosen: this._chosenTemplate,
          editing: this._editingTemplate, name: this._templateName, deadline, expired: this._alarm.status === "expired", compact: this._templateCompact && Boolean(draft) }) : ""}
      ${this._showMap ? mapPanel(labels, mapItems, this._hass, this._navigation) : ""}`;
    this._mapEntities = mapItems.map(item => ({ entity: item.entities.free_total.entityId, name: item.customName || stationName(item), label_mode: "state" }));
    if (locations === this._locations && this._map) this.shadowRoot.querySelector(".map-content")?.append(this._map);
    else this._map = null;
    this._locations = locations;
    this._syncPanels();
    if (focused) {
      const replacement = [...this.shadowRoot.querySelectorAll("button,input,select")].find(element =>
        element.tagName === focused.tagName && element.name === focused.name
        && (element.name !== "station" || element.value === focused.value)
        && element.dataset.panel === focused.dataset.panel
        && element.dataset.template === focused.dataset.template
        && element.dataset.templateAction === focused.dataset.templateAction);
      replacement?.focus({ preventScroll: true });
    }
  }
}

if (!customElements.get("dhl-packstation-tools")) customElements.define("dhl-packstation-tools", PackstationTools);
