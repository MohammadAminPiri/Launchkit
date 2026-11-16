"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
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

export default function ResetPasswordPage() {
  const token = useSearchParams().get("token") ?? "";
  const [done, setDone] = useState(false);
  const { onSubmit, error, pending } = useSubmit(async (fields) => {
    await api("/auth/reset-password", { body: { token, password: fields.password } });
    setDone(true);
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Choose a new password</CardTitle>
        {done && (
          <CardDescription>
            Password changed. You have been signed out on all devices.
          </CardDescription>
        )}
      </CardHeader>
      {!done && (
        <CardContent>
          <form onSubmit={onSubmit} className="grid gap-4">
            <Field
              label="New password"
              name="password"
              type="password"
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              required
            />
            <FormError error={error} />
            <Button type="submit" disabled={pending}>
              {pending ? "Saving…" : "Set new password"}
            </Button>
          </form>
        </CardContent>
      )}
      <CardFooter className="text-sm">
        <Link href={done ? "/login" : "/forgot-password"} className="underline underline-offset-4">
          {done ? "Sign in" : "Request a new link"}
        </Link>
      </CardFooter>
    </Card>
  );
}
