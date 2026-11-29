// F2d proof for F2d-002 and the 404 half of F2d-001: what a failed background refetch looks like to OverviewView.
// OverviewView draws the error state only when `error && !data`; after a first success `data` stays.
import { expect, test } from "bun:test";
import { QueryObserver } from "@tanstack/react-query";

import { ApiError } from "./api";
import { ConsoleErrors, ConsoleQueryClient } from "./console-queries";

test("a failed refetch keeps the old data and sets error: the page draws the old numbers and says nothing", async () => {
  const client = ConsoleQueryClient.create();
  let up = true;
  const observer = new QueryObserver(client, {
    queryKey: ["console", "overview", "7d"],
    queryFn: async () => {
      if (!up) throw new ApiError(502, "error", "Request failed (502)");
      return { health: { database: { ok: true } } };
    },
    retry: false,
  });
  await observer.refetch();
  up = false;
  await observer.refetch();
  const result = observer.getCurrentResult();
  console.log({ status: result.status, hasData: result.data !== undefined, error: String(result.error) });
  expect(result.data).toBeDefined(); // `error && !data` is false: no ErrorState, no banner, health still "working"
  expect(result.error).not.toBeNull();
});

test("a 404 on a refetch is also kept as `error` with data present: useConsoleQuery then calls notFound() mid-session", async () => {
  const client = ConsoleQueryClient.create();
  let gone = false;
  const observer = new QueryObserver(client, {
    queryKey: ["console", "failed-runs"],
    queryFn: async () => {
      if (gone) throw new ApiError(404, "not_found", "Not found.");
      return 2;
    },
    retry: false,
  });
  await observer.refetch();
  gone = true;
  await observer.refetch();
  const result = observer.getCurrentResult();
  console.log({ data: result.data, isNotFound: ConsoleErrors.isNotFound(result.error) });
  expect(ConsoleErrors.isNotFound(result.error)).toBe(true); // -> notFound() is thrown although the page had data
});
