/**
 * The narration API client. The old operator console's `lib/api.ts`, now sending the Studio session's access token
 * (the same sign-in as the rest of babul.us) and offering the org-owned site routes members use.
 */

export interface Site {
  site_id: string;
  label: string;
  disabled: boolean;
  created_at: string;
  cloud_enabled: boolean;
  account_id: string | null;
  org_id: string | null;
  voice_id: string;
}

export interface SiteDetail extends Site {
  site_key: string;
  allowed_origins: string[];
}

export interface SitePatch {
  label?: string;
  allowed_origins?: string[];
  voice_id?: string;
}

export interface Narration {
  content_hash: string;
  status: "pending" | "claimed" | "done" | "failed";
  text?: string;
  name?: string;
  voice_id?: string;
  tts_backend?: string;
  worker_type?: "local" | "batch" | null;
  claimed_by?: string | null;
  waiting_reason?: string | null;
  waiting_message?: string | null;
  created_at?: string;
  completed_at?: string;
  duration_seconds?: number;
  error_message?: string | null;
  audio_url?: string | null;
}

export interface OverviewMetrics {
  counts: { pending: number; claimed: number; done: number; failed: number };
  worker_breakdown: { local: number; batch: number };
  avg_duration_seconds: number;
  batch_queue_state: string;
  total_sampled_jobs: number;
}

export interface DailyCost {
  site_id: string;
  date: string;
  gpu_cost_usd: number;
  platform_cost_usd: number;
  avoided_cost_usd: number;
  batch_job_count: number;
  local_job_count: number;
  billed_seconds: number;
  local_duration_seconds: number;
}

export interface ReconciliationDay {
  site_id: string;
  date: string;
  actual_cost_usd: number;
  estimated_gpu_cost_usd: number;
  variance_usd: number;
  out_of_tolerance: boolean;
  reconciled_at: string;
}

export interface CostSummary {
  daily: DailyCost[];
  total: Omit<DailyCost, "site_id" | "date">;
  // Account-wide actual-vs-estimated GPU cost, one row per reconciled day. AWS Cost Explorer cannot attribute spend
  // per site, so this is separate from `daily`. Only populated for the "all sites" query.
  reconciliation?: ReconciliationDay[];
}

export const EMPTY_COSTS: CostSummary = {
  daily: [],
  total: {
    gpu_cost_usd: 0,
    platform_cost_usd: 0,
    avoided_cost_usd: 0,
    batch_job_count: 0,
    local_job_count: 0,
    billed_seconds: 0,
    local_duration_seconds: 0,
  },
};

/** What the API's refusals mean to a person. */
const ERROR_MESSAGES: Record<string, string> = {
  not_a_member_of_org: "You are not a member of that organization.",
  site_access_denied: "You do not have access to that site.",
  operator_auth_required: "Only an operator can do that.",
  auth_required: "Your sign-in has expired. Sign in again.",
  invalid_allowed_origins: "Each origin must look like https://example.com, with no path.",
  invalid_voice_id: "That voice is not available.",
  invalid_label: "The site needs a name.",
  invalid_account_id: "Turning cloud on needs the billing Account's UUID.",
  job_is_pending: "That narration is already waiting to be generated.",
  job_is_claimed: "That narration is being generated right now.",
};

export class NarrationApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string
  ) {
    super(message);
    this.name = "NarrationApiError";
  }
}

export type NarrationApiOptions = {
  /** The API base address, with or without a trailing slash. */
  baseUrl: string;
  /** The Studio session's access token. */
  getToken: () => Promise<string | null>;
  fetcher?: typeof fetch;
};

export type NarrationApi = ReturnType<typeof createNarrationApi>;

export function createNarrationApi({ baseUrl, getToken, fetcher = (...args) => fetch(...args) }: NarrationApiOptions) {
  const base = baseUrl.replace(/\/+$/, "");

  async function call<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
    if (!base) throw new NarrationApiError("The narration API address is not configured.", 0, "not_configured");
    const token = await getToken();
    const response = await fetcher(`${base}${path}`, {
      method: init.method ?? "GET",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as { error?: string; message?: string };
      const code = body.error ?? body.message;
      throw new NarrationApiError(
        (code && ERROR_MESSAGES[code]) || (response.status === 401 ? ERROR_MESSAGES.auth_required : code) || `HTTP ${response.status}`,
        response.status,
        code
      );
    }
    return (await response.json()) as T;
  }

  const id = encodeURIComponent;

  return {
    async listSites(orgId?: string): Promise<Site[]> {
      const query = orgId ? `?org_id=${id(orgId)}` : "";
      return (await call<{ sites: Site[] }>(`/sites${query}`)).sites ?? [];
    },
    getSite: (siteId: string) => call<SiteDetail>(`/sites/${id(siteId)}`),
    createSite: (input: { label: string; orgId: string; allowedOrigins?: string[]; voiceId?: string }) =>
      call<SiteDetail>("/sites", {
        method: "POST",
        body: {
          label: input.label,
          org_id: input.orgId,
          ...(input.allowedOrigins ? { allowed_origins: input.allowedOrigins } : {}),
          ...(input.voiceId ? { voice_id: input.voiceId } : {}),
        },
      }),
    updateSite: (siteId: string, patch: SitePatch) =>
      call<SiteDetail>(`/sites/${id(siteId)}`, { method: "PATCH", body: patch }),
    revokeSite: (siteId: string) => call<{ site_id: string; deleted: boolean }>(`/sites/${id(siteId)}`, { method: "DELETE" }),
    /** Operators only: the cloud fallback costs money, so members cannot turn it on. */
    setSiteCloud: (siteId: string, cloudEnabled: boolean, accountId?: string) =>
      call<SiteDetail>(`/sites/${id(siteId)}`, {
        method: "PATCH",
        body: { cloud_enabled: cloudEnabled, ...(accountId ? { account_id: accountId } : {}) },
      }),
    listNarrations: (siteId: string, nextToken?: string | null) =>
      call<{ jobs: Narration[]; next_token: string | null }>(
        `/sites/${id(siteId)}/narrations${nextToken ? `?next_token=${id(nextToken)}` : ""}`
      ),
    regenerate: (siteId: string, contentHash: string) =>
      call<{ content_hash: string; status: string }>(
        `/sites/${id(siteId)}/narrations/${id(contentHash)}/regenerate`,
        { method: "POST", body: {} }
      ),

    // Operator routes, as the old console called them.
    fetchOverview: () => call<OverviewMetrics>("/admin/overview"),
    fetchJobs: (status?: string, limit?: number) => {
      const params = new URLSearchParams();
      if (status) params.set("status", status);
      if (limit) params.set("limit", String(limit));
      const query = params.toString();
      return call<{ jobs: Narration[]; next_token: string | null }>(`/admin/jobs${query ? `?${query}` : ""}`);
    },
    retryJob: (contentHash: string, force = false) =>
      call<{ content_hash: string; status: string }>(`/admin/jobs/${id(contentHash)}/retry`, {
        method: "POST",
        body: force ? { force: true } : {},
      }),
    toggleQueue: (state?: "ENABLED" | "DISABLED") =>
      call<{ state: string }>("/admin/queue/toggle", { method: "POST", body: state ? { state } : {} }),
    fetchCosts: (siteId?: string, from?: string, to?: string) => {
      const params = new URLSearchParams();
      if (siteId) params.set("site_id", siteId);
      if (from) params.set("from", from);
      if (to) params.set("to", to);
      const query = params.toString();
      return call<CostSummary>(`/admin/costs${query ? `?${query}` : ""}`);
    },
  };
}
