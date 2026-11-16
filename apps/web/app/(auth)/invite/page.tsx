"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { api, type ApiError } from "@/lib/api";
import { rememberOrg } from "@/lib/session";

// Landing page for the link in an invitation email: /invite?token=...
export default function InvitePage() {
  const token = useSearchParams().get("token") ?? "";
  const router = useRouter();
  const [error, setError] = useState<ApiError | null>(null);
  // An invite can be accepted once, so this must not run twice (React dev double-run).
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    api<{ org_id: string }>("/invites/accept", { body: { token } }).then(({ org_id }) => {
      rememberOrg(org_id); // open the dashboard on the organization just joined
      router.replace("/dashboard/team");
    }, setError);
  }, [token, router]);

  if (!error) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Accepting invitation…</CardTitle>
        </CardHeader>
      </Card>
    );
  }

  const signedOut = error.status === 401;
  const back = encodeURIComponent(`/invite?token=${token}`);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{signedOut ? "Sign in to accept" : "Invitation not accepted"}</CardTitle>
        <CardDescription role="alert">
          {signedOut
            ? "Sign in with the email address this invitation was sent to. No account yet? Create one with that address, then open the invitation link again."
            : error.message}
        </CardDescription>
      </CardHeader>
      <CardFooter className="justify-between text-sm">
        {signedOut ? (
          <>
            {/* A plain link (full page load) on purpose: Next.js would otherwise keep this
                page, with its "not signed in" result, and show it again after login
                instead of retrying the accept. */}
            <a href={`/login?next=${back}`} className="underline underline-offset-4">
              Sign in
            </a>
            <Link href="/register" className="underline underline-offset-4">
              Create account
            </Link>
          </>
        ) : (
          <Link href="/dashboard" className="underline underline-offset-4">
            Go to dashboard
          </Link>
        )}
      </CardFooter>
    </Card>
  );
}
