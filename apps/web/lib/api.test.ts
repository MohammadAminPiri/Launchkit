import { afterEach, expect, test, vi } from "vitest";
import { api, ApiError } from "./api";

function mockFetch(...responses: [status: number, body?: unknown][]) {
  const fetchMock = vi.fn();
  for (const [status, body] of responses) {
    fetchMock.mockResolvedValueOnce(
      new Response(body === undefined ? null : JSON.stringify(body), { status }),
    );
  }
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

test("sends JSON and returns the parsed body", async () => {
  const fetchMock = mockFetch([200, { email: "ada@example.com" }]);
  expect(await api("/me")).toEqual({ email: "ada@example.com" });
  expect(fetchMock).toHaveBeenCalledWith("/api/me", expect.objectContaining({ method: "GET" }));

  mockFetch([204]);
  expect(await api("/auth/logout", { method: "POST" })).toBeUndefined();
});

test("an expired session is refreshed once and the call retried", async () => {
  const fetchMock = mockFetch([401, {}], [204], [200, { ok: true }]);
  expect(await api("/me")).toEqual({ ok: true });
  expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
    "/api/me",
    "/api/auth/refresh",
    "/api/me",
  ]);
});

test("a failed refresh surfaces the original 401", async () => {
  mockFetch(
    [401, { detail: { code: "not_authenticated", message: "Sign in to continue." } }],
    [401, {}],
  );
  const error = await api("/me").catch((e) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect(error).toMatchObject({ status: 401, code: "not_authenticated" });
});

test("auth endpoints never trigger a refresh", async () => {
  const fetchMock = mockFetch([
    401,
    { detail: { code: "invalid_credentials", message: "Wrong email or password." } },
  ]);
  await expect(api("/auth/login", { body: {} })).rejects.toThrow("Wrong email or password.");
  expect(fetchMock).toHaveBeenCalledTimes(1);
});
