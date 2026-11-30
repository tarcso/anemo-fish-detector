import { Fish } from "lucide-react";

export function Brand() {
  return (
    <span className="inline-flex items-center gap-3 text-lg font-bold tracking-tight">
      <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground">
        <Fish aria-hidden="true" size={22} />
      </span>
      FishReview
    </span>
  );
}
