import Link from "next/link";
import { Suspense } from "react";

// Shared frame for the signed-out pages. The Suspense boundary is required by the
// pages that read the URL (?token=...) with useSearchParams.
export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-6 p-6">
      <Link href="/" className="text-lg font-semibold tracking-tight">
        LaunchKit
      </Link>
      <div className="w-full max-w-sm">
        <Suspense>{children}</Suspense>
      </div>
    </main>
  );
}
