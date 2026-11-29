// F2c proof for F2c-004 (run in a temp copy of frontend/: copy to lib/ and `bun test lib/numeric-input.test.ts`).
// Shows that the numeric answer box sends exactly what was typed: no normalisation of "," or U+2212, no check.
import { expect, test } from "bun:test";

import { AnswerLocker } from "./attempt-flow";
import { DeckSession } from "./deck-session";
import { QuestionInputs } from "./question-inputs";

test.each(["3,14", "1,000", "1,00,000", "−3", "0,75"])("the number box sends %p unchanged", async (typed) => {
  const deck = new DeckSession(["t3"]);
  deck.answer(typed);
  const sent: unknown[] = [];
  const locker = new AnswerLocker({ saveAnswer: async (_o, _a, _q, answer) => void sent.push(answer) });
  await locker.lock("L", "A", "t3", deck.answerOf("t3")!);
  expect(sent).toEqual([typed]);
});

test("the hint never mentions separators, and the keypad for a decimal answer is the 'decimal' one", () => {
  const q = { type: "numerical" as const, decimal_precision: 2 };
  expect(QuestionInputs.number.instruction(q)).toBe("Give your answer to 2 decimal places");
  expect(QuestionInputs.number.inputMode(q)).toBe("decimal");
});
