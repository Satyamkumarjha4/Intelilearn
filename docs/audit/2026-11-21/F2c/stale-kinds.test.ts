// F2c proof for F2c-005 (run in a temp copy of frontend/: copy to lib/ and `bun test lib/stale-kinds.test.ts`).
// Mirrors the wizard's own calls: picking "Numbers" for a calculation topic, then changing the topic to one that the
// judge says is not about calculation, leaves "numerical" in the request although the option is no longer shown.
import { expect, test } from "bun:test";

import { QuestionTypeCatalog, type TopicKinds } from "./question-type-catalog";
import { QuizConfigForm } from "./quiz-config-form";

test("a kind picked for the first topic stays in the request after the topic changes", () => {
  const maths: TopicKinds = { numerical: true, code: false };
  const poetry: TopicKinds = { numerical: false, code: false };
  let state = QuizConfigForm.initial();
  state = { ...state, topic: "Quadratic equations" };
  state = QuizConfigForm.toggleKind(state, "numerical"); // the learner picks Numbers (offered for `maths`)
  expect(QuestionTypeCatalog.offered(maths, state.count).map((o) => o.id)).toContain("numerical");

  // they go back and type another topic: the wizard calls setSource-less state updates and the judge answers later
  state = { ...state, topic: "Poetry of the Romantics", mode: "self_rating", rating: 4 };
  expect(QuestionTypeCatalog.offered(poetry, state.count).map((o) => o.id)).not.toContain("numerical"); // hidden...
  expect(QuizConfigForm.request(state, [])?.types).toContain("numerical"); // ...but still sent: the server answers 400

  // the only thing that re-applies the judge is choosing a count again (the component passes `kinds` there)
  expect(QuizConfigForm.setCount(state, state.count, poetry).types).toEqual(["mcq"]);
});
