"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useUrlToken } from "@/lib/url-token";

export default function VerifyEmailPage() {
  const token = useUrlToken();
  const [state, setState] = useState<"checking" | "verified" | "failed">("checking");

  // Verifying twice is harmless on the server, so React's dev double-run is fine.
  useEffect(() => {
    if (token === null) return; // not in the browser yet
    api("/auth/verify-email", { body: { token } }).then(
      () => setState("verified"),
      () => setState("failed"),
    );
  }, [token]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {state === "checking" && "Verifying your email…"}
          {state === "verified" && "Email verified"}
          {state === "failed" && "This link did not work"}
        </CardTitle>
        <CardDescription aria-live="polite">
          {state === "verified" && "Your account is active. You can sign in now."}
          {state === "failed" &&
            "The link is invalid or has expired. Sign in to request a new one."}
        </CardDescription>
      </CardHeader>
      {state !== "checking" && (
        <CardFooter className="text-sm">
          <Link href="/login" className="underline underline-offset-4">
            Go to sign in
          </Link>
        </CardFooter>
      )}
    </Card>
  );
}
