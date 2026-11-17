"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { api, type ApiError } from "@/lib/api";
import { rememberOrg } from "@/lib/session";
import { useUrlToken } from "@/lib/url-token";

// While the visitor signs in, the invitation token waits here (this tab only) instead
// of travelling through the login page's URL, where it would be logged.
const PENDING_INVITE = "launchkit.pendingInvite";

// Landing page for the link in an invitation email: /invite#token=...
export default function InvitePage() {
  const urlToken = useUrlToken();
  const router = useRouter();
  const [error, setError] = useState<ApiError | null>(null);
  // An invite can be accepted once, so this must not run twice (React dev double-run).
  const started = useRef(false);

  useEffect(() => {
    if (urlToken === null || started.current) return; // not in the browser yet / already ran
    started.current = true;
    const token = urlToken || sessionStorage.getItem(PENDING_INVITE) || "";
    api<{ org_id: string }>("/invites/accept", { body: { token } }).then(
      ({ org_id }) => {
        sessionStorage.removeItem(PENDING_INVITE);
        rememberOrg(org_id); // open the dashboard on the organization just joined
        router.replace("/dashboard/team");
      },
      (e: ApiError) => {
        if (e.status === 401) sessionStorage.setItem(PENDING_INVITE, token);
        setError(e);
      },
    );
  }, [urlToken, router]);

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
            <a href="/login?next=/invite" className="underline underline-offset-4">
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
