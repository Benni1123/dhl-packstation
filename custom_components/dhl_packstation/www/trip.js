import { SIZES } from "./data.js";

export const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DAY_MINUTES = 1440;
const STATION_CLOCK = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/Berlin", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const CLOCK_TIME = /^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/;
const minutes = (time) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3));
const clock = (minute) => [Math.floor(minute / 60), minute % 60].map(value => String(value).padStart(2, "0")).join(":");

export function weeklyWindows(hours) {
  return WEEKDAYS.map(day => {
    const windows = hours?.weekdays?.[day];
    if (!Array.isArray(windows)) return [];
    return windows.filter(window => Array.isArray(window) && window.length === 2
      && typeof window[0] === "string" && CLOCK_TIME.test(window[0])
      && typeof window[1] === "string" && (window[1] === "24:00" || CLOCK_TIME.test(window[1]))
      && window[0] !== window[1]);
  });
}

function stationClock(now) {
  const parts = Object.fromEntries(STATION_CLOCK.formatToParts(now).map(({ type, value }) => [type, value]));
  return {
    day: WEEKDAYS.indexOf(parts.weekday.toLowerCase()),
    minute: Number(parts.hour) * 60 + Number(parts.minute),
  };
}

export function validCollectionTime(time) {
  return typeof time === "string" && (time === "24:00" || CLOCK_TIME.test(time));
}

export function nextCollection(times, now = new Date()) {
  const { day, minute } = stationClock(now);
  for (let offset = 0; offset <= 7; offset++) {
    const weekday = (day + offset) % 7;
    const values = times?.[WEEKDAYS[weekday]];
    if (!Array.isArray(values)) continue;
    const time = values.filter(validCollectionTime).sort().find(value => offset > 0 || minutes(value) > minute);
    if (time) return { offset, weekday, time };
  }
  return null;
}

export function scheduledAccess(hours, now = new Date()) {
  if (hours?.kind !== "access") return { state: "unknown" };
  const { day, minute } = stationClock(now);
  const schedule = weeklyWindows(hours);
  const intervals = [];
  for (let offset = -1; offset <= 7; offset++) {
    for (const [start, end] of schedule[(day + offset + 7) % 7]) {
      const first = minutes(start), last = minutes(end);
      intervals.push([offset * DAY_MINUTES + first, offset * DAY_MINUTES + last + (last < first ? DAY_MINUTES : 0)]);
    }
  }
  intervals.sort(([left], [right]) => left - right);
  const merged = [];
  for (const [start, end] of intervals) {
    const last = merged.at(-1);
    if (last && start <= last[1]) last[1] = Math.max(last[1], end);
    else merged.push([start, end]);
  }
  const boundary = (state, time) => ({
    state, offset: Math.floor(time / DAY_MINUTES), weekday: (day + Math.floor(time / DAY_MINUTES)) % 7, time: clock(time % DAY_MINUTES),
  });
  for (const [start, end] of merged) {
    if (start <= minute && minute < end) {
      return end - minute >= 7 * DAY_MINUTES ? { state: "always" } : boundary("open", end);
    }
    if (start > minute) {
      if (!schedule[day].length) return { state: "unknown" };
      for (let offset = 1; offset < Math.floor(start / DAY_MINUTES); offset++) {
        if (!schedule[(day + offset) % 7].length) return { state: "closed" };
      }
      return boundary("closed", start);
    }
  }
  return { state: "unknown" };
}

function allocate(demand, counts, allowLarger) {
  const remaining = { ...counts };
  const missing = [], substitutions = [];
  for (let index = SIZES.length - 1; index >= 0; index--) {
    const size = SIZES[index];
    let need = demand[size] || 0;
    for (const candidate of allowLarger ? SIZES.slice(index) : [size]) {
      const count = Math.min(need, remaining[candidate]);
      if (!count) continue;
      need -= count;
      remaining[candidate] -= count;
      if (size !== candidate) substitutions.push({ count, size, candidate });
    }
    if (need) missing.push({ count: need, size });
  }
  return { missing, substitutions };
}

export function fitCompartments(demand, counts, allowLarger = false) {
  const request = Object.fromEntries(SIZES.map(size => [size, Number.isInteger(demand[size]) && demand[size] > 0 ? demand[size] : 0]));
  const total = Object.values(request).reduce((sum, count) => sum + count);
  if (!total) return null;
  const known = Object.fromEntries(SIZES.map(size => [size, counts[size] ?? 0]));
  const fit = allocate(request, known, allowLarger);
  if (!fit.missing.length) return fit.substitutions.length ? { state: "fits", substitutions: fit.substitutions } : { state: "fits" };
  const optimistic = Object.fromEntries(SIZES.map(size => [size, counts[size] ?? total]));
  const { missing } = allocate(request, optimistic, allowLarger);
  if (!missing.length) return { state: "noData" };
  return { state: "shortage", shortages: missing.reverse().map(({ count, size }) => `${count}× ${size.toUpperCase()}`) };
}
