// F2d proof for F2d-006: figures that round to a clean 100% or $0.000 while the underlying count is not clean.
import { expect, test } from "bun:test";

import { OverviewKpis } from "./console-charts";
import { ConsoleFormat } from "./console-format";
import { RunText } from "./run-text";
import type { ConsoleOverview } from "./types";

test("worked-calls tile: 3 failures in 1000 calls reads 100%", () => {
  const overview = {
    range: "7d",
    lessons: { started: 400, finished: 399, failed: 1, previous_started: 400, previous_finished: 399 },
    spend: { range_total: "1", per_lesson_avg: "0.01", month_to_date: "1", monthly_budget: "25" },
    calls: { total: 1000, ok: 997, retried: 0, failed: 3, fallbacks: 0 },
    daily_activity: [],
  } as unknown as ConsoleOverview;
  const worked = OverviewKpis.of(overview).find((k) => k.key === "worked")!;
  console.log("worked tile:", worked.value, "|", worked.detail);
  expect(worked.value).toBe("100%"); // passes: the tile hides the failures
  const finished = OverviewKpis.of(overview).find((k) => k.key === "finished")!;
  console.log("finished tile:", finished.value, finished.suffix, "|", finished.detail);
});

test("finished can exceed started (counted by updated_at, not by cohort): detail says '133% made it to ready'", () => {
  const overview = {
    range: "today",
    lessons: { started: 3, finished: 4, failed: 0, previous_started: 5, previous_finished: 5 },
    spend: { range_total: "0", per_lesson_avg: "0", month_to_date: "0", monthly_budget: "25" },
    calls: { total: 0, ok: 0, retried: 0, failed: 0, fallbacks: 0 },
    daily_activity: [],
  } as unknown as ConsoleOverview;
  const finished = OverviewKpis.of(overview).find((k) => k.key === "finished")!;
  console.log("finished tile:", finished.value, finished.suffix, "|", finished.detail);
  expect(finished.detail).toContain("133%");
});

test("run cost: a $0.0004 run reads $0.000, although the comment promises it will not read as free", () => {
  console.log("RunText.cost('0.0004') =", RunText.cost("0.0004"), "| ConsoleFormat.money =", ConsoleFormat.money("0.0004"));
  expect(RunText.cost("0.0004")).toBe("$0.000");
});

test("percent/duration rounding edges", () => {
  console.log(ConsoleFormat.percent(99.6), ConsoleFormat.duration(9.96), ConsoleFormat.money(999.996), RunText.duration(9.96));
});
