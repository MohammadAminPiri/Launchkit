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

export default function RegisterPage() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const { onSubmit, error, pending } = useSubmit(async (fields) => {
    await api("/auth/register", { body: fields });
    setSentTo(fields.email);
  });

  if (sentTo) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Check your inbox</CardTitle>
          <CardDescription>
            We sent a verification link to {sentTo}. Open it to activate your account.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Create your account</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="grid gap-4">
          <Field label="Email" name="email" type="email" autoComplete="email" required />
          <Field
            label="Password"
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
            required
          />
          <p className="-mt-2 text-sm text-muted-foreground">At least 8 characters.</p>
          <FormError error={error} />
          <Button type="submit" disabled={pending}>
            {pending ? "Creating account…" : "Create account"}
          </Button>
        </form>
      </CardContent>
      <CardFooter className="text-sm">
        <Link href="/login" className="underline underline-offset-4">
          Already have an account? Sign in
        </Link>
      </CardFooter>
    </Card>
  );
}
