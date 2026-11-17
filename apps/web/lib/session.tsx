"use client";

import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api";

export type Membership = {
  org_id: string;
  name: string;
  slug: string;
  role: "owner" | "member";
  plan: "free" | "pro";
};
export type Me = { id: string; email: string; memberships: Membership[] };

type Session = {
  me: Me;
  /** The organization the dashboard is currently showing. */
  org: Membership;
  selectOrg: (orgId: string) => void;
  /** Re-fetch /me, e.g. after renaming the org or changing a role. */
  reload: () => Promise<void>;
};

const SessionContext = createContext<Session | null>(null);
const ORG_KEY = "launchkit.orgId";

/** Remember which organization to show on the next visit (also used by /invite). */
export function rememberOrg(orgId: string) {
  try {
    localStorage.setItem(ORG_KEY, orgId);
  } catch {
    // Storage can be blocked (private mode); the first organization is shown instead.
  }
}

function rememberedOrg(): string | null {
  try {
    return localStorage.getItem(ORG_KEY);
  } catch {
    return null;
  }
}

/**
 * Go to /login with a full page load, not a client-side navigation. Next.js keeps
 * visited pages mounted in the background; a full load throws all of that away, so
 * nothing from this session (names, team lists) can flash up for the next person
 * who signs in on the same browser tab. Use this for sign out and account deletion.
 */
export function leaveSession() {
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full load is the point
  window.location.assign("/login");
}

/**
 * Wraps the dashboard. Loads the signed-in user once and sends visitors without a
 * session to /login. This is a convenience for the UI only: the API enforces
 * authentication and organization membership on every request.
 */
export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [orgId, setOrgId] = useState<string | null>(null);

  const reload = useCallback(() => api<Me>("/me").then(setMe, leaveSession), []);
  useEffect(() => {
    reload();
  }, [reload]);

  if (!me) return null;

  const wanted = orgId ?? rememberedOrg();
  const org = me.memberships.find((m) => m.org_id === wanted) ?? me.memberships[0];
  if (!org) {
    // Possible after handing over ownership and leaving every organization.
    return (
      <main className="flex flex-1 items-center justify-center p-6 text-center text-muted-foreground">
        You are not a member of any organization. Ask an owner to invite {me.email}.
      </main>
    );
  }

  const selectOrg = (id: string) => {
    rememberOrg(id);
    setOrgId(id);
  };
  return <SessionContext value={{ me, org, selectOrg, reload }}>{children}</SessionContext>;
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession must be used inside the dashboard layout");
  return session;
}
