"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, Cloud, CloudOff, Copy, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { SiteDetail } from "@/lib/narration/api";
import { canChangeCloudSwitch } from "@/lib/narration/access";
import { formatEmbedSnippet } from "@/lib/narration/embed";
import { NARRATION_VOICES } from "@/lib/narration/voices";
import { useNarration } from "./narration-context";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1 text-xs font-medium uppercase tracking-wider text-muted-foreground">{label}</div>
      {children}
    </div>
  );
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        } catch {
          setCopied(false);
        }
      }}
    >
      {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
      {copied ? "Copied" : label}
    </Button>
  );
}

/** One site: its key, embed snippet, allowed origins, voice and the cloud switch. */
export function SiteDetailView({ siteId }: { siteId: string }) {
  const { api, apiUrl, isOperator } = useNarration();
  const [site, setSite] = useState<SiteDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [originsText, setOriginsText] = useState("");
  const [voice, setVoice] = useState("");
  const [cloudAccount, setCloudAccount] = useState("");
  const [busy, setBusy] = useState(false);

  const adopt = useCallback((next: SiteDetail) => {
    setSite(next);
    setOriginsText(next.allowed_origins.join("\n"));
    setVoice(next.voice_id);
    setCloudAccount(next.account_id ?? next.org_id ?? "");
  }, []);

  useEffect(() => {
    api
      .getSite(siteId)
      .then(adopt)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load the site."));
  }, [api, siteId, adopt]);

  async function run(action: () => Promise<void>, done: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(done);
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work.");
    } finally {
      setBusy(false);
    }
  }

  function saveSettings(event: FormEvent) {
    event.preventDefault();
    const origins = originsText
      .split(/[\s,]+/)
      .map((origin) => origin.trim())
      .filter(Boolean);
    void run(async () => adopt(await api.updateSite(siteId, { allowed_origins: origins, voice_id: voice })), "Saved.");
  }

  if (!site) {
    return error ? (
      <p role="alert" className="text-sm text-destructive">
        {error}
      </p>
    ) : (
      <p className="text-sm text-muted-foreground">Loading site...</p>
    );
  }

  const snippet = formatEmbedSnippet({ siteKey: site.site_key, apiUrl, voiceId: site.voice_id });
  const mayChangeCloud = canChangeCloudSwitch(isOperator);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <Link href="/narration" className="text-xs text-muted-foreground hover:text-foreground">
            All sites
          </Link>
          <h1 className="text-lg font-semibold font-heading">{site.label}</h1>
        </div>
        <Button asChild variant="outline">
          <Link href={`/narration/sites/${encodeURIComponent(site.site_id)}/narrations`}>Narrations</Link>
        </Button>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="text-sm text-muted-foreground">
          {notice}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add it to your pages</CardTitle>
          <CardDescription>Paste this once into every page that should have narration.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Field label="Site key">
            <div className="flex items-center gap-2">
              <code className="flex-1 break-all rounded-md bg-muted px-3 py-2 text-xs" data-testid="site-key">
                {site.site_key}
              </code>
              <CopyButton text={site.site_key} label="Copy key" />
            </div>
          </Field>
          <Field label="Embed snippet">
            <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-md bg-muted p-3 text-xs" data-testid="embed-snippet">
              {snippet}
            </pre>
            <p className="mt-2 text-xs text-muted-foreground">
              Each page's title and its site's host are used as the narration's name and byline. To set them for one page,
              add <code className="rounded bg-muted px-1 py-0.5 font-mono text-foreground">data-babulus-name</code> and{" "}
              <code className="rounded bg-muted px-1 py-0.5 font-mono text-foreground">data-babulus-byline</code>.
            </p>
            <div className="mt-2">
              <CopyButton text={snippet} label="Copy snippet" />
            </div>
          </Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Settings</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={saveSettings} className="space-y-4">
            <Field label="Allowed origins">
              <textarea
                aria-label="Allowed origins"
                value={originsText}
                onChange={(event) => setOriginsText(event.target.value)}
                rows={3}
                placeholder="https://example.com"
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              />
              <p className="mt-1 text-xs text-muted-foreground">
                One per line, like https://example.com. Browsers on any other origin are refused.
              </p>
            </Field>
            <Field label="Voice">
              <select
                aria-label="Voice"
                value={voice}
                onChange={(event) => setVoice(event.target.value)}
                className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
              >
                {NARRATION_VOICES.some((option) => option.id === voice) ? null : <option value={voice}>{voice}</option>}
                {NARRATION_VOICES.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </Field>
            <Button type="submit" disabled={busy}>
              Save settings
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            Cloud generation
            <Badge variant="outline" className="gap-1" data-testid="cloud-state">
              {site.cloud_enabled ? <Cloud className="h-3 w-3" /> : <CloudOff className="h-3 w-3" />}
              {site.cloud_enabled ? "On" : "Off"}
            </Badge>
          </CardTitle>
          <CardDescription>
            Narrations are generated on a local GPU worker first. Cloud generation is only the fallback when no local
            worker picks a narration up in time.
            {mayChangeCloud ? "" : " An operator turns this on, because it costs money."}
          </CardDescription>
        </CardHeader>
        {mayChangeCloud ? (
          <CardContent className="space-y-3">
            <Field label="Billing Account UUID">
              <Input aria-label="Billing Account UUID" value={cloudAccount} onChange={(event) => setCloudAccount(event.target.value)} className="font-mono text-xs" />
            </Field>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() =>
                  void run(async () => adopt(await api.setSiteCloud(siteId, true, cloudAccount.trim())), "Cloud generation is on.")
                }
              >
                {site.cloud_enabled ? "Save account" : "Turn on"}
              </Button>
              {site.cloud_enabled ? (
                <Button type="button" variant="outline" disabled={busy} onClick={() => void run(async () => adopt(await api.setSiteCloud(siteId, false)), "Cloud generation is off.")}>
                  Turn off
                </Button>
              ) : null}
            </div>
          </CardContent>
        ) : null}
      </Card>

      <div>
        <Button
          type="button"
          variant="outline"
          className="text-destructive"
          disabled={busy}
          onClick={() => {
            if (!window.confirm("Revoke this site's key? Pages that use it stop getting narration. This cannot be undone.")) return;
            void run(async () => {
              await api.revokeSite(siteId);
              window.location.assign("/narration");
            }, "Revoked.");
          }}
        >
          <Trash2 className="h-4 w-4" />
          Revoke key
        </Button>
      </div>
    </>
  );
}
