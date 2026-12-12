"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useOrgs } from "@/lib/use-org-data";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Building2 } from "lucide-react";
import { UserNav } from "./user-nav";

export function StudioDashboard() {
  const router = useRouter();
  const { orgs, loading: orgsLoading } = useOrgs();

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center px-4 py-0.5 border-b bg-card">
        <div className="text-sm font-medium font-heading text-muted-foreground">Babulus</div>
        <nav aria-label="Areas" className="flex items-center justify-center">
          <Link href="/narration" className="rounded-md px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground">
            Narration
          </Link>
        </nav>
        <UserNav />
      </div>

      {/* Content Area */}
      <div className="flex-1 overflow-auto p-0 bg-muted/10">
        {orgsLoading ? (
          <div className="p-8 flex justify-center text-muted-foreground">
            Loading Accounts...
          </div>
        ) : orgs.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full gap-4 p-8">
            <h2 className="text-xl font-semibold">Welcome to Babulus Studio</h2>
            <p className="text-muted-foreground text-center max-w-md">
              You are signed in, but Babulus is not turned on for any
              of your Accounts. An Anthus operator has to turn it on, then
              you can sign in again.
            </p>
          </div>
        ) : (
          <div className="space-y-2 p-3">
            <div className="flex items-center justify-between h-8">
              <h3 className="text-xs uppercase tracking-wider text-muted-foreground font-medium">Accounts</h3>
            </div>

            <div className="grid gap-2">
              {orgs.map((org) => (
                <Card
                  key={org.id}
                  className="cursor-pointer transition-colors hover:bg-accent/50"
                  onClick={() => router.push(`/organizations/${org.id}`)}
                >
                  <CardHeader className="py-2 pr-2 pl-0 flex flex-row items-center gap-2 space-y-0">
                    <Building2 className="h-4 w-4 text-muted-foreground" />
                    <CardTitle className="text-sm font-medium leading-none">
                      {org.name}
                    </CardTitle>
                  </CardHeader>
                </Card>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
