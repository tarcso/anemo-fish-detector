"use client";

import type { User } from "firebase/auth";
import { CircleAlert, CircleCheck, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { checkApiSession } from "@/lib/api-session.mjs";

type Connection = "checking" | "verified" | "unauthorized" | "unavailable" | "configuration";

export function ApiStatus({ user }: { user: User }) {
  const [connection, setConnection] = useState<Connection>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function verifySession() {
      const result = await checkApiSession(
        process.env.NEXT_PUBLIC_API_URL, window.location.hostname, user, attempt > 0, controller.signal,
      );
      if (!controller.signal.aborted) setConnection(result);
    }

    void verifySession();
    return () => controller.abort();
  }, [attempt, user]);

  const failed = connection === "unavailable" || connection === "unauthorized" || connection === "configuration";
  const Icon = connection === "checking" ? LoaderCircle : failed ? CircleAlert : CircleCheck;

  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
      <p role="status" className="flex items-center gap-2">
        <Icon size={16} aria-hidden="true" className={connection === "checking" ? "animate-spin" : ""} />
        {{
          checking: "Checking API session…",
          verified: "API session verified",
          unauthorized: "API session rejected. Retry to refresh your session, or log out and sign in again.",
          configuration: "API URL is missing or unsafe. Set NEXT_PUBLIC_API_URL to an HTTPS URL (HTTP is allowed only for local development on loopback) and rebuild the frontend.",
          unavailable: "API unavailable",
        }[connection]}
      </p>
      {failed && connection !== "configuration" && (
        <Button
          variant="outline"
          className="min-h-8 px-2.5 text-xs"
          onClick={() => {
            setConnection("checking");
            setAttempt(attempt + 1);
          }}
        >
          Retry
        </Button>
      )}
    </div>
  );
}
