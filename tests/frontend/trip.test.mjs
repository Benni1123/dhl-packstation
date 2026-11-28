import { readFileSync } from "node:fs";
import { deepEqual, equal } from "node:assert/strict";
import { test } from "node:test";
import { fitCompartments, scheduledAccess } from "../../custom_components/dhl_packstation/www/trip.js";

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
