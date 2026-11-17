import Link from "next/link";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";

// Header and footer for the public pages (landing, pricing, legal).
export default function MarketingLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <header className="border-b">
        <div className="mx-auto flex max-w-5xl items-center gap-4 p-4">
          <Link href="/" className="mr-auto text-lg font-semibold tracking-tight">
            LaunchKit
          </Link>
          <Link href="/pricing" className="text-sm hover:underline">
            Pricing
          </Link>
          <Link href="/login" className="text-sm hover:underline">
            Sign in
          </Link>
          <Button asChild size="sm">
            <Link href="/register">Get started</Link>
          </Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 p-6 md:py-16">{children}</main>
      <footer className="border-t">
        <div className="mx-auto flex max-w-5xl flex-wrap gap-4 p-4 text-sm text-muted-foreground">
          <span className="mr-auto">© LaunchKit</span>
          <Link href="/impressum" className="hover:underline">
            Impressum
          </Link>
          <Link href="/datenschutz" className="hover:underline">
            Datenschutz
          </Link>
        </div>
      </footer>
    </>
  );
}
