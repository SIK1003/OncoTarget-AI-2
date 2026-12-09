import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import * as api from "../lib/api.ts";

function fakeStorage() {
  const data = new Map();
  return {
    broken: false,
    getItem(key) { if (this.broken) throw new Error("blocked"); return data.has(key) ? data.get(key) : null; },
    setItem(key, value) { if (this.broken) throw new Error("quota"); data.set(key, String(value)); },
    removeItem(key) { data.delete(key); },
  };
}

beforeEach(() => {
  globalThis.window = { localStorage: fakeStorage(), sessionStorage: fakeStorage(), dispatchEvent() {} };
  globalThis.localStorage = window.localStorage;
  api.clearToken();
});

test("damaged history is ignored and then repaired", () => {
  window.localStorage.setItem("oncotarget.history", "{not json");
  assert.deepEqual(api.readHistory(), []);
  api.pushHistory("EGFR");
  assert.deepEqual(api.readHistory(), ["EGFR"]);
});

test("history of the wrong shape is ignored", () => {
  window.localStorage.setItem("oncotarget.history", '{"a":1}');
  assert.deepEqual(api.readHistory(), []);
  window.localStorage.setItem("oncotarget.history", '["ok",5,null]');
  assert.deepEqual(api.readHistory(), ["ok"]);
});

test("blocked storage does not throw and keeps the result in memory", () => {
  window.localStorage.broken = true;
  window.sessionStorage.broken = true;
  api.saveToken("t1");
  api.saveAnalysis({ query: "EGFR" });
  api.pushHistory("EGFR");
  assert.equal(api.authHeaders().Authorization, "Bearer t1");
  assert.equal(api.loadAnalysis().analysis.query, "EGFR");
  assert.deepEqual(api.readHistory(), ["EGFR"]);
  api.clearToken();
  assert.equal(api.authHeaders().Authorization, undefined);
});

test("a full local storage never shows an older result", () => {
  api.saveAnalysis({ query: "old" });
  const original = window.localStorage.setItem;
  window.localStorage.setItem = () => { throw new Error("quota"); };
  api.saveAnalysis({ query: "new" });
  assert.equal(api.loadAnalysis().analysis.query, "new");
  window.localStorage.setItem = original;
});
