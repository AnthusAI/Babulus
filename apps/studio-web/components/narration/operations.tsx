"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Cloud, Cpu, Power, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EMPTY_COSTS, type CostSummary, type Narration, type OverviewMetrics } from "@/lib/narration/api";
import { firstLine } from "@/lib/narration/text";
import { summarizeWorkers, waitingLabel } from "@/lib/narration/workers";
import { DonutChart } from "./donut-chart";
import { useNarration } from "./narration-context";

type Range = "today" | "7d" | "30d";

function isoDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

function rangeFor(range: Range): { from: string; to: string } {
  const today = new Date();
  const start = new Date(today);
  if (range === "7d") start.setDate(start.getDate() - 6);
  if (range === "30d") start.setDate(start.getDate() - 29);
  return { from: isoDate(start), to: isoDate(today) };
}

const usd = (value: number) => `$${value.toFixed(4)}`;

function Stat({ label, value, note, testId }: { label: string; value: string; note?: string; testId?: string }) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{label}</div>
        <div className="mt-1 text-2xl font-semibold" data-testid={testId}>
          {value}
        </div>
        {note ? <div className="mt-1 text-xs text-muted-foreground">{note}</div> : null}
      </CardContent>
    </Card>
  );
}

function JobLine({ job, detail }: { job: Narration; detail: string }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 border-b py-2 text-sm last:border-b-0">
      <span className="min-w-0 flex-1 truncate">{firstLine(job.text) || job.content_hash.slice(0, 12)}</span>
      <span className="text-xs text-muted-foreground">{detail}</span>
    </li>
  );
}

/** The operators' page: queue switch, the local-first worker state, and costs. */
export function Operations() {
  const { api, isOperator } = useNarration();
  const [error, setError] = useState<string | null>(null);
  const [overview, setOverview] = useState<OverviewMetrics | null>(null);
  const [pending, setPending] = useState<Narration[]>([]);
  const [claimed, setClaimed] = useState<Narration[]>([]);
  const [costs, setCosts] = useState<CostSummary>(EMPTY_COSTS);
  const [range, setRange] = useState<Range>("7d");
  const [toggling, setToggling] = useState(false);
  const [queueMessage, setQueueMessage] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    try {
      const [metrics, pendingPage, claimedPage] = await Promise.all([
        api.fetchOverview(),
        api.fetchJobs("pending", 50),
        api.fetchJobs("claimed", 50),
      ]);
      setOverview(metrics);
      setPending(pendingPage.jobs);
      setClaimed(claimedPage.jobs);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the queue.");
    }
  }, [api]);

  useEffect(() => {
    if (isOperator) void loadQueue();
  }, [isOperator, loadQueue]);

  useEffect(() => {
    if (!isOperator) return;
    const { from, to } = rangeFor(range);
    api
      .fetchCosts(undefined, from, to)
      .then(setCosts)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load costs."));
  }, [api, isOperator, range]);

  const workers = useMemo(() => summarizeWorkers(pending, claimed), [pending, claimed]);

  if (!isOperator) {
    return (
      <p role="alert" className="text-sm text-muted-foreground">
        Operations is for operators. Ask an administrator to add you to the operators group.
      </p>
    );
  }

  const queueState = overview?.batch_queue_state ?? "UNKNOWN";
  const completed = costs.total.local_job_count + costs.total.batch_job_count;
  const localShare = completed > 0 ? Math.round((costs.total.local_job_count / completed) * 100) : 100;

  async function toggleQueue() {
    setToggling(true);
    setQueueMessage(null);
    try {
      const result = await api.toggleQueue(queueState === "ENABLED" ? "DISABLED" : "ENABLED");
      setOverview((previous) => (previous ? { ...previous, batch_queue_state: result.state } : previous));
      setQueueMessage(`The cloud queue is now ${result.state}.`);
    } catch (err) {
      setQueueMessage(err instanceof Error ? err.message : "Could not change the queue.");
    } finally {
      setToggling(false);
    }
  }

  return (
    <>
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold font-heading">Operations</h1>
          <p className="text-sm text-muted-foreground">
            Narrations run on a local GPU worker first. The cloud takes one only when no local worker has claimed it in
            time.
          </p>
        </div>
        <Button type="button" variant="outline" size="sm" onClick={() => void loadQueue()}>
          <RefreshCw className="h-4 w-4" />
          Refresh
        </Button>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}

      <section aria-labelledby="workers-heading" className="space-y-3">
        <h2 id="workers-heading" className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
          Workers
        </h2>
        <div className="grid gap-3 md:grid-cols-3">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Cpu className="h-4 w-4" />
                Waiting for a local worker
                <Badge variant="outline" data-testid="waiting-count">
                  {workers.waitingForLocal.length}
                </Badge>
              </CardTitle>
              <CardDescription>
                Start one with <code className="rounded bg-muted px-1 py-0.5 font-mono text-xs text-foreground">babulus worker</code>.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {workers.waitingForLocal.length === 0 ? (
                <p className="text-xs text-muted-foreground">Nothing is waiting.</p>
              ) : (
                <ul data-testid="waiting-jobs">
                  {workers.waitingForLocal.map((job) => (
                    <JobLine key={job.content_hash} job={job} detail={waitingLabel(job.waiting_reason)} />
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Cpu className="h-4 w-4" />
                Local workers working
                <Badge variant="outline" data-testid="local-count">
                  {workers.localWorkers.length}
                </Badge>
              </CardTitle>
              <CardDescription>Workers holding a claim. An idle worker that is only polling is not recorded.</CardDescription>
            </CardHeader>
            <CardContent>
              {workers.localWorkers.length === 0 ? (
                <p className="text-xs text-muted-foreground">No local worker has a narration right now.</p>
              ) : (
                <ul data-testid="local-workers">
                  {workers.localWorkers.map(({ worker, jobs }) => (
                    <li key={worker} className="border-b py-2 text-sm last:border-b-0">
                      <div className="font-mono text-xs">{worker}</div>
                      <ul>
                        {jobs.map((job) => (
                          <JobLine key={job.content_hash} job={job} detail="Generating on local GPU" />
                        ))}
                      </ul>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Cloud className="h-4 w-4" />
                Running in the cloud
                <Badge variant="outline" data-testid="cloud-count">
                  {workers.runningInCloud.length}
                </Badge>
              </CardTitle>
              <CardDescription>The fallback: a local worker did not claim these in time.</CardDescription>
            </CardHeader>
            <CardContent>
              {workers.runningInCloud.length === 0 ? (
                <p className="text-xs text-muted-foreground">Nothing is running in the cloud.</p>
              ) : (
                <ul data-testid="cloud-jobs">
                  {workers.runningInCloud.map((job) => (
                    <JobLine key={job.content_hash} job={job} detail={job.claimed_by ?? "AWS Batch"} />
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </section>

      <section aria-labelledby="queue-heading" className="space-y-3">
        <h2 id="queue-heading" className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
          Cloud queue
        </h2>
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div>
              <div className="text-sm font-medium">
                AWS Batch GPU queue{" "}
                <Badge
                  variant="outline"
                  className={queueState === "ENABLED" ? "border-emerald-600/30 bg-emerald-100 text-emerald-900" : "border-amber-600/40 bg-amber-100 text-amber-900"}
                  data-testid="queue-state"
                >
                  {queueState}
                </Badge>
              </div>
              <p className="text-xs text-muted-foreground">
                The kill switch stops the cloud fallback. Local workers keep working either way.
              </p>
              {queueMessage ? (
                <p role="status" className="mt-1 text-xs">
                  {queueMessage}
                </p>
              ) : null}
            </div>
            <Button
              type="button"
              variant={queueState === "ENABLED" ? "destructive" : "default"}
              disabled={toggling || !overview}
              onClick={() => void toggleQueue()}
            >
              <Power className="h-4 w-4" />
              {toggling ? "Updating..." : queueState === "ENABLED" ? "Disable the cloud queue" : "Enable the cloud queue"}
            </Button>
          </CardContent>
        </Card>
      </section>

      <section aria-labelledby="costs-heading" className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 id="costs-heading" className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
            Costs
          </h2>
          <div className="flex gap-1" role="group" aria-label="Date range">
            {(["today", "7d", "30d"] as Range[]).map((option) => (
              <Button key={option} type="button" size="sm" variant={range === option ? "secondary" : "ghost"} onClick={() => setRange(option)}>
                {option === "today" ? "Today" : option === "7d" ? "7 days" : "30 days"}
              </Button>
            ))}
          </div>
        </div>
        <p className="text-xs text-muted-foreground">Modelled estimates from rate cards, not an AWS invoice.</p>

        <div className="grid gap-3 md:grid-cols-4">
          <Stat label="Completed" value={String(completed)} note="Local and cloud" testId="completed-count" />
          <Card>
            <CardContent className="p-4">
              <div className="mb-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">Local vs cloud</div>
              <DonutChart
                segments={[
                  { label: "Local", value: costs.total.local_job_count, color: "hsl(var(--primary))", testId: "donut-local-count" },
                  { label: "Cloud", value: costs.total.batch_job_count, color: "hsl(var(--muted-foreground))", testId: "donut-cloud-count" },
                ]}
                centerLabel={`${localShare}%`}
                centerSublabel="Local"
              />
            </CardContent>
          </Card>
          <Stat label="Cloud GPU cost" value={usd(costs.total.gpu_cost_usd)} note="Cloud job GPU hours" testId="gpu-cost" />
          <Stat label="Saved by local workers" value={usd(costs.total.avoided_cost_usd)} note="GPU hours avoided" testId="avoided-cost" />
        </div>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Daily breakdown</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            {costs.daily.length === 0 ? (
              <p className="p-4 text-sm text-muted-foreground">No cost data for this range.</p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Date</TableHead>
                    <TableHead>Site</TableHead>
                    <TableHead>GPU</TableHead>
                    <TableHead>Platform</TableHead>
                    <TableHead>Avoided</TableHead>
                    <TableHead className="text-right">Cloud</TableHead>
                    <TableHead className="text-right">Local</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {[...costs.daily]
                    .sort((a, b) => b.date.localeCompare(a.date))
                    .map((day) => (
                      <TableRow key={`${day.site_id}-${day.date}`}>
                        <TableCell className="font-mono text-xs">{day.date}</TableCell>
                        <TableCell className="font-mono text-xs">{day.site_id.slice(0, 8)}</TableCell>
                        <TableCell>{usd(day.gpu_cost_usd)}</TableCell>
                        <TableCell>{usd(day.platform_cost_usd)}</TableCell>
                        <TableCell>{usd(day.avoided_cost_usd)}</TableCell>
                        <TableCell className="text-right">{day.batch_job_count}</TableCell>
                        <TableCell className="text-right">{day.local_job_count}</TableCell>
                      </TableRow>
                    ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        {costs.reconciliation && costs.reconciliation.length > 0 ? (
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Reconciliation against the AWS bill</CardTitle>
              <CardDescription>
                Account-wide estimate against Cost Explorer spend (Batch and EC2 only). Cost Explorer cannot attribute spend to one site.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto p-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Date</TableHead>
                    <TableHead>Estimated</TableHead>
                    <TableHead>Actual</TableHead>
                    <TableHead>Variance</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {costs.reconciliation.map((row) => (
                    <TableRow key={row.date}>
                      <TableCell className="font-mono text-xs">{row.date}</TableCell>
                      <TableCell>{usd(row.estimated_gpu_cost_usd)}</TableCell>
                      <TableCell>{usd(row.actual_cost_usd)}</TableCell>
                      <TableCell>{usd(row.variance_usd)}</TableCell>
                      <TableCell>
                        <Badge variant={row.out_of_tolerance ? "destructive" : "outline"}>
                          {row.out_of_tolerance ? "Out of tolerance" : "Within tolerance"}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        ) : null}
      </section>
    </>
  );
}
