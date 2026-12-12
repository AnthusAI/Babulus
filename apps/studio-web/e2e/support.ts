import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import type { Page, Route } from "@playwright/test";

/** A made-up organization. Built from parts so no bare UUID sits in the repository. */
export const ORG_ID = ["11111111", "1111", "4111", "8111", "111111111111"].join("-");
export const OTHER_ORG_ID = ["22222222", "2222", "4222", "8222", "222222222222"].join("-");
export const API = "https://narration-api.test";

const BASE_URL = `http://localhost:${process.env.E2E_PORT || 3100}`;
const outputs = JSON.parse(readFileSync(fileURLToPath(new URL("../amplify_outputs.json", import.meta.url)), "utf8"));
const CLIENT_ID: string = outputs.auth.user_pool_client_id;

function jwt(payload: Record<string, unknown>): string {
  const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${encode({ alg: "none", typ: "JWT" })}.${encode(payload)}.signature`;
}

/** Signs a pretend person in: the server session, and the Cognito tokens Amplify keeps in local storage. */
export async function signIn(page: Page, options: { operator?: boolean } = {}) {
  const groups = options.operator ? [ORG_ID, "operators"] : [ORG_ID];
  const now = Math.floor(Date.now() / 1000);
  const base = { sub: "e2e-user", username: "e2e-user", iat: now, exp: now + 3600, iss: "https://issuer.test", "cognito:groups": groups };
  const tokens = {
    accessToken: jwt({ ...base, token_use: "access", client_id: CLIENT_ID }),
    idToken: jwt({ ...base, token_use: "id", aud: CLIENT_ID, email: "maya@example.test", email_verified: true }),
  };
  // The Studio configures Amplify for server rendering, which keeps the tokens in cookies.
  const prefix = `CognitoIdentityServiceProvider.${CLIENT_ID}`;
  const cookies = {
    [`${prefix}.LastAuthUser`]: "e2e-user",
    [`${prefix}.e2e-user.accessToken`]: tokens.accessToken,
    [`${prefix}.e2e-user.idToken`]: tokens.idToken,
    [`${prefix}.e2e-user.refreshToken`]: "refresh",
    [`${prefix}.e2e-user.clockDrift`]: "0",
  };
  await page.context().addCookies(
    Object.entries(cookies).map(([name, value]) => ({ name, value, url: BASE_URL }))
  );
  // Amplify also asks the identity pool for AWS credentials. Answer it with throwaway ones.
  await page.route("https://cognito-identity.us-east-1.amazonaws.com/**", (route) => {
    const target = route.request().headers()["x-amz-target"] ?? "";
    const identityId = "us-east-1:00000000-0000-4000-8000-000000000000";
    return route.fulfill({
      contentType: "application/x-amz-json-1.1",
      json: target.endsWith("GetId")
        ? { IdentityId: identityId }
        : {
            IdentityId: identityId,
            Credentials: { AccessKeyId: "AKIAEXAMPLE", SecretKey: "secret", SessionToken: "session", Expiration: now + 3600 },
          },
    });
  });
  await page.route("**/api/auth/prospectus/session", (route) =>
    route.fulfill({
      json: {
        signedIn: true,
        accounts: [{ accountId: ORG_ID, accountName: "Acme Press", role: "admin" }],
        selectedAccountId: ORG_ID,
      },
    })
  );
  return tokens.accessToken;
}

export type FakeSite = {
  site_id: string;
  site_key: string;
  label: string;
  disabled: boolean;
  created_at: string;
  cloud_enabled: boolean;
  account_id: string | null;
  org_id: string;
  voice_id: string;
  allowed_origins: string[];
};

export type FakeJob = Record<string, unknown> & { content_hash: string; status: string };

export type FakeApi = {
  sites: FakeSite[];
  jobs: Record<string, FakeJob[]>;
  /** Every request the page made, in order. */
  requests: { method: string; path: string; authorization: string | null; body: any }[];
  queueState: string;
  /** Operator job lists by status. */
  adminJobs: Record<string, FakeJob[]>;
};

export function aSite(overrides: Partial<FakeSite> = {}): FakeSite {
  return {
    site_id: "site-1",
    site_key: "key-abc123",
    label: "Acme blog",
    disabled: false,
    created_at: "2026-12-01T12:00:00Z",
    cloud_enabled: false,
    account_id: null,
    org_id: ORG_ID,
    voice_id: "af_heart",
    allowed_origins: ["https://acme.example"],
    ...overrides,
  };
}

/** Answers the narration API from memory, with CORS, so no request leaves the machine. */
export async function fakeNarrationApi(page: Page, initial: Partial<FakeApi> = {}): Promise<FakeApi> {
  const state: FakeApi = { sites: [], jobs: {}, requests: [], queueState: "ENABLED", adminJobs: {}, ...initial };
  const cors = {
    "access-control-allow-origin": "*",
    "access-control-allow-headers": "authorization,content-type",
    "access-control-allow-methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
  };
  await page.route(`${API}/**`, async (route: Route) => {
    const request = route.request();
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const url = new URL(request.url());
    const path = url.pathname;
    const body = request.postData() ? JSON.parse(request.postData()!) : null;
    state.requests.push({ method: request.method(), path, authorization: request.headers()["authorization"] ?? null, body });
    const json = (payload: unknown, status = 200) => route.fulfill({ status, headers: cors, json: payload });
    const summary = ({ site_key: _key, allowed_origins: _origins, ...rest }: FakeSite) => rest;

    if (path === "/sites" && request.method() === "GET") return json({ sites: state.sites.map(summary) });
    if (path === "/sites" && request.method() === "POST") {
      const site = aSite({ site_id: `site-${state.sites.length + 1}`, site_key: "key-new999", label: body.label, org_id: body.org_id, allowed_origins: [] });
      state.sites.unshift(site);
      return json(site, 201);
    }
    const siteMatch = path.match(/^\/sites\/([^/]+)$/);
    if (siteMatch) {
      const site = state.sites.find((row) => row.site_id === siteMatch[1]);
      if (!site) return json({ error: "site_access_denied" }, 403);
      if (request.method() === "PATCH") Object.assign(site, body);
      if (request.method() === "DELETE") state.sites = state.sites.filter((row) => row !== site);
      return json(site);
    }
    const narrations = path.match(/^\/sites\/([^/]+)\/narrations$/);
    if (narrations) return json({ jobs: state.jobs[narrations[1]] ?? [], next_token: null });
    const regenerate = path.match(/^\/sites\/([^/]+)\/narrations\/([^/]+)\/regenerate$/);
    if (regenerate) {
      const job = (state.jobs[regenerate[1]] ?? []).find((row) => row.content_hash === regenerate[2]);
      if (job) job.status = "pending";
      return json({ content_hash: regenerate[2], status: "pending" });
    }
    if (path === "/admin/overview") {
      return json({
        counts: { pending: 0, claimed: 0, done: 0, failed: 0 },
        worker_breakdown: { local: 0, batch: 0 },
        avg_duration_seconds: 0,
        batch_queue_state: state.queueState,
        total_sampled_jobs: 0,
      });
    }
    if (path === "/admin/jobs") return json({ jobs: state.adminJobs[url.searchParams.get("status") ?? ""] ?? [], next_token: null });
    if (path === "/admin/costs") {
      return json({
        daily: [
          { site_id: "site-1", date: "2026-12-11", gpu_cost_usd: 0.0526, platform_cost_usd: 0.0005, avoided_cost_usd: 0.31, batch_job_count: 1, local_job_count: 5, billed_seconds: 360, local_duration_seconds: 1800 },
        ],
        total: { gpu_cost_usd: 0.0526, platform_cost_usd: 0.0005, avoided_cost_usd: 0.31, batch_job_count: 1, local_job_count: 5, billed_seconds: 360, local_duration_seconds: 1800 },
      });
    }
    if (path === "/admin/queue/toggle") {
      state.queueState = body?.state ?? state.queueState;
      return json({ queue_name: "q", state: state.queueState });
    }
    return json({ error: "not_found" }, 404);
  });
  return state;
}
