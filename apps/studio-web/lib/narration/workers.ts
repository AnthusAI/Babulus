import type { Narration } from "./api";

/**
 * Local first, cloud only as the fallback. This reads the queue the way an operator needs it: which narrations are
 * waiting for a local worker, which a local worker is working on, and which the cloud took.
 *
 * The API records a local worker only while it holds a claim, so an idle worker that is polling is not listed: only
 * workers with a narration in hand are.
 */
export type WorkerSummary = {
  /** Pending narrations: waiting for a local worker, with why the cloud has not taken them if the API says so. */
  waitingForLocal: Narration[];
  /** Local workers with a claim, and the narrations they are generating. */
  localWorkers: { worker: string; jobs: Narration[] }[];
  /** Narrations a cloud (AWS Batch) worker is generating. */
  runningInCloud: Narration[];
};

export function summarizeWorkers(pending: Narration[], claimed: Narration[]): WorkerSummary {
  const byWorker = new Map<string, Narration[]>();
  const runningInCloud: Narration[] = [];
  for (const job of claimed) {
    if (job.worker_type === "batch") {
      runningInCloud.push(job);
      continue;
    }
    const worker = job.claimed_by || "unknown worker";
    byWorker.set(worker, [...(byWorker.get(worker) ?? []), job]);
  }
  return {
    waitingForLocal: pending,
    localWorkers: [...byWorker.entries()].map(([worker, jobs]) => ({ worker, jobs })),
    runningInCloud,
  };
}

const WAITING_REASON_LABEL: Record<string, string> = {
  waiting_for_local_worker: "Waiting for a local worker",
  cloud_off: "Waiting for a local worker (cloud is off for this site)",
  quota_exhausted: "Waiting for a local worker (no cloud quota left)",
  quota_forbidden: "Waiting for a local worker (not set up for cloud quota)",
  quota_unavailable: "Waiting for a local worker (quota service unreachable)",
  ceiling_reached: "Waiting for a local worker (cloud at its platform limit)",
  ceiling_unavailable: "Waiting for a local worker (cloud limit could not be checked)",
  kill_switch: "Waiting for a local worker (cloud is switched off)",
  guards_not_configured: "Waiting for a local worker (cloud not fully set up)",
  guards_unavailable: "Waiting for a local worker (a cloud safety check failed)",
  no_account: "Waiting for a local worker (no billing account for cloud)",
  attempt_limit: "Waiting for a local worker (cloud already tried the most times allowed)",
};

/** Why a pending narration is still waiting. Without a reason the cloud fallback timer is simply still running. */
export function waitingLabel(reason: string | null | undefined): string {
  if (!reason) return "Waiting for a local worker; the cloud fallback timer is running";
  return WAITING_REASON_LABEL[reason] ?? `Waiting for a local worker (${reason})`;
}
