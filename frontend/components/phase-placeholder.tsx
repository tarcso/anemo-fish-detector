import type { LucideIcon } from "lucide-react";

export function PhasePlaceholder({
  title, phase, description, icon: Icon,
}: {
  title: string;
  phase: 2 | 3;
  description: string;
  icon: LucideIcon;
}) {
  return (
    <section>
      <h1 className="mb-5 text-3xl font-bold tracking-tight sm:text-4xl">{title}</h1>
      <div className="flex min-h-64 flex-col items-center justify-center rounded-2xl border border-border bg-card p-6 text-center sm:p-10">
        <span className="grid size-14 place-items-center rounded-xl bg-muted text-primary">
          <Icon aria-hidden="true" size={26} />
        </span>
        <h2 className="mt-5 text-lg font-semibold">Planned for Phase {phase}</h2>
        <p className="mt-2 max-w-sm text-sm leading-relaxed text-muted-foreground">{description}</p>
      </div>
    </section>
  );
}
