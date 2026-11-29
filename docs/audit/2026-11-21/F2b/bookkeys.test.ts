import { test } from "bun:test";
import { BookKeys } from "/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/fe/lib/lesson-book";
test("arrow on a focused tab / radio / listbox still turns the page", () => {
  for (const role of ["tab", "radio", "option", "treeitem", "gridcell"]) {
    const target = { tagName: "BUTTON", getAttribute: (n: string) => (n === "role" ? role : null), closest: () => null };
    console.log(role, BookKeys.direction({ key: "ArrowRight", target }));
  }
});
