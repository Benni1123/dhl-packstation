import { readFileSync } from "node:fs";
import { deepEqual, equal } from "node:assert/strict";
import { test } from "node:test";
import { fitCompartments, nextCollection, scheduledAccess } from "../../custom_components/dhl_packstation/www/trip.js";

test("next collection follows Berlin time, skips invalid times, and wraps the week", () => {
  const schedule = { mon: ["17:00", "08:00", "invalid"], sat: ["08:00"] };
  deepEqual(nextCollection(schedule, new Date("2026-11-16T07:00:00Z")), { offset: 0, weekday: 0, time: "17:00" });
  deepEqual(nextCollection(schedule, new Date("2026-11-21T07:00:00Z")), { offset: 2, weekday: 0, time: "08:00" });
  deepEqual(nextCollection({ mon: ["24:00"] }, new Date("2026-11-16T08:00:00Z")), { offset: 1, weekday: 1, time: "00:00" });
  equal(nextCollection({ mon: ["wrong"] }), null);
});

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
