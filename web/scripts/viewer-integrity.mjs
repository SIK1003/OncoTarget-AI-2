// Records the SHA-384 of the pinned 3D viewer file so the browser can verify it.
// The first successful run is trusted: review and commit lib/viewer-integrity.json.
// Later builds keep the recorded hash; use --force only when changing the version.
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";

const file = process.env.VIEWER_INTEGRITY_FILE || new URL("../lib/viewer-integrity.json", import.meta.url);
const force = process.argv.includes("--force");
const record = JSON.parse(await readFile(file, "utf8"));

if (record.integrity && !force) process.exit(0);

try {
  const response = await fetch(record.src, { signal: AbortSignal.timeout(30_000) });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const bytes = Buffer.from(await response.arrayBuffer());
  record.integrity = `sha384-${createHash("sha384").update(bytes).digest("base64")}`;
  await writeFile(file, `${JSON.stringify(record, null, 2)}\n`);
  console.log(`Recorded ${record.integrity} for ${record.src}`);
} catch (error) {
  console.warn(`Could not record the 3D viewer hash (${error.message}). The viewer stays off in this build.`);
  if (force) process.exit(1);
}
