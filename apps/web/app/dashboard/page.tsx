"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";

type Me = {
  id: string;
  email: string;
  memberships: { org_id: string; name: string; slug: string; role: string; plan: string }[];
};

// Minimal signed-in page; the sidebar shell replaces this in the organizations step.
export default function DashboardPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);

  // Not signed in (or the session could not be refreshed): go to the login page.
  useEffect(() => {
    api<Me>("/me").then(setMe, () => router.replace("/login"));
  }, [router]);

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  if (!me) return null;
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
      <p className="text-muted-foreground">
        Signed in as {me.email} · {me.memberships[0]?.name}
      </p>
      <Button variant="outline" onClick={logout}>
        Sign out
      </Button>
    </main>
  );
}
