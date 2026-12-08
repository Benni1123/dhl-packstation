import { readFileSync } from "node:fs";
import { deepEqual, equal } from "node:assert/strict";
import { test } from "node:test";
import { fitCompartments, nextCollection, scheduledAccess } from "../../custom_components/dhl_packstation/www/trip.js";

const examples = JSON.parse(readFileSync(new URL("../fixtures/trip.json", import.meta.url)));

for (const [index, example] of examples.allocation.entries()) {
  test(`package allocation example ${index + 1}`, () => {
    const expected = example.fits ? { state: "fits", substitutions: example.substitutions }
      : example.unknown ? { state: "noData" } : { state: "shortage", shortages: example.shortages };
    deepEqual(fitCompartments(example.demand, example.counts, example.larger), expected);
  });
}

for (const [index, example] of examples.access.entries()) {
  test(`station access example ${index + 1}`, () => {
    const actual = scheduledAccess(example.hours, new Date(example.at));
    equal(actual.state, example.state);
    equal(actual.offset, example.offset);
    equal(actual.time, example.time);
  });
}

test("next regular mailbox collection uses local time, skips past times and wraps the week", () => {
  const values = { mon: ["09:30", "08:00", "bad"], fri: ["17:00"], sat: ["12:30"] };
  deepEqual(nextCollection(values, new Date("2026-11-13T15:00:00Z")),
    { offset: 0, weekday: 4, time: "17:00" });
  deepEqual(nextCollection(values, new Date("2026-11-13T16:00:00Z")),
    { offset: 1, weekday: 5, time: "12:30" });
  deepEqual(nextCollection(values, new Date("2026-11-14T16:00:00Z")),
    { offset: 2, weekday: 0, time: "08:00" });
  deepEqual(nextCollection({ mon: ["24:00"] }, new Date("2026-11-16T22:30:00Z")),
    { offset: 1, weekday: 1, time: "00:00" });
  equal(nextCollection({ mon: ["99:00"] }), null);
});
