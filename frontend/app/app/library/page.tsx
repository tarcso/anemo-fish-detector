import { Film } from "lucide-react";

import { PhasePlaceholder } from "@/components/phase-placeholder";

export const metadata = { title: "Video Library" };

export default function LibraryPage() {
  return (
    <PhasePlaceholder
      title="Video Library"
      phase={3}
      description="Browse and review footage when the video library becomes available."
      icon={Film}
    />
  );
}
