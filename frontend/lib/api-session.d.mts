import type { User } from "firebase/auth";

export function resolveApiUrl(value: string | undefined, pageHostname: string): string | null;
export function resolveAnalysisApiUrl(value: string | undefined, fallback: string | undefined, pageHostname: string): string | null;
export function checkApiSession(
  value: string | undefined,
  pageHostname: string,
  user: Pick<User, "getIdToken">,
  refresh: boolean,
  signal: AbortSignal,
): Promise<"configuration" | "verified" | "unauthorized" | "unavailable">;
