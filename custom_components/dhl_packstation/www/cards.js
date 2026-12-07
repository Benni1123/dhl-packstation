import { language, escapeHTML as esc, selectedStations, stations, text, validateConfig } from "./data.js";
import { styles } from "./styles.js";
import { chevron, helpDialog, locker, overviewView, singleView } from "./view.js";
import "./editor.js";
import "./tools.js";
import { COPY, fitLabel, packageFit, stationAccess } from "./station-view.js";

class PackstationCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._expanded = true;
    this._expandedStations = new Set();
    this.shadowRoot.addEventListener("click", (event) => this._click(event));
    this.shadowRoot.addEventListener("toggle", (event) => {
      if (event.target.tagName === "DETAILS") this._expanded = event.target.open;
    }, true);
  }

  static getConfigElement() { return document.createElement("dhl-packstation-card-editor"); }
  connectedCallback() {
    if (this.overview && !this._accessTimer) {
      this._accessTimer = setInterval(() => {
        const now = new Date();
        this._tools?.refreshFit(now);
        this._updateComparison(now);
      }, 30_000);
    }
  }
  disconnectedCallback() {
    clearInterval(this._accessTimer);
    this._accessTimer = null;
  }
  static getStubConfig(hass) {
    const station = stations(hass)[0];
    return station ? { station: station.id } : {};
  }
  get overview() { return false; }
  getCardSize() { return this.overview ? 3 + (this._items?.length || 1) * 2 : 6; }
  getGridOptions() { return { columns: 12, rows: "auto", min_columns: 6 }; }

  setConfig(config) { this._config = validateConfig(config, this.overview); this._render(); }
  set hass(hass) { this._hass = hass; this._render(); }

  _click(event) {
    const button = event.target.closest?.("button[data-action]");
    if (!button) return;
    if (button.dataset.action === "station-details") {
      const { entity } = button.dataset;
      const open = !this._expandedStations.has(entity);
      if (open) this._expandedStations.add(entity);
      else this._expandedStations.delete(entity);
      button.setAttribute("aria-expanded", String(open));
      this.shadowRoot.getElementById(button.getAttribute("aria-controls")).hidden = !open;
    }
    if (button.dataset.action === "info") this.shadowRoot.querySelector("dialog").showModal();
    if (button.dataset.action === "close") this.shadowRoot.querySelector("dialog").close();
    if (button.dataset.action === "more-info" && button.dataset.entity) this.dispatchEvent(new CustomEvent("hass-more-info", {
      detail: { entityId: button.dataset.entity }, bubbles: true, composed: true,
    }));
  }

  _render() {
    if (!this._config) return;
    const labels = text(this._hass), all = stations(this._hass, this.overview ? this._config.station_names : undefined);
    this._items = this.overview
      ? (this._config.stations?.length ? selectedStations(all, this._config.stations) : all)
      : all.filter((item) => item.id === (this._config.station || all[0]?.id));
    let body;
    if (!this._items.length) {
      const message = !this._hass ? labels.loading : all.length ? labels.missing : labels.empty;
      body = `<p class="empty-message" role="status">${esc(message)}</p>`;
    } else {
      body = this.overview ? overviewView(this._items, this._config, this._hass, this._expandedStations) : singleView(this._items[0], this._config, this._hass);
    }
    const title = this._config.title || (this.overview ? labels.overview : labels.free);
    const html = `<style>${styles}</style><ha-card><details open><summary>${locker}<span>${esc(title)}</span>${chevron}</summary>${body}</details>${helpDialog(this._hass)}</ha-card>`;
    if (html === this._html) {
      this._tools?.update(this._hass, this._items, all, this._config);
      this._updateComparison();
      return;
    }
    const dialogOpen = this.shadowRoot.querySelector("dialog")?.open;
    const summaryFocused = this.shadowRoot.activeElement?.tagName === "SUMMARY";
    const focused = this.shadowRoot.activeElement?.dataset;
    this._html = html;
    this.shadowRoot.innerHTML = html;
    const details = this.shadowRoot.querySelector("details");
    details.open = this._expanded;
    if (this.overview && this._hass && this._items.length) {
      if (!this._tools) {
        this._tools = document.createElement("dhl-packstation-tools");
        this._tools.addEventListener("packstation-demand", () => this._updateComparison());
      }
      this.shadowRoot.querySelector(".overview").prepend(this._tools);
      this._tools.update(this._hass, this._items, all, this._config);
      this._updateComparison();
    }
    if (dialogOpen) this.shadowRoot.querySelector("dialog").showModal();
    else if (summaryFocused) this.shadowRoot.querySelector("summary").focus({ preventScroll: true });
    else if (focused?.action) {
      const button = [...this.shadowRoot.querySelectorAll("button")].find((item) => item.dataset.action === focused.action && item.dataset.entity === focused.entity);
      button?.focus({ preventScroll: true });
    }
  }

  _updateComparison(now = new Date()) {
    const result = this.shadowRoot.querySelector(".compare-result");
    if (!result) return;
    const labels = COPY[language(this._hass)];
    const demand = this._tools?.demand ?? {};
    let matches = 0;
    const rows = [...this.shadowRoot.querySelectorAll(".station")];
    const byId = new Map(rows.map(row => [row.querySelector(".station-toggle").dataset.entity, row]));
    let considered = 0;
    const sorted = this._items.map(station => {
      const node = byId.get(station.id);
      const label = node.querySelector(".compare-label");
      const assignment = node.querySelector(".trip-assignment");
      const fit = this._tools?.includesStation(station.id) ? packageFit(station, demand, this._tools.allowLarger) : null;
      const access = fit?.state === "fits" ? stationAccess(station, this._hass, now) : null;
      if (fit) considered++;
      const blocked = access && this._tools.requireAccess && !["always", "open"].includes(access.state);
      if (access && !blocked) matches++;
      label.className = `compare-label ${blocked ? "partial" : fit?.state ?? label.dataset.state}`;
      const text = access ? `${blocked ? labels.fitButAccess : fitLabel(fit, labels)} · ${access.label}` : (fit ? fitLabel(fit, labels) : label.dataset.default);
      if (label.textContent !== text) label.textContent = text;
      if (access) label.title = labels.scheduleBasis;
      else label.removeAttribute("title");
      const substitutions = fit?.substitutions ?? [];
      assignment.hidden = !substitutions.length;
      assignment.textContent = substitutions.map(({ count, size, candidate }) =>
        labels.allocated(count, size.toUpperCase(), candidate.toUpperCase())).join(" · ");
      const rank = { always: 0, open: 0, unknown: 1, closed: 2 }[access?.state] ?? 3;
      return { node, rank };
    }).sort((a, b) => a.rank - b.rank);
    if (sorted.some(({ node }, index) => node !== rows[index])) {
      const focus = this.shadowRoot.activeElement;
      let next = rows[0];
      for (const { node } of sorted) {
        if (node === next) next = next.nextElementSibling;
        else result.parentElement.insertBefore(node, next);
      }
      if (this.shadowRoot.activeElement !== focus) focus?.focus({ preventScroll: true });
    }
    result.hidden = !considered;
    this.shadowRoot.querySelector(".access-plan-note").hidden = !considered;
    const label = labels.matches(matches, considered);
    if (result.textContent !== label) result.textContent = label;
  }
}

class PackstationOverviewCard extends PackstationCard {
  get overview() { return true; }
  static getStubConfig() { return {}; }
}

if (!customElements.get("dhl-packstation-card")) customElements.define("dhl-packstation-card", PackstationCard);
if (!customElements.get("dhl-packstation-overview-card")) customElements.define("dhl-packstation-overview-card", PackstationOverviewCard);
window.customCards = window.customCards || [];
for (const card of [
  { type: "dhl-packstation-card", name: "DHL Packstation · Freie Fächer", description: "Eine Packstation mit S/M/L/XL im DHL-Stil.", preview: true },
  { type: "dhl-packstation-overview-card", name: "DHL Packstation · Mehrere Stationen", description: "Freie Fächer mehrerer Packstationen vergleichen.", preview: true },
]) {
  if (!window.customCards.some((item) => item.type === card.type)) window.customCards.push({ ...card, documentationURL: "https://github.com/TimMixedIt/dhl-packstation#dashboard-cards" });
}
