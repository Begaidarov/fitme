// Run: npm test (node --test, Node strips the TypeScript types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import { detectBodyType } from "./body-type.ts";

const f = (chest, waist, hips) => detectBodyType("female", { chest, waist, hips });
const m = (chest, waist, hips = null) => detectBodyType("male", { chest, waist, hips });

test("female types", () => {
  assert.equal(f(90, 64, 92), "hourglass");
  assert.equal(f(88, 72, 90), "rectangle");
  assert.equal(f(86, 70, 102), "pear");
  assert.equal(f(94, 83, 100), "pear"); // the 1688 coat case
  assert.equal(f(100, 76, 90), "inverted_triangle");
  assert.equal(f(104, 98, 102), "apple");
});

test("male types", () => {
  assert.equal(m(110, 84), "inverted_triangle");
  assert.equal(m(102, 88), "trapezoid");
  assert.equal(m(96, 90, 96), "rectangle");
  assert.equal(m(96, 88, 102), "pear");
  assert.equal(m(108, 110), "apple");
});

test("not enough data", () => {
  assert.equal(detectBodyType("", { chest: 90, waist: 64, hips: 92 }), null);
  assert.equal(f(90, 64, null), null);
  assert.equal(m(100, null), null);
});
