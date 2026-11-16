"use client";

import Link from "next/link";
import { useState } from "react";
import { Field, FormError } from "@/components/field";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { api } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

export default function ForgotPasswordPage() {
  const [sent, setSent] = useState(false);
  const { onSubmit, error, pending } = useSubmit(async (fields) => {
    await api("/auth/forgot-password", { body: fields });
    setSent(true);
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Reset your password</CardTitle>
        <CardDescription>
          {sent
            ? "If that email has an account, a reset link is on its way."
            : "Enter your email and we will send you a reset link."}
        </CardDescription>
      </CardHeader>
      {!sent && (
        <CardContent>
          <form onSubmit={onSubmit} className="grid gap-4">
            <Field label="Email" name="email" type="email" autoComplete="email" required />
            <FormError error={error} />
            <Button type="submit" disabled={pending}>
              {pending ? "Sending…" : "Send reset link"}
            </Button>
          </form>
        </CardContent>
      )}
      <CardFooter className="text-sm">
        <Link href="/login" className="underline underline-offset-4">
          Back to sign in
        </Link>
      </CardFooter>
    </Card>
  );
}
