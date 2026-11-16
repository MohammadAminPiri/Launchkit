"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Field, FormError } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

export default function LoginPage() {
  const router = useRouter();
  // Where to go after signing in (e.g. back to an invitation). Only same-site paths
  // are accepted, so a crafted link cannot send a user to another website.
  const next = useSearchParams().get("next") ?? "";
  const destination = /^\/[^/\\]/.test(next) ? next : "/dashboard";
  const [email, setEmail] = useState("");
  const [resent, setResent] = useState(false);
  const { onSubmit, error, pending } = useSubmit(async (fields) => {
    setEmail(fields.email);
    setResent(false);
    await api("/auth/login", { body: fields });
    router.push(destination);
  });

  async function resend() {
    await api("/auth/resend-verification", { body: { email } }).catch(() => {});
    setResent(true);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Sign in</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="grid gap-4">
          <Field label="Email" name="email" type="email" autoComplete="email" required />
          <Field
            label="Password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
          />
          <FormError error={error} />
          {error?.code === "email_not_verified" &&
            (resent ? (
              <p className="text-sm text-muted-foreground">Verification email sent.</p>
            ) : (
              <Button type="button" variant="outline" onClick={resend}>
                Resend verification email
              </Button>
            ))}
          <Button type="submit" disabled={pending}>
            {pending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </CardContent>
      <CardFooter className="justify-between text-sm">
        <Link href="/forgot-password" className="underline underline-offset-4">
          Forgot password?
        </Link>
        <Link href="/register" className="underline underline-offset-4">
          Create account
        </Link>
      </CardFooter>
    </Card>
  );
}
