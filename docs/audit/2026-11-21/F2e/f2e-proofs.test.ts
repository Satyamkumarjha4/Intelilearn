// Proofs for F2e (run in a temp copy of frontend/lib: `bun test lib/f2e-proofs.test.ts`).
import { describe, expect, test } from "bun:test";

import { AuditAreas, AuditText } from "@/lib/console-audit";
import { FlowBands } from "@/lib/flow-bands";
import { ProbeQueue } from "@/lib/probe-queue";
import { ModelForm } from "@/lib/model-form";
import { FieldDraft } from "@/lib/console-credits/field-draft";
import { RefundForm } from "@/lib/console-credits/forms";
import type { AuditEntry, ConsoleModel } from "@/lib/types";

const entry = (action: string, target_type: string, id: string, before: unknown, after: unknown): AuditEntry =>
  ({ id: 1, actor: null, actor_email: "staff@example.test", action, target_type, target_id: id, before, after, changed_fields: ["balance", "amount", "reason"], created_at: "2026-11-21T00:00:00Z" }) as unknown as AuditEntry;

describe("F2e-004: money and people actions in the change log", () => {
  for (const [action, type] of [["credits.adjust", "wallet"], ["credits.price", "action_price"], ["credits.plan", "plan"], ["payments.refund", "payment_order"], ["learner.erase", "learner"], ["signup.approved", "pending_signup"]] as const) {
    test(`${action} has no sentence of its own and no area`, () => {
      const e = entry(action, type, "0b6f3c1e-aaaa", { balance: 5 }, { balance: 55, amount: 50, reason: "x" });
      const text = AuditText.sentence(e).map((s) => s.text).join("");
      console.log(action, "=>", JSON.stringify(text), "area:", AuditAreas.of(e));
      expect(text.startsWith("Ran ")).toBe(true);
      expect(AuditAreas.of(e)).toBeNull();
    });
  }
});

describe("F2e-009: the 'where learners go' preview with the mastery switch off", () => {
  test("a score of 9 is drawn as study sheets, but the server needs both hard questions right", () => {
    const view = FlowBands.of({ diagnostic_questions_per_band: 2, prereq_trigger_max_correct: 2, mastery_requires_all_correct: false, prerequisite_question_count: 5 });
    console.log(view.cells.map((c) => `${c.score}:${c.zone}`).join(" "));
    expect(view.cells.find((c) => c.score === 9)?.zone).toBe("study");
  });
});

describe("F2e-007: Test all then Test on a queued model probes it twice", () => {
  test("a model waiting in the queue is not 'testing', so a second run probes it again", async () => {
    const calls: number[] = [];
    const queue = new ProbeQueue(async (id) => { calls.push(id); await new Promise((r) => setTimeout(r, 5)); return { ok: true, latency_s: 0.1, error: null, checks: [] }; }, 1);
    const all = queue.run([1, 2, 3], {});          // "Test all": id 1 starts; 2 and 3 are waiting, so not in `testing`
    const one = queue.run([3], {});                // "Test" clicked on the waiting model 3 (button enabled)
    await Promise.all([all, one]);
    console.log("probe calls:", calls.join(","));
    expect(calls.filter((id) => id === 3).length).toBe(2);
  });
});

describe("F2e-006: the model form's price boxes", () => {
  test("a price typed here is the legacy field, which the server ignores once a ModelPrice row exists", () => {
    const model = { name: "m", label: "", provider: "g", input_cost_per_mtok: "0.1000", output_cost_per_mtok: "0.4000", price: { input: "0.15", output: "0.60", legacy: false, checked_on: "2026-01-01", source_url: "https://x", cached_input: null, valid_until: null } } as unknown as ConsoleModel;
    const values = { ...ModelForm.fromModel({ ...model, default_params: {}, context_window: 1, max_output_tokens: 1, rpm_limit: null } as ConsoleModel), input_cost_per_mtok: "9" };
    const changes = ModelForm.changes({ ...model, default_params: {}, context_window: 1, max_output_tokens: 1, rpm_limit: null } as ConsoleModel, values);
    console.log(JSON.stringify(changes));
    expect(changes).toEqual({ input_cost_per_mtok: "9" });
  });
});

describe("F2e-010: bounds the forms do not check", () => {
  test("plan and credit-rule boxes accept 0 and up to 999,999,999 (price_paise 0 = free plan)", () => {
    expect(FieldDraft.whole("0")).toBe(0);
    expect(FieldDraft.whole("999999999")).toBe(999999999);
    expect(FieldDraft.errors({ price_paise: 14700 }, { price_paise: "0" })).toEqual({});
  });
  test("a refund box accepts any positive amount, even above what remains (the server refuses)", () => {
    expect(RefundForm.amount("99999.99")).toEqual({ ok: true, rupees: "99999.99" });
  });
});
