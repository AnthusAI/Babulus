"use client";

import type { ReactNode } from "react";
import { AppLayout } from "@/components/app-layout";
import { NarrationShell } from "@/components/narration/narration-shell";

export default function NarrationLayout({ children }: { children: ReactNode }) {
  return (
    <AppLayout>
      <NarrationShell>{children}</NarrationShell>
    </AppLayout>
  );
}
