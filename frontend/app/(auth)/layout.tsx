import type { ReactNode } from "react";

import { Brand } from "@/components/brand";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[100rem] flex-col bg-card lg:grid lg:grid-cols-[1fr_1fr]">
      <div className="water-panel relative flex flex-col overflow-hidden px-6 py-5 text-white sm:px-9 lg:min-h-dvh lg:justify-between lg:px-12 lg:py-11">
        <div className="depth-contours hidden lg:block" aria-hidden="true" />
        <div><Brand /></div>
        <p className="hidden max-w-md py-4 text-5xl leading-[1.1] font-bold tracking-tight lg:block xl:text-6xl">
          A workspace for reviewing underwater video.
        </p>
      </div>
      <div className="flex flex-1 items-center justify-center px-6 py-12 sm:px-12">{children}</div>
    </main>
  );
}
