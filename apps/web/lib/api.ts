// The one way the browser talks to the backend. Always same-origin (/api/*), so the
// httpOnly auth cookies are sent automatically and never touched by JavaScript.

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

// Refresh tokens are single-use. If two tabs refreshed at once with the same token,
// the server would see a reuse and end the session. A Web Lock makes every tab take
// turns; each one then sends whatever cookie the previous tab left behind.
async function refreshSession(): Promise<boolean> {
  const refresh = async () => (await fetch("/api/auth/refresh", { method: "POST" })).ok;
  return globalThis.navigator?.locks
    ? navigator.locks.request("launchkit-refresh", refresh)
    : refresh();
}

/**
 * Call the API. `body` is sent as JSON (method defaults to POST when there is one).
 * Throws ApiError with the server's `code` and `message` on any non-2xx response.
 * An expired access token is refreshed once, transparently, and the call retried.
 */
export async function api<T = void>(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<T> {
  const hasBody = options.body !== undefined;
  const send = () =>
    fetch(`/api${path}`, {
      method: options.method ?? (hasBody ? "POST" : "GET"),
      headers: hasBody ? { "Content-Type": "application/json" } : undefined,
      body: hasBody ? JSON.stringify(options.body) : undefined,
    });

  let response = await send();
  if (response.status === 401 && !path.startsWith("/auth/") && (await refreshSession())) {
    response = await send();
  }

  const text = await response.text();
  const data = text ? JSON.parse(text) : undefined;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      data?.detail?.code ?? "error",
      data?.detail?.message ?? "Something went wrong. Try again.",
    );
  }
  return data as T;
}
