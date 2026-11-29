// F2f proof: contrast of text/background pairs used in the F2f slice that no test holds. Run in a temp copy of frontend/.
import { test } from "bun:test";
import { readFileSync } from "node:fs";
import { Oklch } from "@/lib/contrast";

const css = readFileSync("app/globals.css", "utf8");
const decl = (sel: string) => {
  const s = css.indexOf(`${sel} {`);
  const body = css.slice(css.indexOf("{", s) + 1, css.indexOf("\n}", s));
  return Object.fromEntries([...body.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1]!, m[2]!.trim()]));
};
const T = { light: decl(":root"), dark: decl(".dark") } as Record<string, Record<string, string>>;
const c = (theme: string, name: string) => Oklch.parse(T[theme]![`--${name}`]!);
// alpha mix of fg over bg in linear-light space is not exact; approximate in oklch L (fine for a ratio estimate)
const mix = (theme: string, fg: string, bg: string, a: number) => {
  const f = c(theme, fg), b = c(theme, bg);
  return Oklch.parse(`oklch(${f.lightness * a + b.lightness * (1 - a)} ${f.chroma * a + b.chroma * (1 - a)} ${f.hue})`);
};
const pairs: [string, string, (t: string) => Oklch, (t: string) => Oklch][] = [
  ["text-destructive on bg-card (Alert destructive, form errors, profile/onboarding)", "4.5", (t) => c(t, "destructive"), (t) => c(t, "card")],
  ["text-destructive on bg-background", "4.5", (t) => c(t, "destructive"), (t) => c(t, "background")],
  ["text-destructive/90 on bg-card (AlertDescription destructive)", "4.5", (t) => mix(t, "destructive", "card", 0.9), (t) => c(t, "card")],
  ["Badge destructive: text-destructive on destructive/10", "4.5", (t) => c(t, "destructive"), (t) => mix(t, "destructive", "card", 0.1)],
  ["tab trigger: text-foreground/60 on bg-muted (TabsList default)", "4.5", (t) => mix(t, "foreground", "muted", 0.6), (t) => c(t, "muted")],
  ["text-muted-foreground on bg-muted", "4.5", (t) => c(t, "muted-foreground"), (t) => c(t, "muted")],
  ["text-muted-foreground on bg-card", "4.5", (t) => c(t, "muted-foreground"), (t) => c(t, "card")],
  ["text-marigold-text on bg-marigold-soft (cost label, notices)", "4.5", (t) => c(t, "marigold-text"), (t) => c(t, "marigold-soft")],
  ["text-muted-foreground on bg-marigold-soft (pricing 'what credits buy' caption)", "4.5", (t) => c(t, "muted-foreground"), (t) => c(t, "marigold-soft")],
  ["text-destructive-text on bg-destructive-soft (short cost label)", "4.5", (t) => c(t, "destructive-text"), (t) => c(t, "destructive-soft")],
  ["text-success-text on bg-success-soft", "4.5", (t) => c(t, "success-text"), (t) => c(t, "success-soft")],
  ["text-insight-text on bg-insight-soft", "4.5", (t) => c(t, "insight-text"), (t) => c(t, "insight-soft")],
  ["text-primary-text on bg-primary-soft", "4.5", (t) => c(t, "primary-text"), (t) => c(t, "primary-soft")],
  ["text-primary-text on bg-card", "4.5", (t) => c(t, "primary-text"), (t) => c(t, "card")],
  ["text-primary-text on bg-background", "4.5", (t) => c(t, "primary-text"), (t) => c(t, "background")],
  ["text-marigold-foreground on bg-marigold (CTA band, badge)", "4.5", (t) => c(t, "marigold-foreground"), (t) => c(t, "marigold")],
  ["text-muted-foreground on bg-background", "4.5", (t) => c(t, "muted-foreground"), (t) => c(t, "background")],
  ["landing progress panel dark: text-foreground on primary-soft", "4.5", (t) => c(t, "foreground"), (t) => c(t, "primary-soft")],
  ["landing progress panel dark: eyebrow/icon marigold-text on primary-soft", "4.5", (t) => c(t, "marigold-text"), (t) => c(t, "primary-soft")],
  ["landing progress panel light: marigold-soft icon on primary-deep (large icon, 3:1)", "3", (t) => c(t, "marigold-soft"), (t) => c(t, "primary-deep")],
  ["streak 'pending' day: text-primary-text on bg-card", "4.5", (t) => c(t, "primary-text"), (t) => c(t, "card")],
  ["streak repaired: marigold-text on marigold-soft", "4.5", (t) => c(t, "marigold-text"), (t) => c(t, "marigold-soft")],
  ["streak missed: muted-foreground on muted", "4.5", (t) => c(t, "muted-foreground"), (t) => c(t, "muted")],
  ["border (border-border) on card, non-text 3:1 (inputs, tiles)", "3", (t) => c(t, "border"), (t) => c(t, "card")],
  ["input border on card, non-text 3:1", "3", (t) => c(t, "input"), (t) => c(t, "card")],
];
test("print contrast table", () => {
  const out: string[] = ["theme | pair | ratio | need | verdict"];
  for (const [name, need, fg, bg] of pairs) for (const t of ["light", "dark"]) {
    const r = Oklch.contrast(fg(t), bg(t));
    out.push(`${t} | ${name} | ${r.toFixed(2)} | ${need} | ${r >= Number(need) ? "ok" : "FAIL"}`);
  }
  console.log(out.join("\n"));
});
