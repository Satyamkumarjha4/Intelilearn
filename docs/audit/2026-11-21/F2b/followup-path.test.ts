import { test } from "bun:test";
import { PipelineModel, PipelinePaths } from "/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/fe/lib/pipeline";
import { Journey } from "/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/fe/lib/journey";
import { LessonTabs } from "/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/fe/lib/lesson-tabs";
test("followup entry is treated as a quick-check lesson", () => {
  const lesson = { entry: "followup", self_rating: null, intent: "lesson" } as never;
  const path = PipelinePaths.of(lesson);
  console.log("path", JSON.stringify(path));
  const early = new PipelineModel("preparing_diagnostic", Date.now, "", path);
  console.log("preparing steps:", early.steps.map((s) => s.label));
  const build = new PipelineModel("generating_lesson", Date.now, "lesson", path);
  for (const node of ["load_context", "entry_router", "assess_from_source", "level_gate", "plan_lesson", "validate_plan", "write_page", "write_page", "write_page", "write_test", "authored_join", "widgets_join", "alignment_judge", "assemble_document", "persist_lesson"]) {
    build.apply({ name: "node", data: { node, status: "done" } } as never);
  }
  console.log("after full run:", build.steps.map((s) => s.label + ":" + s.status), build.percent + "%", "|", build.headline);
  console.log("journey", Journey.of({ stage: "generating_lesson", route: "lesson", assessment: { level: "foundation" }, results: { diagnostic: null, prerequisite: null }, test_status: "not_started", latest_score: null, active_run_id: "x", entry: "followup", intent: "lesson" } as never).map((s) => s.label + ":" + s.state));
  console.log("tabs", LessonTabs.of({ stage: "ready", sheets_only: false, test_status: "not_started", latest_score: null, attempts_count: 0, entry: "followup" } as never).map((t) => t.label));
});
