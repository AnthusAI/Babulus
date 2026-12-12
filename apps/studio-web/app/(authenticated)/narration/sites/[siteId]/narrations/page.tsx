"use client";

import { useParams } from "next/navigation";
import { NarrationList } from "@/components/narration/narration-list";

export default function SiteNarrationsPage() {
  const { siteId } = useParams<{ siteId: string }>();
  return <NarrationList siteId={siteId} />;
}
