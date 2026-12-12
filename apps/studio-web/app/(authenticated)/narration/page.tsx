import type { Metadata } from "next";
import { NarrationSites } from "@/components/narration/narration-sites";

export const metadata: Metadata = {
  title: "Narration - Babulus",
  description: "Your organization's narration sites.",
};

export default function NarrationPage() {
  return <NarrationSites />;
}
