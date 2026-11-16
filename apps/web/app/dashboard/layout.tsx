"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, Suspense } from "react";
import { Select } from "@/components/field";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { leaveSession, SessionProvider, useSession } from "@/lib/session";

// Add a dashboard page: create app/dashboard/<name>/page.tsx and list it here.
const NAV = [
  { href: "/dashboard", label: "Overview" },
  { href: "/dashboard/team", label: "Team" },
  { href: "/dashboard/billing", label: "Billing" },
  { href: "/dashboard/settings", label: "Settings" },
];

function Sidebar() {
  const { me, org, selectOrg } = useSession();
  const pathname = usePathname();

  async function signOut() {
    await api("/auth/logout", { method: "POST" });
    leaveSession();
  }

  return (
    <aside className="flex shrink-0 flex-col gap-4 border-b p-4 md:w-60 md:border-r md:border-b-0">
      <Link href="/dashboard" className="text-lg font-semibold tracking-tight">
        LaunchKit
      </Link>
      <Select
        aria-label="Organization"
        value={org.org_id}
        onChange={(event) => selectOrg(event.target.value)}
      >
        {me.memberships.map((m) => (
          <option key={m.org_id} value={m.org_id}>
            {m.name}
          </option>
        ))}
      </Select>
      <nav aria-label="Dashboard" className="flex gap-1 md:flex-col">
        {NAV.map(({ href, label }) => (
          <Link
            key={href}
            href={href}
            aria-current={pathname === href ? "page" : undefined}
            className="rounded-md px-3 py-2 text-sm hover:bg-muted aria-[current=page]:bg-muted aria-[current=page]:font-medium"
          >
            {label}
          </Link>
        ))}
      </nav>
      <div className="mt-auto grid gap-2 text-sm">
        <span className="truncate text-muted-foreground" title={me.email}>
          {me.email}
        </span>
        <Button variant="outline" size="sm" onClick={signOut}>
          Sign out
        </Button>
      </div>
    </aside>
  );
}

// Keyed by organization: switching org remounts the page, so nothing loaded for the
// previous organization can stay on screen.
function Page({ children }: { children: ReactNode }) {
  const { org } = useSession();
  return (
    <div key={org.org_id} className="mx-auto grid max-w-3xl gap-6">
      {/* Suspense: required by pages that read the URL with useSearchParams */}
      <Suspense>{children}</Suspense>
    </div>
  );
}

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <SessionProvider>
      <div className="flex flex-1 flex-col md:flex-row">
        <Sidebar />
        <main className="flex-1 p-6 md:p-10">
          <Page>{children}</Page>
        </main>
      </div>
    </SessionProvider>
  );
}
