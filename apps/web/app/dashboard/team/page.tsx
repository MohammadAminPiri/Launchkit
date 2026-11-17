"use client";

import Link from "next/link";
import { useState } from "react";
import { Field, FormError, Select } from "@/components/field";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useApi } from "@/lib/use-api";
import { useSubmit } from "@/lib/use-submit";

type Role = "owner" | "member";
type Member = { user_id: string; email: string; role: Role };
type Invite = { id: string; email: string; role: Role; expires_at: string };

const ROLE_OPTIONS = (
  <>
    <option value="member">Member</option>
    <option value="owner">Owner</option>
  </>
);

export default function TeamPage() {
  const { me, org, reload: reloadSession } = useSession();
  const isOwner = org.role === "owner";
  const base = `/orgs/${org.org_id}`;
  const members = useApi<Member[]>(`${base}/members`);
  const invites = useApi<Invite[]>(isOwner ? `${base}/invites` : null); // owners only
  const [actionError, setActionError] = useState<ApiError | null>(null);

  /** Run one change (role, remove, revoke), then refresh everything it may affect. */
  async function change(path: string, options: { method: string; body?: unknown }) {
    setActionError(null);
    await api(path, options).catch(setActionError);
    members.reload();
    invites.reload();
    await reloadSession(); // my own role, or my membership, may have changed
  }

  /** Pro feature. The API enforces the plan (402); the UI only decides what to offer. */
  async function exportCsv() {
    setActionError(null);
    try {
      await api("/me"); // renews an expired session first; a file download cannot retry
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- file download, not a page
      window.location.assign(`/api${base}/members/export.csv`);
    } catch (e) {
      setActionError(e as ApiError);
    }
  }

  const invite = useSubmit(async (fields) => {
    await api(`${base}/invites`, { body: fields });
    invites.reload();
  });

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Team</h1>
      <FormError error={members.error ?? actionError} />

      <Card>
        <CardHeader>
          <CardTitle>Members</CardTitle>
          <CardAction>
            {org.plan === "pro" ? (
              <Button variant="outline" size="sm" onClick={exportCsv}>
                Export CSV
              </Button>
            ) : (
              // Locked state for a paid feature: say what it is and where to get it.
              <Button asChild variant="outline" size="sm">
                <Link href="/dashboard/billing">Export CSV (Pro plan)</Link>
              </Button>
            )}
          </CardAction>
        </CardHeader>
        <CardContent>
          <ul className="divide-y">
            {members.data?.map((member) => {
              const isMe = member.user_id === me.id;
              return (
                <li key={member.user_id} className="flex flex-wrap items-center gap-3 py-3">
                  <span className="min-w-0 flex-1 truncate">
                    {member.email}
                    {isMe && <span className="text-muted-foreground"> (you)</span>}
                  </span>
                  {isOwner ? (
                    <Select
                      aria-label={`Role of ${member.email}`}
                      value={member.role}
                      onChange={(event) =>
                        change(`${base}/members/${member.user_id}`, {
                          method: "PATCH",
                          body: { role: event.target.value },
                        })
                      }
                    >
                      {ROLE_OPTIONS}
                    </Select>
                  ) : (
                    <span className="text-sm text-muted-foreground capitalize">{member.role}</span>
                  )}
                  {(isOwner || isMe) && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        confirm(isMe ? `Leave ${org.name}?` : `Remove ${member.email}?`) &&
                        change(`${base}/members/${member.user_id}`, { method: "DELETE" })
                      }
                    >
                      {isMe ? "Leave" : "Remove"}
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        </CardContent>
      </Card>

      {isOwner && (
        <Card>
          <CardHeader>
            <CardTitle>Invite people</CardTitle>
            <CardDescription>
              They get an email with a link that is valid for 7 days.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4">
            <form onSubmit={invite.onSubmit} className="flex flex-wrap items-end gap-3">
              <div className="min-w-48 flex-1">
                <Field label="Email" name="email" type="email" required />
              </div>
              <Select name="role" aria-label="Role" defaultValue="member">
                {ROLE_OPTIONS}
              </Select>
              <Button type="submit" disabled={invite.pending}>
                {invite.pending ? "Sending…" : "Send invite"}
              </Button>
            </form>
            <FormError error={invite.error} />
            {!!invites.data?.length && (
              <ul className="divide-y">
                {invites.data.map((pending) => (
                  <li key={pending.id} className="flex flex-wrap items-center gap-3 py-3">
                    <span className="min-w-0 flex-1 truncate">{pending.email}</span>
                    <span className="text-sm text-muted-foreground">
                      {pending.role}, expires {new Date(pending.expires_at).toLocaleDateString()}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => change(`${base}/invites/${pending.id}`, { method: "DELETE" })}
                    >
                      Revoke
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      )}
    </>
  );
}
