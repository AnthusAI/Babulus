"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { narrationNavigation } from "@/lib/narration/access";
import { UserNav } from "@/components/user-nav";
import { NarrationProvider, useNarration } from "./narration-context";

function Header() {
  const { isOperator, orgName } = useNarration();
  const pathname = usePathname();
  return (
    <header className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-4 border-b bg-card px-4 py-0.5">
      <Link href="/dashboard" className="text-sm font-medium font-heading text-muted-foreground hover:text-foreground">
        Babulus
      </Link>
      <nav aria-label="Narration" className="flex items-center gap-1">
        <span className="mr-2 hidden text-sm font-medium sm:inline">Narration</span>
        {narrationNavigation(isOperator).map((item) => {
          const active = item.href === "/narration" ? pathname.startsWith("/narration") && !pathname.startsWith("/narration/operations") : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm transition-colors",
                active ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:text-foreground"
              )}
            >
              {item.label}
            </Link>
          );
        })}
        <span className="ml-3 hidden truncate text-xs text-muted-foreground md:inline" data-testid="org-name">
          {orgName}
        </span>
      </nav>
      <UserNav />
    </header>
  );
}

export function NarrationShell({ children }: { children: ReactNode }) {
  return (
    <NarrationProvider>
      <div className="flex h-full flex-col">
        <Header />
        <div className="flex-1 overflow-auto bg-muted/10">
          <div className="mx-auto w-full max-w-5xl space-y-4 p-4">{children}</div>
        </div>
      </div>
    </NarrationProvider>
  );
}
