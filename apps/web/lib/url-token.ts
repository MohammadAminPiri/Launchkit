"use client";

import { useSyncExternalStore } from "react";

const noSubscription = () => () => {};
const tokenFromHash = () => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";

/**
 * The token of an emailed link such as /verify-email#token=...
 *
 * Tokens travel after "#" on purpose: browsers never send that part of a URL to a
 * server, so the token cannot appear in an access log or a Referer header.
 *
 * Returns null until the page runs in the browser (the server never sees the
 * fragment), then the token, or "" when the link has none.
 */
export function useUrlToken(): string | null {
  return useSyncExternalStore(noSubscription, tokenFromHash, () => null);
}
