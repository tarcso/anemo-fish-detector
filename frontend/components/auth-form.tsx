"use client";

import { FirebaseError } from "firebase/app";
import { createUserWithEmailAndPassword, sendPasswordResetEmail, signInWithEmailAndPassword } from "firebase/auth";
import { ArrowRight, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { authErrorMessage } from "@/lib/auth-errors";
import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const copy = {
  login: {
    title: "Sign in",
    description: "Access your FishReview workspace.",
    action: "Sign in",
  },
  register: {
    title: "Create an account",
    description: "Get started with your FishReview workspace.",
    action: "Create account",
  },
  reset: {
    title: "Reset your password",
    description: "Enter your account email to request a password reset link.",
    action: "Send reset link",
  },
};

const resetConfirmation = "If an account exists for this email address, you’ll receive a password reset link.";

export function AuthForm({ mode }: { mode: keyof typeof copy }) {
  const { title, description, action } = copy[mode];
  const state = useAuth();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);

  const user = state.status === "ready" ? state.user : null;
  useEffect(() => {
    if (user) router.replace("/app");
  }, [router, user]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (state.status !== "ready" || busy) return;

    const data = new FormData(event.currentTarget);
    const email = String(data.get("email")).trim();
    const password = String(data.get("password") ?? "");
    setBusy(true);
    setError("");

    try {
      if (mode === "register") {
        await createUserWithEmailAndPassword(state.auth, email, password);
      } else if (mode === "reset") {
        await sendPasswordResetEmail(state.auth, email);
        setSent(true);
      } else {
        await signInWithEmailAndPassword(state.auth, email, password);
      }
    } catch (error) {
      if (mode === "reset" && error instanceof FirebaseError && error.code === "auth/user-not-found") {
        setSent(true);
      } else {
        setError(authErrorMessage(error));
      }
    } finally {
      setBusy(false);
    }
  }

  if (user) return <p role="status" className="text-muted-foreground">Opening your workspace…</p>;

  const disabled = state.status !== "ready" || busy;
  const linkStyle = "font-semibold text-primary underline-offset-4 hover:underline";

  return (
    <div className="w-full max-w-sm">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{title}</h1>
      <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{description}</p>

      {state.status === "unavailable" && (
        <p className="mt-5 rounded-lg border border-border bg-muted p-3 text-sm" role="alert">
          Firebase Authentication is unavailable. Reload the page to retry. If the problem persists, check the frontend Firebase settings and restart the app.
        </p>
      )}

      {sent ? (
        <p role="status" className="mt-7 rounded-lg border border-border bg-muted p-4 text-sm">
          {resetConfirmation}
        </p>
      ) : (
        <form onSubmit={submit} className="mt-7 space-y-5" aria-busy={busy}>
          <div className="space-y-2">
            <label className="block text-sm font-semibold" htmlFor="email">Email address</label>
            <Input id="email" name="email" type="email" autoComplete="email" required disabled={disabled} />
          </div>

          {mode !== "reset" && (
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-3 text-sm">
                <label className="font-semibold" htmlFor="password">Password</label>
                {mode === "login" && <Link className={linkStyle} href="/reset-password">Forgot password?</Link>}
              </div>
              <Input
                id="password"
                name="password"
                type="password"
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                minLength={mode === "register" ? 6 : undefined}
                aria-describedby={mode === "register" ? "password-hint" : undefined}
                required
                disabled={disabled}
              />
              {mode === "register" && (
                <p id="password-hint" className="text-xs text-muted-foreground">Use at least 6 characters.</p>
              )}
            </div>
          )}

          {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
          <Button type="submit" className="min-h-11 w-full" disabled={disabled}>
            {action}
            {busy ? <LoaderCircle aria-hidden="true" size={16} className="animate-spin" /> :
              <ArrowRight aria-hidden="true" size={16} />}
          </Button>
        </form>
      )}

      <p className="mt-7 text-sm text-muted-foreground">
        {mode === "login" ? (
          <>New to FishReview? <Link className={linkStyle} href="/register">Create an account</Link></>
        ) : (
          <Link className={linkStyle} href="/login">Back to sign in</Link>
        )}
      </p>
    </div>
  );
}
