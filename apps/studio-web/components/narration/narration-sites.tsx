"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Cloud, CloudOff, Globe, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { Site } from "@/lib/narration/api";
import { voiceLabel } from "@/lib/narration/voices";
import { useNarration } from "./narration-context";

/** The Narration home: the organization's sites, and a form to add one. */
export function NarrationSites() {
  const { api, orgId, orgName } = useNarration();
  const [sites, setSites] = useState<Site[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    try {
      setSites(await api.listSites(orgId));
      setError(null);
    } catch (err) {
      setSites([]);
      setError(err instanceof Error ? err.message : "Could not load sites.");
    }
  }, [api, orgId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: FormEvent) {
    event.preventDefault();
    const name = label.trim();
    if (!name) return;
    setCreating(true);
    setError(null);
    try {
      const site = await api.createSite({ label: name, orgId });
      setLabel("");
      // The key is on the site page, so go there to copy it and set the origins.
      window.location.assign(`/narration/sites/${encodeURIComponent(site.site_id)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the site.");
      setCreating(false);
    }
  }

  return (
    <>
      <div>
        <h1 className="text-lg font-semibold font-heading">Narration sites</h1>
        <p className="text-sm text-muted-foreground">
          Each site is a place {orgName} publishes narrated pages. A site has a key you paste into the page, and the
          origins that may use it.
        </p>
      </div>

      <form onSubmit={create} className="flex flex-wrap items-end gap-2" aria-label="Add a site">
        <div className="min-w-[240px] flex-1">
          <label htmlFor="site-label" className="mb-1 block text-xs font-medium uppercase tracking-wider text-muted-foreground">
            New site name
          </label>
          <Input id="site-label" value={label} onChange={(event) => setLabel(event.target.value)} placeholder="Example blog" disabled={creating} />
        </div>
        <Button type="submit" disabled={creating || !label.trim()}>
          <Plus className="h-4 w-4" />
          {creating ? "Adding..." : "Add site"}
        </Button>
      </form>

      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}

      {sites === null ? (
        <p className="text-sm text-muted-foreground">Loading sites...</p>
      ) : sites.length === 0 ? (
        <p className="text-sm text-muted-foreground" data-testid="no-sites">
          No sites yet. Add one above to get a key and an embed snippet.
        </p>
      ) : (
        <ul className="grid gap-2" aria-label="Sites">
          {sites.map((site) => (
            <li key={site.site_id}>
              <Link href={`/narration/sites/${encodeURIComponent(site.site_id)}`} className="block">
                <Card className="transition-colors hover:bg-accent/50">
                  <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0 py-3">
                    <CardTitle className="flex items-center gap-2 text-sm font-medium leading-none">
                      <Globe className="h-4 w-4 text-muted-foreground" />
                      {site.label}
                    </CardTitle>
                    <div className="flex items-center gap-2">
                      {site.disabled ? <Badge variant="destructive">Disabled</Badge> : null}
                      <Badge variant="outline" className="gap-1">
                        {site.cloud_enabled ? <Cloud className="h-3 w-3" /> : <CloudOff className="h-3 w-3" />}
                        {site.cloud_enabled ? "Cloud on" : "Cloud off"}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="pb-3 text-xs text-muted-foreground">
                    Voice: {voiceLabel(site.voice_id)} · Created {new Date(site.created_at).toLocaleDateString()}
                  </CardContent>
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
