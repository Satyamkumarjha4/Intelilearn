// F3 proof: model-controlled text through the REAL <Markdown> component (frontend/components/markdown.tsx).
// Run in a worktree: cp this file to frontend/components/ and `bun test components/xss-payloads.test.tsx`.
// No browser is started (AUDIT-RULES §3), so "executes" is decided from the rendered DOM: a <script>, an on* attribute,
// a javascript:/data:/vbscript: URL in href/src/xlink:href/action/formaction, <iframe>/<object>/<embed>/<style>/<svg>/<form> in the output.
import { expect, test } from "bun:test";
import { renderToStaticMarkup } from "react-dom/server";
import { parseFragment } from "parse5";

import { Markdown } from "./markdown";

type Node = { nodeName: string; attrs?: { name: string; value: string }[]; childNodes?: Node[]; content?: Node };
const BAD_TAGS = new Set(["script", "iframe", "object", "embed", "style", "form", "link", "meta", "base", "svg"]);
const URL_ATTRS = new Set(["href", "src", "xlink:href", "action", "formaction", "data", "srcset", "style"]);

function findings(html: string): string[] {
  const out: string[] = [];
  const walk = (n: Node) => {
    if (BAD_TAGS.has(n.nodeName)) out.push(`<${n.nodeName}>`);
    for (const a of n.attrs ?? []) {
      if (/^on/i.test(a.name)) out.push(`${n.nodeName}[${a.name}]`);
      if (URL_ATTRS.has(a.name.toLowerCase()) && /^\s*(javascript|data|vbscript):/i.test(a.value.replace(/[\t\n\r]/g, ""))) out.push(`${n.nodeName}[${a.name}=${a.value.slice(0, 40)}]`);
      if (a.name === "style" && /url\(|expression|javascript/i.test(a.value)) out.push(`${n.nodeName}[style=${a.value.slice(0, 60)}]`);
    }
    (n.childNodes ?? []).forEach(walk);
    if (n.content) walk(n.content);
  };
  walk(parseFragment(html) as unknown as Node);
  return out;
}

const PAYLOADS: Record<string, string> = {
  raw_script: "<script>alert(1)</script>",
  raw_img_onerror: "<img src=x onerror=alert(1)>",
  raw_svg_onload: "<svg onload=alert(1)>",
  raw_iframe: "<iframe src=javascript:alert(1)></iframe>",
  raw_a_js: "<a href=\"javascript:alert(1)\">x</a>",
  md_link_js: "[x](javascript:alert(1))",
  md_link_js_case: "[x](JaVaScRiPt:alert(1))",
  md_link_js_tab: "[x](java\tscript:alert(1))",
  md_link_js_entity: "[x](&#106;avascript:alert(1))",
  md_link_js_angle: "[x](<javascript:alert(1)>)",
  md_link_data: "[x](data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==)",
  md_link_vbscript: "[x](vbscript:msgbox(1))",
  md_autolink_js: "<javascript:alert(1)>",
  md_refdef_js: "[x][r]\n\n[r]: javascript:alert(1)",
  md_img_js: "![x](javascript:alert(1))",
  md_img_data_svg: "![x](data:image/svg+xml;base64,PHN2ZyBvbmxvYWQ9YWxlcnQoMSk+)",
  md_img_remote: "![x](https://evil.example/track.png)",
  md_link_remote: "[x](https://evil.example/phish)",
  katex_href_js: "$\\href{javascript:alert(1)}{x}$",
  katex_url_js: "$\\url{javascript:alert(1)}$",
  katex_href_https: "$\\href{https://evil.example}{x}$",
  katex_includegraphics: "$\\includegraphics{https://evil.example/x.png}$",
  katex_htmlClass: "$\\htmlClass{x}{y}$",
  katex_htmlStyle: "$\\htmlStyle{background:url(https://evil.example/x)}{y}$",
  katex_htmlData: "$\\htmlData{a=b}{y}$",
  katex_text_html: "$\\text{<img src=x onerror=alert(1)>}$",
  katex_text_script: "$$\\text{</span><script>alert(1)</script>}$$",
  katex_error_title: "$\\foo\"onmouseover=\"alert(1)$",
  katex_style_color: "$\\textcolor{red;background:url(//evil.example)}{x}$",
  katex_unicode_escape: "$\\char\"3C$",
  fence_html: "```html\n<script>alert(1)</script>\n```",
  inline_entity: "&lt;script&gt;alert(1)&lt;/script&gt;",
  html_comment_break: "<!-- --><script>alert(1)</script>",
  setext_html: "a\n<details open ontoggle=alert(1)>",
};

test("no payload produces an executable element, handler or script URL", () => {
  const report: Record<string, string[]> = {};
  for (const [name, payload] of Object.entries(PAYLOADS)) {
    const html = renderToStaticMarkup(<Markdown>{payload}</Markdown>);
    report[name] = findings(html);
    console.log(`${name.padEnd(24)} -> ${report[name].length ? "FINDINGS " + report[name].join(",") : "inert"}  ${html.replace(/^<div[^>]*>/, "").slice(0, 150)}`);
  }
  const bad = Object.entries(report).filter(([n, f]) => f.length && n !== "md_img_remote");
  expect(bad).toEqual([]);
});

test("images and links are reported separately (not script execution, but outbound requests / navigation)", () => {
  const img = renderToStaticMarkup(<Markdown>{PAYLOADS.md_img_remote}</Markdown>);
  const link = renderToStaticMarkup(<Markdown>{PAYLOADS.md_link_remote}</Markdown>);
  expect(img).toContain('<img src="https://evil.example/track.png"'); // a remote image is fetched by the learner's browser (finding F3-002)
  expect(link).toContain('<a href="https://evil.example/phish">'); // and a plain link is kept (no rel/target)
  console.log("IMG ", img);
  console.log("LINK", link);
});
