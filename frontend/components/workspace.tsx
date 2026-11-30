"use client";

import { signOut } from "firebase/auth";
import { Film, LoaderCircle, LogOut, Upload } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { ApiStatus } from "@/components/api-status";
import { useAuth } from "@/components/auth-provider";
import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { authErrorMessage } from "@/lib/auth-errors";
import { cn } from "@/lib/utils";

const navigation = [
  { href: "/app/upload", label: "Upload", icon: Upload },
  { href: "/app/library", label: "Video Library", icon: Film },
];

export function Workspace({ children }: { children: ReactNode }) {
  const state = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const shouldRedirect = state.status === "unavailable" ||
    (state.status === "ready" && state.user === null);

  useEffect(() => {
    if (shouldRedirect) router.replace("/login");
  }, [router, shouldRedirect]);

  async function logout() {
    if (state.status !== "ready") return;
    setBusy(true);
    setError("");
    try {
      await signOut(state.auth);
    } catch (error) {
      setError(authErrorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  if (state.status !== "ready" || !state.user) {
    return (
      <main className="grid min-h-dvh place-items-center p-6">
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <LoaderCircle aria-hidden="true" className="animate-spin" size={16} />
          {shouldRedirect ? "Opening sign in…" : "Restoring your session…"}
        </p>
      </main>
    );
  }

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16rem_1fr]">
      <header className="flex min-w-0 flex-col gap-4 border-b border-border bg-card px-5 py-4 sm:px-8 lg:min-h-dvh lg:border-r lg:border-b-0 lg:px-5 lg:py-7">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-4 lg:contents">
          <Link href="/app" aria-label="FishReview home"><Brand /></Link>
          <div className="flex min-w-0 flex-wrap items-center gap-2 lg:order-last lg:mt-auto lg:grid lg:gap-3 lg:border-t lg:border-border lg:pt-4">
            <span className="text-sm break-all text-muted-foreground">{state.user.email}</span>
            <Button variant="outline" onClick={logout} disabled={busy} className="w-fit">
              <LogOut aria-hidden="true" size={16} /> Log out
            </Button>
            {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
          </div>
        </div>
        <nav aria-label="Workspace" className="flex flex-wrap gap-2 lg:mt-6 lg:flex-col">
          {navigation.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              aria-current={pathname === href ? "page" : undefined}
              className={cn(
                "flex min-h-10 items-center gap-2 rounded-lg px-3 text-sm font-semibold hover:bg-muted",
                pathname === href ? "bg-muted text-primary" : "text-muted-foreground",
              )}
            >
              <Icon aria-hidden="true" size={18} />
              {label}
            </Link>
          ))}
        </nav>
      </header>

      <main className="mx-auto w-full min-w-0 max-w-6xl px-5 py-8 sm:px-8 lg:px-12 lg:py-12">
        <div className="mb-6 flex justify-end border-b border-border pb-4 lg:mb-8">
          <ApiStatus key={state.user.uid} user={state.user} />
        </div>
        {children}
      </main>
    </div>
  );
}
