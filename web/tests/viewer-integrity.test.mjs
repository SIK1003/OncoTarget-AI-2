import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const script = fileURLToPath(new URL("../scripts/viewer-integrity.mjs", import.meta.url));

async function run(record, ...args) {
  const file = join(await mkdtemp(join(tmpdir(), "sri-")), "record.json");
  await writeFile(file, JSON.stringify(record));
  const env = { ...process.env, VIEWER_INTEGRITY_FILE: file, NODE_USE_ENV_PROXY: "0" };
  await promisify(execFile)(process.execPath, [script, ...args], { env });
  return JSON.parse(await readFile(file, "utf8"));
}

test("records the hash of the pinned file once", async () => {
  const body = "window.$3Dmol = {};";
  const server = createServer((request, response) => response.end(body)).listen(0, "127.0.0.1");
  await new Promise((resolve) => server.once("listening", resolve));
  const src = `http://127.0.0.1:${server.address().port}/lib.js`;
  const expected = `sha384-${createHash("sha384").update(body).digest("base64")}`;
  assert.equal((await run({ src, integrity: "" })).integrity, expected);
  assert.equal((await run({ src, integrity: "sha384-kept" })).integrity, "sha384-kept");
  server.close();
});

test("stays empty when the file cannot be fetched", async () => {
  assert.equal((await run({ src: "http://127.0.0.1:1/lib.js", integrity: "" })).integrity, "");
});
