import { escapeHTML as esc, language, navigationApps, stationName, status, SIZES, availableCount } from "./data.js";

import { WEEKDAYS, collectionTimes, fitCompartments, nextCollection, scheduledAccess, weeklyWindows } from "./trip.js";

export const COPY = {
  de: {
    total: "Frei gesamt", week: "Wochentrend", weekInfo: "Eigene Messungen: typischer Tageswert aus bis zu 8 Wochen. Mindestens zwei beobachtete Tage je Wochentag.",
    forecast: "DHL-Auslastung nach Wochentag", forecastInfo: "1 niedrig · 2 mittel · 3 hoch",
    forecastLevels: ["Keine Angabe", "Niedrige Auslastung", "Mittlere Auslastung", "Hohe Auslastung"],
    operation: "Bedienung", controls: { display: "Mit Display", app: "Ohne Display · per App", app_and_display: "Mit Display und App" },
    accessHours: "Zugangszeiten", openingHours: "Öffnungszeiten", unknownHours: "Keine Angabe", aroundClock: "Rund um die Uhr", nextDay: "Folgetag",
    collectionTimes: "Briefkastenleerung",
    shortAge: age => `DHL-Daten ${age} Min. alt`, noFresh: "Keine aktuellen DHL-Daten",
    shortAlways: "Rund um die Uhr zugänglich", shortUntil: time => `Regulär bis ${time} offen`,
    shortFrom: time => `Regulär wieder offen ab ${time}`, shortClosed: "Laut Plan geschlossen",
    collectionNext: time => `Nächste reguläre Leerung ${time}`,
    showAlternatives: "Passende Alternativen anzeigen", hideAlternatives: "Passende Alternativen ausblenden",
    nextCollection: time => `Briefkastenleerung: ${time}`, today: "heute", tomorrow: "morgen", nextWeek: "in einer Woche",
    accessibleUntil: time => `Jetzt zugänglich · bis ${time}`, collectionBasis: "Leerung laut DHL-Wochenplan",
    allowLarger: "Größere Fächer erlauben", requireAccess: "Nur während der Zugangszeit melden",
    scheduledAlways: "Zugang rund um die Uhr", scheduledUnknown: "Zugang unbekannt",
    scheduledClosed: "Derzeit kein Zugang",
    fitButAccess: "Fächer passen",
    scheduledUntil: time => `Zugang bis ${time}`, scheduledFrom: time => `Zugang ab ${time}`,
    allocated: (count, size, candidate) => `${count}× ${size} im Fach ${candidate}`,
    compartmentMatch: sizes => `Passende Fächer · ${sizes}`, scheduleBasis: "Zugang laut DHL-Wochenplan",
    missing: "Noch zu wenig Daten", few: "Wenige frei", many: "Viele frei", none: "Keine frei",
    alarm: "Paketalarm", map: "Standortkarte", select: "Stationen", notify: "Benachrichtigung",
    tools: "Kartenfunktionen", mapLoading: "Karte wird geladen …", mapError: "Karte konnte nicht geladen werden.",
    searchRunning: "Suche läuft", searchMatched: "Treffer",
    expired: "Suchzeit abgelaufen", expires: "Suche endet", noDeadline: "Ohne Ablaufzeit",
    oneHour: "In 1 Stunde", fourHours: "In 4 Stunden", endToday: "Heute am Tagesende",
    customTime: "Heute zu einer Uhrzeit", timeInGermany: "Uhrzeit in Deutschland",
    templateSelect: "Vorlagen", newTemplate: "Neue Vorlage", templateName: "Vorlagenname",
    saveTemplate: "Vorlage speichern", deleteTemplate: "Vorlage löschen", adjustTemplate: "Suche anpassen",
    templateMissing: "Prüfe die gespeicherten Stationen und das Benachrichtigungsziel.",
    templateError: "Vorlagen konnten nicht geladen oder gespeichert werden.",
    inbox: "HA-Glocke (ohne Push)", notifyHint: "Wähle ein Gerät für eine Push-Nachricht.", apple: "Apple Karten",
    fits: "Passt", noData: "Daten fehlen", shortage: "Fehlt", stationCol: "Station", comparison: "Freie Fächer im Vergleich",
    overviewShortage: shortages => `${shortages.join(", ")} ${shortages.length === 1 && shortages[0].startsWith("1× ") ? "fehlt" : "fehlen"}`,
    matches: (count, total) => `${count} von ${total} Stationen passen`, start: "Suche starten", stop: "Suche stoppen", reset: "Neue Suche",
    waiting: "Warte auf passende Fächer", matched: "Passende Fächer gemeldet",
    error: "Aktion fehlgeschlagen. Prüfe Paketzahlen, Stationsauswahl und Benachrichtigung.",
    empty: "Wähle mindestens eine Station und gib eine Paketanzahl ein.",
    sizes: "Pakete pro Fachgröße", coordinates: "Noch keine Standortkoordinaten verfügbar.",
  },
  en: {
    total: "Total free", week: "Weekday trend", weekInfo: "Local observations: typical daily value over up to 8 weeks. At least two observed days per weekday.",
    forecast: "DHL utilization by weekday", forecastInfo: "1 low · 2 medium · 3 high",
    forecastLevels: ["No estimate", "Low utilization", "Medium utilization", "High utilization"],
    operation: "Operation", controls: { display: "With display", app: "App only · no display", app_and_display: "With display and app" },
    accessHours: "Access hours", openingHours: "Opening hours", unknownHours: "Not reported", aroundClock: "Open 24/7", nextDay: "next day",
    collectionTimes: "Mailbox collection",
    shortAge: age => `DHL data ${age} min old`, noFresh: "No current DHL data",
    shortAlways: "Accessible 24/7", shortUntil: time => `Scheduled open until ${time}`,
    shortFrom: time => `Scheduled to reopen ${time}`, shortClosed: "Closed according to schedule",
    collectionNext: time => `Next scheduled collection ${time}`,
    showAlternatives: "Show matching alternatives", hideAlternatives: "Hide matching alternatives",
    nextCollection: time => `Mailbox collection: ${time}`, today: "today", tomorrow: "tomorrow", nextWeek: "in one week",
    accessibleUntil: time => `Accessible now · until ${time}`, collectionBasis: "Collection based on DHL’s weekly schedule",
    allowLarger: "Allow larger compartments", requireAccess: "Notify only during access hours",
    scheduledAlways: "Access 24/7", scheduledUnknown: "Access unknown",
    scheduledClosed: "Currently closed",
    fitButAccess: "Compartments fit",
    scheduledUntil: time => `Access until ${time}`, scheduledFrom: time => `Access from ${time}`,
    allocated: (count, size, candidate) => `${count}× ${size} in a size ${candidate} compartment`,
    compartmentMatch: sizes => `Matching compartments · ${sizes}`, scheduleBasis: "Access based on DHL’s weekly schedule",
    missing: "Not enough data yet", few: "Few free", many: "Many free", none: "None free",
    alarm: "Package alarm", map: "Station map", select: "Stations", notify: "Notification",
    tools: "Card actions", mapLoading: "Loading map …", mapError: "The map could not be loaded.",
    searchRunning: "Searching", searchMatched: "Match found",
    expired: "Search expired", expires: "Search ends", noDeadline: "No deadline",
    oneHour: "In 1 hour", fourHours: "In 4 hours", endToday: "At the end of today",
    customTime: "At a time today", timeInGermany: "Time in Germany",
    templateSelect: "Templates", newTemplate: "New template", templateName: "Template name",
    saveTemplate: "Save template", deleteTemplate: "Delete template", adjustTemplate: "Adjust search",
    templateMissing: "Check the saved stations and notification target.",
    templateError: "Could not load or save templates.",
    inbox: "HA inbox (no push)", notifyHint: "Choose a device to receive a push notification.", apple: "Apple Maps",
    fits: "Fits", noData: "Data missing", shortage: "Missing", stationCol: "Station", comparison: "Compare free compartments",
    overviewShortage: shortages => `${shortages.join(", ")} missing`,
    matches: (count, total) => `${count} of ${total} stations fit`, start: "Start search", stop: "Stop search", reset: "New search",
    waiting: "Waiting for matching compartments", matched: "Matching compartments reported",
    error: "Action failed. Check package counts, selected stations and notification.",
    empty: "Select at least one station and enter a package count.",
    sizes: "Packages by compartment size", coordinates: "No station coordinates available yet.",
  },
};

function groupWeek(values, dayLabel) {
  const groups = [];
  values.forEach((label, index) => {
    if (!label) return;
    const last = groups.at(-1);
    if (last?.label === label && last.end === index - 1) last.end = index;
    else groups.push({ start: index, end: index, label });
  });
  return groups.map(({ start, end, label }) => [
    start === end ? dayLabel(start) : `${dayLabel(start)}–${dayLabel(end)}`, label,
  ]);
}

function weeklyRows(values, dayLabel) {
  const rows = groupWeek(values, dayLabel);
  return rows.length ? `<ul class="access-hours">${rows.map(([days, label]) =>
    `<li><span>${esc(days)}</span><span>${esc(label)}</span></li>`).join("")}</ul>` : "";
}

function accessSchedule(hours, labels) {
  const schedule = weeklyWindows(hours);
  const always = schedule.every(windows => windows.length === 1 && windows[0][0] === "00:00" && windows[0][1] === "24:00");
  const times = schedule.map(windows => windows.map(([start, end]) =>
    `${start}–${end}${end < start ? ` (${labels.nextDay})` : ""}`).join(", "));
  return { always, times, title: hours?.kind === "opening" ? labels.openingHours : labels.accessHours };
}

export function weekdayLabel(hass) {
  const days = new Intl.DateTimeFormat(language(hass), { weekday: "short", timeZone: "UTC" });
  return index => days.format(new Date(Date.UTC(2026, 0, 5 + index)));
}

export function nextCollectionLabel(station, now, dayLabel, labels) {
  const next = nextCollection(station.entities.source_timestamp?.attributes?.collection_times, now);
  if (!next) return "";
  const day = ({ 0: labels.today, 1: labels.tomorrow, 7: labels.nextWeek })[next.offset] ?? dayLabel(next.weekday);
  return labels.nextCollection(`${day}, ${next.time}`);
}

function stationProfile(attributes, dayLabel, labels) {
  const controls = attributes?.station_controls;
  const access = accessSchedule(attributes?.station_hours, labels);
  const times = access.always ? esc(labels.aroundClock) : access.times.some(Boolean)
    ? weeklyRows(access.times.map(time => time || labels.unknownHours), dayLabel) : esc(labels.unknownHours);
  const collection = weeklyRows(WEEKDAYS.map((_, day) =>
    collectionTimes(attributes?.collection_times, day).join(", ")), dayLabel);
  return `<dl class="station-profile"><div><dt>${esc(labels.operation)}</dt><dd>${esc(Object.hasOwn(labels.controls, controls) ? labels.controls[controls] : labels.unknownHours)}</dd></div>
    <div><dt>${esc(access.title)}</dt><dd>${times}</dd></div>
    ${collection ? `<div class="collection-times"><dt>${esc(labels.collectionTimes)}</dt><dd>${collection}</dd></div>` : ""}</dl>`;
}

export function stationSummary(station, hass, showLocalTrend, navigation) {
  const sensor = station.entities.free_total;
  const labels = COPY[language(hass)];
  const week = sensor?.attributes?.week;
  const source = station.entities.source_timestamp?.attributes;
  const forecast = source?.dhl_weekday_utilization;
  const total = status(station) === "fresh" && /^\d+$/.test(sensor?.state) ? sensor.state : "–";
  const dayLabel = weekdayLabel(hass);
  const levels = WEEKDAYS.map(day => forecast?.[day]);
  let weekly = "";
  if (levels.some(level => [1, 2, 3].includes(level))) {
    const cells = levels.map((level, index) => {
      const valid = [1, 2, 3].includes(level);
      const name = dayLabel(index);
      return `<li class="${valid ? `level-${level}` : "missing"}" aria-label="${esc(`${name}, ${labels.forecastLevels[valid ? level : 0]}`)}"><span>${esc(name)}</span><span class="trend-value">${valid ? level : "–"}</span></li>`;
    }).join("");
    weekly = `<section class="week forecast"><h2>${esc(labels.forecast)}</h2><ul>${cells}</ul><p>${esc(labels.forecastInfo)}</p></section>`;
  } else if (showLocalTrend && Array.isArray(week) && week.length === WEEKDAYS.length) {
    const cells = week.map((day, index) => {
      const value = typeof day?.typical === "number" && Number.isFinite(day.typical) ? day.typical : null;
      const category = value === null ? "missing" : value >= 6 ? "many" : value > 0 ? "few" : "none";
      const number = value === null ? "–" : new Intl.NumberFormat(language(hass)).format(value);
      const name = dayLabel(index);
      return `<li class="${category}" aria-label="${esc(`${name}, ${labels[category]}, ${number}`)}"><span>${esc(name)}</span><span class="trend-value">${esc(number)}</span></li>`;
    }).join("");
    weekly = `<section class="week"><h2>${esc(labels.week)}</h2><ul>${cells}</ul><p>${esc(labels.weekInfo)}</p></section>`;
  }
  return `${sensor ? `<div class="station-summary"><span>${esc(labels.total)} <strong>${esc(total)}</strong></span>${directions(station, hass, navigation)}</div>` : ""}${stationProfile(source, dayLabel, labels)}${weekly}`;
}

export function coordinates(station) {
  const { latitude: lat, longitude: lon } = station.entities.free_total?.attributes ?? {};
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return `${lat},${lon}`;
}

export function directions(station, hass, navigation) {
  const apps = navigationApps(navigation);
  if (!apps.length) return "";
  const point = coordinates(station);
  if (!point) return "";
  const name = stationName(station);
  const destination = encodeURIComponent(point);
  const [lat, lon] = point.split(",").map(encodeURIComponent);
  const links = [
    ["apple", COPY[language(hass)].apple, `https://maps.apple.com/directions?destination=${destination}`],
    ["google", "Google Maps", `https://www.google.com/maps/dir/?api=1&destination=${destination}`],
    ["osm", "OpenStreetMap", `https://www.openstreetmap.org/directions?to=${destination}#map=18/${lat}/${lon}`],
  ];
  return `<span class="directions">${links.filter(([app]) => apps.includes(app)).map(([, label, url]) => `<a href="${esc(url)}" aria-label="${esc(`${label} · ${name}`)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`).join("")}</span>`;
}

export function packageFit(station, demand, allowLarger = false) {
  const counts = Object.fromEntries(SIZES.map(size => [size, availableCount(station, size)]));
  return fitCompartments(demand, counts, allowLarger);
}

export function fitLabel(fit, copy, overview = false) {
  if (!fit) return "";
  if (!fit.shortages) return copy[fit.state];
  return overview ? copy.overviewShortage(fit.shortages) : `${copy.shortage} ${fit.shortages.join(", ")}`;
}

export function stationAccess(station, hass, now, overview = false) {
  const lang = language(hass), copy = COPY[lang];
  const access = scheduledAccess(station.entities.source_timestamp?.attributes?.station_hours, now);
  if (access.state === "always") return { ...access, label: copy.scheduledAlways };
  if (access.state === "unknown") return { ...access, label: copy.scheduledUnknown };
  if (!access.time) return { ...access, label: copy.scheduledClosed };
  const time = access.offset ? `${weekdayLabel(hass)(access.weekday)} ${access.time}` : access.time;
  const until = overview ? copy.accessibleUntil : copy.scheduledUntil;
  return { ...access, label: access.state === "open" ? until(time) : copy.scheduledFrom(time) };
}

export function quickStatus(station, hass, now) {
  const copy = COPY[language(hass)];
  const quality = status(station);
  const updated = Date.parse(station.entities.source_timestamp?.state);
  const age = Math.max(0, Math.floor((now.getTime() - updated) / 60_000));
  if (quality !== "fresh" && quality !== "partial") return { label: copy.noFresh, tone: "caution" };
  if (age >= 30) return { label: copy.shortAge(age) };

  const attrs = station.entities.source_timestamp?.attributes;
  const collection = nextCollection(attrs?.collection_times, now);
  const access = scheduledAccess(attrs?.station_hours, now);
  const dayLabel = weekdayLabel(hass);
  const describeTime = ({ offset, weekday, time }) =>
    `${offset === 0 ? copy.today : offset === 1 ? copy.tomorrow : dayLabel(weekday)} ${time}`;
  if (access.state === "closed") return {
    label: access.time ? copy.shortFrom(describeTime(access)) : copy.shortClosed,
    tone: "caution",
  };
  if (collection) return { label: copy.collectionNext(describeTime(collection)), tone: "positive" };
  if (access.state === "always") return { label: copy.shortAlways, tone: "positive" };
  if (access.state === "open") return { label: copy.shortUntil(describeTime(access)), tone: "positive" };
  return { label: Number.isFinite(age) ? copy.shortAge(age) : copy.noFresh };
}
