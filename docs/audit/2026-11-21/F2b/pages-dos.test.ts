import { test, expect } from "bun:test";
import { SandboxMessages } from "/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/fe/lib/sandbox-bridge";
import { LessonBook } from "/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/fe/lib/lesson-book";
test("pages count is not bounded", () => {
  const m = SandboxMessages.parse({ type: "pages", count: 3e7, titles: [] });
  expect(m).toEqual({ type: "pages", count: 3e7, titles: [] });
  const t = performance.now();
  const flaps = new LessonBook(0).withPages(3e7, []).flaps.length;
  console.log("flaps", flaps, "ms", Math.round(performance.now() - t));
  const h = SandboxMessages.parse({ type: "height", height: 1e12 });
  console.log(JSON.stringify(h));
});
