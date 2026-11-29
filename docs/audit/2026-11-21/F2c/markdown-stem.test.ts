import { expect, test } from "bun:test";
import { renderToStaticMarkup } from "react-dom/server";
import { createElement } from "react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkMath from "remark-math";

const md = (s: string) => renderToStaticMarkup(createElement(ReactMarkdown, { remarkPlugins: [remarkMath], rehypePlugins: [rehypeKatex] }, s));
test("proof", () => {
  for (const s of ["Evaluate 5*x + 3*y when x = 2 and y = 4", "What does `mid` hold in binary_search(low, high)?", "A cost of $5 and $10 in total", "Compute 2^10 and 3*4*5", "Which line has <b>bold</b> text?"]) console.log(JSON.stringify(s), "=>", md(s));
  expect(true).toBe(true);
});
