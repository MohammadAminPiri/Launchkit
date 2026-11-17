"use client";

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useSession } from "@/lib/session";

export default function OverviewPage() {
  const { me, org } = useSession();
  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">{org.name}</h1>
      <div className="grid gap-4 sm:grid-cols-3">
        {[
          ["Signed in as", me.email],
          ["Your role", org.role],
          ["Plan", org.plan],
        ].map(([label, value]) => (
          <Card key={label}>
            <CardHeader>
              <CardDescription>{label}</CardDescription>
              <CardTitle className="truncate">{value}</CardTitle>
            </CardHeader>
          </Card>
        ))}
      </div>
    </>
  );
}
