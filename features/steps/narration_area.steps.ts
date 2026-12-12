import assert from "node:assert/strict";
import { Given, Then, When } from "@cucumber/cucumber";
import type { DataTable } from "@cucumber/cucumber";
import { canChangeCloudSwitch, isOperatorGroups, narrationNavigation } from "../../apps/studio-web/lib/narration/access.js";
import { createNarrationApi, type Narration, type NarrationApi } from "../../apps/studio-web/lib/narration/api.js";
import { formatEmbedSnippet } from "../../apps/studio-web/lib/narration/embed.js";
import { NARRATION_VOICES } from "../../apps/studio-web/lib/narration/voices.js";
import { summarizeWorkers, waitingLabel, type WorkerSummary } from "../../apps/studio-web/lib/narration/workers.js";

type World = {
  siteKey?: string;
  apiUrl?: string;
  voiceId?: string;
  snippet?: string;
  groups?: string[];
  navigation?: { label: string }[];
  queued?: Narration[];
  workers?: WorkerSummary;
  calls?: { url: string; method: string; authorization: string | null; body: any }[];
  api?: NarrationApi;
  error?: string;
};

function snippetAttribute(snippet: string, name: string): string | undefined {
  return new RegExp(`${name}="([^"]*)"`).exec(snippet)?.[1];
}

Given("a site with the key {string} and the API {string}", function (this: World, key: string, api: string) {
  this.siteKey = key;
  this.apiUrl = api;
  this.voiceId = undefined;
});

Given("the site speaks with {string}", function (this: World, voice: string) {
  this.voiceId = voice;
});

When("the embed snippet is written", function (this: World) {
  this.snippet = formatEmbedSnippet({ siteKey: this.siteKey!, apiUrl: this.apiUrl, voiceId: this.voiceId });
});

Then("the snippet loads {string}", function (this: World, src: string) {
  assert.equal(snippetAttribute(this.snippet!, "src"), src);
});

Then("the snippet has the attribute {string} set to {string}", function (this: World, name: string, value: string) {
  assert.equal(snippetAttribute(this.snippet!, name), value);
});

Then("the snippet has no attribute {string}", function (this: World, name: string) {
  assert.equal(snippetAttribute(this.snippet!, name), undefined);
});

Then("the first voice offered is {string}", (id: string) => {
  assert.equal(NARRATION_VOICES[0].id, id);
});

Then("every voice offered is a well-formed voice id", () => {
  for (const voice of NARRATION_VOICES) assert.match(voice.id, /^[a-z0-9][a-z0-9_-]{0,63}$/);
});

Given("a person in the groups {string}", function (this: World, groups: string) {
  this.groups = groups.split(",").map((group) => group.trim());
});

When("the Narration navigation is built", function (this: World) {
  this.navigation = narrationNavigation(isOperatorGroups(this.groups!));
});

Then("the navigation offers {string}", function (this: World, label: string) {
  assert.ok(this.navigation!.some((item) => item.label === label), `no ${label} in ${JSON.stringify(this.navigation)}`);
});

Then("the navigation does not offer {string}", function (this: World, label: string) {
  assert.ok(!this.navigation!.some((item) => item.label === label));
});

Then("that person cannot change the cloud switch", function (this: World) {
  assert.equal(canChangeCloudSwitch(isOperatorGroups(this.groups!)), false);
});

Then("that person can change the cloud switch", function (this: World) {
  assert.equal(canChangeCloudSwitch(isOperatorGroups(this.groups!)), true);
});

Given("these queued narrations", function (this: World, table: DataTable) {
  this.queued = table.hashes().map((row, index) => ({
    content_hash: `hash-${index}`,
    status: row.status as Narration["status"],
    worker_type: (row.worker_type || null) as Narration["worker_type"],
    claimed_by: row.claimed_by || null,
    waiting_reason: row.waiting_reason || null,
  }));
});

When("the workers are summarized", function (this: World) {
  const queued = this.queued!;
  this.workers = summarizeWorkers(
    queued.filter((job) => job.status === "pending"),
    queued.filter((job) => job.status === "claimed")
  );
});

Then("{int} narrations are waiting for a local worker", function (this: World, count: number) {
  assert.equal(this.workers!.waitingForLocal.length, count);
});

Then("the local worker {string} has {int} narrations", function (this: World, worker: string, count: number) {
  assert.equal(this.workers!.localWorkers.find((entry) => entry.worker === worker)?.jobs.length, count);
});

Then("{int} narration is running in the cloud", function (this: World, count: number) {
  assert.equal(this.workers!.runningInCloud.length, count);
});

Then("the waiting label for {string} says the cloud is off", (reason: string) => {
  assert.match(waitingLabel(reason), /cloud is off/);
});

Then("the waiting label for no reason says the fallback timer is running", () => {
  assert.match(waitingLabel(null), /fallback timer is running/);
});

function fakeApi(world: World, token: string, refusal?: { status: number; error: string }): NarrationApi {
  world.calls = [];
  return createNarrationApi({
    baseUrl: "https://api.example.test/",
    getToken: async () => token,
    fetcher: (async (url: any, init: any) => {
      world.calls!.push({
        url: String(url),
        method: init.method,
        authorization: init.headers.Authorization ?? null,
        body: init.body ? JSON.parse(init.body) : null,
      });
      if (refusal) return new Response(JSON.stringify({ error: refusal.error }), { status: refusal.status });
      return new Response(JSON.stringify({ sites: [], site_id: "s1", site_key: "k", allowed_origins: [] }), { status: 200 });
    }) as typeof fetch,
  });
}

Given("a narration API that accepts the token {string}", function (this: World, token: string) {
  this.api = fakeApi(this, token);
});

Given("a narration API that refuses with {int} and {string}", function (this: World, status: number, error: string) {
  this.api = fakeApi(this, "t", { status, error });
});

When("the member lists the sites of the organization {string}", async function (this: World, org: string) {
  await this.api!.listSites(org);
});

When("the member creates the site {string} for the organization {string}", async function (this: World, label: string, org: string) {
  await this.api!.createSite({ label, orgId: org });
});

When("the member turns cloud on for a site", async function (this: World) {
  try {
    await this.api!.setSiteCloud("s1", true, "acct");
  } catch (error) {
    this.error = (error as Error).message;
  }
});

Then("every call carried the bearer token {string}", function (this: World, token: string) {
  assert.ok(this.calls!.length > 0);
  for (const call of this.calls!) assert.equal(call.authorization, `Bearer ${token}`);
});

Then("the create call named the organization {string}", function (this: World, org: string) {
  const create = this.calls!.find((call) => call.method === "POST");
  assert.equal(create?.body.org_id, org);
  assert.equal(create?.url, "https://api.example.test/sites");
});

Then("the person is told {string}", function (this: World, message: string) {
  assert.equal(this.error, message);
});
