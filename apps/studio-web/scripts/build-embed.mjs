#!/usr/bin/env node
// Builds packages/embed and copies the browser bundle into the Studio's static
// files, so babul.us serves it at /embed/v1/babulus.js. Runs as the `prebuild`
// step of `npm run build` (locally and on Amplify). The output is not committed.
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, statSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const embedDir = join(here, "..", "..", "..", "packages", "embed");
const outDir = join(here, "..", "public", "embed", "v1");
const npm = process.platform === "win32" ? "npm.cmd" : "npm";

// packages/embed is not an npm workspace, so it has its own install.
if (!existsSync(join(embedDir, "node_modules", "tsup"))) {
  execFileSync(npm, ["ci", "--no-audit", "--no-fund"], { cwd: embedDir, stdio: "inherit" });
}
execFileSync(npm, ["run", "build"], { cwd: embedDir, stdio: "inherit" });

const built = join(embedDir, "dist", "embed.js");
if (!existsSync(built) || statSync(built).size === 0) {
  throw new Error(`The embed build did not produce ${built}`);
}
if (!readFileSync(built, "utf8").includes("Babulus")) {
  throw new Error(`${built} does not look like the Babulus embed`);
}
mkdirSync(outDir, { recursive: true });
copyFileSync(built, join(outDir, "babulus.js"));
console.log(`Embed copied to ${join(outDir, "babulus.js")}`);
