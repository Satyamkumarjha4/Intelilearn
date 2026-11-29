// F2f proof: what the PDF export prints for Hindi, symbols and formulas. Run in a temp copy of frontend/.
import { expect, test } from "bun:test";
import { pdf } from "@react-pdf/renderer";
import { writeFileSync } from "node:fs";
import { StudyPdf } from "@/lib/pdf/study-pdf";
import { LessonPdf } from "@/lib/pdf/lesson-pdf";
import { PlainText } from "@/lib/plain-text";

const sheet = {
  title: "जल चक्र (Water cycle) cheat sheet",
  summary: "पानी का चक्र: वाष्पीकरण → संघनन → वर्षा. Speed \\(\\leq\\) 5, angle α, √2, ∞, ≠",
  sections: [
    {
      heading: "Formulas / सूत्र",
      items: [
        { label: "Speed", content: "Use $v = \\frac{d}{t}$ and $x \\geq \\sqrt{2}$", formula: "v = \\frac{d}{t}", variables: [{ symbol: "v", meaning: "वेग" }], when_to_use: "" },
        { label: "Price", content: "It costs $5 and $10 in total", formula: "", variables: [], when_to_use: "" },
      ],
    },
  ],
};

test("render the sheet to a PDF file", async () => {
  const el = StudyPdf.element("cheat_sheet", sheet as never);
  const blob = await pdf(el).toBlob();
  writeFileSync("/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/proof-study.pdf", Buffer.from(await blob.arrayBuffer()));
  expect(blob.size).toBeGreaterThan(500);
});

test("PlainText on typical formulas", () => {
  const rows = ["v = \\frac{d}{t}", "$\\frac{1}{2}mv^2$", "It costs $5 and $10", "x \\geq \\sqrt{2}", "\\sin\\theta", "a_{n}^{2}", "\\int_0^1 x\\,dx"];
  console.log(rows.map((r) => `${JSON.stringify(r)} -> ${JSON.stringify(PlainText.of(r))}`).join("\n"));
});
