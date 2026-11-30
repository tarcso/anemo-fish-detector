import { Upload } from "lucide-react";

import { PhasePlaceholder } from "@/components/phase-placeholder";

export const metadata = { title: "Upload" };

export default function UploadPage() {
  return (
    <PhasePlaceholder
      title="Upload"
      phase={2}
      description="Upload underwater footage for review when this feature becomes available."
      icon={Upload}
    />
  );
}
