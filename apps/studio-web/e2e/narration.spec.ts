import { expect, test } from "@playwright/test";
import { aSite, API, fakeNarrationApi, ORG_ID, signIn } from "./support";

const narrations = [
  {
    content_hash: "hash-ready",
    status: "done",
    text: "Welcome to the Acme blog.\nSecond line that should not show.",
    audio_url: "https://audio.example.test/audio/hash-ready.wav",
    worker_type: "local",
  },
  { content_hash: "hash-waiting", status: "pending", text: "Still waiting.", waiting_message: "Waiting for a local worker. Cloud rendering is not turned on for this account." },
  { content_hash: "hash-failed", status: "failed", text: "This one broke.", error_message: "Out of memory" },
];

test.describe("Narration area, as a member of an organization", () => {
  test("lists the organization's sites and creates one", async ({ page }) => {
    const token = await signIn(page);
    const api = await fakeNarrationApi(page, { sites: [aSite()] });

    await page.goto("/narration");
    await expect(page.getByRole("heading", { name: "Narration sites" })).toBeVisible();
    await expect(page.getByRole("link", { name: /Acme blog/ })).toBeVisible();
    await expect(page.getByTestId("org-name")).toHaveText("Acme Press");
    expect(api.requests[0]).toMatchObject({ method: "GET", path: "/sites", authorization: `Bearer ${token}` });

    await page.getByLabel("New site name").fill("Second blog");
    await page.getByRole("button", { name: "Add site" }).click();
    await expect(page).toHaveURL(/\/narration\/sites\/site-2$/);
    await expect(page.getByTestId("site-key")).toHaveText("key-new999");
    const created = api.requests.find((request) => request.method === "POST" && request.path === "/sites");
    expect(created?.body).toMatchObject({ label: "Second blog", org_id: ORG_ID });
  });

  test("a site page shows the key, the snippet, origins, voice and a read-only cloud switch", async ({ page }) => {
    await signIn(page);
    const api = await fakeNarrationApi(page, { sites: [aSite({ voice_id: "bf_emma" })] });

    await page.goto("/narration/sites/site-1");
    await expect(page.getByTestId("site-key")).toHaveText("key-abc123");
    const snippet = page.getByTestId("embed-snippet");
    await expect(snippet).toContainText('src="https://babul.us/embed/v1/babulus.js"');
    await expect(snippet).toContainText('data-babulus-site-key="key-abc123"');
    await expect(snippet).toContainText(`data-babulus-api="${API}"`);
    await expect(snippet).toContainText('data-babulus-voice="bf_emma"');

    await expect(page.getByLabel("Allowed origins")).toHaveValue("https://acme.example");
    await expect(page.getByLabel("Voice")).toHaveValue("bf_emma");

    // Members see the cloud switch but cannot change it.
    await expect(page.getByTestId("cloud-state")).toHaveText(/Off/);
    await expect(page.getByRole("button", { name: "Turn on" })).toHaveCount(0);
    await expect(page.getByText("An operator turns this on")).toBeVisible();

    await page.getByLabel("Allowed origins").fill("https://acme.example\nhttps://shop.acme.example");
    await page.getByLabel("Voice").selectOption("am_adam");
    await page.getByRole("button", { name: "Save settings" }).click();
    await expect(page.getByRole("status")).toHaveText("Saved.");
    const patch = api.requests.find((request) => request.method === "PATCH");
    expect(patch?.body).toEqual({ allowed_origins: ["https://acme.example", "https://shop.acme.example"], voice_id: "am_adam" });
    await expect(page.getByTestId("embed-snippet")).toContainText('data-babulus-voice="am_adam"');
  });

  test("the narrations list shows status, first line, a player and Regenerate", async ({ page }) => {
    await signIn(page);
    const api = await fakeNarrationApi(page, { sites: [aSite()], jobs: { "site-1": narrations } });

    await page.goto("/narration/sites/site-1/narrations");
    const rows = page.getByTestId("narration");
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(0)).toContainText("Welcome to the Acme blog.");
    await expect(rows.nth(0)).not.toContainText("Second line");
    await expect(rows.nth(0)).toContainText("Ready");
    await expect(rows.nth(0).locator("audio")).toHaveAttribute("src", "https://audio.example.test/audio/hash-ready.wav");
    await expect(rows.nth(1)).toContainText("Waiting");
    await expect(rows.nth(1)).toContainText("Cloud rendering is not turned on");
    await expect(rows.nth(1).getByRole("button", { name: "Regenerate" })).toHaveCount(0);
    await expect(rows.nth(2)).toContainText("Out of memory");
    // Retry is an operator action.
    await expect(page.getByRole("button", { name: "Retry" })).toHaveCount(0);

    await rows.nth(0).getByRole("button", { name: "Regenerate" }).click();
    await expect(rows.nth(0)).toContainText("Waiting");
    expect(api.requests.some((request) => request.method === "POST" && request.path === "/sites/site-1/narrations/hash-ready/regenerate")).toBe(true);
  });

  test("Operations is hidden from members", async ({ page }) => {
    await signIn(page);
    await fakeNarrationApi(page, { sites: [aSite()] });

    await page.goto("/narration");
    await expect(page.getByRole("link", { name: "Sites" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Operations" })).toHaveCount(0);

    await page.goto("/narration/operations");
    await expect(page.getByText("Operations is for operators")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Workers" })).toHaveCount(0);
  });
});

test.describe("Narration area, as an operator", () => {
  test("sees Operations with the local-first worker state, costs and the queue switch", async ({ page }) => {
    await signIn(page, { operator: true });
    const api = await fakeNarrationApi(page, {
      sites: [aSite()],
      adminJobs: {
        pending: [
          { content_hash: "p1", status: "pending", text: "Waiting on cloud off.", waiting_reason: "cloud_off" },
          { content_hash: "p2", status: "pending", text: "Fallback timer running." },
        ],
        claimed: [
          { content_hash: "c1", status: "claimed", text: "On the laptop GPU.", worker_type: "local", claimed_by: "laptop-gpu" },
          { content_hash: "c2", status: "claimed", text: "Taken by the cloud.", worker_type: "batch", claimed_by: "batch:job-9" },
        ],
      },
    });

    await page.goto("/narration");
    await page.getByRole("link", { name: "Operations" }).click();
    await expect(page.getByRole("heading", { name: "Operations" })).toBeVisible();

    await expect(page.getByTestId("waiting-count")).toHaveText("2");
    await expect(page.getByTestId("waiting-jobs")).toContainText("cloud is off for this site");
    await expect(page.getByTestId("waiting-jobs")).toContainText("the cloud fallback timer is running");
    await expect(page.getByTestId("local-workers")).toContainText("laptop-gpu");
    await expect(page.getByTestId("local-count")).toHaveText("1");
    await expect(page.getByTestId("cloud-jobs")).toContainText("Taken by the cloud.");
    await expect(page.getByTestId("cloud-count")).toHaveText("1");

    await expect(page.getByTestId("gpu-cost")).toHaveText("$0.0526");
    await expect(page.getByTestId("completed-count")).toHaveText("6");
    await expect(page.getByTestId("donut-local-count")).toHaveText("5");

    await expect(page.getByTestId("queue-state")).toHaveText("ENABLED");
    await page.getByRole("button", { name: "Disable the cloud queue" }).click();
    await expect(page.getByTestId("queue-state")).toHaveText("DISABLED");
    expect(api.requests.find((request) => request.path === "/admin/queue/toggle")?.body).toEqual({ state: "DISABLED" });
  });

  test("can turn cloud generation on for a site and retry a failed narration", async ({ page }) => {
    await signIn(page, { operator: true });
    const api = await fakeNarrationApi(page, { sites: [aSite()], jobs: { "site-1": narrations } });

    await page.goto("/narration/sites/site-1");
    await expect(page.getByLabel("Billing Account UUID")).toHaveValue(ORG_ID);
    await page.getByRole("button", { name: "Turn on" }).click();
    await expect(page.getByTestId("cloud-state")).toHaveText(/On/);
    const patch = api.requests.find((request) => request.method === "PATCH");
    expect(patch?.body).toEqual({ cloud_enabled: true, account_id: ORG_ID });

    await page.goto("/narration/sites/site-1/narrations");
    await expect(page.getByRole("button", { name: "Retry" })).toHaveCount(1);
  });
});
