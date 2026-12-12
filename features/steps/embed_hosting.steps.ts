import { Given, Then } from "@cucumber/cucumber";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const EMBED_URL = "https://babul.us/embed/v1/babulus.js";
const SNIPPET_FILES = [
  "apps/console/lib/embed.ts",
  "apps/console/app/sites/page.tsx",
  "packages/speech/src/babulus_speech/embed.py",
  "packages/speech/src/babulus_speech/commands/player.py",
  "packages/embed/README.md",
  "docs/speech/README.md",
];

const read = (path: string) => readFileSync(join(process.cwd(), path), "utf8");

let packageJson: { scripts: Record<string, string> };
let text = "";

Given("the Studio's package scripts", () => {
  packageJson = JSON.parse(read("apps/studio-web/package.json"));
});

Then("the build runs the embed copy step first", () => {
  assert.equal(packageJson.scripts.prebuild, "node scripts/build-embed.mjs");
  assert.equal(packageJson.scripts.build, "next build");
});

Then("the embed copy step writes the embed into the Studio's public folder", () => {
  const script = read("apps/studio-web/scripts/build-embed.mjs");
  assert.match(script, /"public", "embed", "v1"/);
  assert.ok(script.includes('"babulus.js"'));
  assert.ok(script.includes('"dist", "embed.js"'));
});

Then("the copied embed is not committed", () => {
  assert.match(read(".gitignore"), /^apps\/studio-web\/public\/embed\/$/m);
});

Given("the Amplify build file", () => {
  text = read("amplify.yml");
});

Then("the Studio frontend builds with npm run build", () => {
  const studio = text.split("appRoot: apps/studio-web")[0];
  assert.ok(studio.includes("- npm run build"));
});

Then("the embed path is cached for five minutes", () => {
  const config = read("apps/studio-web/next.config.mjs");
  assert.ok(config.includes('source: "/embed/v1/babulus.js"'));
  assert.ok(config.includes('"public, max-age=300, s-maxage=300"'));
});

Given("the files that print an embed snippet", () => {
  text = "";
});

Then("none of them points at aurit.us", () => {
  for (const file of SNIPPET_FILES) {
    assert.ok(!read(file).includes("aurit.us"), `${file} still mentions aurit.us`);
  }
});

Then("each of them points at the hosted embed address", () => {
  for (const file of SNIPPET_FILES) {
    assert.ok(read(file).includes(EMBED_URL), `${file} does not use ${EMBED_URL}`);
  }
});
