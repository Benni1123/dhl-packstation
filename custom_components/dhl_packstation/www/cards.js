import { language, escapeHTML as esc, relativeTimestamp, selectedStations, stations, status, text, validateConfig } from "./data.js";
import { styles } from "./styles.js";
import { chevron, helpDialog, locker, overviewView, singleView } from "./view.js";
import "./editor.js";
import "./tools.js";
import { COPY, fitLabel, nextCollectionLabel, packageFit, quickStatus, stationAccess, weekdayLabel } from "./station-view.js";

class PackstationCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._expanded = true;
    this._expandedStations = new Set();
    this.shadowRoot.addEventListener("click", (event) => this._click(event));
    this.shadowRoot.addEventListener("toggle", (event) => {
      if (event.target.matches("details.card-disclosure")) this._expanded = event.target.open;
    }, true);
  }

  static getConfigElement() { return document.createElement("dhl-packstation-card-editor"); }
  connectedCallback() {
    if (this.overview && !this._accessTimer) {
      this._accessTimer = setInterval(() => {
        const now = new Date();
        this._tools?.refreshFit(now);
        this._updateComparison(now);
        this._updateSchedules(now);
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
    if (button.dataset.action === "favorites") {
      this._favoritesOnly = !this._favoritesOnly;
      try {
        if (this._favoritesOnly) localStorage.setItem(this._favoritesKey, "1");
        else localStorage.removeItem(this._favoritesKey);
      } catch {
        // The filter remains usable if the browser blocks storage.
      }
      this._updateComparison();
    }
    if (button.dataset.action === "alternatives") {
      this._showAlternatives = !this._showAlternatives;
      this._updateComparison();
    }
    if (button.dataset.action === "station-details") {
      const { entity } = button.dataset;
      const open = !this._expandedStations.has(entity);
      if (open) this._expandedStations.add(entity);
      else this._expandedStations.delete(entity);
      this._showStationDetails(button, open);
    }
    if (button.dataset.action === "info") this.shadowRoot.querySelector("dialog").showModal();
    if (button.dataset.action === "close") this.shadowRoot.querySelector("dialog").close();
    if (button.dataset.action === "more-info" && button.dataset.entity) this.dispatchEvent(new CustomEvent("hass-more-info", {
      detail: { entityId: button.dataset.entity }, bubbles: true, composed: true,
    }));
  }

  _showStationDetails(button, open) {
    button.setAttribute("aria-expanded", String(open));
    this.shadowRoot.getElementById(button.getAttribute("aria-controls")).hidden = !open;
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
      body = this.overview ? overviewView(this._items, this._config, this._hass) : singleView(this._items[0], this._config, this._hass);
    }
    const title = this._config.title || (this.overview ? labels.overview : labels.free);
    const heading = this._config.show_title === false ? "" : `${locker}<span>${esc(title)}</span>`;
    const content = this._config.collapsible === false
      ? `${heading ? `<h2 class="card-heading">${heading}</h2>` : ""}${body}`
      : `<details class="card-disclosure" open><summary${heading ? "" : ` class="icon-only" aria-label="${esc(title)}"`}>${heading}${chevron}</summary>${body}</details>`;
    const html = `<style>${styles}</style><ha-card>${content}${helpDialog(this._hass)}</ha-card>`;
    if (this.overview) this._restoreFavorites();
    if (html === this._html) {
      this._tools?.update(this._hass, this._items, all, this._config);
      this._updateComparison();
      this._updateSchedules();
      return;
    }
    const dialogOpen = this.shadowRoot.querySelector("dialog")?.open;
    const summaryFocused = this.shadowRoot.activeElement?.tagName === "SUMMARY";
    const focused = this.shadowRoot.activeElement?.dataset;
    this._html = html;
    this.shadowRoot.innerHTML = html;
    const details = this.shadowRoot.querySelector(".card-disclosure");
    if (details) details.open = this._expanded;
    if (this.overview && this._hass && this._items.length) {
      // Restore disclosure state only for new DOM, independently of HA data updates.
      for (const button of this.shadowRoot.querySelectorAll(".station-toggle")) {
        if (this._expandedStations.has(button.dataset.entity)) this._showStationDetails(button, true);
      }
      if (!this._tools) {
        this._tools = document.createElement("dhl-packstation-tools");
        this._tools.addEventListener("packstation-demand", () => this._updateComparison());
      }
      this.shadowRoot.querySelector(".overview").prepend(this._tools);
      this._tools.update(this._hass, this._items, all, this._config);
      this._updateComparison();
      this._updateSchedules();
    }
    if (dialogOpen) this.shadowRoot.querySelector("dialog").showModal();
    else if (summaryFocused) details?.querySelector("summary")?.focus({ preventScroll: true });
    else if (focused?.action) {
      const button = [...this.shadowRoot.querySelectorAll("button")].find((item) => item.dataset.action === focused.action && item.dataset.entity === focused.entity);
      const target = focused.action === "alternatives" && button?.hidden
        ? this.shadowRoot.querySelector(".favorite-filter") : button;
      target?.focus({ preventScroll: true });
    }
  }

  _restoreFavorites() {
    const key = `dhl-packstation:favorites-only:${JSON.stringify([
      location.pathname, this._hass?.user?.id ?? "", this._config.title || "",
      [...new Set(this._config.stations)].sort(),
    ])}`;
    if (key === this._favoritesKey) return;
    this._favoritesKey = key;
    this._favoritesOnly = false;
    this._showAlternatives = false;
    try {
      this._favoritesOnly = localStorage.getItem(key) === "1";
    } catch {
      // Storage is optional, so default to showing all stations.
    }
  }

  _updateSchedules(now = new Date()) {
    if (!this.overview || (!this._config?.show_quick_status && !this._config?.show_access_hours && !this._config?.show_collection_times && !this._config?.relative_last_updated)) return;
    const labels = COPY[language(this._hass)];
    const dayLabel = weekdayLabel(this._hass);
    const stations = new Map(this._items.map(station => [station.id, station]));
    for (const button of this.shadowRoot.querySelectorAll(".station-toggle")) {
      const station = stations.get(button.dataset.entity);
      const accessLine = button.querySelector(".overview-access");
      const collectionLine = button.querySelector(".overview-collection");
      const relativeLine = button.querySelector(".overview-relative");
      const quickLine = button.querySelector(".station-quick");
      if (quickLine) {
        const { label, tone } = quickStatus(station, this._hass, now);
        this._setScheduleLine(quickLine, label);
        quickLine.classList.toggle("positive", tone === "positive");
        quickLine.classList.toggle("caution", tone === "caution");
      }
      if (accessLine) {
        const access = stationAccess(station, this._hass, now, true);
        this._setScheduleLine(accessLine, access.state === "unknown" ? "" : access.label);
        accessLine.classList.toggle("positive", ["always", "open"].includes(access.state));
        accessLine.classList.toggle("closed", access.state === "closed");
      }
      if (collectionLine) this._setScheduleLine(collectionLine, nextCollectionLabel(station, now, dayLabel, labels));
      if (relativeLine) {
        const state = status(station);
        const label = state === "stale" ? text(this._hass).staleShort :
          state === "offline" ? text(this._hass).offline : relativeTimestamp(station, this._hass, now);
        this._setScheduleLine(relativeLine, label, relativeLine.querySelector("span") ?? relativeLine);
      }
    }
  }

  _setScheduleLine(node, label, content = node) {
    if (content.textContent !== label) content.textContent = label;
    node.hidden = !label;
  }

  _updateComparison(now = new Date()) {
    const result = this.shadowRoot.querySelector(".compare-result");
    if (!result) return;
    const labels = COPY[language(this._hass)];
    const demand = this._tools?.demand ?? {};
    const filter = this.shadowRoot.querySelector(".favorite-filter");
    const favoritesOnly = Boolean(filter && this._favoritesOnly);
    filter?.setAttribute("aria-pressed", String(favoritesOnly));
    const alternatives = this.shadowRoot.querySelector(".alternatives-button");
    const focus = this.shadowRoot.activeElement;
    const rows = [...this.shadowRoot.querySelectorAll(".station")];
    const byId = new Map(rows.map(row => [row.querySelector(".station-toggle").dataset.entity, row]));
    const sorted = this._items.map(station => {
      const node = byId.get(station.id);
      const label = node.querySelector(".compare-label");
      const assignment = node.querySelector(".trip-assignment");
      const fit = this._tools?.includesStation(station.id) ? packageFit(station, demand, this._tools.allowLarger) : null;
      const access = fit?.state === "fits" ? stationAccess(station, this._hass, now) : null;
      const blocked = access && this._tools.requireAccess && !["always", "open"].includes(access.state);
      label.className = `compare-label ${blocked ? "partial" : fit?.state ?? label.dataset.state}`;
      const separateAccess = this._config.show_access_hours && access && access.state !== "unknown";
      const inlineAccess = access && !separateAccess && (blocked || !this._config.show_access_hours);
      const fitText = blocked ? labels.fitButAccess : fitLabel(fit, labels, true);
      const text = inlineAccess ? `${fitText} · ${access.label}` : fit ? fitText : label.dataset.default;
      const closedInline = inlineAccess && access.state === "closed";
      if (label.textContent !== text || Boolean(label.firstElementChild) !== Boolean(closedInline)) {
        if (closedInline) {
          const accessText = document.createElement("span");
          accessText.className = "closed-access";
          accessText.textContent = access.label;
          label.replaceChildren(`${fitText} · `, accessText);
        } else {
          label.textContent = text;
        }
      }
      if (inlineAccess && access.state !== "unknown") label.title = labels.scheduleBasis;
      else label.removeAttribute("title");
      const substitutions = fit?.substitutions ?? [];
      assignment.hidden = !substitutions.length;
      assignment.textContent = substitutions.map(({ count, size, candidate }) =>
        labels.allocated(count, size.toUpperCase(), candidate.toUpperCase())).join(" · ");
      const rank = { always: 0, open: 0, unknown: 1, closed: 2 }[access?.state] ?? 3;
      return { node, rank, favorite: node.hasAttribute("data-favorite"), compared: Boolean(fit), fits: Boolean(access && !blocked) };
    }).sort((a, b) =>
      Number(b.compared) - Number(a.compared) || Number(b.fits) - Number(a.fits) || a.rank - b.rank);
    const canShowAlternatives = favoritesOnly
      && !sorted.some(item => item.favorite && item.fits)
      && sorted.some(item => !item.favorite && item.fits);
    if (!canShowAlternatives) this._showAlternatives = false;
    alternatives.hidden = !canShowAlternatives;
    alternatives.setAttribute("aria-expanded", String(Boolean(this._showAlternatives)));
    const caption = this._showAlternatives ? labels.hideAlternatives : labels.showAlternatives;
    if (alternatives.textContent !== caption) alternatives.textContent = caption;
    let matches = 0;
    let considered = 0;
    for (const { node, favorite, compared, fits } of sorted) {
      // Keep unsuccessful searches visible even when the station is not a favorite.
      const showSearchResult = compared && !fits;
      node.hidden = favoritesOnly && !favorite && !showSearchResult && !(this._showAlternatives && fits);
      if (!node.hidden && compared) considered++;
      if (!node.hidden && fits) matches++;
    }
    if (sorted.some(({ node }, index) => node !== rows[index])) {
      let next = rows[0];
      for (const { node } of sorted) {
        if (node === next) next = next.nextElementSibling;
        else result.parentElement.insertBefore(node, next);
      }
    }
    if ((focus === alternatives && alternatives.hidden) || focus?.closest(".station")?.hidden) {
      (alternatives.hidden ? filter : alternatives)?.focus({ preventScroll: true });
    } else if (this.shadowRoot.activeElement !== focus) focus?.focus({ preventScroll: true });
    result.hidden = !considered;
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
