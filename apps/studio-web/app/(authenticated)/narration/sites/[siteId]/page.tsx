"use client";

import { useParams } from "next/navigation";
import { SiteDetailView } from "@/components/narration/site-detail";

export default function SitePage() {
  const { siteId } = useParams<{ siteId: string }>();
  return <SiteDetailView siteId={siteId} />;
}
