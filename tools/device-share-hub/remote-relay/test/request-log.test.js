import assert from "node:assert/strict";
import { test } from "node:test";
import { shouldLogRelayRequest } from "../src/request-log.js";

test("routine success is sampled but failures and state changes are always logged", () => {
  const path = "/v1/p2p/sessions";
  assert.equal(shouldLogRelayRequest("GET", path, 200, () => 0.009), true);
  assert.equal(shouldLogRelayRequest("GET", path, 200, () => 0.01), false);
  assert.equal(shouldLogRelayRequest("GET", path, 403, () => 0.99), true);
  assert.equal(shouldLogRelayRequest("GET", path, 503, () => 0.99), true);
  assert.equal(shouldLogRelayRequest("POST", path, 201, () => 0.99), true);
  assert.equal(shouldLogRelayRequest("PUT", "/v1/catalog", 200, () => 0.99), true);
  assert.equal(shouldLogRelayRequest("POST", "/v1/presence", 200, () => 0.99), false);
});