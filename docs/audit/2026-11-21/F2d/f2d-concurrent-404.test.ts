// F2d proof for F2d-001: two console requests that both meet the expired-session 404 at the same moment.
// The first renews the session and is retried; the second is told "renewed less than a minute ago" and gives the 404
// back at once, although the renewal is still in flight. useConsoleQuery turns that 404 into notFound().
import { expect, test } from "bun:test";

import { ApiError, type ApiClient } from "./api";
import { ConsoleApi } from "./console-api";

test("two parallel requests after the access cookie expired: one is retried, the other gets a 404 (staff would see Not Found)", async () => {
  let sessionValid = false;
  let refreshes = 0;
  const client = {
    request: async (path: string) => {
      if (!sessionValid) throw new ApiError(404, "not_found", "Not found.");
      return { path };
    },
    // the real ApiClient.refreshSession() shares one promise; it takes a network round trip
    refreshSession: async () => {
      refreshes += 1;
      await new Promise((resolve) => setTimeout(resolve, 20));
      sessionValid = true;
      return true;
    },
  } as unknown as ApiClient;
  const api = new ConsoleApi(client, () => Date.now());

  // the overview and the sidebar's failed-runs badge both poll every 60 s, so they fire together
  const results = await Promise.allSettled([api.overview("7d"), api.runs({ status: "failed", pageSize: 100 })]);

  console.log(results.map((r) => r.status), "refreshes:", refreshes);
  expect(results[0].status).toBe("fulfilled");
  expect(results[1].status).toBe("fulfilled"); // FAILS: it is rejected with a 404
});
