"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { RefreshCw, RotateCcw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Narration } from "@/lib/narration/api";
import { firstLine } from "@/lib/narration/text";
import { useNarration } from "./narration-context";

const STATUS_LABEL: Record<Narration["status"], string> = {
  pending: "Waiting",
  claimed: "Generating",
  done: "Ready",
  failed: "Failed",
};

/** A site's narrations, newest first, each with a player for its permanent audio link. */
export function NarrationList({ siteId }: { siteId: string }) {
  const { api, isOperator } = useNarration();
  const [jobs, setJobs] = useState<Narration[] | null>(null);
  const [nextToken, setNextToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState<string | null>(null);

  const load = useCallback(
    async (token?: string | null) => {
      try {
        const page = await api.listNarrations(siteId, token);
        setJobs((previous) => (token && previous ? [...previous, ...page.jobs] : page.jobs));
        setNextToken(page.next_token);
        setError(null);
      } catch (err) {
        setJobs((previous) => previous ?? []);
        setError(err instanceof Error ? err.message : "Could not load narrations.");
      }
    },
    [api, siteId]
  );

  useEffect(() => {
    void load();
  }, [load]);

  async function act(hash: string, action: () => Promise<unknown>) {
    setWorking(hash);
    setError(null);
    try {
      await action();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work.");
    } finally {
      setWorking(null);
    }
  }

  return (
    <>
      <div className="flex items-center justify-between gap-2">
        <div>
          <Link href={`/narration/sites/${encodeURIComponent(siteId)}`} className="text-xs text-muted-foreground hover:text-foreground">
            Back to the site
          </Link>
          <h1 className="text-lg font-semibold font-heading">Narrations</h1>
        </div>
        <Button type="button" variant="outline" size="sm" onClick={() => void load()}>
          <RefreshCw className="h-4 w-4" />
          Refresh
        </Button>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}

      {jobs === null ? (
        <p className="text-sm text-muted-foreground">Loading narrations...</p>
      ) : jobs.length === 0 ? (
        <p className="text-sm text-muted-foreground" data-testid="no-narrations">
          No narrations yet. They appear here when a page with this site's snippet is read.
        </p>
      ) : (
        <ul className="grid gap-2" aria-label="Narrations">
          {jobs.map((job) => (
            <li key={job.content_hash} className="rounded-lg border bg-card p-3" data-testid="narration">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="min-w-0 flex-1 truncate text-sm font-medium">{firstLine(job.text) || "Narration"}</p>
                <div className="flex items-center gap-2">
                  <Badge variant={job.status === "failed" ? "destructive" : "outline"}>{STATUS_LABEL[job.status]}</Badge>
                  {job.status === "done" || job.status === "failed" ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={working === job.content_hash}
                      onClick={() => void act(job.content_hash, () => api.regenerate(siteId, job.content_hash))}
                    >
                      <RefreshCw className="h-4 w-4" />
                      Regenerate
                    </Button>
                  ) : null}
                  {isOperator && job.status === "failed" ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={working === job.content_hash}
                      onClick={() => void act(job.content_hash, () => api.retryJob(job.content_hash))}
                    >
                      <RotateCcw className="h-4 w-4" />
                      Retry
                    </Button>
                  ) : null}
                </div>
              </div>
              {job.status === "done" && job.audio_url ? (
                <audio controls preload="none" src={job.audio_url} className="mt-2 w-full" aria-label="Narration audio" />
              ) : null}
              {job.status === "pending" && job.waiting_message ? (
                <p className="mt-1 text-xs text-muted-foreground">{job.waiting_message}</p>
              ) : null}
              {job.status === "failed" && job.error_message ? <p className="mt-1 text-xs text-destructive">{job.error_message}</p> : null}
            </li>
          ))}
        </ul>
      )}

      {nextToken ? (
        <Button type="button" variant="outline" onClick={() => void load(nextToken)}>
          Load older narrations
        </Button>
      ) : null}
    </>
  );
}
