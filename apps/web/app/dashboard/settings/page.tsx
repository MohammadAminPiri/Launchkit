"use client";

import { Field, FormError } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { leaveSession, useSession } from "@/lib/session";
import { useSubmit } from "@/lib/use-submit";

export default function SettingsPage() {
  const { org, reload } = useSession();
  const isOwner = org.role === "owner";

  const rename = useSubmit(async (fields) => {
    await api(`/orgs/${org.org_id}`, { method: "PATCH", body: fields });
    await reload(); // the sidebar shows the name too
  });

  const deleteAccount = useSubmit(async (fields) => {
    await api("/me", { method: "DELETE", body: fields });
    leaveSession();
  });

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>

      <Card>
        <CardHeader>
          <CardTitle>Organization</CardTitle>
          {!isOwner && <CardDescription>Only an owner can change these settings.</CardDescription>}
        </CardHeader>
        <CardContent>
          {/* key: show the saved name again after a rename or an org switch */}
          <form key={org.name} onSubmit={rename.onSubmit} className="grid gap-4">
            <Field
              label="Name"
              name="name"
              defaultValue={org.name}
              maxLength={100}
              disabled={!isOwner}
              required
            />
            <FormError error={rename.error} />
            {isOwner && (
              <Button type="submit" disabled={rename.pending} className="justify-self-start">
                {rename.pending ? "Saving…" : "Save"}
              </Button>
            )}
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Delete account</CardTitle>
          <CardDescription>
            Permanently deletes your account and every organization where you are the only
            member. This cannot be undone. If you are the only owner of an organization that
            has other members, make one of them an owner first.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={deleteAccount.onSubmit} className="grid gap-4">
            <Field
              label="Confirm with your password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
            />
            <FormError error={deleteAccount.error} />
            <Button
              type="submit"
              variant="destructive"
              disabled={deleteAccount.pending}
              className="justify-self-start"
            >
              {deleteAccount.pending ? "Deleting…" : "Delete my account"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </>
  );
}
