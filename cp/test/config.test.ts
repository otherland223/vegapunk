// The control plane listens on loopback only unless the config names more addresses (owner, 2026-11-17).
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadConfig } from "../lib/config.ts";

test("bind defaults to loopback only", () => {
  const old = process.env.FACTORY_CP_BIND; delete process.env.FACTORY_CP_BIND;
  process.env.FACTORY_CP_CONFIG = "/nonexistent-factory-cp-config";
  try { assert.deepEqual(loadConfig().bind, ["127.0.0.1", "::1"]); }
  finally { if (old !== undefined) process.env.FACTORY_CP_BIND = old; delete process.env.FACTORY_CP_CONFIG; }
});

test("bind takes a comma list from the environment", () => {
  process.env.FACTORY_CP_BIND = "127.0.0.1, 100.64.0.1";
  process.env.FACTORY_CP_CONFIG = "/nonexistent-factory-cp-config";
  try { assert.deepEqual(loadConfig().bind, ["127.0.0.1", "100.64.0.1"]); }
  finally { delete process.env.FACTORY_CP_BIND; delete process.env.FACTORY_CP_CONFIG; }
});

test("no peer skips the login by default", () => {
  delete process.env.FACTORY_CP_NOLOGIN_FROM;
  process.env.FACTORY_CP_CONFIG = "/nonexistent-factory-cp-config";
  try { assert.deepEqual(loadConfig().noLoginFrom, []); }
  finally { delete process.env.FACTORY_CP_CONFIG; }
});
